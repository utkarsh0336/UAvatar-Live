"""Quizzes, the question bank, marks and question papers (module 5). PDF 2.1, 8.1 and 8.3.

- The bank: questions of six kinds, each with a topic, a level, a language, the page it comes from and a state. Only approved ones are used;
  an approved question is never changed, only withdrawn, so that old results stay right.
- A quiz runs in class (the teacher shows one question after the other, also on the screens of a running lesson of module 2) or at home.
  Every answer is a row in learning.answer and the event answer.given, in the same transaction. An answer that comes twice counts once.
- Marks: choices by the key, numbers and formulas by calculation (SymPy, in a marking process of its own with a hard limit of time and memory), short
  texts by a rubric. A rubric is only a suggestion until the teacher says yes; a number that can be read in two ways and a late answer go to the teacher;
  the teacher sees every calculated mark before the marks are given free, and no student sees a mark before that (PDF 8.3: no grading without a person).
  A student never sees the key of a question.
- A question paper to print, with its answers apart and a second version in another order.
"""
from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import FIRST, Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import daily, mark, own, worker

router = APIRouter(lifespan=daily.start)
router.include_router(own.router)
LANGUAGE = Language
GRACE = timedelta(seconds=30)  # an answer that was on its way when the time ran out still counts


# --- what goes in and out -------------------------------------------------------------------------------------------------------------------------------------

class Topic(BaseModel):
    id: UUID
    code: str
    names: dict[str, str]
    grade: int
    subject_id: UUID
    subject: str


class Group(BaseModel):
    id: UUID
    name: str
    grade: int


class Subject(BaseModel):
    id: UUID
    code: str
    name: str


class Lesson(BaseModel):
    id: UUID
    class_id: UUID
    class_name: str
    title: str
    state: str


class Choices(BaseModel):
    classes: list[Group]
    subjects: list[Subject]
    topics: list[Topic]
    lessons: list[Lesson]
    on: bool = True  # module 12: quizzes are switched on for this school


def switched_on(c: psycopg.Connection, me: Person) -> bool:
    return bool(ask("licences.allows", c, me.school_id, "quizzes", stand_in=True))


def licensed(c: psycopg.Connection, me: Person) -> None:
    """Module 12: quizzes are a switch of the school, asked when a quiz is made, opened and begun by a student. Off: what runs may be finished
    (a begun turn, its answers, closing and marking), and everything may be read."""
    if not switched_on(c, me):
        raise Refused(403, "Quizzes are switched off for this school.", "A quiz that runs can be finished, and every mark can still be read. Ask the administrator of your school.",
                      code="quizzes_off")


class QuestionIn(BaseModel):
    topic_id: UUID
    kind: Literal["one", "many", "number", "text", "match", "picture"]
    level: int = Field(ge=1, le=3)
    language: LANGUAGE
    text: str = Field(min_length=1, max_length=1000)
    body: dict[str, Any] = {}
    key: dict[str, Any]
    marks: float = Field(default=1, gt=0, le=100)
    source: str = Field(default="", max_length=300)


class QuestionOut(BaseModel):
    id: UUID
    topic_id: UUID
    topic: dict[str, str]
    kind: str
    level: int
    language: str
    text: str
    body: dict[str, Any]
    key: dict[str, Any]
    marks: float
    source: str
    state: str
    made_how: str
    made_by: str | None
    approved_by: str | None
    approved_at: datetime | None
    used: int


class NewQuiz(BaseModel):
    class_id: UUID
    title: str = Field(min_length=1, max_length=120)
    place: Literal["class", "home"]
    language: LANGUAGE = "en"
    minutes: int | None = Field(default=None, ge=1, le=240)
    due_at: datetime | None = None
    topics: list[UUID] = Field(default=[], max_length=20)
    levels: list[int] = Field(default=[1, 2, 3], max_length=3)
    count: int = Field(default=10, ge=1, le=50)
    question_ids: list[UUID] = Field(default=[], max_length=50)
    session_id: UUID | None = None
    students: list[UUID] = Field(default=[], max_length=200)  # only for these students of the class, at home; empty: the whole class
    follow: bool = False  # at home: the same topics for everybody, each question at the level of the student who gets it


class QuizRow(BaseModel):
    id: UUID
    title: str
    class_id: UUID
    class_name: str
    subject: str
    language: str
    place: str
    state: str
    minutes: int | None
    due_at: datetime | None
    shown: int
    questions: int
    marks: float
    made_at: datetime
    opened_at: datetime | None
    closed_at: datetime | None
    released_at: datetime | None
    session_id: UUID | None
    practice: bool = False  # made of practice questions written by UAvatar: the pages say so
    kind: str = "quiz"  # quiz, own (own exercises for each student) or revision (older topics again)
    for_some: bool = False  # not for the whole class
    # for the teacher
    students: int = 0
    answered: int = 0
    done: int = 0  # handed in
    waiting: int = 0
    # for a student
    why: list[own.Why] = []  # why he got it, in numbers
    reminded_at: datetime | None = None  # his teacher reminded him
    started: bool = False
    sent: bool = False
    points: float | None = None
    more_time: float | None = 1.0  # his own time is minutes times this; None: no time limit for him (module 8)


class QuizQuestion(BaseModel):
    id: UUID
    n: int
    kind: str
    level: int
    topic: dict[str, str]
    text: str
    body: dict[str, Any]
    key: dict[str, Any] | None = None
    marks: float
    source: str
    answers: int = 0
    right: int = 0


class QuizOut(QuizRow):
    items: list[QuizQuestion]


class Do(BaseModel):
    what: Literal["open", "show", "next", "close"]
    n: int | None = Field(default=None, ge=1, le=50)
    session_id: UUID | None = None


class Mine(BaseModel):
    """What a student sees of a quiz: the questions without their keys, his own answers, and his time."""
    quiz: QuizRow
    items: list[QuizQuestion]
    answers: dict[str, dict[str, Any]]
    until: datetime | None
    started_at: datetime | None = None
    more_time: float | None  # None: no time limit for this student (module 8)
    now: datetime


class AnswerIn(BaseModel):
    id: UUID
    question_id: UUID
    way: Literal["voice", "text", "picture"]
    given: dict[str, Any]
    made_after: float | None = Field(default=None, ge=0, le=60 * 60 * 24 * 120)  # seconds since the start the service gave, as the device counted them
    language: LANGUAGE | None = None  # of the page the student answered in: it says how a number is written (1,000 or 2,5)


class Saved(BaseModel):
    id: UUID
    question_id: UUID
    already: bool
    late: bool = False


class Marked(BaseModel):
    points: float
    out_of: float
    correct: bool | None
    how: str
    final: bool
    why: dict[str, Any]
    note: str
    by: str | None
    at: datetime


class AnswerRow(BaseModel):
    id: UUID
    person_id: UUID
    question_id: UUID
    n: int
    given: dict[str, Any]
    way: str
    at: datetime
    more_time: bool | None = None  # it counts only thanks to the student's more time (module 8). None: said only to a teacher of the class
    mark: Marked
    before: list[Marked]


class StudentRow(BaseModel):
    id: UUID
    name: str
    answered: int
    points: float
    out_of: float
    questions: int = 0  # his own number, where each student has other ones
    waiting: int
    sent: bool


class Marks(BaseModel):
    quiz: QuizRow
    items: list[QuizQuestion]
    students: list[StudentRow]
    answers: list[AnswerRow]


class ReleaseIn(BaseModel):
    seen: list[UUID] = Field(default=[], max_length=5000)  # the calculated marks that the page showed the teacher before "Give the marks"


class MarkIn(BaseModel):
    points: float = Field(ge=0, le=100)
    note: str = Field(default="", max_length=300)


class Result(BaseModel):
    quiz: QuizRow
    items: list[QuizQuestion]
    answers: dict[str, dict[str, Any]]
    marks: dict[str, Marked]
    points: float
    out_of: float


class NewPaper(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    language: LANGUAGE = "en"
    topics: list[UUID] = Field(min_length=1, max_length=20)
    levels: list[int] = Field(default=[1, 2, 3], min_length=1, max_length=3)
    marks: int = Field(default=20, ge=1, le=200)


class PaperRow(BaseModel):
    id: UUID
    title: str
    language: str
    subject: str
    wanted: dict[str, Any]
    questions: int
    marks: float
    made_by: str | None
    made_at: datetime


class PaperOut(PaperRow):
    school: str
    items: list[QuizQuestion]
    versions: dict[str, list[int]]


# --- helpers --------------------------------------------------------------------------------------------------------------------------------------------------

TOPIC = """select t.id, t.code, t.names, t.grade, t.subject_id, s.name as subject from learning.topic t join core.subject s on s.id = t.subject_id"""
QUESTION = """select q.id, q.topic_id, t.names as topic, q.kind, q.level, q.language, q.text, q.body, q.key, q.marks::float as marks, q.source, q.state, q.made_how,
                     m.shown_name as made_by, a.shown_name as approved_by, q.approved_at,
                     (select count(*) from learning.quiz_question x where x.question_id = q.id) + (select count(*) from learning.paper_question x where x.question_id = q.id) as used
              from learning.question q join learning.topic t on t.id = q.topic_id left join core.person m on m.id = q.made_by left join core.person a on a.id = q.approved_by"""
QUIZ = """select z.id, z.title, z.class_id, k.name as class_name, z.subject_id, s.name as subject, z.language, z.place, z.state, z.minutes, z.due_at, z.shown,
                 (select count(*) from learning.quiz_question x where x.quiz_id = z.id) as questions,
                 coalesce((select sum(q.marks) from learning.quiz_question x join learning.question q on q.id = x.question_id where x.quiz_id = z.id), 0)::float as marks,
                 z.made_at, z.opened_at, z.closed_at, z.released_at, z.session_id, z.kind, z.for_some,
                 exists (select from learning.quiz_question x join learning.question q on q.id = x.question_id where x.quiz_id = z.id and q.made_how = 'practice') as practice
          from learning.quiz z join core.class k on k.id = z.class_id join core.subject s on s.id = z.subject_id"""
CURRENT = """select distinct on (m.answer_id) m.answer_id, m.points::float as points, m.out_of::float as out_of, m.correct, m.how, m.final, m.why, m.note, p.shown_name as by, m.at
             from learning.mark m left join core.person p on p.id = m.person_id"""


def staff(me: Person) -> bool:
    return me.is_a("teacher", "school_admin")


# How many students have this quiz z, and how many of them handed it in with at least one answer.
GIVEN = """case when z.for_some then (select count(*) from learning.quiz_for f where f.quiz_id = z.id) else (select count(*) from core.class_student s where s.class_id = z.class_id) end"""
HANDED_IN = """(select count(*) from learning.attempt t where t.quiz_id = z.id and t.sent_at is not null and exists (select from learning.answer a where a.quiz_id = z.id and a.person_id = t.person_id))"""
HIS = "(not z.for_some or exists (select from learning.quiz_for f where f.quiz_id = z.id and f.person_id = %(me)s))"


def looked(c: psycopg.Connection, me: Person, target: str, kind: str, **detail: Any) -> None:
    """Who looked at the answers, marks or lists of students goes into the log, once in ten minutes for the same page: a page that loads again is no second look."""
    if not c.execute("""select 1 from core.audit where person_id = %s and what = 'report.read' and target = %s and detail->>'kind' = %s and at > clock_timestamp() - interval '10 minutes' limit 1""",
                     (me.id, target, kind)).fetchone():
        events.audit(c, me, "report.read", target, kind=kind, **detail)


def his_part(c: psycopg.Connection, me: Person, quiz: dict) -> list[str] | None:
    """The questions of this student in a quiz that gives each his own; None: all of them."""
    if not quiz["for_some"]:
        return None
    row = c.execute("select question_ids::text[] as ids from learning.quiz_for where quiz_id = %s and person_id = %s", (str(quiz["id"]), me.id)).fetchone()
    return row["ids"] if row else None


def his_rows(c: psycopg.Connection, me: Person, rows: list[dict]) -> list[dict]:
    """A quiz as this student has it: how many questions and points, why he got it, and whether his teacher reminded him."""
    ids = [str(r["id"]) for r in rows]
    parts = {str(f["quiz_id"]): f for f in c.execute("""select f.quiz_id, f.why, cardinality(f.question_ids) as n, (select sum(q.marks)::float from learning.question q where q.id = any(f.question_ids)) as marks
                                                        from learning.quiz_for f where f.person_id = %s and f.quiz_id = any(%s::uuid[])""", (me.id, ids)).fetchall()}
    reminded = {str(r["quiz_id"]): r["at"] for r in c.execute("select quiz_id, max(at) as at from learning.reminder where person_id = %s and quiz_id = any(%s::uuid[]) group by quiz_id", (me.id, ids)).fetchall()}
    names = {t["code"]: t["names"] for t in c.execute("select code, names from learning.topic").fetchall()} if parts else {}
    out = []
    for r in rows:
        part = parts.get(str(r["id"]))
        mine_ = {} if not part else {"why": [w | {"names": names.get(w["topic"], {})} for w in part["why"]], **({"questions": part["n"], "marks": part["marks"] or 0.0} if part["n"] else {})}
        out.append(r | mine_ | {"reminded_at": reminded.get(str(r["id"]))})
    return out


def a_quiz(c: psycopg.Connection, me: Person, id: object) -> dict:
    """The quiz, if this person may see it: the teacher of its class, the office, or a student of the class once it is open. Otherwise it does not exist."""
    row = c.execute(f"{QUIZ} where z.id = %s", (str(id),)).fetchone()
    if row and staff(me) and str(row["class_id"]) in rights.classes(c, me):
        return row
    if row and me.is_a("student") and row["state"] != "ready" and str(row["class_id"]) in rights.classes(c, me) \
            and (not row["for_some"] or c.execute("select 1 from learning.quiz_for where quiz_id = %s and person_id = %s", (str(id), me.id)).fetchone()):
        return row
    raise Refused(404, "There is no such quiz.", code="no_quiz")


def items(c: psycopg.Connection, quiz_id: object, keys: bool, up_to: int | None = None, only: list[str] | None = None) -> list[dict]:
    """The questions of a quiz. only: those of one student, in his order."""
    rows = c.execute("""select q.id, x.n, q.kind, q.level, t.names as topic, q.text, q.body, q.key, q.marks::float as marks, q.source,
                               (select count(*) from learning.answer a where a.quiz_id = x.quiz_id and a.question_id = q.id) as answers,
                               (select count(*) from learning.answer a join lateral (select m.correct from learning.mark m where m.answer_id = a.id order by m.at desc limit 1) m on true
                                where a.quiz_id = x.quiz_id and a.question_id = q.id and m.correct) as right
                        from learning.quiz_question x join learning.question q on q.id = x.question_id join learning.topic t on t.id = q.topic_id
                        where x.quiz_id = %s and (%s::int is null or x.n <= %s) order by x.n""", (str(quiz_id), up_to, up_to)).fetchall()
    if only is not None:
        rows = [r | {"n": n} for n, r in enumerate(sorted((r for r in rows if str(r["id"]) in only), key=lambda r: only.index(str(r["id"]))), 1)]
    return [r if keys else r | {"key": None, "answers": 0, "right": 0} for r in rows]


def for_class(item: dict, quiz: dict) -> dict:
    """A question as the screens of a class get it: without its key."""
    return {"quiz": str(quiz["id"]), "id": str(item["id"]), "n": item["n"], "of": quiz["questions"], "kind": item["kind"], "text": item["text"],
            "body": item["body"], "language": quiz["language"], "marks": item["marks"], "title": quiz["title"]}


def lessons(c: psycopg.Connection, me: Person) -> list[dict]:
    """Running lessons of module 2 in the classes of this teacher: a quiz in class can be sent to their screens."""
    return c.execute("""select s.id, s.class_id, k.name as class_name, coalesce(l.title, '') as title, s.state from core.session s join core.class k on k.id = s.class_id
                        left join core.lesson l on l.id = s.lesson_id where s.state in ('running', 'paused', 'taken_over') and s.class_id = any(%s::uuid[])
                        order by s.started_at desc nulls last limit 20""", (list(rights.classes(c, me)),)).fetchall()


def show(c: psycopg.Connection, quiz: dict, n: int | None) -> None:
    """The question n on the screens of the lesson (the students' and the big screen), if the quiz belongs to a running one; n None takes it away.
    Never with its key. Without module 2 the students see it on their quiz page and the big screen on /learning/board."""
    if not quiz["session_id"]:
        return
    item = next((i for i in items(c, quiz["id"], keys=False) if i["n"] == n), None) if n else None
    for to in ("students", "board"):
        ask("classroom.send", c, str(quiz["session_id"]), "quiz", {"question": for_class(item, quiz) if item else None}, to=to, stand_in=None)


def judged(kind: str, body: dict, key: dict, given: dict, marks: Any, language: str, who: str | None = None) -> mark.Judged:
    """The machine's mark. A plain number is compared at once; a formula is calculated in a marking process with a hard limit of time and memory
    (worker.py), with the fair share of the school (who), so that nothing a student types holds the service; what cannot be calculated in time goes
    to the teacher. Never call it while a connection to the database is held: it may wait for a process."""
    written = str(given.get("value", ""))
    if kind != "number" or mark.plain(written, language)[1]:
        return mark.judge(kind, body, key, given, marks, language)  # what cannot be calculated is said at once, without SymPy
    if quick := mark.quick(key, given, marks, language):
        return quick
    done, out = worker.call("judge", kind, body, key, given, marks, language, who=who)
    if done:
        return out
    return mark.Judged(mark.two(0), mark.two(marks), None, "nobody", {"read": False, "reason": "too_big" if out in ("time", "memory") else "unsure", "written": written})


def checked(kind: str, body: dict, key: dict, who: str | None = None) -> str:
    """What is wrong with a new question; a number key is calculated in the marking process as well."""
    if kind != "number":
        return mark.check_question(kind, body, key)
    done, out = worker.call("check_question", kind, body, key, who=who)
    return out if done else "The right answer must be a number or a formula that can be calculated."


def save_mark(c: psycopg.Connection, me: Person, answer_id: object, judged: mark.Judged, note: str = "", by: str | None = None) -> None:
    c.execute("""insert into learning.mark (school_id, answer_id, points, out_of, correct, how, final, why, person_id, note) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
              (me.school_id, str(answer_id), judged.points, judged.out_of, judged.correct, judged.how, judged.how in ("key", "sum", "teacher"), Jsonb(judged.why), by, note))


def check_given(kind: str, body: dict, given: dict) -> dict:
    """Only what this kind of question can be answered with. Anything else is refused, never guessed."""
    def number_in(v: Any, n: int) -> bool:
        return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < n
    options = len(body.get("options") or [])
    if kind in ("one", "picture") and number_in(given.get("choice"), options):
        return {"choice": given["choice"]}
    if kind == "many" and isinstance(given.get("choices"), list) and 1 <= len(set(given["choices"])) == len(given["choices"]) <= options and all(number_in(v, options) for v in given["choices"]):
        return {"choices": sorted(given["choices"])}
    if kind == "number" and isinstance(given.get("value"), str) and 0 < len(given["value"].strip()) <= 60:
        return {"value": given["value"].strip()}
    if kind == "text" and isinstance(given.get("text"), str) and 0 < len(given["text"].strip()) <= 1000:
        return {"text": given["text"].strip()}
    left = len(body.get("left") or [])
    if kind == "match" and isinstance(given.get("pairs"), list) and len(given["pairs"]) == left and all(number_in(v, left) for v in given["pairs"]):
        return {"pairs": given["pairs"]}
    raise Refused(422, "Answer the question first.", code="empty_answer")


def pick(c: psycopg.Connection, topics: list[UUID], levels: list[int], language: str, count: int) -> list[dict]:
    """Approved questions of these topics and levels, in this language, mixed by chance; each topic gets its share."""
    rows = c.execute("""select q.id, q.topic_id, q.marks::float as marks, t.subject_id from learning.question q join learning.topic t on t.id = q.topic_id
                        where q.state = 'approved' and q.topic_id = any(%s::uuid[]) and q.level = any(%s::int[]) and q.language = %s""",
                     ([str(t) for t in topics], levels, language)).fetchall()
    chance = random.SystemRandom()
    chance.shuffle(rows)
    by_topic: dict[str, list[dict]] = {}
    for r in rows:
        by_topic.setdefault(str(r["topic_id"]), []).append(r)
    chosen: list[dict] = []
    while len(chosen) < count and any(by_topic.values()):  # one of each topic in turn: no topic is forgotten
        for group in by_topic.values():
            if group and len(chosen) < count:
                chosen.append(group.pop())
    return chosen


# --- topics and choices ---------------------------------------------------------------------------------------------------------------------------------------

@router.get("/topics")
def topics(subject_id: UUID | None = None, grade: int | None = Query(default=None, ge=0, le=13), me: Person = need("teacher", "school_admin", "student", "guardian")) -> list[Topic]:
    with db.school(me) as c:
        return c.execute(f"{TOPIC} where (%(s)s::uuid is null or t.subject_id = %(s)s) and (%(g)s::int is null or t.grade = %(g)s) order by t.grade, t.code",
                         {"s": str(subject_id) if subject_id else None, "g": grade}).fetchall()


@router.get("/choices")
def choices(me: Person = need("teacher", "school_admin")) -> Choices:
    with db.school(me) as c:
        mine = list(rights.classes(c, me))
        return Choices(classes=c.execute("select id, name, grade from core.class where id = any(%s::uuid[]) order by name", (mine,)).fetchall(),
                       subjects=c.execute("select id, code, name from core.subject order by name").fetchall(),
                       topics=c.execute(f"{TOPIC} order by t.grade, t.code").fetchall(), lessons=lessons(c, me), on=switched_on(c, me))


# --- the question bank ----------------------------------------------------------------------------------------------------------------------------------------

@router.get("/questions")
def questions(topic_id: UUID | None = None, level: int | None = Query(default=None, ge=1, le=3), language: LANGUAGE | None = None,
              state: Literal["draft", "approved", "withdrawn"] | None = None, me: Person = need("teacher", "school_admin")) -> list[QuestionOut]:
    with db.school(me) as c:
        return c.execute(f"""{QUESTION} where (%(t)s::uuid is null or q.topic_id = %(t)s) and (%(l)s::int is null or q.level = %(l)s)
                             and (%(g)s::text is null or q.language = %(g)s) and (%(s)s::text is null or q.state = %(s)s)
                             order by q.state = 'withdrawn', t.code, q.level, q.made_at desc limit 500""",
                         {"t": str(topic_id) if topic_id else None, "l": level, "g": language, "s": state}).fetchall()


@router.post("/questions", status_code=201)
def new_question(new: QuestionIn, me: Person = need("teacher")) -> QuestionOut:
    if wrong := checked(new.kind, new.body, new.key, who=me.school_id):
        raise Refused(422, wrong, code="bad_question")
    marks = len(new.key.get("ideas") or []) if new.kind == "text" else new.marks  # a rubric: one point for each idea
    with db.school(me) as c:
        if not c.execute("select 1 from learning.topic where id = %s", (str(new.topic_id),)).fetchone():
            raise Refused(404, "There is no such topic.", code="no_topic")
        row = c.execute("""insert into learning.question (school_id, topic_id, kind, level, language, text, body, key, marks, source, made_by)
                           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                        (me.school_id, str(new.topic_id), new.kind, new.level, new.language, new.text.strip(), Jsonb(new.body), Jsonb(new.key), marks, new.source.strip(), me.id)).fetchone()
        return c.execute(f"{QUESTION} where q.id = %s", (row["id"],)).fetchone()


@router.post("/questions/{id}/approve")
def approve(id: UUID, me: Person = need("teacher")) -> QuestionOut:
    """A person approves a question before it is used: also one that the machine made."""
    with db.school(me) as c:
        if not c.execute("update learning.question set state = 'approved', approved_by = %s, approved_at = now() where id = %s and state = 'draft'", (me.id, str(id))).rowcount:
            raise Refused(409, "Only a draft can be approved.", code="not_draft")
        events.audit(c, me, "question.approved", str(id))
        return c.execute(f"{QUESTION} where q.id = %s", (str(id),)).fetchone()


@router.post("/questions/{id}/withdraw")
def withdraw(id: UUID, me: Person = need("teacher", "school_admin")) -> QuestionOut:
    """Never changed, never deleted once used: withdrawn, so that it comes into no new quiz and old results stay right."""
    with db.school(me) as c:
        if not c.execute("update learning.question set state = 'withdrawn' where id = %s and state <> 'withdrawn'", (str(id),)).rowcount:
            raise Refused(404, "There is no such question.", code="no_question")
        events.audit(c, me, "question.withdrawn", str(id))
        return c.execute(f"{QUESTION} where q.id = %s", (str(id),)).fetchone()


@router.delete("/questions/{id}", status_code=204)
def delete_draft(id: UUID, me: Person = need("teacher")) -> None:
    with db.school(me) as c:
        gone = c.execute("""delete from learning.question q where q.id = %s and q.state = 'draft' and not exists (select from learning.quiz_question x where x.question_id = q.id)
                            and not exists (select from learning.paper_question p where p.question_id = q.id) returning q.text""", (str(id),)).fetchone()
        if not gone:
            raise Refused(409, "Only a draft can be deleted. Withdraw an approved question.", code="not_draft")
        events.audit(c, me, "question.deleted", str(id), text=gone["text"][:200])


# --- quizzes --------------------------------------------------------------------------------------------------------------------------------------------------

@router.get("/quizzes")
def quizzes(me: Person = need("teacher", "school_admin", "student")) -> list[QuizRow]:
    with db.school(me) as c:
        mine = list(rights.classes(c, me))
        if staff(me):
            return c.execute(f"""select * from ({QUIZ} where z.class_id = any(%(k)s::uuid[])) z,
                                 lateral (select {GIVEN} as students, {HANDED_IN} as done,
                                                 (select count(distinct a.person_id) from learning.answer a where a.quiz_id = z.id) as answered,
                                                 (select count(*) from learning.answer a join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true
                                                  where a.quiz_id = z.id and not m.final) as waiting) n
                                 order by z.made_at desc limit 300""", {"k": mine}).fetchall()
        rows = c.execute(f"""select * from ({QUIZ} where z.class_id = any(%(k)s::uuid[]) and z.state <> 'ready' and {HIS}) z,
                             lateral (select exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = %(me)s)
                                               or exists (select from learning.answer a where a.quiz_id = z.id and a.person_id = %(me)s) as started,
                                             exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = %(me)s and t.sent_at is not null) as sent,
                                             case when z.released_at is not null then (select coalesce(sum(m.points), 0)::float from learning.answer a
                                               join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true where a.quiz_id = z.id and a.person_id = %(me)s) end as points) n
                             order by z.state = 'closed', z.made_at desc limit 300""", {"k": mine, "me": me.id}).fetchall()
        his, rows = more_time(c, me), his_rows(c, me, rows)
        return [r | {"more_time": his_factor(c, me, r, attempt(c, me, r, his) if r["started"] and r["state"] == "open" else None, his)} for r in rows]


@router.post("/quizzes", status_code=201)
def new_quiz(new: NewQuiz, me: Person = need("teacher")) -> QuizOut:
    with db.school(me) as c:
        rights.sees_class(c, me, new.class_id)
        licensed(c, me)
        people = [m["id"] for m in own.members(c, new.class_id)]
        some = list(dict.fromkeys(str(s) for s in new.students))
        if (some or new.follow) and new.place != "home":
            raise Refused(422, "In class everybody gets the same questions.", "Give it at home if it is only for some students.", code="only_at_home")
        if unknown := set(some) - set(people):
            raise Refused(404, f"{len(unknown)} of these students do not sit in this class.", code="no_student")
        parts: dict[str, own.Part] = {}
        if new.follow:
            parts = own.at_their_level(c, some or people, new.topics, new.language, new.count)
            order = list(dict.fromkeys(q for p in parts.values() for q in p.questions))
            chosen = sorted(c.execute("select q.id, t.subject_id from learning.question q join learning.topic t on t.id = q.topic_id where q.id = any(%s::uuid[])", (order,)).fetchall(), key=lambda r: order.index(str(r["id"])))
        elif new.question_ids:
            chosen = c.execute("""select q.id, t.subject_id from learning.question q join learning.topic t on t.id = q.topic_id
                                  where q.id = any(%s::uuid[]) and q.state = 'approved'""", ([str(q) for q in new.question_ids],)).fetchall()
            order = {str(q): i for i, q in enumerate(new.question_ids)}
            chosen.sort(key=lambda r: order[str(r["id"])])
            if len(chosen) != len(set(new.question_ids)):
                raise Refused(422, "Only approved questions can be used.", code="not_approved")
        else:
            chosen = pick(c, new.topics, new.levels or [1, 2, 3], new.language, new.count)
        if not chosen:
            raise Refused(422, "There are no approved questions for these topics, levels and this language.", "Choose other topics or approve questions in the bank.", code="no_questions")
        if len({str(r["subject_id"]) for r in chosen}) > 1:
            raise Refused(422, "All questions of a quiz must belong to one subject.", code="many_subjects")
        session = None
        if new.session_id:
            session = next((s for s in lessons(c, me) if s["id"] == new.session_id and s["class_id"] == new.class_id), None)
            if not session:
                raise Refused(404, "This class has no such running lesson.", code="no_lesson")
        row = c.execute("""insert into learning.quiz (school_id, class_id, subject_id, title, language, place, minutes, due_at, session_id, made_by, for_some)
                           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                        (me.school_id, str(new.class_id), str(chosen[0]["subject_id"]), new.title.strip(), new.language, new.place, new.minutes, new.due_at,
                         str(new.session_id) if session else None, me.id, bool(some or parts))).fetchone()
        for n, q in enumerate(chosen, 1):
            c.execute("insert into learning.quiz_question (school_id, quiz_id, question_id, n) values (%s, %s, %s, %s)", (me.school_id, row["id"], q["id"], n))
        for person in some or parts:
            own.for_one(c, me, row["id"], person, parts.get(person))
        return one_quiz(c, me, row["id"])


def one_quiz(c: psycopg.Connection, me: Person, id: object) -> QuizOut:
    quiz = a_quiz(c, me, id)
    return QuizOut(**quiz, items=items(c, id, keys=True))


@router.get("/quizzes/{id}")
def quiz(id: UUID, me: Person = need("teacher", "school_admin")) -> QuizOut:
    with db.school(me) as c:
        out = one_quiz(c, me, id)
        n = c.execute(f"select {GIVEN} as students, {HANDED_IN} as done from learning.quiz z where z.id = %s", (str(id),)).fetchone()
        out.students, out.done = n["students"], n["done"]
        out.answered = c.execute("select count(distinct person_id) as n from learning.answer where quiz_id = %s", (str(id),)).fetchone()["n"]
        return out


@router.post("/quizzes/{id}/do")
def do(id: UUID, what: Do, me: Person = need("teacher")) -> QuizOut:
    """open, show question n (in class), the next question, close. A closed quiz takes no more answers; then the teacher marks it."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        if what.session_id:
            if not any(s["id"] == what.session_id and s["class_id"] == quiz["class_id"] for s in lessons(c, me)):
                raise Refused(404, "This class has no such running lesson.", code="no_lesson")
            c.execute("update learning.quiz set session_id = %s where id = %s", (str(what.session_id), str(id)))
        if what.what == "open":
            if quiz["state"] != "ready":
                raise Refused(409, "This quiz has been opened already.", code="quiz_state")
            licensed(c, me)
            own.fits(c, quiz)
            c.execute("update learning.quiz set state = 'open', opened_at = now(), shown = case when place = 'class' then 1 else 0 end where id = %s", (str(id),))
        elif what.what in ("show", "next"):
            if quiz["state"] != "open" or quiz["place"] != "class":
                raise Refused(409, "Only an open quiz in class shows one question after the other.", code="quiz_state")
            n = what.n if what.what == "show" else quiz["shown"] + 1
            if not n or n > quiz["questions"]:
                raise Refused(409, "There is no such question in this quiz.", code="no_question")
            c.execute("update learning.quiz set shown = %s where id = %s", (n, str(id)))
        elif what.what == "close":
            if quiz["state"] != "open":
                raise Refused(409, "Only an open quiz can be closed.", code="quiz_state")
            c.execute("update learning.quiz set state = 'closed', closed_at = now() where id = %s", (str(id),))
            c.execute("update learning.attempt set sent_at = now() where quiz_id = %s and sent_at is null", (str(id),))
        quiz = a_quiz(c, me, id)
        if quiz["place"] == "class":
            show(c, quiz, quiz["shown"] if what.what in ("open", "show", "next") else None)
        return one_quiz(c, me, id)


@router.delete("/quizzes/{id}", status_code=204)
def delete_quiz(id: UUID, me: Person = need("teacher")) -> None:
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        if quiz["state"] != "ready":
            raise Refused(409, "A quiz that was opened stays, with its answers.", code="quiz_state")
        c.execute("delete from learning.quiz where id = %s", (str(id),))
        events.audit(c, me, "quiz.deleted", str(id), title=quiz["title"])


# --- a student answers ----------------------------------------------------------------------------------------------------------------------------------------

def more_time(c: psycopg.Connection, me: Person) -> tuple[float | None, datetime | None]:
    """Module 8: "more time" of this student, between 1 and 3 (1.0 = normal, also without module 8), and since when he has it. None: no time limit for him:
    no clock, and his answers are taken until the teacher closes the quiz (also after its due time)."""
    factor, since = ask("access.more_time", c, me.id, stand_in=(1.0, None))
    return factor if factor is None else min(3.0, max(1.0, factor)), since


def before_due(quiz: dict, since: datetime | None) -> bool:
    return not (since and quiz["due_at"] and since > quiz["due_at"])


def attempt(c: psycopg.Connection, me: Person, quiz: dict, his: tuple | None = None) -> dict | None:
    """His turn: `until` is his own end (None: no clock), `free`: no time limit for him. More time chosen while his time runs counts at once, and his clock only
    ever gets longer. Chosen after his own time or the due time was over it changes nothing for this quiz: a quiz that is over does not begin again."""
    turn = c.execute("select started_at, until, sent_at, free or (until is null and %s::int is not null) as free from learning.attempt where quiz_id = %s and person_id = %s",
                     (quiz["minutes"], str(quiz["id"]), me.id)).fetchone()
    if not turn:
        return None
    if not turn["sent_at"]:
        factor, since = his or more_time(c, me)
        if before_due(quiz, since) and (turn["free"] or not since or not turn["until"] or since <= turn["until"]):
            until = turn["until"]
            if until and quiz["minutes"] and factor:
                until = max(until, turn["started_at"] + timedelta(minutes=quiz["minutes"] * factor))
            if (until, factor is None) != (turn["until"], turn["free"]):
                turn |= {"until": until, "free": factor is None}
                c.execute("update learning.attempt set until = %s, free = %s where quiz_id = %s and person_id = %s", (until, factor is None, str(quiz["id"]), me.id))
    return turn | {"until": None if turn["free"] else turn["until"]}


def his_factor(c: psycopg.Connection, me: Person, quiz: dict, turn: dict | None, his: tuple | None = None) -> float | None:
    """His time for this quiz as a part of everybody's: what holds for his turn, else what he would get if he began now. None: no limit."""
    if turn and quiz["minutes"]:
        return None if turn["free"] else round((turn["until"] - turn["started_at"]) / timedelta(minutes=quiz["minutes"]), 2) if turn["until"] else 1.0
    factor, since = his or more_time(c, me)
    return factor if before_due(quiz, since) else 1.0


def mine(c: psycopg.Connection, me: Person, quiz: dict) -> Mine:
    turn = attempt(c, me, quiz)
    up_to = quiz["shown"] if quiz["place"] == "class" and quiz["state"] == "open" else None
    given = c.execute("select question_id, given, way, at, late from learning.answer where quiz_id = %s and person_id = %s", (str(quiz["id"]), me.id)).fetchall()
    row = QuizRow(**his_rows(c, me, [quiz])[0], started=bool(turn) or bool(given), sent=bool(turn and turn["sent_at"]), more_time=his_factor(c, me, quiz, turn))
    return Mine(quiz=row, items=items(c, quiz["id"], keys=False, up_to=up_to, only=his_part(c, me, quiz)), answers={str(g["question_id"]): {"given": g["given"], "way": g["way"], "late": g["late"] is not None} for g in given},
                until=turn["until"] if turn else None, started_at=turn["started_at"] if turn else None, more_time=row.more_time, now=datetime.now(UTC))


@router.get("/quizzes/{id}/play")
def play(id: UUID, me: Person = need("student")) -> Mine:
    with db.school(me) as c:
        return mine(c, me, a_quiz(c, me, id))


@router.post("/quizzes/{id}/start")
def start(id: UUID, me: Person = need("student")) -> Mine:
    """The clock of a quiz with minutes begins now, lengthened by the student's "more time" (module 8)."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        if quiz["state"] != "open":
            raise Refused(409, "This quiz is not open.", code="quiz_closed")
        if not c.execute("select 1 from learning.attempt where quiz_id = %s and person_id = %s", (str(id), me.id)).fetchone():
            licensed(c, me)  # a turn begun before goes on
        factor = his_factor(c, me, quiz, None)
        began = datetime.now(UTC)
        until = began + timedelta(minutes=quiz["minutes"] * (factor or 1)) if quiz["minutes"] else None  # kept also without a limit: if he takes that back, this holds
        c.execute("""insert into learning.attempt (school_id, quiz_id, person_id, started_at, until, free) values (%s, %s, %s, %s, %s, %s)
                     on conflict (quiz_id, person_id) do nothing""", (me.school_id, str(id), me.id, began, until, factor is None))
        return mine(c, me, quiz)


@router.post("/quizzes/{id}/answers", status_code=201)
def answer(id: UUID, new: AnswerIn, me: Person = need("student")) -> Saved:
    """One answer: a row in learning.answer, the machine's mark and the event answer.given, in one transaction. The same id twice counts once.
    An answer that comes late (made on a device without a line and sent when the line came back, or after the time, the hand-in or the closing) is never
    dropped: it is kept with when the device says it was made, and the teacher decides on it.
    The mark is calculated between two short transactions, never while a connection of the pool is held: a class that sends heavy formulas never
    keeps another school from the database."""
    arrived = datetime.now(UTC)  # late or not: when it came, not when it was calculated
    with db.school(me) as c:
        found = answerable(c, me, id, new)
        if isinstance(found, Saved):
            return found
        quiz, item, _turn, given = found
        proposes = ask("safety.may", c, "marks", stand_in=True)
    machine = judged(item["kind"], item["body"], item["key"], given, item["marks"], new.language or quiz["language"], who=me.school_id)
    if machine.how == "rubric" and not proposes:  # the school wants no marks proposed by the AI: the teacher reads the text and gives them
        machine = mark.Judged(mark.two(0), machine.out_of, None, "nobody", {"found": [], "missing": []})
    if machine.correct is not True and cries(given.get("text") or given.get("value") or ""):
        machine = mark.Judged(mark.two(0), machine.out_of, None, "nobody", machine.why | {"reason": "person"})
    with db.school(me) as c:
        found = answerable(c, me, id, new)  # again: what changed while it was calculated (closed, answered on another device) counts
        if isinstance(found, Saved):
            return found
        quiz, item, turn, given = found
        free = turn["free"] if turn else his_factor(c, me, quiz, None) is None  # no time limit for him: the due time does not hold either
        late = ("closed" if quiz["state"] != "open" or (quiz["due_at"] and not free and arrived > quiz["due_at"] + GRACE)
                else "handed_in" if turn and turn["sent_at"]
                else "time" if turn and turn["until"] and arrived > turn["until"] + GRACE else None)
        # it counts only thanks to his more time: for everybody else the time, or the due time, was over. His teacher sees it beside the answer.
        longer = not late and bool((turn and quiz["minutes"] and arrived > turn["started_at"] + timedelta(minutes=quiz["minutes"]) + GRACE)
                                   or (quiz["due_at"] and arrived > quiz["due_at"] + GRACE))
        row = c.execute("""insert into learning.answer (id, school_id, quiz_id, question_id, person_id, session_id, way, given, late, made_after, more_time)
                           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                        (str(new.id), me.school_id, str(id), str(item["id"]), me.id, quiz["session_id"], new.way, Jsonb(given), late, new.made_after, longer)).fetchone()
        if not row:
            if c.execute("select 1 from learning.answer where quiz_id = %s and question_id = %s and person_id = %s", (str(id), str(item["id"]), me.id)).fetchone():
                raise Refused(409, "You have answered this question already.", code="answered")
            raise Refused(409, "This answer cannot be saved. Load the page again and answer once more.", code="answer_id")
        if quiz["place"] == "class" and not turn:
            c.execute("insert into learning.attempt (school_id, quiz_id, person_id) values (%s, %s, %s) on conflict do nothing", (me.school_id, str(id), me.id))
        if late:
            began = turn["started_at"] if turn else None
            machine = mark.Judged(machine.points, machine.out_of, None, "late", machine.why | {"late": {
                "reason": late, "made": new.made_after, "suggested": machine.how,
                "allowed": (turn["until"] - began).total_seconds() if turn and turn["until"] and began else None,
                "arrived": round((arrived - began).total_seconds(), 1) if began else None}})
        save_mark(c, me, row["id"], machine)
        events.record(c, me, "answer.given", session=str(quiz["session_id"]) if quiz["session_id"] else None, person=me.id,
                      data={"question": str(item["id"]), "topic": item["topic"], "right": machine.correct if machine.final else None, "points": float(machine.points),
                            "of": float(machine.out_of), "way": new.way, "quiz": str(id), "final": machine.final, "late": bool(late),
                            "class": str(quiz["class_id"]), "subject": str(quiz["subject_id"])})  # also outside a lesson the answer belongs to the class it was given to
        return Saved(id=row["id"], question_id=item["id"], already=False, late=bool(late))


def cries(text: str) -> bool:
    """A child in trouble writes into the field that is open. No machine marks that: the teacher reads it, and the page says why. It may also be a good answer about a war."""
    return bool(text) and ask("masters.allowed", None, None, text, FIRST, limits={}, stand_in={"ok": True}).get("why") == "danger"


def answerable(c: psycopg.Connection, me: Person, id: UUID, new: AnswerIn) -> Saved | tuple[dict, dict, dict | None, dict]:
    """May this answer be saved? The same id again: Saved with already. Otherwise the quiz, the question, the student's turn and the answer as checked;
    refused when the question is not shown, the quiz not started, or this question was answered already."""
    if same := c.execute("select id, question_id, late from learning.answer where id = %s and person_id = %s", (str(new.id), me.id)).fetchone():
        return Saved(id=same["id"], question_id=same["question_id"], already=True, late=bool(same["late"]))
    quiz = a_quiz(c, me, id)
    item = c.execute("""select q.id, x.n, q.kind, q.body, q.key, q.marks, t.code as topic from learning.quiz_question x join learning.question q on q.id = x.question_id
                        join learning.topic t on t.id = q.topic_id where x.quiz_id = %s and q.id = %s""", (str(id), str(new.question_id))).fetchone()
    part = his_part(c, me, quiz) if item else None
    if not item or (part is not None and str(item["id"]) not in part) or (quiz["place"] == "class" and item["n"] > quiz["shown"] and quiz["state"] == "open"):
        raise Refused(404, "There is no such question in this quiz.", code="no_question")
    turn = attempt(c, me, quiz)
    if quiz["place"] == "home" and not turn:
        raise Refused(409, "Start the quiz first.", code="not_started")
    if c.execute("select 1 from learning.answer where quiz_id = %s and question_id = %s and person_id = %s", (str(id), str(item["id"]), me.id)).fetchone():
        raise Refused(409, "You have answered this question already.", code="answered")
    return quiz, item, turn, check_given(item["kind"], item["body"], new.given)


class BoardOut(BaseModel):
    quiz: UUID
    title: str
    language: str
    state: str
    question: dict[str, Any] | None
    answers: int
    students: int


@router.get("/quizzes/{id}/board")
def board(id: UUID, me: Person = need("teacher", "school_admin")) -> BoardOut:
    """What the big screen of the class shows when no lesson of module 2 runs: the question shown now, without its key, and how many answered it."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        item = next((i for i in items(c, id, keys=False) if i["n"] == quiz["shown"]), None) if quiz["state"] == "open" and quiz["place"] == "class" else None
        answers = c.execute("select count(*) as n from learning.answer where quiz_id = %s and question_id = %s", (str(id), str(item["id"]))).fetchone()["n"] if item else 0
        students = c.execute(f"select {GIVEN} as n from learning.quiz z where z.id = %s", (str(id),)).fetchone()["n"]
        return BoardOut(quiz=quiz["id"], title=quiz["title"], language=quiz["language"], state=quiz["state"], question=for_class(item, quiz) if item else None,
                        answers=answers, students=students)


class NowOut(BaseModel):
    question: dict | None


@router.get("/lessons/{session_id}/now")
def now(session_id: UUID, me: Person = need("teacher", "school_admin", "student")) -> NowOut:
    """The question of a quiz in class that a lesson of module 2 shows now, without its key: a screen that opens later gets it with its first load
    (the live line of the lesson brings only what comes after). None if no quiz of the lesson is open, or the person may not see it."""
    with db.school(me) as c:
        row = c.execute(f"{QUIZ} where z.session_id = %s and z.place = 'class' and z.state = 'open' and z.shown > 0 order by z.opened_at desc limit 1", (str(session_id),)).fetchone()
        try:
            quiz = a_quiz(c, me, row["id"]) if row else None
        except Refused:
            quiz = None
        item = next((i for i in items(c, quiz["id"], keys=False) if i["n"] == quiz["shown"]), None) if quiz else None
        return NowOut(question=for_class(item, quiz) if item else None)


@router.post("/quizzes/{id}/send")
def send(id: UUID, me: Person = need("student")) -> Mine:
    """Handed in: no more answers. Marks come only after the teacher's yes."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        before = c.execute("select started_at, sent_at from learning.attempt where quiz_id = %s and person_id = %s for update", (str(id), me.id)).fetchone()
        c.execute("""insert into learning.attempt (school_id, quiz_id, person_id, sent_at) values (%s, %s, %s, now())
                     on conflict (quiz_id, person_id) do update set sent_at = coalesce(learning.attempt.sent_at, now())""", (me.school_id, str(id), me.id))
        if quiz["place"] == "home" and before and not before["sent_at"] and c.execute("select 1 from learning.answer where quiz_id = %s and person_id = %s limit 1", (str(id), me.id)).fetchone():
            minutes = min(240, round((datetime.now(UTC) - before["started_at"]).total_seconds() / 60))  # since he began, also with a pause in it: never more than four hours
            events.record(c, me, "homework.done", person=me.id, data={"homework": str(id), "minutes": minutes, "class": str(quiz["class_id"]), "quiz": str(id)})
        return mine(c, me, quiz)


def for_student(m: dict) -> dict:
    """What a student sees of a mark: the points, the teacher's note and, for a short text, where his own words showed an idea. Never the key,
    not even the words of the rubric."""
    found = (m.get("why") or {}).get("found") or []
    return m | {"why": {"found": [{"idea": f["idea"], "at": f["at"], "words": f["words"]} for f in found]} if found else {}}


@router.get("/quizzes/{id}/result")
def result(id: UUID, me: Person = need("student")) -> Result:
    """A student's own marks, only after the teacher has given them free, and only to a student who answered: his answers and points, never a key."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        given = c.execute(f"""select a.question_id, a.given, a.way, m.* from learning.answer a join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true
                              where a.quiz_id = %s and a.person_id = %s""", (str(id), me.id)).fetchall()
        if not given:
            raise Refused(404, "You have no answers in this quiz.", code="no_answers")
        if not quiz["released_at"]:
            raise Refused(409, "Your teacher has not given the marks yet.", code="not_released")
        quiz = his_rows(c, me, [quiz])[0]
        return Result(quiz=QuizRow(**quiz, sent=True, started=True), items=items(c, id, keys=False, only=his_part(c, me, quiz)),
                      answers={str(g["question_id"]): {"given": g["given"], "way": g["way"]} for g in given},
                      marks={str(g["question_id"]): Marked(**for_student(g)) for g in given}, points=sum(g["points"] for g in given if g["final"]), out_of=quiz["marks"])


# --- marks: the teacher's yes ---------------------------------------------------------------------------------------------------------------------------------

def teaches_class(c: psycopg.Connection, me: Person, class_id: object) -> bool:
    """In charge of this class or teaching in it: not the office, which sees every class."""
    return bool(c.execute("""select 1 from core.class k where k.id = %(k)s and (k.in_charge = %(me)s
                             or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s))""", {"k": str(class_id), "me": me.id}).fetchone())


def without_time(m: dict) -> dict:
    """A mark for the office: "late" and why, without the time the student had, and when he wrote. That an answer may be a call for help only the teachers of the class learn: for the office the
    machine could not decide."""
    why = dict(m["why"] or {})
    if late := why.get("late"):
        why["late"] = {k: v for k, v in late.items() if k in ("reason", "suggested")}
    if why.get("reason") == "person":
        why["reason"] = "unsure"
    return m | {"why": why}


@router.get("/quizzes/{id}/marks")
def marks(id: UUID, me: Person = need("teacher", "school_admin")) -> Marks:
    """Which student uses more time only the teachers of the class learn (module 8). The office sees that an answer was late, never the time he had."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        teaches = teaches_class(c, me, quiz["class_id"])
        looked(c, me, str(id), "answers", title=quiz["title"])
        parts = {str(f["person_id"]): f for f in c.execute("""select f.person_id, f.question_ids::text[] as ids, (select sum(q.marks)::float from learning.question q where q.id = any(f.question_ids)) as marks
                                                              from learning.quiz_for f where f.quiz_id = %s""", (str(id),)).fetchall()}
        answers = c.execute("""select a.id, a.person_id, a.question_id, x.n, a.given, a.way, a.at, a.more_time from learning.answer a
                               join learning.quiz_question x on x.quiz_id = a.quiz_id and x.question_id = a.question_id where a.quiz_id = %s order by x.n, a.at""", (str(id),)).fetchall()
        history: dict[str, list[dict]] = {}
        for m in c.execute("""select m.answer_id, m.points::float as points, m.out_of::float as out_of, m.correct, m.how, m.final, m.why, m.note, p.shown_name as by, m.at
                              from learning.mark m join learning.answer a on a.id = m.answer_id left join core.person p on p.id = m.person_id
                              where a.quiz_id = %s order by m.at desc""", (str(id),)).fetchall():
            history.setdefault(str(m["answer_id"]), []).append(m if teaches else without_time(m))
        rows = [AnswerRow(**(a if teaches else a | {"more_time": None}), mark=Marked(**history[str(a["id"])][0]), before=[Marked(**m) for m in history[str(a["id"])][1:]]) for a in answers]
        # the full name, as in the reports: a class may have two of the same first name
        people = c.execute("""select p.id, coalesce(nullif(trim(p.given_name || ' ' || p.family_name), ''), p.shown_name) as name, exists (select from learning.attempt t where t.quiz_id = %(q)s and t.person_id = p.id and t.sent_at is not null) as sent
                              from core.person p where case when %(some)s then p.id in (select f.person_id from learning.quiz_for f where f.quiz_id = %(q)s)
                                else p.id in (select s.person_id from core.class_student s where s.class_id = %(k)s) end order by name, p.id""",
                           {"q": str(id), "k": str(quiz["class_id"]), "some": quiz["for_some"]}).fetchall()
        students = []
        for p in people:
            his = [r for r in rows if r.person_id == p["id"]]
            part = parts.get(str(p["id"]))
            students.append(StudentRow(id=p["id"], name=p["name"], answered=len(his), points=sum(r.mark.points for r in his), out_of=part["marks"] if part and part["ids"] else quiz["marks"],
                                       questions=len(part["ids"]) if part and part["ids"] else quiz["questions"], waiting=sum(1 for r in his if not r.mark.final), sent=p["sent"]))
        return Marks(quiz=QuizRow(**quiz), items=items(c, id, keys=True), students=students, answers=rows)


@router.post("/answers/{id}/mark")
def give_mark(id: UUID, given: MarkIn, me: Person = need("teacher")) -> AnswerRow:
    """The teacher's yes to a suggestion, or a correction: a new row. The older marks stay readable."""
    with db.school(me) as c:
        row = c.execute(f"""select a.id, a.quiz_id, a.person_id, a.question_id, x.n, a.given, a.way, a.at, a.more_time, t.code as topic, m.out_of, m.points as before
                            from learning.answer a join learning.quiz_question x on x.quiz_id = a.quiz_id and x.question_id = a.question_id
                            join learning.question q on q.id = a.question_id join learning.topic t on t.id = q.topic_id
                            join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true where a.id = %s""", (str(id),)).fetchone()
        if not row:
            raise Refused(404, "There is no such answer.", code="no_answer")
        quiz = a_quiz(c, me, row["quiz_id"])
        if quiz["state"] != "closed":
            raise Refused(409, "Close the quiz first. Then you mark it.", code="quiz_state")
        points = mark.two(given.points)
        if points > mark.two(row["out_of"]):
            raise Refused(422, "The points are more than the question gives.", code="too_many_points")
        out_of = mark.two(row["out_of"])
        save_mark(c, me, id, mark.Judged(points, out_of, points == out_of, "teacher"), given.note.strip(), me.id)
        events.record(c, me, "answer.marked", person=str(row["person_id"]),
                      data={"answer": str(id), "question": str(row["question_id"]), "topic": row["topic"], "right": points == out_of, "points": float(points), "of": float(out_of), "quiz": str(quiz["id"])})
        if quiz["released_at"]:
            events.audit(c, me, "mark.corrected", str(id), before=row["before"], after=float(points))
        return _answer_row(c, id)


def _answer_row(c: psycopg.Connection, id: object) -> AnswerRow:
    a = c.execute("""select a.id, a.person_id, a.question_id, x.n, a.given, a.way, a.at, a.more_time from learning.answer a
                     join learning.quiz_question x on x.quiz_id = a.quiz_id and x.question_id = a.question_id where a.id = %s""", (str(id),)).fetchone()
    history = c.execute("""select m.points::float as points, m.out_of::float as out_of, m.correct, m.how, m.final, m.why, m.note, p.shown_name as by, m.at
                           from learning.mark m left join core.person p on p.id = m.person_id where m.answer_id = %s order by m.at desc""", (str(id),)).fetchall()
    return AnswerRow(**a, mark=Marked(**history[0]), before=[Marked(**m) for m in history[1:]])


@router.post("/quizzes/{id}/release")
def release(id: UUID, seen: ReleaseIn | None = None, me: Person = need("teacher")) -> QuizOut:
    """The teacher's yes for the marks of the whole quiz: from now on each student sees his own. Only when no suggestion is left without a yes, and when
    the page has shown the teacher every calculated mark with the answer as it was written (seen): no mark goes out that no person looked at."""
    with db.school(me) as c:
        quiz = a_quiz(c, me, id)
        if quiz["state"] != "closed":
            raise Refused(409, "Close the quiz first. Then you mark it.", code="quiz_state")
        waiting = c.execute(f"""select count(*) as n from learning.answer a join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true
                                where a.quiz_id = %s and not m.final""", (str(id),)).fetchone()["n"]
        if waiting:
            raise Refused(409, f"{waiting} answers still wait for your yes.", "Look at each suggestion and say yes or give other points.", code="marks_waiting")
        calculated = {str(r["id"]) for r in c.execute(f"""select a.id from learning.answer a join lateral ({CURRENT} where m.answer_id = a.id order by m.answer_id, m.at desc) m on true
                                                         where a.quiz_id = %s and m.how = 'sum'""", (str(id),)).fetchall()}
        if unseen := calculated - {str(s) for s in (seen.seen if seen else [])}:
            raise Refused(409, f"{len(unseen)} calculated marks were not shown to you.", "Look at the calculated marks, then give the marks.", code="calculated_unseen")
        c.execute("update learning.quiz set released_at = coalesce(released_at, now()), released_by = coalesce(released_by, %s) where id = %s", (me.id, str(id)))
        events.audit(c, me, "marks.released", str(id), calculated=len(calculated))
        return one_quiz(c, me, id)


# --- question papers ------------------------------------------------------------------------------------------------------------------------------------------

PAPER = """select p.id, p.title, p.language, s.name as subject, p.wanted, m.shown_name as made_by, p.made_at,
                  (select count(*) from learning.paper_question x where x.paper_id = p.id) as questions,
                  coalesce((select sum(q.marks) from learning.paper_question x join learning.question q on q.id = x.question_id where x.paper_id = p.id), 0)::float as marks
           from learning.paper p join core.subject s on s.id = p.subject_id left join core.person m on m.id = p.made_by"""


@router.get("/papers")
def papers(me: Person = need("teacher", "school_admin")) -> list[PaperRow]:
    with db.school(me) as c:
        return c.execute(f"{PAPER} order by p.made_at desc limit 200").fetchall()


@router.post("/papers", status_code=201)
def new_paper(new: NewPaper, me: Person = need("teacher")) -> PaperOut:
    """Questions of these topics and levels until the marks are reached, as near as the bank allows. Version B: the same questions in another order."""
    with db.school(me) as c:
        found = pick(c, new.topics, new.levels, new.language, 60)
        chosen, total = [], 0.0
        for q in found:
            if total + q["marks"] <= new.marks:
                chosen.append(q)
                total += q["marks"]
        if not chosen:
            raise Refused(422, "There are no approved questions for these topics, levels and this language.", "Choose other topics or approve questions in the bank.", code="no_questions")
        if len({str(r["subject_id"]) for r in chosen}) > 1:
            raise Refused(422, "All questions of a paper must belong to one subject.", code="many_subjects")
        chosen.sort(key=lambda q: q["marks"])  # the easier, shorter ones first
        row = c.execute("insert into learning.paper (school_id, subject_id, title, language, wanted, made_by) values (%s, %s, %s, %s, %s, %s) returning id",
                        (me.school_id, str(chosen[0]["subject_id"]), new.title.strip(), new.language,
                         Jsonb({"topics": [str(t) for t in new.topics], "levels": new.levels, "marks": new.marks}), me.id)).fetchone()
        for n, q in enumerate(chosen, 1):
            c.execute("insert into learning.paper_question (school_id, paper_id, question_id, n) values (%s, %s, %s, %s)", (me.school_id, row["id"], q["id"], n))
        return one_paper(c, me, row["id"])


def one_paper(c: psycopg.Connection, me: Person, id: object) -> PaperOut:
    row = c.execute(f"{PAPER} where p.id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such paper.", code="no_paper")
    shown = c.execute("""select q.id, x.n, q.kind, q.level, t.names as topic, q.text, q.body, q.key, q.marks::float as marks, q.source
                         from learning.paper_question x join learning.question q on q.id = x.question_id join learning.topic t on t.id = q.topic_id
                         where x.paper_id = %s order by x.n""", (str(id),)).fetchall()
    order = [i["n"] for i in shown]
    other = order[:]
    random.Random(str(id)).shuffle(other)  # always the same version B for this paper
    if len(other) > 1 and other == order:
        other = order[1:] + order[:1]
    school = c.execute("select name from core.school").fetchone()["name"]
    return PaperOut(**row, school=school, items=shown, versions={"A": order, "B": other})


@router.get("/papers/{id}")
def paper(id: UUID, me: Person = need("teacher", "school_admin")) -> PaperOut:
    with db.school(me) as c:
        return one_paper(c, me, id)

