"""Keys that may also write (point 265): another program of the school puts one student right, and says in which classes he sits. Nothing else can be written with a key.

    PUT /links/v1/students/{id}     students.write: name, e-mail, here or gone; seats.write: his classes

It is the same work as a list with one row (roster.py), so the same rules hold: whoever is not clear is never decided here. Then the answer says needs_office, and nothing was saved.
A key changes only so much in one day (links.key.writes_a_day); somebody who is marked as gone counts ten times. Teachers, parents, rights and marks cannot be written at all.
"""
from __future__ import annotations

import re

import psycopg
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from school import db, events, ids
from school.people import Person
from school.problems import Refused

from . import roster
from .files import Clock, Faults, Klass, Roster, Student, Year, bad, check_student, unsafe_id
from .keys import program

router = APIRouter()
GONE_COUNTS = 10


class Utf8(JSONResponse):
    media_type = "application/json; charset=utf-8"


class StudentIn(BaseModel):
    given_name: str = Field(min_length=1, max_length=100)
    family_name: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=254)
    active: bool = True  # false: he has left the school. He is marked as gone, never deleted
    classes: list[str] | None = Field(default=None, max_length=20)  # the ids of all his classes of this school year; left out: they stay as they are

    @field_validator("given_name", "family_name", "email")
    @classmethod
    def plain(cls, v: str) -> str:
        v = v.strip()
        if bad(v):
            raise ValueError("no control signs")
        return v


class Written(BaseModel):
    id: str  # his U Avatar ID
    outside_id: str
    changed: bool
    state: str  # new, changed, same, gone


def _count(c: psycopg.Connection, me: Person, n: int) -> None:
    row = c.execute("""update links.key set wrote = case when wrote_on = current_date then wrote else 0 end + %s, wrote_on = current_date where id = %s
                       returning wrote, writes_a_day""", (n, me.id)).fetchone()
    if row["wrote"] > row["writes_a_day"]:
        raise Refused(429, f"This key may make {row['writes_a_day']} changes in a day.", "Go on tomorrow, or ask the school office for a key that may do more.", code="key_writes")


def _classes(c: psycopg.Connection, said: list[str]) -> list[dict]:
    rows = []
    for k in dict.fromkeys(said):
        row = c.execute("""select k.id, k.uid, k.name, k.grade, k.year_id, o.sourced_id from core.class k left join links.outside o on o.class_id = k.id where o.sourced_id = %s or k.uid = %s""", (k, k.upper())).fetchone()
        if not row:
            raise Refused(404, "There is no such class.", code="no_class")
        rows.append(row)
    return rows


@router.put("/v1/students/{id}", response_class=Utf8)
def v1_put_student(id: str, new: StudentIn, me: Person = Depends(program("students.write"))) -> Written:
    """One student, under the id that the other program gives him, or under his U Avatar ID. A new id is a new student, if nobody of the school has his name or his e-mail."""
    if len(id) > 255 or bad(id) or unsafe_id(id) or not re.search(r"\S", id):
        raise Refused(422, "This is not an ID.", code="wrong_input", field="id")
    if new.classes is not None and "seats.write" not in me.positions:
        raise Refused(403, "This key may not use seats.write.", "Ask the school office for a key with this right.", code="key_scope")
    try:
        with db.school(me) as c:
            c.execute("select pg_advisory_xact_lock(hashtext('links.list'), hashtext(%s))", (me.school_id,))
            return _put(c, me, id, new)
    except psycopg.IntegrityError:
        raise Refused(409, "Somebody else has changed this student at the same moment. Nothing was saved.", "Send it once more.", code="list_changed") from None


def _put(c: psycopg.Connection, me: Person, id: str, new: StudentIn) -> Written:
    uid = ids.tidy(id) or ""
    had = c.execute("""select p.id, p.uid, p.left_on, o.sourced_id from core.person p left join links.outside o on o.person_id = p.id where p.kind = 'student' and (o.sourced_id = %s or p.uid = %s)""", (id, uid)).fetchone()
    if not new.active:
        if not had:
            raise Refused(404, "There is no such student.", code="no_student")
        if not had["left_on"]:
            _count(c, me, GONE_COUNTS)
            day = roster.today(c)
            c.execute("update core.person set left_on = %s where id = %s", (day, had["id"]))
            events.audit(c, me, "masters.person_left", str(had["id"]), on=day.isoformat(), source="key")
        return Written(id=had["uid"], outside_id=had["sourced_id"] or had["uid"], changed=not had["left_on"], state="gone")
    faults, r = Faults(), Roster(where="student")
    row = Student(id, new.given_name, new.family_name, new.email.lower())
    sits = new.classes if new.classes is not None else None
    if sits is None:
        r.seats = False
        found = []
    else:
        found = _classes(c, sits)
        years = c.execute("select id, name, starts_on, ends_on from core.year where id = any(%s) or current_date between starts_on and ends_on", ([k["year_id"] for k in found],)).fetchall()
        r.years = [Year(str(y["id"]), y["name"], y["starts_on"].isoformat(), y["ends_on"].isoformat()) for y in years]
    r.classes = [Klass(k["sourced_id"] or k["uid"], k["name"], k["grade"], str(k["year_id"])) for k in found]
    row.classes = [k.sid for k in r.classes]
    r.students = [row]
    check_student(row, "student", ("given_name", "family_name", "email"), {}, faults)
    p = roster.plan(c, r, "oneroster", faults, {"list:classes": "leave"}, Clock(2))
    if p.faults:
        f = p.faults[0].said()
        raise Refused(422, f["say"], code=f"list_{f['code']}" if f["code"] in ("no_seats", "licence_ended") else "wrong_input", field=f["column"])
    if p.open:
        raise Refused(409, "It is not clear who this is: the school has somebody with this name or e-mail. Nothing was saved.", "The school office decides it, with a list or in its own pages.", code="needs_office")
    if p.ops:
        _count(c, me, 1)
        roster.apply(c, me, p, "key")
    now = c.execute("select p.uid, o.sourced_id from core.person p left join links.outside o on o.person_id = p.id where p.kind = 'student' and (o.sourced_id = %s or p.uid = %s)", (id, uid)).fetchone()
    return Written(id=now["uid"], outside_id=now["sourced_id"] or now["uid"], changed=bool(p.ops), state="new" if not had else "changed" if p.ops else "same")
