"""The schools: to add one with its first School Admin, to change it, to stop it and start it again, and to ask it for a look at more than totals."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from school import db, events
from school.languages import Language
from school.people import Person, need
from school.problems import Refused

from . import gate
from .forms import Email, In, Short, admin, our_school

router = APIRouter()
Look = Literal["marks", "lesson", "names"]


class Admin(BaseModel):
    id: UUID
    name: str
    login: str
    in_already: bool  # has chosen a password
    until: datetime | None  # the end of the invitation, as long as it is open


class School(BaseModel):
    id: UUID
    uid: str
    name: str
    country: str
    city: str
    language: str
    languages: list[str]
    time_zone: str
    state: Literal["open", "stopping", "stopped"]
    stops_at: datetime | None
    students: int
    teachers: int
    classes: int
    rooms: int
    rooms_here: int  # seen in the last day
    admins: list[Admin]
    unused: bool  # nothing of a class in it yet: only such a school can be deleted here


class NewSchool(In):
    name: Short
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
    time_zone: Short
    languages: list[Language] = Field(min_length=1, max_length=3)
    admin: Short
    email: Email


class Change(In):
    name: Short
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    time_zone: Short
    languages: list[Language] = Field(min_length=1, max_length=3)


class Made(BaseModel):
    id: UUID
    admin: UUID


class Stop(In):
    when: Literal["now", "after"]  # after: when the last lesson of today is over


class Asking(In):
    what: list[Look] = Field(min_length=1, max_length=3)
    why: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    hours: Literal[1, 24]


class Asked(BaseModel):
    id: UUID
    what: list[str]
    why: str
    hours: int
    asked_at: datetime
    answer: bool | None
    answered_at: datetime | None


class Answer(In):
    yes: bool


def _zone(c: psycopg.Connection, name: str) -> str:
    if not c.execute("select 1 from pg_timezone_names where name = %s", (name,)).fetchone():
        raise Refused(422, "This is not a time zone.", "For example Asia/Jerusalem.", code="no_zone")
    return name


def _own(c: psycopg.Connection, id: str, **values: object) -> None:
    """The row beside core.school: made when it is written for the first time."""
    names = sorted(values)
    c.execute(f"""insert into um.school (school_id, {', '.join(names)}) values (%(id)s, {', '.join(f'%({n})s' for n in names)})
                  on conflict (school_id) do update set {', '.join(f'{n} = excluded.{n}' for n in names)}""", values | {"id": id})


def _one(row: dict) -> School:
    """`row` of core.school with what UAvatar keeps beside it. The rest are counts from inside the school, and the names of its administrators; no other name leaves it."""
    with db.school_by_id(row["id"]) as c:
        n = c.execute("""select (select count(*) from core.person where kind = 'student' and left_on is null) as students, (select count(*) from core.class) as classes,
                                (select count(distinct r.person_id) from core.role r join core.person p on p.id = r.person_id where r.role = 'teacher' and p.left_on is null) as teachers,
                                count(*) filter (where d.kind in ('classroom', 'box')) as rooms, count(*) filter (where d.kind in ('classroom', 'box') and d.last_seen > now() - interval '1 day' and not d.blocked) as rooms_here,
                                (select count(*) from core.session) as sessions, (select count(*) from core.person where kind <> 'staff') as people from core.device d""").fetchone()
        admins = c.execute("""select p.id, p.shown_name as name, coalesce(p.email, p.uid) as login, s.password_at is not null as in_already,
                                     case when s.password_at is null and s.start_until > now() then s.start_until end as until
                              from core.person p join core.role r on r.person_id = p.id and r.role = 'school_admin' left join people.secret s on s.person_id = p.id
                              where p.left_on is null order by p.since, p.shown_name""").fetchall()
    unused = not (n.pop("sessions") or n.pop("people") or n["classes"] or any(a["in_already"] for a in admins))
    state = "open" if not row["stops_at"] else "stopped" if row["stops_at"] <= row["now"] else "stopping"
    return School(**{k: row[k] for k in ("id", "uid", "name", "country", "city", "language", "time_zone", "stops_at")}, languages=row["languages"] or [row["language"]],
                  state=state, admins=admins, unused=unused, **n)


# A school that left (module 14, leaving.py) keeps its row, for the log and the invoices. It is no school of ours any more.
ROWS = """select s.id, s.uid, s.name, s.country, s.language, s.time_zone, coalesce(u.city, '') as city, u.languages, u.stops_at, now() as now
          from core.school s left join um.school u on u.school_id = s.id where s.state <> 'closed' and (%s::uuid is null or s.id = %s) order by s.name"""


@router.get("/schools")
def schools(me: Person = Depends(admin)) -> list[School]:
    with db.platform() as c:
        rows = c.execute(ROWS, (None, None)).fetchall()
    return [_one(r) for r in rows]


def _again(id: str) -> School:
    with db.platform() as c:
        return _one(c.execute(ROWS, (id, id)).fetchone())


@router.post("/schools", status_code=201)
def add(new: NewSchool, me: Person = Depends(admin)) -> Made:
    """A school with its first School Admin. The invitation (a start code) comes from /people/schools/{id}/admins/{person}/start, the licence from /licences/licences."""
    with db.platform() as c:
        if c.execute("select 1 from core.school where lower(name) = lower(%s)", (new.name,)).fetchone():
            raise Refused(409, "There is a school with this name already.", "Add the city to the name.", code="school_exists")
        id = str(c.execute("insert into core.school (name, country, language, time_zone) values (%s, %s, %s, %s) returning id",
                           (new.name, new.country, new.languages[0], _zone(c, new.time_zone))).fetchone()["id"])
        _own(c, id, city=new.city, languages=list(dict.fromkeys(new.languages)))
        events.audit(c, me, "um.school_added", id, school=new.name)
    given, _, family = new.admin.partition(" ")
    with db.school_by_id(id) as c:
        person = c.execute("insert into core.person (school_id, kind, given_name, family_name, shown_name, language, email) values (%s, 'staff', %s, %s, %s, %s, %s) returning id",
                           (id, given, family, new.admin, new.languages[0], new.email)).fetchone()["id"]
        c.execute("insert into core.role (school_id, person_id, role, position) values (%s, %s, 'school_admin', 'office')", (id, person))
        events.audit(c, replace(me, school_id=id), "um.first_admin", str(person), by="uavatar")
    return Made(id=id, admin=person)


@router.patch("/schools/{id}")
def change(id: UUID, new: Change, me: Person = Depends(admin)) -> School:
    with db.platform() as c:
        school = our_school(c, id)
        if c.execute("select 1 from core.school where lower(name) = lower(%s) and id <> %s", (new.name, school["id"])).fetchone():
            raise Refused(409, "There is a school with this name already.", "Add the city to the name.", code="school_exists")
        language = school["language"] if school["language"] in new.languages else new.languages[0]
        c.execute("update core.school set name = %s, time_zone = %s, language = %s where id = %s", (new.name, _zone(c, new.time_zone), language, school["id"]))
        _own(c, school["id"], city=new.city, languages=list(dict.fromkeys(new.languages)))
        events.audit(c, me, "um.school_changed", school["id"], school=new.name)
    return _again(school["id"])


@router.post("/schools/{id}/stop")
def stop(id: UUID, how: Stop, me: Person = Depends(admin)) -> School:
    """From then on nobody of the school gets in; everything it has stays as it is."""
    with db.platform() as c:
        school = our_school(c, id)
    with db.school_by_id(school["id"]) as c:  # the end of its last lesson of today, by its own clock
        last = c.execute("""select max((t.day + t.starts + make_interval(mins => t.minutes)) at time zone %(zone)s) as ends from (select (now() at time zone %(zone)s)::date as day) l,
                            lateral masters.planned(l.day, l.day) t where t.happens""", {"zone": school["time_zone"]}).fetchone()["ends"]
    with db.platform() as c:
        now = c.execute("select now() as now").fetchone()["now"]
        _own(c, school["id"], stops_at=max(last, now) if how.when == "after" and last else now)
        events.audit(c, me, "um.school_stopped", school["id"], school=school["name"], when=how.when)
    gate.forget(school["id"])
    return _again(school["id"])


@router.post("/schools/{id}/go-on")
def go_on(id: UUID, me: Person = Depends(admin)) -> School:
    with db.platform() as c:
        school = our_school(c, id)
        _own(c, school["id"], stops_at=None)
        events.audit(c, me, "um.school_goes_on", school["id"], school=school["name"])
    gate.forget(school["id"])
    return _again(school["id"])


@router.delete("/schools/{id}", status_code=204)
def delete(id: UUID, me: Person = Depends(admin)) -> None:
    """Only a school that nobody has used yet. What holds data of people cannot be deleted by one press here."""
    with db.platform() as c:
        school = our_school(c, id)
        if c.execute("select 1 from licences.invoice where school_id = %s limit 1", (school["id"],)).fetchone() or not c.execute("select um.remove_unused(%s) as gone", (school["id"],)).fetchone()["gone"]:
            raise Refused(409, "This school has been used. It cannot be deleted here.", "Suspend it: nobody gets in, and nothing is lost.", code="school_used")
        events.audit(c, me, "um.school_deleted", school["id"], school=school["name"])


# ---- a look at more than totals

ASKED = "select id, what, why, hours, asked_at, answer, answered_at from um.asked"


@router.get("/schools/{id}/asks")
def asks(id: UUID, me: Person = Depends(admin)) -> list[Asked]:
    with db.platform() as c:
        return c.execute(f"{ASKED} where school_id = %s order by asked_at desc limit 20", (our_school(c, id)["id"],)).fetchall()


@router.post("/schools/{id}/asks", status_code=201)
def ask_school(id: UUID, new: Asking, me: Person = Depends(admin)) -> Asked:
    with db.platform() as c:
        school = our_school(c, id)
        if c.execute("select 1 from um.asked where school_id = %s and answer is null", (school["id"],)).fetchone():
            raise Refused(409, "The school has not answered your last question yet.", "Take it back first.", code="asked_already")
        row = c.execute("insert into um.asked (school_id, what, why, hours, asked_by) values (%s, %s, %s, %s, %s) returning id", (school["id"], sorted(set(new.what)), new.why, new.hours, me.id)).fetchone()
        events.audit(c, me, "um.access_asked", school["id"], school=school["name"], looks=sorted(set(new.what)), hours=new.hours)
        return c.execute(f"{ASKED} where id = %s", (row["id"],)).fetchone()


@router.delete("/asks/{id}", status_code=204)
def take_back(id: UUID, me: Person = Depends(admin)) -> None:
    with db.platform() as c:
        row = c.execute("delete from um.asked where id = %s and answer is null returning school_id", (str(id),)).fetchone()
        if not row:
            raise Refused(404, "This question is not open any more.", code="no_ask")
        events.audit(c, me, "um.access_taken_back", str(row["school_id"]))


@router.get("/questions")
def questions(me: Person = need("school_admin")) -> list[Asked]:
    """What UAvatar has asked this school."""
    with db.school(me) as c:
        return c.execute(f"{ASKED} order by asked_at desc limit 20").fetchall()


@router.post("/questions/{id}")
def answer(id: UUID, said: Answer, me: Person = need("school_admin")) -> Asked:
    """The school says yes or no, once. A yes opens what was asked for, for the hours that were asked for (module 14, closer.py), and every look stands in the log of the school."""
    with db.school(me) as c:
        if not c.execute("update um.asked set answer = %s, answered_by = %s, answered_at = clock_timestamp() where id = %s and answer is null returning id", (said.yes, me.id, str(id))).fetchone():
            raise Refused(404, "This question is not open any more.", code="no_ask")
        events.audit(c, me, "um.access_answered", str(id), yes=said.yes)
        return c.execute(f"{ASKED} where id = %s", (str(id),)).fetchone()
