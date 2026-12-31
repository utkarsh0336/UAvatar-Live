"""Student: the pages /st ask the other modules for nearly everything. Here is only what none of them has: the lessons that a student can read again."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from school import db, rights
from school.people import Person, need

router = APIRouter()


class Line(BaseModel):
    say: str
    write: str
    """What stood on the board with this sentence, "" for a sentence without writing."""


class Thing(BaseModel):
    id: UUID
    title: str
    subject: str
    language: str
    direction: str
    teacher: str
    """The person who gave the class, not the AI teacher."""
    day: date
    steps: list[Line]


@router.get("/things")
def things(me: Person = need("student")) -> list[Thing]:
    """The lessons that a class of this student has had with the AI teacher, each once, the newest first, in writing. A lesson that is not approved any more is not
    shown again. A class that is too young for the AI teacher has none."""
    with db.school(me) as c:
        mine = [k for k in rights.classes(c, me) if rights.students_may_use(c, k)]
        rows = c.execute("""select * from (select distinct on (l.id) l.id, l.title, l.language, l.body, j.name as subject, coalesce(p.shown_name, '') as teacher,
                                                  (x.started_at at time zone o.time_zone)::date as day
                                           from core.session x join core.lesson l on l.id = x.lesson_id join core.subject j on j.id = l.subject_id join core.school o on o.id = x.school_id
                                           left join core.person p on p.id = x.teacher_id
                                           where x.state = 'ended' and x.started_at is not null and l.state = 'approved' and x.class_id = any(%s::uuid[]) order by l.id, x.started_at desc) t
                            order by day desc, title limit 200""", (mine,)).fetchall()
    return [Thing(**{k: v for k, v in r.items() if k != "body"}, direction=r["body"].get("direction", "ltr"), steps=[
        Line(say=say, write=" ".join(" ".join(p.get("write") or "" for p in s.get("parts") or []).split()))
        for s in r["body"].get("steps", []) if (say := s.get("say") or " ".join(p.get("say", "") for p in s.get("parts") or []))]) for r in rows]
