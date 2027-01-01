"""UAvatar looks closer at a school: only after that school said yes, only at what it said yes to, only so long, and every look stands in the log of the school (PDF 9.3, 9.5).

The question and the answer are in um/schools.py (um.asked): what (names: the list of one class, marks: the marks of one class, lesson: one lesson), why, and 1 or 24 hours.
Here is what the yes opens:

    GET  /safety/looks                        UAvatar: which yes counts now, and until when
    GET  /safety/looks/{id}                   which class or lesson there is to choose: no person is in it
    GET  /safety/looks/{id}/class/{one}       the class: names only if the school said yes to names, marks only if it said yes to marks; without names it is "1", "2", "3"
    GET  /safety/looks/{id}/lesson/{one}      the lesson: when, what about, how many were there, what was asked. Never who asked
    GET  /safety/look                         the school: what runs now and how often UAvatar has looked
    POST /safety/look/{id}/end                the school: that is enough. It counts at once

The first class or lesson that is opened is the one: for another one UAvatar asks again.
"""
from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from school import db, events
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from .care import our_school, uavatar

router = APIRouter()
RUNS = """select a.id, a.school_id::text as school_id, a.what, a.why, a.answered_at + make_interval(hours => a.hours) as until from um.asked a
          where a.answer and a.answered_at + make_interval(hours => a.hours) > clock_timestamp()"""


class Look(BaseModel):
    id: UUID
    what: list[str]
    why: str
    until: datetime


class OfSchool(Look):
    school: str


class Mine(Look):
    seen: int
    about: str  # the class or the lesson that was opened; "": nothing yet


class Choice(BaseModel):
    id: UUID
    name: str
    at: datetime | None = None


class Choices(OfSchool):
    classes: list[Choice]
    lessons: list[Choice]
    chosen: list[UUID]


class OfOne(BaseModel):
    who: str
    right: int | None  # None: marks were not asked for
    of: int | None


class TheClass(BaseModel):
    name: str
    named: bool
    people: list[OfOne]


class Asked(BaseModel):
    text: str
    state: str


class TheLesson(BaseModel):
    title: str
    class_name: str
    subject: str
    state: str
    started_at: datetime | None
    ended_at: datetime | None
    there: int
    questions: list[Asked]


def _open(id: UUID) -> dict:
    with db.platform() as c:
        row = c.execute(f"{RUNS} and a.id = %s", (str(id),)).fetchone()
    if row:
        our_school(row["school_id"])
        with db.school_by_id(row["school_id"]) as c:
            if not c.execute("select 1 from safety.look where id = %s and ended_at is not null", (str(id),)).fetchone():
                return row | {"school": c.execute("select name from core.school").fetchone()["name"]}
    raise Refused(403, "No school has said yes to this, or the time is over.", "Ask the school.", code="no_yes")


def _noted(c: psycopg.Connection, me: Person, yes: dict, column: str, one: UUID, name: str, kinds: list[str], number: int) -> None:
    """The look itself: bound to this class or lesson, counted, and in the log of the school, in the same transaction as what is shown. Without the line nothing is shown."""
    kept = c.execute(f"""insert into safety.look (id, school_id, {column}, about) values (%(id)s, %(school)s, %(one)s, %(name)s)
                         on conflict (id) do update set {column} = coalesce(look.{column}, excluded.{column}), about = case when look.{column} is null then concat_ws(', ', nullif(look.about, ''), excluded.about) else look.about end,
                         seen = look.seen + 1 returning {column} as one""", {"id": yes["id"], "school": yes["school_id"], "one": one, "name": name}).fetchone()
    if kept["one"] != one:
        raise Refused(403, "The school said yes to one class or lesson, and another one is open already.", "Ask the school again for this one.", code="another_one")
    events.audit(c, replace(me, school_id=yes["school_id"]), "safety.looked", str(yes["id"]), kinds=kinds, number=number, by="uavatar")


@router.get("/looks")
def looks(me: Person = Depends(uavatar)) -> list[OfSchool]:
    with db.platform() as c:
        rows = c.execute(f"{RUNS} order by until").fetchall()
    out = []
    for r in rows:
        try:
            out.append(OfSchool(**_open(r["id"])))
        except Refused:
            pass  # the school ended it
    return out


@router.get("/looks/{id}")
def choices(id: UUID, me: Person = Depends(uavatar)) -> Choices:
    yes = _open(id)
    with db.school_by_id(yes["school_id"]) as c:
        kept = c.execute("select class_id, lesson_id from safety.look where id = %s", (str(id),)).fetchone() or {}
        classes = c.execute("""select k.id, k.name from core.class k join core.year y on y.id = k.year_id where current_date between y.starts_on and y.ends_on order by k.grade, k.name""").fetchall() if {"names", "marks"} & set(yes["what"]) else []
        lessons = c.execute("""select s.id, k.name || ' · ' || coalesce(l.title, '') as name, s.started_at as at from core.session s join core.class k on k.id = s.class_id left join core.lesson l on l.id = s.lesson_id
                               where s.started_at is not null order by s.started_at desc limit 40""").fetchall() if "lesson" in yes["what"] else []
        return Choices(**yes, classes=classes, lessons=lessons, chosen=[v for v in kept.values() if v])


@router.get("/looks/{id}/class/{one}")
def of_class(id: UUID, one: UUID, me: Person = Depends(uavatar)) -> TheClass:
    yes = _open(id)
    named, marked = "names" in yes["what"], "marks" in yes["what"]
    with db.school_by_id(yes["school_id"]) as c:
        k = c.execute("select name from core.class where id = %s", (one,)).fetchone()
        if not (named or marked) or not k:
            raise Refused(403, "No school has said yes to this, or the time is over.", "Ask the school.", code="no_yes")
        people = c.execute("""select p.id::text as id, trim(p.given_name || ' ' || p.family_name) as name from core.class_student s join core.person p on p.id = s.person_id
                              where s.class_id = %s and p.left_on is null order by p.family_name, p.given_name""", (one,)).fetchall()
        if not named:  # the order of the names would tell who it is
            people.sort(key=lambda p: hashlib.sha256(f"{id}{p['id']}".encode()).digest())
        marks: dict[str, list[bool]] = {}
        for m in ask("learning.marks", c, [p["id"] for p in people], stand_in=[]) if marked else []:
            marks.setdefault(m["person"], []).append(m["right"])
        _noted(c, me, yes, "class_id", one, k["name"], [w for w in ("names", "marks") if w in yes["what"]], len(people))
        return TheClass(name=k["name"], named=named, people=[OfOne(who=p["name"] if named else str(i), right=sum(marks.get(p["id"], [])) if marked else None, of=len(marks.get(p["id"], [])) if marked else None)
                                                            for i, p in enumerate(people, 1)])


@router.get("/looks/{id}/lesson/{one}")
def of_lesson(id: UUID, one: UUID, me: Person = Depends(uavatar)) -> TheLesson:
    yes = _open(id)
    with db.school_by_id(yes["school_id"]) as c:
        s = c.execute("""select coalesce(l.title, '') as title, k.name as class_name, b.code as subject, s.state, s.started_at, s.ended_at,
                                (select count(*) from classroom.participant p where p.session_id = s.id) as there
                         from core.session s join core.class k on k.id = s.class_id join core.subject b on b.id = s.subject_id left join core.lesson l on l.id = s.lesson_id where s.id = %s""", (one,)).fetchone()
        if "lesson" not in yes["what"] or not s:
            raise Refused(403, "No school has said yes to this, or the time is over.", "Ask the school.", code="no_yes")
        asked = c.execute("select text, state from classroom.question where session_id = %s and text <> '' order by at limit 200", (one,)).fetchall()
        _noted(c, me, yes, "lesson_id", one, f"{s['title']} ({s['class_name']})", ["lesson"], len(asked))
        return TheLesson(**s, questions=asked)


# ---- the school

@router.get("/look")
def look(me: Person = need("school_admin")) -> list[Mine]:
    with db.school(me) as c:
        return _mine(c)


def _mine(c: psycopg.Connection) -> list[Mine]:
    rows: list[dict[str, Any]] = c.execute(f"{RUNS} and not exists (select from safety.look l where l.id = a.id and l.ended_at is not null) order by until").fetchall()
    seen = {r["id"]: r for r in c.execute("select id, seen, about from safety.look where id = any(%s)", ([r["id"] for r in rows],)).fetchall()}
    return [Mine(**r, seen=seen.get(r["id"], {}).get("seen", 0), about=seen.get(r["id"], {}).get("about", "")) for r in rows]


@router.post("/look/{id}/end")
def enough(id: UUID, me: Person = need("school_admin")) -> list[Mine]:
    with db.school(me) as c:
        if not any(r.id == id for r in _mine(c)):
            raise Refused(404, "Nothing is open here any more.", code="no_look")
        c.execute("""insert into safety.look (id, school_id, seen, ended_at, ended_name) values (%s, %s, 0, clock_timestamp(), %s)
                     on conflict (id) do update set ended_at = excluded.ended_at, ended_name = excluded.ended_name""", (str(id), me.school_id, me.name))
        events.audit(c, me, "safety.look_ended", str(id))
        return _mine(c)
