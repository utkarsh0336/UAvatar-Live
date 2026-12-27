"""Offline mode and sync (module 9), first version: the browser is the box.

A page keeps what a person did at once on the device (IndexedDB, frontend/src/school/modules/box/outbox.ts), each piece with an id made on the spot, and sends
it here in rounds whenever the line is there. This service stores each id exactly once and names the ids it has: only those may be deleted on the device.
So an answer sent twice (a retry, two tabs, the line coming back after the save but before the answer) is one row, and nothing is deleted before it is here.
Who sent it and to which school it belongs is decided when it arrives, by the sign-in of that moment, never by what the device says.

    POST /box/answers   a round: {"device", "mode", "waiting", "items": [...]} -> {"saved", "had", "later", "refused"}
    GET  /box/ping      open, tiny: the pages measure the line with it (there and back, losses, speed)
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from school import db, events, rights
from school.offers import ask
from school.people import Person, need

from . import offers

router = APIRouter()

Mode = Literal["online", "weak", "offline"]
DEVICE = r"^[A-Za-z0-9-]{4,40}$"
# Practice questions (the stand-in until module 5): how many choices each has. Their words stand in the texts of the pages, in three languages.
PRACTICE = {"box-1": 3, "box-2": 3, "box-3": 3, "box-4": 3, "box-5": 3, "box-6": 3}
# A device clock further off than this is wrong: our time of arrival stands in its place, and the row says so.
AHEAD, BEHIND = timedelta(minutes=5), timedelta(days=60)


class Item(BaseModel):
    """One thing a page kept. `to`: box (a practice answer), line (a change of the line), or the module whose offer take_answer stores it.
    `by`: the U Avatar ID of the person who was signed in on the device when it was made."""
    id: UUID
    to: str = Field(pattern=r"^[a-z]{2,20}$")
    by: str = Field(max_length=20)
    session_id: UUID | None = None
    question: str = Field(default="", max_length=80)
    answer: dict = Field(default_factory=dict)
    made_at: datetime

    @field_validator("answer")
    @classmethod
    def small(cls, value: dict) -> dict:
        if len(json.dumps(value)) > 2000:
            raise ValueError("at most 2000 signs")
        return value


class Round(BaseModel):
    device: str = Field(pattern=DEVICE)
    mode: Mode = "online"
    waiting: int = Field(default=0, ge=0, le=1_000_000, description="what the device still holds besides these items")
    items: list[Item] = Field(min_length=1, max_length=50)


class No(BaseModel):
    id: str
    code: str


class Taken(BaseModel):
    saved: list[str]
    had: list[str]
    later: list[str]
    refused: list[No]
    at: datetime


@router.get("/ping", openapi_extra={"x-open": True})  # open: it says nothing but the time, and the pages measure the line with it before anybody signed in
def ping(size: int = Query(0, ge=0, le=65536)) -> dict:
    return {"at": datetime.now(UTC).isoformat(), "fill": "x" * size}


@router.post("/answers")
def answers(round: Round, me: Person = need("student", "teacher", "school_admin", "guardian")) -> Taken:
    now = datetime.now(UTC)
    got: dict[str, list] = {"saved": [], "had": [], "later": [], "refused": []}
    with db.school(me) as c:
        for item in round.items:
            with c.transaction():  # one piece that is refused takes nothing else with it
                state, code = take(c, me, item, round.device, now)
            got[state].append(No(id=str(item.id), code=code) if state == "refused" else str(item.id))
        c.execute("""insert into box.round (school_id, person_id, device, mode, sent, saved, had, later, refused, waiting)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                  (me.school_id, me.id, round.device, round.mode, len(round.items), *(len(got[k]) for k in ("saved", "had", "later", "refused")),
                   round.waiting + len(got["later"])))
    return Taken(**got, at=now)


def take(c: psycopg.Connection, me: Person, item: Item, device: str, now: datetime) -> tuple[str, str]:
    """saved, had (it was here already: the device may delete it), later (keep it: another person's, or its module is not there yet), refused."""
    if item.by != me.uid:
        return "later", "other_person"  # made while somebody else was signed in on this device: it waits for that person, and is never stored as this one's
    made, clock_ok = (item.made_at, True) if now - BEHIND <= item.made_at <= now + AHEAD else (now, False)
    if item.to == "box":
        return practice(c, me, item, device, made, clock_ok)
    if item.to == "line":
        return line(c, me, item, device, made, clock_ok)
    try:
        with c.transaction():
            said = ask(f"{item.to}.take_answer", c, me, item.model_dump(mode="json") | {"made_at": made.isoformat(), "device": device}, stand_in=None)
    except RuntimeError:  # a server without that module: it waits on the device
        said = None
    except Exception:  # noqa: BLE001 - a mistake in the offer of another module: the piece stays on the device and comes again
        logging.getLogger("school").exception("box: %s.take_answer failed", item.to)
        return "later", "mistake"
    if said is None:
        return "later", "not_ready"
    state, code = said
    return (state, str(code)) if state in ("saved", "had", "later", "refused") else ("later", "mistake")


def practice(c: psycopg.Connection, me: Person, item: Item, device: str, made: datetime, clock_ok: bool) -> tuple[str, str]:
    if had := c.execute("select person_id from box.answer where id = %s", (item.id,)).fetchone():
        return ("had", "") if str(had["person_id"]) == me.id else ("refused", "not_yours")
    if not me.is_a("student"):
        return "refused", "no_right"
    if item.question not in PRACTICE:
        return "refused", "no_question"
    choice = item.answer.get("choice")
    if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < PRACTICE[item.question]:
        return "refused", "wrong_input"
    if item.session_id and not c.execute("""select 1 as here from core.session s join core.class_student k on k.class_id = s.class_id and k.person_id = %s
                                             where s.id = %s and s.started_at is not null""", (me.id, item.session_id)).fetchone():
        return "refused", "no_session"  # the lesson is gone, or the student is no longer in its class: checked now, not when it was made
    row = c.execute("""insert into box.answer (id, school_id, person_id, session_id, question, answer, device, made_at, clock_ok)
                       values (%s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                    (item.id, me.school_id, me.id, item.session_id, item.question, Jsonb({"choice": choice}), device, made, clock_ok)).fetchone()
    if row:
        return "saved", ""
    if had := c.execute("select person_id from box.answer where id = %s", (item.id,)).fetchone():  # the same id from another tab, a moment earlier
        return ("had", "") if str(had["person_id"]) == me.id else ("refused", "not_yours")
    if c.execute("select 1 as here from box.answer where person_id = %s and question = %s and session_id is not distinct from %s", (me.id, item.question, item.session_id)).fetchone():
        return "refused", "answered"  # another answer to the same question came first: the first one counts
    return "refused", "id_taken"  # the id belongs to a row that this school cannot see


def line(c: psycopg.Connection, me: Person, item: Item, device: str, made: datetime, clock_ok: bool) -> tuple[str, str]:
    """A change of the line. From a teacher during his lesson it becomes the mode of that lesson, with the event session.mode."""
    if c.execute("select 1 as here from box.line where id = %s", (item.id,)).fetchone():
        return "had", ""
    a = item.answer
    mode, was = a.get("mode"), a.get("was")
    number = lambda key, top: a[key] if isinstance(a.get(key), (int, float)) and not isinstance(a.get(key), bool) and 0 <= a[key] <= top else None
    if mode not in offers.MODES or was not in (*offers.MODES, None):
        return "refused", "wrong_input"
    session = None
    if me.is_a("teacher"):  # the lesson he was giving at that moment, by the clock of the device, as long as that clock was right
        found = c.execute("""select id from core.session where teacher_id = %(me)s and started_at <= %(at)s and (ended_at is null or ended_at >= %(at)s)
                             and state <> 'planned' order by started_at desc limit 1""", {"me": me.id, "at": made}).fetchone() if clock_ok else None
        session = found["id"] if found else None
    loss = number("loss", 1)
    row = c.execute("""insert into box.line (id, school_id, person_id, session_id, device, mode, was, rtt_ms, loss, kbps, made_at, clock_ok)
                       values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                    (item.id, me.school_id, me.id, session, device, mode, was, _whole(number("rtt_ms", 600_000)), loss, _whole(number("kbps", 10_000_000)),
                     made, clock_ok)).fetchone()
    if not row:
        return ("had", "") if c.execute("select 1 as here from box.line where id = %s", (item.id,)).fetchone() else ("refused", "id_taken")
    if session and was != mode:
        events.record(c, me, "session.mode", session=str(session), data={"from": was or "online", "to": mode, "device": device}, at=made.isoformat(), id=str(item.id))
    return "saved", ""


def _whole(value: float | None) -> int | None:
    return None if value is None else round(value)


# ---- what the pages show


class Practice(BaseModel):
    code: str
    choices: int


class Lesson(BaseModel):
    id: UUID
    class_name: str


class Mine(BaseModel):
    id: UUID
    session_id: UUID | None
    question: str
    choice: int
    made_at: datetime
    came_at: datetime
    clock_ok: bool
    in_lesson: bool


class Questions(BaseModel):
    lesson: Lesson | None
    questions: list[Practice]
    mine: list[Mine]


@router.get("/questions")
def questions(me: Person = need("student")) -> Questions:
    """The practice questions, the lesson that runs now in the student's class (answers belong to it), and what has arrived of the student's answers."""
    with db.school(me) as c:
        lesson = c.execute("""select s.id, k.name as class_name from core.session s join core.class k on k.id = s.class_id
                              join core.class_student m on m.class_id = s.class_id and m.person_id = %s
                              where s.state in ('running', 'paused', 'taken_over') order by s.started_at desc nulls last limit 1""", (me.id,)).fetchone()
        mine = c.execute("""select id, session_id, question, (answer->>'choice')::int as choice, made_at, came_at, clock_ok, session_id is not null as in_lesson
                            from box.answer where person_id = %s order by came_at desc limit 200""", (me.id,)).fetchall()
    return Questions(lesson=lesson, questions=[Practice(code=k, choices=n) for k, n in PRACTICE.items()], mine=mine)


class Running(BaseModel):
    id: UUID
    class_name: str
    state: str
    mode: Mode
    answers: int
    late: int


class Sync(BaseModel):
    who: str
    device: str
    mode: Mode
    sent: int
    saved: int
    had: int
    later: int
    refused: int
    waiting: int
    at: datetime


class Change(BaseModel):
    who: str
    class_name: str | None
    mode: Mode
    was: Mode | None
    rtt_ms: int | None
    loss: float | None
    kbps: int | None
    made_at: datetime
    came_at: datetime
    clock_ok: bool


class Overview(BaseModel):
    waiting: int
    last: datetime | None
    lessons: list[Running]
    rounds: list[Sync]
    changes: list[Change]


@router.get("/overview")
def overview(me: Person = need("teacher", "school_admin")) -> Overview:
    """For the teacher: has everything arrived? The rounds of his students and his own, what still waits on their devices, the lessons that run now in his
    classes with their mode, and the changes of the line. An administrator sees the whole school."""
    with db.school(me) as c:
        people = [*rights.students(c, me), me.id]
        groups = list(rights.classes(c, me)) if me.is_a("school_admin") else [r["id"] for r in c.execute(
            "select class_id as id from core.teaches where person_id = %(me)s union select id from core.class where in_charge = %(me)s", {"me": me.id}).fetchall()]
        rounds = c.execute("""select p.shown_name as who, r.device, r.mode, r.sent, r.saved, r.had, r.later, r.refused, r.waiting, r.at from box.round r
                              join core.person p on p.id = r.person_id where r.person_id = any(%s::uuid[]) and r.at > clock_timestamp() - interval '7 days'
                              order by r.at desc limit 50""", (people,)).fetchall()
        # what still waits: the last word of each device of each person in the last day
        last = c.execute("""select coalesce(sum(waiting), 0) as waiting, max(at) as at from (select distinct on (person_id, device) waiting, at from box.round
                            where person_id = any(%s::uuid[]) and at > clock_timestamp() - interval '1 day' order by person_id, device, at desc) x""", (people,)).fetchone()
        lessons = c.execute("""select s.id, k.name as class_name, s.state,
                                      (select count(*) from box.answer a where a.session_id = s.id) as answers,
                                      (select count(*) from box.answer a where a.session_id = s.id and a.came_at - a.made_at > interval '1 minute') as late
                               from core.session s join core.class k on k.id = s.class_id
                               where s.class_id = any(%s::uuid[]) and s.state in ('running', 'paused', 'taken_over') order by s.started_at desc""", (groups,)).fetchall()
        changes = c.execute("""select p.shown_name as who, k.name as class_name, l.mode, l.was, l.rtt_ms, l.loss, l.kbps, l.made_at, l.came_at, l.clock_ok
                               from box.line l join core.person p on p.id = l.person_id left join core.session s on s.id = l.session_id left join core.class k on k.id = s.class_id
                               where l.person_id = %s or l.session_id in (select id from core.session where class_id = any(%s::uuid[]))
                               order by l.made_at desc limit 30""", (me.id, groups)).fetchall()
        lessons = [r | {"mode": offers.mode(c, r["id"])} for r in lessons]
    return Overview(waiting=last["waiting"], last=last["at"], lessons=lessons, rounds=rounds, changes=changes)
