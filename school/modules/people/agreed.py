"""The yes of the parents (task 3.5, PDF 9.3): written down by the office from the signed paper, and read at each use, so that taking it back works at once.

    GET /people/agreed            who said yes, who has not answered yet, and who took it back
    PUT /people/agreed/{student}  what the parents of this student say yes to now; without a word in the list: to nothing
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
Function = Literal["voice", "camera", "history", "photo", "outside"]
ALL: tuple[str, ...] = ("voice", "camera", "history", "photo", "outside")


def agreed(c: psycopg.Connection, person_id: object, function: str) -> bool:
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


@router.get("/agreed")
def answers(me: Person = need("school_admin")) -> Answers:
    with db.school(me) as c:
        rows = c.execute("""select p.id, trim(p.given_name || ' ' || p.family_name) as name,
                                   coalesce((select string_agg(k.name, ', ' order by k.grade, k.name) from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id), '') as class_name,
                                   a.id is not null as answered, a.yes, a.back_at
                            from core.person p left join people.agreed a on a.person_id = p.id
                            where p.kind = 'student' and p.left_on is null order by a.back_at desc nulls last, class_name, name""").fetchall()
    child = lambda r: Child(id=r["id"], name=r["name"], class_name=r["class_name"], stopped=[f for f in ALL if r["answered"] and f not in r["yes"]], back_at=r["back_at"])
    back = [r for r in rows if r["back_at"]]
    return Answers(yes=sum(1 for r in rows if r["answered"] and not r["back_at"]), open=[child(r) for r in rows if not r["answered"]], back=[child(r) for r in back])


class Said(BaseModel):
    yes: list[Function] = Field(max_length=5)


@router.put("/agreed/{student}", status_code=204)
def write_down(student: UUID, said: Said, me: Person = need("school_admin")) -> None:
    with db.school(me) as c:
        who = c.execute("select id, uid from core.person where id = %s and kind = 'student' and left_on is null", (student,)).fetchone()
        if not who:
            raise Refused(404, "There is no such student.", code="no_student")
        yes = [f for f in ALL if f in said.yes]
        c.execute("""insert into people.agreed (school_id, person_id, yes, back_at, by_name) values (%(school)s, %(who)s, %(yes)s, case when %(all)s then null else now() end, %(me)s)
                     on conflict (school_id, person_id) do update set yes = excluded.yes, said_at = clock_timestamp(), back_at = excluded.back_at, by_name = excluded.by_name""",
                  {"school": me.school_id, "who": who["id"], "yes": yes, "all": len(yes) == len(ALL), "me": me.name})
        if len(yes) == len(ALL):
            events.audit(c, me, "people.agreed", who["uid"])
        else:
            events.audit(c, me, "people.agreed_back", who["uid"], kind=[f for f in ALL if f not in yes])
