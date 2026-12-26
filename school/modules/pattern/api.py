"""A small complete module to copy from: a teacher writes a notice for a class, and its students read it. It exists only in practice mode.

What every module does like this:
- `need(...)` says who may call at all, `rights` which class or student it may be about, and the database keeps the schools apart.
- One `with db.school(me)` is one transaction. Values go in as parameters, never into the text of the SQL.
- What goes out has a type, so that the pages and /docs know it.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from school import db, events, rights
from school.people import Person, need
from school.problems import Refused

router = APIRouter()


class New(BaseModel):
    class_id: UUID
    text: str = Field(min_length=1, max_length=500)


class Notice(BaseModel):
    id: UUID
    class_name: str
    writer: str
    text: str
    at: datetime
    mine: bool


class Group(BaseModel):
    id: UUID
    name: str


READ = """select n.id, k.name as class_name, p.shown_name as writer, n.text, n.at, n.person_id = %(me)s as mine
          from pattern.notice n join core.class k on k.id = n.class_id join core.person p on p.id = n.person_id"""


@router.get("/classes")
def classes(me: Person = need("teacher")) -> list[Group]:
    with db.school(me) as c:
        return c.execute("select id, name from core.class where id = any(%s::uuid[]) order by name", (list(rights.classes(c, me)),)).fetchall()


@router.get("/notices")
def notices(me: Person = need("teacher", "student")) -> list[Notice]:
    with db.school(me) as c:
        return c.execute(f"{READ} where n.class_id = any(%(classes)s::uuid[]) order by n.at desc limit 100", {"me": me.id, "classes": list(rights.classes(c, me))}).fetchall()


@router.post("/notices", status_code=201)
def write(new: New, me: Person = need("teacher")) -> Notice:
    with db.school(me) as c:
        rights.sees_class(c, me, new.class_id)
        row = c.execute("insert into pattern.notice (school_id, class_id, person_id, text) values (%s, %s, %s, %s) returning id", (me.school_id, new.class_id, me.id, new.text)).fetchone()
        return c.execute(f"{READ} where n.id = %(id)s", {"me": me.id, "id": row["id"]}).fetchone()


@router.delete("/notices/{id}", status_code=204)
def remove(id: UUID, me: Person = need("teacher")) -> None:
    with db.school(me) as c:
        if not c.execute("delete from pattern.notice where id = %s and person_id = %s", (id, me.id)).rowcount:
            raise Refused(404, "There is no such notice.", code="no_notice")
        events.audit(c, me, "notice.deleted", str(id))  # deletions, exports, changes of rights and settings go into the audit log
