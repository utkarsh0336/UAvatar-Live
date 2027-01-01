"""Help: everybody of a school tells UAvatar what does not work, and reads the answer here. No message is sent anywhere.

    GET  /um/help                  my reports; the office sees all of its school
    POST /um/help                  a new one: {"kind": "broken", "page": "te.live", "words": "..."}
    POST /um/help/{id}/words       one more sentence
    POST /um/help/{id}/close       it is settled; /seen: the answer was read
    GET  /um/helps                 UMaster: the reports of all schools; who wrote is not told, only the role
    POST /um/helps/{id}/answer     UMaster answers: {"words": "...", "close": false}

No student belongs into a report: a text with the name or the U Avatar ID of a student or a parent of the school is refused, before it is stored.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from pydantic import StringConstraints

from school import db, events
from school.people import Person, need
from school.problems import Refused

from .forms import In, admin

router = APIRouter()
SCHOOL = need("student", "teacher", "school_admin", "guardian")
Kind = Literal["broken", "question", "wish", "plan"]
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
MANY = 20  # open reports of one person: then UAvatar has enough to read
ROLE = ("school_admin", "teacher", "guardian", "student")


class Said(In):
    ours: bool  # by UAvatar
    words: str
    at: datetime


class Ticket(In):
    id: UUID
    school: str = ""
    role: str
    kind: Kind
    page: str
    state: Literal["open", "answered", "closed"]
    at: datetime
    mine: bool = False
    new: bool = False  # an answer that this person has not read
    said: list[Said]


class NewTicket(In):
    kind: Kind
    page: Annotated[str, StringConstraints(pattern=r"^[a-z.]{0,40}$")] = ""
    words: Words


class More(In):
    words: Words


class Answer(In):
    words: Words
    close: bool = False


def no_names(c: psycopg.Connection, words: str) -> None:
    """Nobody's child is named to UAvatar. The whole name of a student or a parent of this school, and the IDs of students and parents."""
    plain = " ".join(words.casefold().split())
    if re.search(r"\b[SP]-[0-9A-Z]{4}-?[0-9A-Z]{4}\b", words, re.IGNORECASE) or c.execute("""select 1 from core.person where kind in ('student', 'guardian') and (
            (given_name <> '' and family_name <> '' and (position(lower(given_name || ' ' || family_name) in %(w)s) > 0 or position(lower(family_name || ' ' || given_name) in %(w)s) > 0))
            or (length(shown_name) > 4 and position(' ' in shown_name) > 0 and position(lower(shown_name) in %(w)s) > 0)) limit 1""", {"w": plain}).fetchone():
        raise Refused(422, "There is the name of a student or a parent in it.", "Write it without names: UAvatar needs only what happened.", code="name_in_it", field="words")


def _all(c: psycopg.Connection, me: Person | None) -> list[dict]:
    rows = c.execute("""select t.id, t.role, t.kind, t.page, t.state, t.at, t.person_id = core.this_person() as mine, t.person_id = core.this_person() and t.state = 'answered' and t.changed_at > t.seen_at as new from um.ticket t
                        order by t.state = 'closed', t.changed_at desc limit 100""").fetchall()
    return _with_words(c, rows)


def _with_words(c: psycopg.Connection, rows: list[dict]) -> list[dict]:
    said: dict = {}
    for w in c.execute("select ticket_id, ours, words, at from um.ticket_word where ticket_id = any(%s::uuid[]) order by at, id", ([str(r["id"]) for r in rows],)).fetchall():
        said.setdefault(w.pop("ticket_id"), []).append(w)
    return [r | {"said": said.get(r["id"], [])} for r in rows]


@router.get("/help")
def mine(me: Person = SCHOOL) -> list[Ticket]:
    with db.school(me) as c:
        return _all(c, me)


@router.post("/help", status_code=201)
def report(new: NewTicket, me: Person = SCHOOL) -> list[Ticket]:
    with db.school(me) as c:
        no_names(c, new.words)
        if c.execute("select count(*) as n from um.ticket where person_id = %s and state <> 'closed'", (me.id,)).fetchone()["n"] >= MANY:
            raise Refused(409, "There are many open reports of yours.", "Close those that are settled first.", code="many_reports")
        id = c.execute("insert into um.ticket (school_id, person_id, role, kind, page) values (core.this_school(), %s, %s, %s, %s) returning id",
                       (me.id, next(r for r in ROLE if r in me.roles), new.kind, new.page)).fetchone()["id"]
        c.execute("insert into um.ticket_word (school_id, ticket_id, ours, words) values (core.this_school(), %s, false, %s)", (id, new.words))
        events.audit(c, me, "um.help_asked", str(id))
        return _all(c, me)


def _own(c: psycopg.Connection, id: UUID, change: str) -> None:
    if not c.execute(f"update um.ticket set {change} where id = %s and person_id = core.this_person() returning id", (str(id),)).fetchone():
        raise Refused(404, "There is no such report of yours.", code="no_report")


@router.post("/help/{id}/words")
def more(id: UUID, new: More, me: Person = SCHOOL) -> list[Ticket]:
    with db.school(me) as c:
        no_names(c, new.words)
        _own(c, id, "state = 'open', seen_at = clock_timestamp()")
        c.execute("insert into um.ticket_word (school_id, ticket_id, ours, words) values (core.this_school(), %s, false, %s)", (str(id), new.words))
        return _all(c, me)


@router.post("/help/{id}/{what}")
def settled(id: UUID, what: Literal["close", "seen"], me: Person = SCHOOL) -> list[Ticket]:
    with db.school(me) as c:
        _own(c, id, "state = 'closed', seen_at = clock_timestamp()" if what == "close" else "seen_at = clock_timestamp() + interval '1 second'")
        if what == "close":
            events.audit(c, me, "um.help_closed", str(id))
        return _all(c, me)


HELPS = "select t.id, t.role, t.kind, t.page, t.state, t.at, s.name as school from um.ticket t join core.school s on s.id = t.school_id"


@router.get("/helps")
def helps(me: Person = Depends(admin)) -> list[Ticket]:
    with db.platform() as c:
        return _with_words(c, c.execute(f"{HELPS} order by t.state <> 'open', t.state = 'closed', t.changed_at desc limit 200").fetchall())


@router.post("/helps/{id}/answer")
def answer(id: UUID, new: Answer, me: Person = Depends(admin)) -> list[Ticket]:
    with db.platform() as c:
        row = c.execute("update um.ticket set state = %s where id = %s returning school_id", ("closed" if new.close else "answered", str(id))).fetchone()
        if not row:
            raise Refused(404, "There is no such report.", code="no_report")
        c.execute("insert into um.ticket_word (school_id, ticket_id, ours, words) values (%s, %s, true, %s)", (row["school_id"], str(id), new.words))
        events.audit(c, me, "um.help_answered", str(id))
    return helps(me)
