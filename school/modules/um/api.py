"""UMaster (module um): what the pages of UAvatar's own people need beyond the calls of the other modules.

The schools (schools.py), the people of UAvatar and who sees which page (staff.py), who gets in at all (gate.py), the models (engines.py); here what runs today,
the languages and the AI. UMaster sees totals of a school, never a student's name, mark or answer: a count of fewer than ten students is not shown.
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints

from school import db, events, offers
from school.languages import CODES as THERE
from school.people import Person
from school.problems import Refused

from . import duties, engines, help, schools, staff
from .forms import Email, In, Short, admin

router = APIRouter()
router.include_router(schools.router)
router.include_router(staff.router)
router.include_router(duties.router)
router.include_router(help.router)
FEWEST = 10  # students: a total of fewer would tell about single children


class Running(BaseModel):
    school_id: UUID
    school: str
    class_name: str
    subject: str
    topic: str
    since: datetime
    paused: bool


class Learnt(BaseModel):
    school_id: UUID
    school: str
    lessons: int  # held in the last three weeks
    right: int | None  # per cent of the marked answers; None: too few students answered


class Today(BaseModel):
    running: list[Running]
    learnt: list[Learnt]


@router.get("/today")
def today(me: Person = Depends(admin)) -> Today:
    """The lessons that run now, and how the schools learn: one number for each school."""
    running, learnt = [], []
    right = offers.ask("learning.right_sql", "e", stand_in="(case e.data->>'right' when 'true' then true when 'false' then false end)")
    with db.platform() as c:
        all_schools = c.execute("select id, name from core.school where state <> 'closed' order by name").fetchall()
    for s in all_schools:
        with db.school_by_id(s["id"]) as c:
            running += [Running(school_id=s["id"], school=s["name"], **r) for r in c.execute("""
                select k.name as class_name, j.name as subject, coalesce(l.title, '') as topic, x.started_at as since, x.state = 'paused' as paused
                from core.session x join core.class k on k.id = x.class_id join core.subject j on j.id = x.subject_id left join core.lesson l on l.id = x.lesson_id
                where x.state in ('running', 'paused', 'taken_over') and x.started_at > now() - interval '4 hours' order by x.started_at""").fetchall()]
            n = c.execute(f"""select count(*) filter (where {right}) as good, count(*) filter (where {right} is not null) as marked, count(distinct e.person_id) as students,
                                     (select count(*) from core.session where state = 'ended' and started_at > now() - interval '21 days') as lessons
                              from core.event e where e.kind = 'answer.given' and e.at > now() - interval '21 days'""").fetchone()
        learnt.append(Learnt(school_id=s["id"], school=s["name"], lessons=n["lessons"], right=round(100 * n["good"] / n["marked"]) if n["marked"] and n["students"] >= FEWEST else None))
    return Today(running=running, learnt=learnt)


# ---- languages

class Use(BaseModel):
    code: str
    schools: list[str]
    lessons: int  # approved


class Coming(BaseModel):
    code: str
    name: str
    reader: str
    reader_email: str
    asked_at: datetime


class Languages(BaseModel):
    use: list[Use]
    coming: list[Coming]


class NewLanguage(In):
    code: Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}$")]
    name: Short
    reader: Short
    reader_email: Email




@router.get("/languages")
def languages(me: Person = Depends(admin)) -> Languages:
    """Which schools teach in a language and how many lessons are ready in it; and the languages that were begun."""
    use = {code: Use(code=code, schools=[], lessons=0) for code in THERE}
    with db.platform() as c:
        rows = c.execute("select s.id, s.name, s.language, u.languages from core.school s left join um.school u on u.school_id = s.id where s.state <> 'closed' order by s.name").fetchall()
        coming = c.execute("select code, name, reader, reader_email, asked_at from um.language order by name").fetchall()
    for s in rows:
        for code in s["languages"] or [s["language"]]:
            if code in use:
                use[code].schools.append(s["name"])
        with db.school_by_id(s["id"]) as c:
            for code, n in offers.ask("languages.given", c, stand_in={}).items():
                if code in use:
                    use[code].lessons += n
    return Languages(use=list(use.values()), coming=coming)


@router.post("/languages", status_code=201)
def begin_language(new: NewLanguage, me: Person = Depends(admin)) -> Coming:
    """Notes that a language shall come and who reads it at the end. The work itself, the texts, is done in the code."""
    with db.platform() as c:
        try:
            if new.code in THERE:
                raise psycopg.errors.UniqueViolation
            row = c.execute("insert into um.language (code, name, reader, reader_email) values (%s, %s, %s, %s) returning *", (new.code, new.name, new.reader, new.reader_email)).fetchone()
        except psycopg.errors.UniqueViolation:
            raise Refused(409, "This language is there already.", code="language_there") from None
        events.audit(c, me, "um.language_begun", new.code, name=new.name)
        return Coming(**row)


@router.delete("/languages/{code}", status_code=204)
def leave_language(code: str, me: Person = Depends(admin)) -> None:
    with db.platform() as c:
        if not c.execute("delete from um.language where code = %s returning code", (code.replace("\x00", ""),)).fetchone():
            raise Refused(404, "This language was not begun.", code="no_language")
        events.audit(c, me, "um.language_left", code)


# ---- AI

@router.get("/ai")
def ai(me: Person = Depends(admin)) -> list[engines.Engine]:
    return engines.engines()
