"""What module 5 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg

from school.offers import ask


def topics(c: psycopg.Connection, subject_id: object, grade: int | None = None, language: str = "en") -> list[dict]:
    """The topics of a subject: [{"code", "name", "grade"}], name in this language (English where it has none). subject_id: the id or the code."""
    rows = c.execute("""select t.code, t.names, t.grade from learning.topic t join core.subject s on s.id = t.subject_id
                        where (s.id::text = %(s)s or s.code = %(s)s) and (%(g)s::int is null or t.grade = %(g)s) order by t.grade, t.code""",
                     {"s": str(subject_id), "g": grade}).fetchall()
    return [{"code": r["code"], "name": r["names"].get(language) or r["names"]["en"], "grade": r["grade"]} for r in rows]


def asks_running_test(c: psycopg.Connection, text: str, class_id: object) -> bool:
    """Is this a question of a test that the class writes at the moment? Then the AI teacher says nothing to it (masters.allowed). A test: a quiz in the class, or one with a time.
    The same: it holds all numbers of the question (three or more of them), or nearly all of its words."""
    import re

    parts = lambda said: re.findall(r"\d+|[^\W\d_]+", said.lower())  # noqa: E731
    asked = parts(text)
    for row in c.execute("""select q.text from learning.quiz z join learning.quiz_question n on n.quiz_id = z.id join learning.question q on q.id = n.question_id
                            where z.class_id = %s and z.state = 'open' and (z.place = 'class' or z.minutes is not null)""", (str(class_id),)).fetchall():
        theirs = parts(row["text"])
        numbers, words = [w for w in theirs if w.isdigit()], {w for w in theirs if not w.isdigit()}
        if sorted(numbers) == sorted(w for w in asked if w.isdigit()) and (len(numbers) >= 3 or len(words) >= 3 and len(words & set(asked)) >= 0.75 * len(words)):
            return True
    return False


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything that module 5 holds about one person: his answers to quizzes, each with all its marks, and the quizzes he began or handed in."""
    answers = c.execute("""select a.id, z.title as quiz, q.text as question, a.given, a.way, a.at,
                                  coalesce((select json_agg(json_build_object('points', m.points, 'out_of', m.out_of, 'how', m.how, 'final', m.final, 'note', m.note, 'at', m.at) order by m.at)
                                            from learning.mark m where m.answer_id = a.id), '[]') as marks
                           from learning.answer a join learning.quiz z on z.id = a.quiz_id join learning.question q on q.id = a.question_id
                           where a.person_id = %s order by a.at""", (str(person_id),)).fetchall()
    turns = c.execute("""select z.title as quiz, t.started_at, t.until, t.sent_at from learning.attempt t join learning.quiz z on z.id = t.quiz_id
                         where t.person_id = %s order by t.started_at""", (str(person_id),)).fetchall()
    given = c.execute("""select z.title as quiz, f.why, z.opened_at as at from learning.quiz_for f join learning.quiz z on z.id = f.quiz_id where f.person_id = %s order by z.opened_at""", (str(person_id),)).fetchall()
    reminded = c.execute("select z.title as quiz, r.at from learning.reminder r join learning.quiz z on z.id = r.quiz_id where r.person_id = %s order by r.at", (str(person_id),)).fetchall()
    switched = c.execute("select s.name as subject, o.is_on, o.at from learning.own_homework o join core.subject s on s.id = o.subject_id where o.person_id = %s order by o.at", (str(person_id),)).fetchall()
    plain = lambda rows: [{k: (v if isinstance(v, (dict, list, bool)) else str(v)) for k, v in r.items()} for r in rows]  # noqa: E731
    return {"answers": plain(answers), "quizzes": [{k: str(v) for k, v in r.items()} for r in turns],
            **{name: plain(rows) for name, rows in (("own_exercises", given), ("reminders", reminded), ("own_exercises_on", switched)) if rows}}


def marks(c: psycopg.Connection, people: list[str]) -> list[dict]:
    """The marks of quizzes that count for the reports of module 6: only of quizzes whose marks the teacher gave out (released), each answer with its
    newest mark, so the teacher's word (a mark by hand, a correction, also after the release), never the machine's alone. An answer of a quiz whose
    marks were not given out is missing here: it counts as answered and waiting. [{"person", "quiz", "question", "right"}]"""
    if not people:
        return []
    return c.execute("""select distinct on (a.id) a.person_id::text as person, a.quiz_id::text as quiz, a.question_id::text as question,
                               coalesce(m.correct, m.points >= m.out_of) as right
                        from learning.answer a join learning.quiz z on z.id = a.quiz_id join learning.mark m on m.answer_id = a.id
                        where z.released_at is not null and a.person_id = any(%s::uuid[]) order by a.id, m.at desc""", (people,)).fetchall()


def lesson_over(c: psycopg.Connection, session_id: str) -> int:
    """The lesson has ended: a quiz that still runs in it is closed, as with "Close the quiz". Else it stands as "running now" for good. How many there were. A quiz at home goes on, and one
    that was not opened is free for the next lesson."""
    shut = [r["id"] for r in c.execute("update learning.quiz set state = 'closed', closed_at = now() where session_id = %s and place = 'class' and state = 'open' returning id", (session_id,)).fetchall()]
    c.execute("update learning.attempt set sent_at = now() where quiz_id = any(%s) and sent_at is null", (shut,))
    c.execute("update learning.quiz set session_id = null where session_id = %s and state = 'ready'", (session_id,))
    for to in ("students", "board") if shut else ():
        ask("classroom.send", c, session_id, "quiz", {"question": None}, to=to, stand_in=None)  # the question leaves the screens
    return len(shut)


def to_mark(c: psycopg.Connection, person_id: str) -> int:
    """How many answers wait for this teacher's word, for the start page of module 1: their newest mark is only a suggestion. Of the quizzes of the classes
    and subjects that this teacher teaches, counted as the list of the quizzes counts them, so that both pages show the same number."""
    return c.execute("""select count(*) as n from learning.answer a join learning.quiz z on z.id = a.quiz_id
                        join lateral (select m.final from learning.mark m where m.answer_id = a.id order by m.at desc limit 1) m on true
                        where not m.final and exists (select from core.teaches t where t.person_id = %s and t.class_id = z.class_id and t.subject_id = z.subject_id)""",
                     (str(person_id),)).fetchone()["n"]


def calls(c: psycopg.Connection, person_id: str) -> int:
    """How many of them may be a call for help (api.py, cries) and wait for this teacher, also from a quiz at home that nobody corrects before its last day: the bell names them before everything else.
    Only a number, and only for the teachers of this class in this subject. It stops when the teacher has given the mark."""
    return c.execute("""select count(*) as n from learning.answer a join learning.quiz z on z.id = a.quiz_id
                        join lateral (select m.final, m.why from learning.mark m where m.answer_id = a.id order by m.at desc limit 1) m on true
                        where not m.final and m.why->>'reason' = 'person'
                          and exists (select from core.teaches t where t.person_id = %s and t.class_id = z.class_id and t.subject_id = z.subject_id)""", (str(person_id),)).fetchone()["n"]


def to_answer(c: psycopg.Connection, person_id: str) -> int:
    """How many open quizzes of the own classes this student has not handed in, for the start page and the bell (module 1). One whose day is over is not counted."""
    return c.execute("""select count(*) as n from learning.quiz z join core.class_student s on s.class_id = z.class_id and s.person_id = %(me)s
                        where z.state = 'open' and (z.due_at is null or z.due_at > now()) and (not z.for_some or exists (select from learning.quiz_for f where f.quiz_id = z.id and f.person_id = %(me)s))
                          and not exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = %(me)s and t.sent_at is not null)""", {"me": str(person_id)}).fetchone()["n"]


def reminded(c: psycopg.Connection, person_id: str) -> list[dict]:
    """The quizzes at home of which his teacher reminded this student and that he can still hand in: [{"quiz", "title", "due_at", "at"}], for the bell and the start page."""
    return c.execute("""select distinct on (z.id) z.id::text as quiz, z.title, z.due_at, r.at from learning.reminder r join learning.quiz z on z.id = r.quiz_id
                        where r.person_id = %(me)s and z.state = 'open' and (z.due_at is null or z.due_at > now())
                          and not exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = %(me)s and t.sent_at is not null) order by z.id, r.at desc""", {"me": str(person_id)}).fetchall()


def homework(c: psycopg.Connection, people: list[str], since: object = None, until: object = None, class_id: object = None) -> dict[str, dict[str, int]]:
    """{student: {"given", "done"}} of the quizzes at home (own exercises too) that were given in this time (dates of the school), for "x of y done" in a report.
    One that is open and not handed in yet is not counted: nobody missed it. A student to whom nothing was given is missing here."""
    from . import own

    return own.done_by(c, [str(p) for p in people], since, until, class_id) if people else {}


def give(c: psycopg.Connection, me, class_id: object, subject_id: object, people: dict[str, list[str]], *, kind: str = "revision", days: int = 7, language: str = "") -> str | None:
    """A mixed set of older topics for these students, after the teacher's yes (module 6, its ideas): people = {student: [topic codes]}. Each gets questions at his level,
    never more minutes on the day it is due than the school allows. The id of the quiz, or None when there is nothing to give (no approved questions, or the day is full)."""
    from . import own

    return own.revise(c, me, class_id, subject_id, people, kind=kind, days=days, language=language or None)


QUIZ_ID = "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"  # a quiz of this module is named by its id


def waits_sql(e: str = "e") -> str:
    """Whether one answer.given event named e waits for a mark that a teacher can give on the pages of this module: an answer to a quiz of module 5 without the
    mark of right_sql. An answer on paper that came without a mark (the practice school of module 1) waits for nobody here, as in to_mark()."""
    return f"({e}.data->>'quiz' ~* '{QUIZ_ID}' and {right_sql(e)} is null)"


def right_sql(e: str = "e") -> str:
    """The rule of marks() as SQL for one answer.given event named e, for pages that count many answers at once (the start pages of module 1):
    true or false only by the newest mark of a quiz whose marks the teacher gave out, null while it waits; an answer without a quiz of this module (none,
    or one named by a title as in the practice school of module 1) keeps its own."""
    return f"""(case when {e}.data->>'quiz' ~* '{QUIZ_ID}' then (select coalesce(m.correct, m.points >= m.out_of) from learning.answer a join learning.quiz z on z.id = a.quiz_id
                     join learning.mark m on m.answer_id = a.id where z.released_at is not null and a.quiz_id = ({e}.data->>'quiz')::uuid
                     and a.question_id = ({e}.data->>'question')::uuid and a.person_id = {e}.person_id order by m.at desc limit 1)
                 else case {e}.data->>'right' when 'true' then true when 'false' then false end end)"""


_OUT_OF = """coalesce((select sum(q.marks) from learning.quiz_for f join learning.question q on q.id = any(f.question_ids) where f.quiz_id = z.id and f.person_id = {person}),
                       (select sum(q.marks) from learning.quiz_question x join learning.question q on q.id = x.question_id where x.quiz_id = z.id), 0)::float8"""


def quiz_named(c: psycopg.Connection, quiz_id: object) -> dict | None:
    """One quiz of this school for another program (links): {"title", "class", "subject", "out_of"}, or None. No question and no answer."""
    return c.execute(f"""select z.title, z.class_id::text as class, j.name as subject, {_OUT_OF.format(person="null::uuid")} as out_of
                         from learning.quiz z join core.subject j on j.id = z.subject_id where z.id = %s""", (str(quiz_id),)).fetchone()


def results(c: psycopg.Connection) -> list[dict]:
    """For the mark book of another program (links): of each quiz whose marks the teacher gave out, the points of each student who answered, with the newest word of the teacher.
    [{"quiz", "title", "class", "subject", "person", "points", "out_of", "released_at"}]. Quizzes of the last 400 days; nothing that still waits for the teacher."""
    return c.execute(f"""select z.id::text as quiz, z.title, z.class_id::text as class, j.name as subject, a.person_id::text as person, sum(m.points) filter (where m.final)::float8 as points,
                                {_OUT_OF.format(person="a.person_id")} as out_of, z.released_at
                         from learning.quiz z join core.subject j on j.id = z.subject_id join learning.answer a on a.quiz_id = z.id
                         join lateral (select points, final from learning.mark where answer_id = a.id order by at desc limit 1) m on true
                         where z.released_at > now() - interval '400 days' group by z.id, j.name, a.person_id having bool_and(m.final) order by z.released_at, z.id, a.person_id""").fetchall()
