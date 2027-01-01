"""Homework for named students (task 5.5): own exercises out of a student's own answers, a limit for the whole day, who has done what, and a reminder.

    GET  /learning/own                  what each student of a class would get, and why: the teacher looks, nothing is given yet
    POST /learning/own                  the teacher's yes: these students get their exercises. From then on they get new ones every week by themselves (daily.py)
    PUT  /learning/own/student          switched off, or on again, for one student
    GET/PUT /learning/homework/rules    how many minutes of homework a day may have, for each class level (the office)
    GET  /learning/done                 how much of the homework of a class is done, student by student
    POST /learning/quizzes/{id}/remind  the teacher reminds those who have not handed it in

More from the topics that are not sure yet, less from the sure ones, and never more minutes due on one day than the school allows over all subjects together.
Nobody is put in an order, and no page says a word such as "weak" about a student: it says how many of his last answers in a topic were right.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

router = APIRouter()
DAY_MINUTES = 30  # as long as the office has chosen nothing
MINUTES = {"one": 1, "picture": 1, "many": 2, "number": 2, "match": 2, "text": 4}  # how long a question takes, roughly
LONGEST, MOST, SURE_MOST = 20, 8, 3  # minutes and questions of one set of own exercises; whoever is sure in every topic only keeps in practice
SURE, HELP = 0.8, 0.5  # as in the reports (module 6)
NO_AGAIN = timedelta(hours=20)  # one reminder a day
TITLES = {"own": {"en": "Exercises for you", "he": "תרגילים בשבילך", "ar": "تمارين لك"}, "revision": {"en": "Do you still know it?", "he": "עוד זוכרים?", "ar": "هل ما زلت تتذكر؟"}}
TIME = "case q.kind " + " ".join(f"when '{k}' then {n}" for k, n in MINUTES.items()) + " else 2 end"


class Why(BaseModel):
    """Why these exercises: in this topic `right` of the last `of` answers were right, so there are `n` of it."""
    topic: str
    names: dict[str, str] = {}
    right: int
    of: int
    n: int


class Row(BaseModel):
    id: UUID
    name: str
    state: Literal["new", "on", "off"]  # new: the teacher has not said yes yet
    ready: Literal["ready", "too_few", "open", "full", "no_questions"]  # why there is nothing for him now
    questions: int = 0
    minutes: int = 0
    why: list[Why] = []


class Own(BaseModel):
    class_id: UUID
    subject_id: UUID
    subject: str
    subjects: list[dict[str, Any]]
    due: date
    limit: int
    students: list[Row]


class Yes(BaseModel):
    class_id: UUID
    subject_id: UUID
    students: list[UUID] = Field(min_length=1, max_length=200)
    due: date | None = None
    language: Language | None = None


class Switch(BaseModel):
    class_id: UUID
    subject_id: UUID
    person_id: UUID
    on: bool


class Rule(BaseModel):
    grade: int | None = Field(default=None, ge=0, le=13)
    minutes: int = Field(ge=5, le=240)


class Rules(BaseModel):
    usual: int = DAY_MINUTES
    grades: list[int]
    rules: list[Rule]


class DoneRow(BaseModel):
    id: UUID
    name: str
    given: int
    done: int


class Done(BaseModel):
    given: int
    done: int
    students: list[DoneRow]


class Reminded(BaseModel):
    reminded: int


@dataclass
class Part:
    """What one student gets."""
    questions: list[str] = field(default_factory=list)
    minutes: int = 0
    why: list[dict] = field(default_factory=list)


# --- the school's clock and the limit of a day ------------------------------------------------------------------------------------------------------------

def zone(c: psycopg.Connection) -> ZoneInfo:
    return ZoneInfo(c.execute("select time_zone from core.school where id = core.this_school()").fetchone()["time_zone"])


def end_of(day: date, where: ZoneInfo) -> datetime:
    return datetime.combine(day, time(23, 59), where)


def rule(c: psycopg.Connection, class_id: object) -> int | None:
    """The minutes a day of this class as the office chose them, None: nothing chosen."""
    row = c.execute("""select r.minutes from learning.homework_rule r join core.class k on k.id = %s where r.grade is null or r.grade = k.grade order by r.grade nulls last limit 1""",
                    (str(class_id),)).fetchone()
    return row["minutes"] if row else None


def due_that_day(c: psycopg.Connection, people: list[str], day: date, without: object = None) -> dict[str, int]:
    """{student: minutes of homework due on this day, in all subjects and classes together}. Handed in already counts too: it was work of this day."""
    found = c.execute(f"""select p.id::text as person, sum(coalesce(nullif(f.minutes, 0), z.minutes, (select sum({TIME}) from learning.quiz_question x join learning.question q on q.id = x.question_id
                                   where x.quiz_id = z.id and (f.question_ids is null or q.id = any(f.question_ids)))))::int as minutes
                          from core.person p join learning.quiz z on z.place = 'home' and z.state <> 'ready' and (z.due_at at time zone %(zone)s)::date = %(day)s
                          left join learning.quiz_for f on f.quiz_id = z.id and f.person_id = p.id
                          where p.id = any(%(people)s::uuid[]) and (%(without)s::uuid is null or z.id <> %(without)s::uuid)
                            and case when z.for_some then f.id is not null else exists (select from core.class_student s where s.class_id = z.class_id and s.person_id = p.id) end
                          group by p.id""", {"people": people, "day": day, "zone": str(zone(c)), "without": str(without) if without else None}).fetchall()
    return {r["person"]: r["minutes"] or 0 for r in found}


def members(c: psycopg.Connection, class_id: object) -> list[dict]:
    return c.execute("""select p.id::text as id, coalesce(nullif(trim(p.given_name || ' ' || p.family_name), ''), p.shown_name) as name from core.class_student s
                        join core.person p on p.id = s.person_id where s.class_id = %s and p.left_on is null order by name, p.id""", (str(class_id),)).fetchall()


def given_to(c: psycopg.Connection, quiz: dict) -> list[str]:
    """The students of a quiz: the whole class, or those it was made for."""
    if quiz["for_some"]:
        return [str(r["id"]) for r in c.execute("select person_id as id from learning.quiz_for where quiz_id = %s", (str(quiz["id"]),)).fetchall()]
    return [m["id"] for m in members(c, quiz["class_id"])]


def fits(c: psycopg.Connection, quiz: dict) -> None:
    """A quiz at home with a day: refused when a student of it would have more minutes due on that day than the office allows. Nothing chosen by the office: no limit here."""
    most = rule(c, quiz["class_id"])
    if most is None or quiz["place"] != "home" or not quiz["due_at"]:
        return
    people, day = given_to(c, quiz), quiz["due_at"].astimezone(zone(c)).date()
    there = due_that_day(c, people, day, without=quiz["id"])
    own = {str(r["person_id"]): r["minutes"] for r in c.execute("select person_id, minutes from learning.quiz_for where quiz_id = %s", (str(quiz["id"]),)).fetchall()}
    takes = quiz["minutes"] or c.execute(f"select coalesce(sum({TIME}), 0)::int as n from learning.quiz_question x join learning.question q on q.id = x.question_id where x.quiz_id = %s", (str(quiz["id"]),)).fetchone()["n"]
    longest = max((there.get(p, 0) + (own.get(p) or takes) for p in people), default=0)
    if longest > most:
        raise Refused(409, f"That would be {longest} minutes of homework for one day. Your school allows {most}.", "Choose another day, or fewer questions.", code="too_much_homework")


# --- what each student gets -------------------------------------------------------------------------------------------------------------------------------

def _share(level: float) -> float:
    """The part of a topic: 0 of 10 right counts ten times as much as 10 of 10."""
    return max(0.1, 1 - level)


def own_levels(level: float | None) -> list[int]:
    """Which questions fit, the best first: easy ones while a topic is new, hard ones where he is sure."""
    return [2, 1, 3] if level is None or HELP <= level < SURE else [1, 2] if level < HELP else [3, 2]


def _bank(c: psycopg.Connection, subject_id: object, language: str, topics: list[str] | None = None) -> list[dict]:
    return c.execute(f"""select q.id::text as id, t.id::text as topic_id, t.code as topic, t.names, q.level, {TIME} as minutes from learning.question q join learning.topic t on t.id = q.topic_id
                         where q.state = 'approved' and q.language = %s and t.subject_id = %s and (%s::uuid[] is null or t.id = any(%s::uuid[])) order by q.made_at, q.id""",
                     (language, str(subject_id), topics, topics)).fetchall()


def _seen(c: psycopg.Connection, people: list[str]) -> dict[str, dict[str, tuple[bool, datetime]]]:
    """{student: {question: (right, when)}}, his newest answer to each question: what he has not seen comes first, then what went wrong, then the oldest."""
    out: dict[str, dict[str, tuple[bool, datetime]]] = {}
    for r in c.execute("""select distinct on (a.person_id, a.question_id) a.person_id::text as person, a.question_id::text as question, a.at, coalesce(m.correct, false) as good
                          from learning.answer a left join lateral (select correct from learning.mark m where m.answer_id = a.id order by m.at desc limit 1) m on true
                          where a.person_id = any(%s::uuid[]) order by a.person_id, a.question_id, a.at desc""", (people,)).fetchall():
        out.setdefault(r["person"], {})[r["question"]] = (r["good"], r["at"])
    return out


def compose(bank: list[dict], levels: dict[str, dict], seen: dict[str, tuple[bool, datetime]], minutes: int, most: int = MOST, used: set[str] | None = None) -> Part:
    """The exercises of one student. levels: {topic: {"level", "answers"}} (module 6); a topic without one is left out: nobody knows yet whether he needs it.
    used: the questions of the others in the same quiz, which has room for fifty: when it is full only those."""
    topics = {t: levels[t]["level"] for t in dict.fromkeys(q["topic"] for q in bank) if t in levels}
    if topics and min(topics.values()) >= SURE:
        most = min(most, SURE_MOST)
    never = datetime.min.replace(tzinfo=UTC)
    rest = {t: sorted((q for q in bank if q["topic"] == t), key=lambda q: (q["id"] in seen, seen.get(q["id"], (False, never))[0], (own_levels(topics[t]) + [1, 2, 3]).index(q["level"]),
                                                                            seen.get(q["id"], (False, never))[1])) for t in topics}
    part, count = Part(), dict.fromkeys(topics, 0)
    while len(part.questions) < most:
        rest = {t: [q for q in group if part.minutes + q["minutes"] <= minutes and (used is None or len(used) < 50 or q["id"] in used)] for t, group in rest.items()}
        open_ = [t for t in topics if rest[t]]
        if not open_:
            break
        t = max(open_, key=lambda t: (_share(topics[t]) / (count[t] + 1), -topics[t], t))  # the next one from the topic that has the least of its share
        q = rest[t].pop(0)
        part.questions.append(q["id"])
        part.minutes += q["minutes"]
        count[t] += 1
        if used is not None:
            used.add(q["id"])
    part.why = [{"topic": t, "right": round(topics[t] * min(10, levels[t]["answers"])), "of": min(10, levels[t]["answers"]), "n": n} for t, n in sorted(count.items(), key=lambda x: (-x[1], topics[x[0]])) if n]
    return part


def levelled(bank: list[dict], levels: dict[str, dict], seen: dict[str, tuple[bool, datetime]], count: int, used: set[str]) -> Part:
    """The same topics for everybody, each question at the level of the student who gets it: a quiz that follows the level."""
    part, by_topic = Part(), {}
    for q in bank:
        by_topic.setdefault(q["topic"], []).append(q)
    for t, group in by_topic.items():
        order = own_levels(levels.get(t, {}).get("level")) + [1, 2, 3]
        group.sort(key=lambda q: (order.index(q["level"]), q["id"] in seen))
    while len(part.questions) < count and any(by_topic.values()):
        for group in by_topic.values():
            while group and len(used) >= 50 and group[0]["id"] not in used:
                group.pop(0)
            if group and len(part.questions) < count:
                q = group.pop(0)
                part.questions.append(q["id"])
                part.minutes += q["minutes"]
                used.add(q["id"])
    return part


def at_their_level(c: psycopg.Connection, people: list[str], topics: list[UUID], language: str, count: int) -> dict[str, Part]:
    """{student: his questions} for a quiz that follows the level. Every topic counts the same for everybody, only how hard the questions are changes."""
    ids = [str(t) for t in topics]
    bank = [q for row in c.execute("select distinct subject_id from learning.topic where id = any(%s::uuid[])", (ids,)).fetchall() for q in _bank(c, row["subject_id"], language, ids)]
    seen, used = _seen(c, people), set()
    parts = {p: levelled(bank, ask("reports.levels", c, p, stand_in={}) or {}, seen.get(p, {}), count, used) for p in people}
    return {p: part for p, part in parts.items() if part.questions}


def spoken(c: psycopg.Connection, class_id: object, subject_id: object, language: str | None) -> str:
    """The language of the class in this subject: that of its last quiz, else English."""
    if language:
        return language
    row = c.execute("select language from learning.quiz where class_id = %s and subject_id = %s order by made_at desc limit 1", (str(class_id), str(subject_id))).fetchone()
    return row["language"] if row else "en"


def _open_own(c: psycopg.Connection, class_id: object, subject_id: object) -> set[str]:
    """Who still has own exercises of this subject: open and not handed in."""
    return {r["person"] for r in c.execute("""select f.person_id::text as person from learning.quiz_for f join learning.quiz z on z.id = f.quiz_id
                                              where z.class_id = %s and z.subject_id = %s and z.kind = 'own' and z.state = 'open' and (z.due_at is null or z.due_at > now())
                                                and not exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = f.person_id and t.sent_at is not null)""",
                                           (str(class_id), str(subject_id))).fetchall()}


def proposals(c: psycopg.Connection, class_id: object, subject_id: object, due: date, language: str | None) -> tuple[list[Row], dict[str, Part], int]:
    people = members(c, class_id)
    ids = [p["id"] for p in people]
    states = {r["person"]: r["is_on"] for r in c.execute("select person_id::text as person, is_on from learning.own_homework where class_id = %s and subject_id = %s", (str(class_id), str(subject_id))).fetchall()}
    bank, seen, busy, there = _bank(c, subject_id, spoken(c, class_id, subject_id, language)), _seen(c, ids), _open_own(c, class_id, subject_id), due_that_day(c, ids, due)
    names, limit = {q["topic"]: q["names"] for q in bank}, rule(c, class_id) or DAY_MINUTES
    rows, parts, used = [], {}, set()
    for p in people:
        state = "new" if p["id"] not in states else "on" if states[p["id"]] else "off"
        row = Row(id=p["id"], name=p["name"], state=state, ready="ready")
        if p["id"] in busy:
            row.ready = "open"
        elif not bank:
            row.ready = "no_questions"
        else:
            levels = {t: v for t, v in (ask("reports.levels", c, p["id"], stand_in={}) or {}).items() if t in names}
            left = limit - there.get(p["id"], 0)
            part = compose(bank, levels, seen.get(p["id"], {}), min(LONGEST, left), used=used) if levels and state != "off" else Part()
            row.ready = "too_few" if not levels else "full" if state != "off" and not part.questions else "ready"
            if part.questions:
                parts[p["id"]] = part
                row.questions, row.minutes, row.why = len(part.questions), part.minutes, [Why(**w, names=names[w["topic"]]) for w in part.why]
        rows.append(row)
    return rows, parts, limit


def make(c: psycopg.Connection, me: Person, class_id: object, subject_id: object, parts: dict[str, Part], due: datetime | None, language: str, kind: str, title: str = "") -> str:
    """One quiz at home for these students, each with his own questions. Open at once: the teacher said yes."""
    order = list(dict.fromkeys(q for p in parts.values() for q in p.questions))
    row = c.execute("""insert into learning.quiz (school_id, class_id, subject_id, title, language, place, due_at, made_by, kind, for_some, state, opened_at)
                       values (%s, %s, %s, %s, %s, 'home', %s, %s, %s, true, 'open', now()) returning id""",
                    (me.school_id, str(class_id), str(subject_id), title or TITLES[kind][language], language, due, me.id, kind)).fetchone()
    for n, q in enumerate(order, 1):
        c.execute("insert into learning.quiz_question (school_id, quiz_id, question_id, n) values (%s, %s, %s, %s)", (me.school_id, row["id"], q, n))
    for person, part in parts.items():
        for_one(c, me, row["id"], person, part)
    return str(row["id"])


def for_one(c: psycopg.Connection, me: Person, quiz_id: object, person: str, part: Part | None) -> None:
    c.execute("insert into learning.quiz_for (school_id, quiz_id, person_id, question_ids, minutes, why) values (%s, %s, %s, %s::uuid[], %s, %s)",
              (me.school_id, str(quiz_id), person, part.questions if part else None, part.minutes if part else 0, Jsonb(part.why if part else [])))


def revise(c: psycopg.Connection, me: Person, class_id: object, subject_id: object, people: dict[str, list[str]], *, kind: str = "revision", days: int = 7, language: str | None = None) -> str | None:
    """Older topics mixed, for each student those that are named for him: one question of each in turn, so that no topic is forgotten."""
    language, where = spoken(c, class_id, subject_id, language), zone(c)
    bank = _bank(c, subject_id, language)
    there_now = {m["id"] for m in members(c, class_id)}
    day = max(next_day(c, class_id, subject_id), datetime.now(where).date() + timedelta(days=2)) if days >= 7 else datetime.now(where).date() + timedelta(days=days)
    wanted = {p: t for p, t in people.items() if p in there_now}
    limit, busy, seen, used = rule(c, class_id) or DAY_MINUTES, due_that_day(c, list(wanted), day), _seen(c, list(wanted)), set()
    parts = {}
    for p, topics in wanted.items():
        levels = ask("reports.levels", c, p, stand_in={}) or {}
        own_bank, left = [q for q in bank if q["topic"] in topics], min(LONGEST, limit - busy.get(p, 0))
        part = levelled(own_bank, levels, seen.get(p, {}), MOST, used)
        time_of = {q["id"]: q["minutes"] for q in own_bank}
        while part.questions and sum(time_of[q] for q in part.questions) > left:
            part.questions.pop()
        part.minutes = sum(time_of[q] for q in part.questions)
        of = {q["id"]: q["topic"] for q in own_bank}
        for t in topics:
            if n := sum(of[q] == t for q in part.questions):
                known = levels.get(t, {"level": 0, "answers": 0})
                part.why.append({"topic": t, "right": round(known["level"] * min(10, known["answers"])), "of": min(10, known["answers"]), "n": n})
        if part.questions:
            parts[p] = part
    return make(c, me, class_id, subject_id, parts, end_of(day, where), language, kind) if parts else None


def next_day(c: psycopg.Connection, class_id: object, subject_id: object, least: int = 2) -> date:
    """The day of the next lesson of this subject that is at least two days away, so that there is time for it; without a timetable in a week."""
    today = datetime.now(zone(c)).date()
    # the next lesson that really takes place: after the holidays, and not the one that was cancelled (module 18)
    return ask("masters.next_lesson", c, class_id, subject_id, today + timedelta(days=least - 1), stand_in=None) or today + timedelta(days=7)


# --- the calls ---------------------------------------------------------------------------------------------------------------------------------------------

def _subjects(c: psycopg.Connection, me: Person, class_id: object) -> list[dict]:
    """The subjects of this class that have approved questions, those of this teacher first."""
    return c.execute("""select s.id::text as id, s.name, exists (select from core.teaches t where t.class_id = %(k)s and t.subject_id = s.id and t.person_id = %(me)s) as own from core.subject s
                        where exists (select from learning.question q join learning.topic t on t.id = q.topic_id where t.subject_id = s.id and q.state = 'approved')
                          and exists (select from core.teaches t where t.class_id = %(k)s and t.subject_id = s.id) order by own desc, s.name""", {"k": str(class_id), "me": me.id}).fetchall()


@router.get("/own")
def own(class_id: UUID, subject_id: UUID | None = None, due: date | None = None, me: Person = need("teacher")) -> Own:
    """What each student would get now, out of his own answers. Nothing is given by looking."""
    from . import api

    with db.school(me) as c:
        rights.sees_class(c, me, class_id)
        subjects = _subjects(c, me, class_id)
        subject = next((s for s in subjects if subject_id is None or s["id"] == str(subject_id)), None)
        if not subject:
            raise Refused(404, "There are no approved questions for a subject of this class.", "Approve questions in the bank first.", code="no_questions")
        day = due or next_day(c, class_id, subject["id"])
        rows, _, limit = proposals(c, class_id, subject["id"], day, None)
        api.looked(c, me, str(class_id), "own")
        return Own(class_id=class_id, subject_id=subject["id"], subject=subject["name"], subjects=[{"id": s["id"], "name": s["name"]} for s in subjects], due=day, limit=limit, students=rows)


@router.post("/own", status_code=201)
def give(yes: Yes, me: Person = need("teacher")) -> Own:
    """The teacher's yes. It is reckoned again here, from the answers of this moment: what the page sends are only the names."""
    from . import api

    with db.school(me) as c:
        rights.sees_class(c, me, yes.class_id)
        api.licensed(c, me)
        if str(yes.subject_id) not in {s["id"] for s in _subjects(c, me, yes.class_id)}:
            raise Refused(404, "There are no approved questions for a subject of this class.", "Approve questions in the bank first.", code="no_questions")
        where, wanted = zone(c), {str(s) for s in yes.students}
        day = yes.due or next_day(c, yes.class_id, yes.subject_id)
        if day < datetime.now(where).date():
            raise Refused(422, "This day is over.", "Choose a later day.", code="day_over")
        language = spoken(c, yes.class_id, yes.subject_id, yes.language)
        rows, parts, _ = proposals(c, yes.class_id, yes.subject_id, day, language)
        if unknown := wanted - {str(r.id) for r in rows}:
            raise Refused(404, f"{len(unknown)} of these students do not sit in this class.", code="no_student")
        chosen = {p: part for p, part in parts.items() if p in wanted}
        if not chosen:
            raise Refused(409, "There is nothing to give to these students now.", "They have too few answers, or the day is full.", code="nothing_for_them")
        quiz = make(c, me, yes.class_id, yes.subject_id, chosen, end_of(day, where), language, "own")
        for person in chosen:
            _switch(c, me, yes.class_id, yes.subject_id, person, True)
        events.audit(c, me, "quiz.own_given", quiz, number=len(chosen))
    return own(yes.class_id, yes.subject_id, day, me)


def _switch(c: psycopg.Connection, me: Person, class_id: object, subject_id: object, person: object, on: bool) -> None:
    c.execute("""insert into learning.own_homework (school_id, class_id, subject_id, person_id, is_on, by_id) values (%s, %s, %s, %s, %s, %s)
                 on conflict (class_id, subject_id, person_id) do update set is_on = excluded.is_on, by_id = excluded.by_id, at = now()""", (me.school_id, str(class_id), str(subject_id), str(person), on, me.id))


@router.put("/own/student")
def switch(new: Switch, me: Person = need("teacher")) -> dict[str, bool]:
    """Off for one student: he gets no own exercises in this subject any more. What is open stays open."""
    with db.school(me) as c:
        rights.sees_class(c, me, new.class_id)
        if str(new.person_id) not in {m["id"] for m in members(c, new.class_id)}:
            raise Refused(404, "There is no such student.", code="no_student")
        if not c.execute("select 1 from core.subject where id = %s", (str(new.subject_id),)).fetchone():
            raise Refused(404, "There is no such subject.", code="no_subject")
        _switch(c, me, new.class_id, new.subject_id, new.person_id, new.on)
        events.audit(c, me, "quiz.own_switched", str(new.person_id), kind="on" if new.on else "off")
        return {"on": new.on}


@router.get("/homework/rules")
def rules(me: Person = need("school_admin", "teacher")) -> Rules:
    with db.school(me) as c:
        return Rules(grades=[r["grade"] for r in c.execute("select distinct grade from core.class order by grade").fetchall()],
                     rules=c.execute("select grade, minutes from learning.homework_rule order by grade nulls first").fetchall())


@router.put("/homework/rules")
def choose(new: Rule, me: Person = need("school_admin")) -> Rules:
    """For one class level, or without one for all: then the choices of single levels go."""
    with db.school(me) as c:
        if new.grade is None:
            c.execute("delete from learning.homework_rule")
        c.execute("insert into learning.homework_rule (school_id, grade, minutes) values (%s, %s, %s) on conflict (school_id, grade) do update set minutes = excluded.minutes", (me.school_id, new.grade, new.minutes))
        events.audit(c, me, "quiz.homework_rule", "", number=new.minutes, **({"on": new.grade} if new.grade is not None else {}))
    return rules(me)


def done_by(c: psycopg.Connection, people: list[str], since: date | None = None, until: date | None = None, class_id: object = None, subject_id: object = None) -> dict[str, dict[str, int]]:
    """{student: {"given", "done"}} of the quizzes at home that were given in this time. Done: handed in with at least one answer. One that is still open and not done does
    not count as given yet: nobody missed it."""
    where = str(zone(c))
    rows = c.execute("""select p.id::text as person, count(*) as given, count(*) filter (where d.done) as done from core.person p
                        join learning.quiz z on z.place = 'home' and z.opened_at is not null and (%(class)s::uuid is null or z.class_id = %(class)s::uuid) and (%(subject)s::uuid is null or z.subject_id = %(subject)s::uuid)
                          and (%(since)s::date is null or (z.opened_at at time zone %(zone)s)::date >= %(since)s::date) and (%(until)s::date is null or (z.opened_at at time zone %(zone)s)::date <= %(until)s::date)
                          and case when z.for_some then exists (select from learning.quiz_for f where f.quiz_id = z.id and f.person_id = p.id)
                                   else exists (select from core.class_student s where s.class_id = z.class_id and s.person_id = p.id) end
                        cross join lateral (select exists (select from learning.attempt t where t.quiz_id = z.id and t.person_id = p.id and t.sent_at is not null)
                                                   and exists (select from learning.answer a where a.quiz_id = z.id and a.person_id = p.id) as done) d
                        where p.id = any(%(people)s::uuid[]) and (d.done or z.state = 'closed' or z.due_at < now()) group by p.id""",
                     {"people": people, "class": str(class_id) if class_id else None, "subject": str(subject_id) if subject_id else None, "since": since, "until": until, "zone": where}).fetchall()
    return {r["person"]: {"given": r["given"], "done": r["done"]} for r in rows}


@router.get("/done")
def done(class_id: UUID, since: date | None = None, me: Person = need("teacher", "school_admin")) -> Done:
    """Homework of this class, "x of y done", for each student and for all together. No order but that of the names."""
    from . import api

    with db.school(me) as c:
        rights.sees_class(c, me, class_id)
        people = members(c, class_id)
        found = done_by(c, [p["id"] for p in people], since, class_id=class_id)
        api.looked(c, me, str(class_id), "homework")
        rows = [DoneRow(id=p["id"], name=p["name"], **found.get(p["id"], {"given": 0, "done": 0})) for p in people]
        return Done(given=sum(r.given for r in rows), done=sum(r.done for r in rows), students=rows)


@router.post("/quizzes/{id}/remind")
def remind(id: UUID, me: Person = need("teacher")) -> Reminded:
    """Everybody who has not handed in this quiz at home reads on his page that his teacher reminds him. At most once a day."""
    from . import api

    with db.school(me) as c:
        quiz = api.a_quiz(c, me, id)
        if quiz["state"] != "open" or quiz["place"] != "home":
            raise Refused(409, "Only a quiz at home that is open can still be handed in.", code="quiz_state")
        sent = {str(r["id"]) for r in c.execute("select person_id as id from learning.attempt where quiz_id = %s and sent_at is not null", (str(id),)).fetchall()}
        late = {str(r["id"]) for r in c.execute("select distinct person_id as id from learning.reminder where quiz_id = %s and at > %s", (str(id), datetime.now(UTC) - NO_AGAIN)).fetchall()}
        missing = [p for p in given_to(c, quiz) if p not in sent]
        if not missing:
            raise Refused(409, "Everybody has handed it in.", code="all_done")
        fresh = [p for p in missing if p not in late]
        if not fresh:
            raise Refused(409, "You have reminded them today already.", "Once a day is enough.", code="reminded")
        for p in fresh:
            c.execute("insert into learning.reminder (school_id, quiz_id, person_id, by_id) values (%s, %s, %s, %s)", (me.school_id, str(id), p, me.id))
        return Reminded(reminded=len(fresh))
