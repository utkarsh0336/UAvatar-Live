"""A new school year: every class goes up one grade, with a look before anything is saved.

    GET    /masters/up          what would happen: the next year, and for each class its new name and grade, or that it finishes school
    POST   /masters/up          it is so: the new year with its classes, their students and, if wanted, who teaches what and the timetable
    DELETE /masters/up/{id}     taken back, as long as the new year has not begun and no lesson was planned in it

Nothing of the old year changes: its classes, marks and reports stay as they are, and until its last day it is the year that runs.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from school import events
from school.people import Person, need
from school.problems import Refused

from . import store as s

router = APIRouter()
OFFICE = need("school_admin")
LAST_GRADE = 12
HEBREW = ("", "א", "ב", "ג", "ד", "ה", "ו", "ז", "ח", "ט", "י", "יא", "יב")


class GoesUp(BaseModel):
    id: UUID
    name: str
    grade: int
    students: int
    teacher: str  # in charge
    new_name: str
    new_grade: int
    leaves: bool  # the last grade: nobody of it gets a new class


class Look(BaseModel):
    year: str  # the year that the classes come from
    name: str
    starts_on: date
    ends_on: date
    classes: list[GoesUp]
    twice: bool  # classes of a later year are there already
    back: UUID | None  # the year that was made this way and can still be taken back


class NewClass(s.In):
    id: UUID
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    leaves: bool = False


class UpIn(s.YearIn):
    classes: list[NewClass] = Field(min_length=1, max_length=200)
    take: bool = True  # who teaches what, and the timetable


class Went(BaseModel):
    id: UUID
    classes: int
    students: int


def next_name(name: str, grade: int) -> str:
    """8A becomes 9A, and ח1 becomes ט1. A name that does not begin with its grade stays as it is: the office changes it."""
    if m := re.match(rf"{grade}(?!\d)", name):
        return f"{grade + 1}{name[m.end():]}"
    if 1 <= grade < len(HEBREW) - 1 and (m := re.match(rf"{HEBREW[grade]}(?![א-ת])", name)):
        return f"{HEBREW[grade + 1]}{name[m.end():]}"
    return name


def next_year(name: str) -> str:
    """2026-2027 becomes 2027-2028, and 2026/27 becomes 2027/28."""
    new = re.sub(r"\d+", lambda m: str(int(m.group()) + 1).zfill(len(m.group())), name)
    return new if new != name else f"{name} +1"


def _later(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:  # 29 February
        return day.replace(year=day.year + 1, day=28)


def _from(c: psycopg.Connection) -> dict:
    """The year that runs, or else the last one that has begun."""
    year = c.execute("""select y.id, y.name, y.starts_on, y.ends_on from core.year y, lateral (select (now() at time zone z.time_zone)::date as day from core.school z where z.id = y.school_id) d
                        where y.starts_on <= d.day order by y.starts_on desc limit 1""").fetchone()
    if not year:
        raise Refused(404, "There is no such school year.", code="no_year")
    return year


def _classes(c: psycopg.Connection, year_id: object) -> list[dict]:
    return c.execute("""select k.id, k.name, k.grade, k.in_charge, coalesce(p.shown_name, '') as teacher,
                               (select count(*) from core.class_student x join core.person q on q.id = x.person_id where x.class_id = k.id and q.left_on is null) as students
                        from core.class k left join core.person p on p.id = k.in_charge where k.year_id = %s order by k.grade, k.name""", (str(year_id),)).fetchall()


@router.get("/up")
def look(me: Person = OFFICE) -> Look:
    with s.school(me) as c:
        year = _from(c)
        later = c.execute("select y.id, y.starts_on > (select (now() at time zone time_zone)::date from core.school where id = core.this_school()) as waits from core.year y where y.starts_on > %s and exists (select from core.class k where k.year_id = y.id) order by y.starts_on limit 1",
                          (year["starts_on"],)).fetchone()
        classes = [GoesUp(**{k: v for k, v in r.items() if k != "in_charge"}, new_name=next_name(r["name"], r["grade"]), new_grade=r["grade"] + 1, leaves=r["grade"] >= LAST_GRADE) for r in _classes(c, year["id"])]
        return Look(year=year["name"], name=next_year(year["name"]), starts_on=_later(year["starts_on"]), ends_on=_later(year["ends_on"]), classes=classes, twice=bool(later),
                    back=later["id"] if later and later["waits"] and not _used(c, later["id"]) else None)


@router.post("/up", status_code=201)
def go_up(new: UpIn, me: Person = OFFICE) -> Went:
    with s.school(me) as c, s.plain():
        c.execute("select id from core.school where id = core.this_school() for share")
        year = _from(c)
        c.execute("select id from core.year where id = %s for update", (year["id"],))  # two people of the office at the same moment: one after the other
        if new.starts_on <= year["ends_on"]:
            raise Refused(422, f"{year['name']} ends on {year['ends_on']}. The new year has to begin after that.", "Choose a later day.", code="year_too_soon", field="starts_on")
        if c.execute("select 1 from core.class k join core.year y on y.id = k.year_id where y.starts_on > %s limit 1", (year["starts_on"],)).fetchone():
            raise Refused(409, "The classes of the next year are there already.", "Take them back first.", code="up_twice")
        old = {r["id"]: r for r in _classes(c, year["id"])}
        if {k.id for k in new.classes} != set(old):
            raise Refused(409, "The classes have changed in the meantime.", "Look at it again.", code="changed_meanwhile")
        go = [k for k in new.classes if not k.leaves]
        if len({k.name.casefold() for k in go}) != len(go):
            raise Refused(409, "Two classes would have the same name.", "Change one of the names.", code="twice", field="name")
        id, _ = s.save_year(c, s.YearIn(name=new.name, starts_on=new.starts_on, ends_on=new.ends_on))
        people = 0
        for k in go:
            was = old[k.id]
            in_charge = was["in_charge"] if was["in_charge"] and c.execute("select 1 from core.person where id = %s and left_on is null", (was["in_charge"],)).fetchone() else None
            klass, _ = s.save_class(c, s.ClassIn(name=k.name, grade=min(was["grade"] + 1, 13), year_id=UUID(id), in_charge=in_charge))
            people += c.execute("""insert into core.class_student (school_id, class_id, person_id, seat) select x.school_id, %s, x.person_id, x.seat from core.class_student x join core.person p on p.id = x.person_id
                                   where x.class_id = %s and p.left_on is null""", (klass, str(k.id))).rowcount
            if new.take:
                c.execute("""insert into core.teaches (school_id, class_id, subject_id, person_id) select t.school_id, %s, t.subject_id, t.person_id from core.teaches t join core.person p on p.id = t.person_id
                             where t.class_id = %s and t.during is null and p.left_on is null""", (klass, str(k.id)))
                c.execute("""insert into core.slot (school_id, class_id, subject_id, person_id, weekday, starts, minutes) select l.school_id, %s, l.subject_id, case when p.left_on is null then l.person_id end, l.weekday, l.starts, l.minutes
                             from core.slot l left join core.person p on p.id = l.person_id where l.class_id = %s""", (klass, str(k.id)))
        events.audit(c, me, "masters.year_moved_up", id, name=new.name, classes=len(go), students=people)
        return Went(id=id, classes=len(go), students=people)


def _used(c: psycopg.Connection, year_id: object) -> bool:
    return bool(c.execute("select 1 from core.session x join core.class k on k.id = x.class_id where k.year_id = %s limit 1", (str(year_id),)).fetchone())


@router.delete("/up/{id}", status_code=204)
def back(id: UUID, me: Person = OFFICE) -> None:
    with s.school(me) as c, s.plain():
        year = c.execute("select y.id, y.name, y.starts_on <= (select (now() at time zone time_zone)::date from core.school where id = core.this_school()) as begun from core.year y where y.id = %s for update", (id,)).fetchone()
        if not year:
            raise Refused(404, "There is no such school year.", code="no_year")
        if year["begun"] or _used(c, id):
            raise Refused(409, "The new year has begun already.", "Its classes stay. Change them one by one.", code="year_begun")
        c.execute("delete from core.class_student where class_id in (select k.id from core.class k where k.year_id = %s)", (id,))
        n = c.execute("delete from core.class where year_id = %s", (id,)).rowcount
        c.execute("delete from core.year where id = %s", (id,))
        events.audit(c, me, "masters.year_taken_back", str(id), name=year["name"], classes=n)
