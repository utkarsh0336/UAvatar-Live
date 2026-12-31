"""How the AI teacher teaches in this school: the office chooses for all grades or for one grade which avatar comes to a class, and how much he explains when somebody asks.

    GET /classroom/manner   the grades of the school, its avatars and what is chosen
    PUT /classroom/manner   for one grade, or without a grade for all: then the choices of single grades go

It counts from the next lesson that is planned (the avatar) and from the next question (how much he explains). A teacher can still take another avatar for a lesson.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field

from school import db, events
from school.people import Person, need
from school.problems import Refused

router = APIRouter()
Explains = Literal["short", "steps", "depth"]
LEVEL = {"short": 0.3, "steps": 0.5, "depth": 0.8}  # what knowledge.answer is asked for: two, three or four sentences


class Avatar(BaseModel):
    id: UUID
    name: str
    languages: list[str]


class Choice(BaseModel):
    grade: int | None = Field(default=None, ge=1, le=13)
    avatar_id: UUID | None = None
    explains: Explains = "steps"


class Manner(BaseModel):
    grades: list[int]
    avatars: list[Avatar]
    chosen: list[Choice]


def of(c: psycopg.Connection, class_id: object) -> dict:
    """What counts for this class: the choice for its grade, else that for all, else nothing."""
    return c.execute("""select m.avatar_id, m.explains from classroom.manner m join core.class k on k.id = %s where m.grade is null or m.grade = k.grade
                        order by m.grade nulls last limit 1""", (str(class_id),)).fetchone() or {"avatar_id": None, "explains": "steps"}


@router.get("/manner")
def manner(me: Person = need("school_admin")) -> Manner:
    with db.school(me) as c:
        return Manner(grades=[r["grade"] for r in c.execute("select distinct grade from core.class where grade is not null order by grade").fetchall()],
                      avatars=c.execute("select id, name, languages from core.avatar where active order by name").fetchall(),
                      chosen=c.execute("select grade, avatar_id, explains from classroom.manner order by grade nulls first").fetchall())


@router.put("/manner")
def choose(new: Choice, me: Person = need("school_admin")) -> Manner:
    with db.school(me) as c:
        if new.avatar_id and not c.execute("select 1 from core.avatar where id = %s and active", (new.avatar_id,)).fetchone():
            raise Refused(404, "There is no such avatar.", code="no_avatar")
        if new.grade is None:
            c.execute("delete from classroom.manner")
        c.execute("""insert into classroom.manner (school_id, grade, avatar_id, explains) values (%s, %s, %s, %s)
                     on conflict (school_id, grade) do update set avatar_id = excluded.avatar_id, explains = excluded.explains""", (me.school_id, new.grade, new.avatar_id, new.explains))
        events.audit(c, me, "session.manner_changed", "", kind=new.explains, **({"number": new.grade} if new.grade else {}))
    return manner(me)
