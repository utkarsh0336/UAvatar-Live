"""The yes of the parents (task 3.5, PDF 9.3): written down by the office from the signed paper, and read at each use, so that taking it back works at once.

    GET /people/agreed            who said yes, who has not answered yet, and who took it back
    PUT /people/agreed/{student}  what the parents of this student say yes to now; without a word in the list: to nothing
    PATCH /people/agreed/{student}  one thing more, from a paper of its own, or one thing less; the other answers stay as they are
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field

from school import db, events
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

router = APIRouter()
# Only what the platform really does, each read where it is done (tests/test_agreed.py looks for that place): nobody is asked for a yes to something that does not exist.
# A photo of homework stood here until 1 January 2027. No part of the platform takes one; whoever builds it puts "photo" back, here and on the parents' form, and asks for it there.
Function = Literal["voice", "camera", "history", "outside", "attention"]
ALL: tuple[str, ...] = ("voice", "camera", "history", "outside")  # every parent is asked for these. Who says yes to all four has said yes to everything
# A yes of its own: whether the student looks at the lesson. Who does not give it has refused nothing, and it is never taken along with the others.
APART: tuple[str, ...] = ("attention",)


def possible(c: psycopg.Connection) -> bool:
    """Whether this school may ask for "attention" at all: not in the EU and the EEA (the list stands in the migration, and the database refuses it too)."""
    row = c.execute("select people.attention_possible(country) as yes from core.school where id = core.this_school()").fetchone()
    return bool(row and row["yes"])


def agreed(c: psycopg.Connection, person_id: object, function: str) -> bool:
    if function in APART and not possible(c):
        return False
    row = c.execute("select %s = any(yes) as yes from people.agreed where person_id = %s", (function, str(person_id))).fetchone()
    if row:
        return row["yes"]
    # A practice school that has not written down a single answer has not begun with this: there everybody counts as a yes. On a server nobody does.
    return practice() and not c.execute("select 1 from people.agreed limit 1").fetchone()


class Child(BaseModel):
    id: UUID
    name: str
    class_name: str
    stopped: list[str] = []  # what does not work for this student any more
    back_at: datetime | None = None


class Answers(BaseModel):
    yes: int
    open: list[Child]
    back: list[Child]
    attention: list[UUID] | None = None  # whose parents said yes to "looks at the lesson"; None: this school cannot ask for it


@router.get("/agreed")
def answers(me: Person = need("school_admin")) -> Answers:
    with db.school(me) as c:
        ask_it = possible(c)
        rows = c.execute("""select p.id, trim(p.given_name || ' ' || p.family_name) as name,
                                   coalesce((select string_agg(k.name, ', ' order by k.grade, k.name) from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id), '') as class_name,
                                   a.id is not null as answered, a.yes, a.back_at
                            from core.person p left join people.agreed a on a.person_id = p.id
                            where p.kind = 'student' and p.left_on is null order by a.back_at desc nulls last, class_name, name""").fetchall()
    child = lambda r: Child(id=r["id"], name=r["name"], class_name=r["class_name"], stopped=[f for f in ALL if r["answered"] and f not in r["yes"]], back_at=r["back_at"])
    back = [r for r in rows if r["back_at"]]
    return Answers(yes=sum(1 for r in rows if r["answered"] and not r["back_at"]), open=[child(r) for r in rows if not r["answered"]], back=[child(r) for r in back],
                   attention=[r["id"] for r in rows if r["answered"] and "attention" in r["yes"]] if ask_it else None)


class Said(BaseModel):
    yes: list[Function] = Field(max_length=len(ALL + APART))


class Change(BaseModel):
    add: list[Literal["attention"]] = Field(default=[], max_length=1)  # the others stand on the first letter, which is written down as a whole
    stop: list[Function] = Field(default=[], max_length=len(ALL + APART))


def _student(c: psycopg.Connection, student: UUID) -> dict:
    who = c.execute("select id, uid from core.person where id = %s and kind = 'student' and left_on is null", (student,)).fetchone()
    if not who:
        raise Refused(404, "There is no such student.", code="no_student")
    return who


def _keep(c: psycopg.Connection, me: Person, who: dict, yes: list[str]) -> None:
    if "attention" in yes and not possible(c):
        raise Refused(409, "Your school is in the EU or the EEA. The rules there for AI that watches students are strict, so nobody is asked for this.", code="attention_not_here")
    c.execute("""insert into people.agreed (school_id, person_id, yes, back_at, by_name) values (%(school)s, %(who)s, %(yes)s, case when %(all)s then null else now() end, %(me)s)
                 on conflict (school_id, person_id) do update set yes = excluded.yes, said_at = clock_timestamp(), back_at = excluded.back_at, by_name = excluded.by_name""",
              {"school": me.school_id, "who": who["id"], "yes": yes, "all": set(ALL) <= set(yes), "me": me.name})


@router.put("/agreed/{student}", status_code=204)
def write_down(student: UUID, said: Said, me: Person = need("school_admin")) -> None:
    with db.school(me) as c:
        who = _student(c, student)
        before = c.execute("select yes from people.agreed where person_id = %s for update", (student,)).fetchone() or {"yes": []}
        yes = [f for f in ALL + APART if f in said.yes]
        _keep(c, me, who, yes)
        if missing := [f for f in ALL if f not in yes]:
            events.audit(c, me, "people.agreed_back", who["uid"], kind=missing + [f for f in APART if f in before["yes"] and f not in yes])
        else:
            events.audit(c, me, "people.agreed", who["uid"], kind=yes)


@router.patch("/agreed/{student}", status_code=204)
def change(student: UUID, new: Change, me: Person = need("school_admin")) -> None:
    with db.school(me) as c:
        who = _student(c, student)
        now = c.execute("select yes from people.agreed where person_id = %s for update", (student,)).fetchone()
        if not now:
            raise Refused(409, "Nobody has written down an answer of these parents yet.", "First write down the letter of the school.", code="no_letter")
        stop, add = [f for f in now["yes"] if f in new.stop], [f for f in new.add if f not in now["yes"] and f not in new.stop]
        if not stop and not add:
            return
        _keep(c, me, who, [f for f in ALL + APART if f in now["yes"] and f not in stop or f in add])
        if stop:
            events.audit(c, me, "people.agreed_back", who["uid"], kind=stop)
        if add:
            events.audit(c, me, "people.agreed", who["uid"], kind=add)
