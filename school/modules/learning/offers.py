"""What module 5 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg


def topics(c: psycopg.Connection, subject_id: object, grade: int | None = None, language: str = "en") -> list[dict]:
    """The topics of a subject: [{"code", "name", "grade"}], name in this language (English where it has none). subject_id: the id or the code."""
    rows = c.execute("""select t.code, t.names, t.grade from learning.topic t join core.subject s on s.id = t.subject_id
                        where (s.id::text = %(s)s or s.code = %(s)s) and (%(g)s::int is null or t.grade = %(g)s) order by t.grade, t.code""",
                     {"s": str(subject_id), "g": grade}).fetchall()
    return [{"code": r["code"], "name": r["names"].get(language) or r["names"]["en"], "grade": r["grade"]} for r in rows]


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything that module 5 holds about one person: his answers to quizzes, each with all its marks, and the quizzes he began or handed in."""
    answers = c.execute("""select a.id, z.title as quiz, q.text as question, a.given, a.way, a.at,
                                  coalesce((select json_agg(json_build_object('points', m.points, 'out_of', m.out_of, 'how', m.how, 'final', m.final, 'note', m.note, 'at', m.at) order by m.at)
                                            from learning.mark m where m.answer_id = a.id), '[]') as marks
                           from learning.answer a join learning.quiz z on z.id = a.quiz_id join learning.question q on q.id = a.question_id
                           where a.person_id = %s order by a.at""", (str(person_id),)).fetchall()
    turns = c.execute("""select z.title as quiz, t.started_at, t.until, t.sent_at from learning.attempt t join learning.quiz z on z.id = t.quiz_id
                         where t.person_id = %s order by t.started_at""", (str(person_id),)).fetchall()
    return {"answers": [{k: (v if isinstance(v, (dict, list)) else str(v)) for k, v in r.items()} for r in answers],
            "quizzes": [{k: str(v) for k, v in r.items()} for r in turns]}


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


def to_mark(c: psycopg.Connection, person_id: str) -> int:
    """How many answers wait for this teacher's word, for the start page of module 1: their newest mark is only a suggestion. Of the quizzes of the classes
    and subjects that this teacher teaches, counted as the list of the quizzes counts them, so that both pages show the same number."""
    return c.execute("""select count(*) as n from learning.answer a join learning.quiz z on z.id = a.quiz_id
                        join lateral (select m.final from learning.mark m where m.answer_id = a.id order by m.at desc limit 1) m on true
                        where not m.final and exists (select from core.teaches t where t.person_id = %s and t.class_id = z.class_id and t.subject_id = z.subject_id)""",
                     (str(person_id),)).fetchone()["n"]


def to_answer(c: psycopg.Connection, person_id: str) -> int:
    """How many open quizzes of the own classes this student has not handed in, for the start page and the bell (module 1). One whose day is over is not counted."""
    return c.execute("""select count(*) as n from learning.quiz z join core.class_student s on s.class_id = z.class_id and s.person_id = %(me)s
                        where z.state = 'open' and (z.due_at is null or z.due_at > now())
                          and not exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = %(me)s and t.sent_at is not null)""", {"me": str(person_id)}).fetchone()["n"]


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
