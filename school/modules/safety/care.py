"""What the AI may do in a school, what parents ask for, and incidents (PDF 9.3, 9.5; task 3.5).

    GET  /safety/may                      what this school lets the AI do
    PUT  /safety/may/{what}               on or off; it counts at once
    GET  /safety/requests                 a school: what its parents asked for; UAvatar: the same of all schools, without a name
    POST /safety/requests                 the office writes one down: a copy of everything, a correction, or to delete it all
    GET  /safety/requests/{id}/file       everything about this student, as one page that can be printed or saved
    POST /safety/requests/{id}/{answer}   done (a copy or a correction), yes (to a deletion: the first of two people), no
    POST /safety/requests/{id}/erase      UAvatar, the second person: now everything about the student is deleted
    GET  /safety/incidents                what went wrong, for UAvatar; POST writes one down; POST /{id}/step says how far it is

Nobody deletes a person alone: the office of the school says yes, and UAvatar says yes. UAvatar never sees who it is.
"""
from __future__ import annotations

import html
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from school import db, events
from school.languages import direction
from school.offers import ask, there
from school.people import Person, need
from school.problems import Refused
from school.settings import MODULES

from . import words

router = APIRouter()
What = Literal["teach", "listen", "marks", "parents"]
WHATS: tuple[str, ...] = ("teach", "listen", "marks", "parents")
ANSWER_IN = timedelta(days=30)


def may(c: psycopg.Connection, what: str) -> bool:
    row = c.execute("select is_on from safety.may where what = %s", (what,)).fetchone()
    return row["is_on"] if row else True


def uavatar(me: Person = need("platform_admin")) -> Person:
    from .api import reader  # it knows about the second factor
    return reader(me)


uavatar.roles = frozenset({"platform_admin"})  # the attack test reads it


def our_school(id: object) -> str:
    """The id of a school that exists, from our own list: only then may db.school_by_id use it."""
    with db.platform() as c:
        row = c.execute("select id from core.school where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such school.", code="no_school")
    return str(row["id"])


# ---- what the AI may do

class May(BaseModel):
    on: dict[str, bool]
    by_name: str = ""  # who changed it last
    at: datetime | None = None


class Switched(BaseModel):
    on: bool


@router.get("/may")
def all_may(me: Person = need("school_admin")) -> May:
    with db.school(me) as c:
        rows = c.execute("select what, is_on, by_name, at from safety.may order by at desc").fetchall()
    return May(on={w: next((r["is_on"] for r in rows if r["what"] == w), True) for w in WHATS}, by_name=rows[0]["by_name"] if rows else "", at=rows[0]["at"] if rows else None)


@router.put("/may/{what}")
def switch(what: What, to: Switched, me: Person = need("school_admin")) -> May:
    with db.school(me) as c:
        if may(c, what) != to.on:
            c.execute("""insert into safety.may (school_id, what, is_on, by_name) values (%s, %s, %s, %s)
                         on conflict (school_id, what) do update set is_on = excluded.is_on, by_name = excluded.by_name, at = clock_timestamp()""", (me.school_id, what, to.on, me.name))
            events.audit(c, me, "safety.may_changed", what, on=to.on)
    return all_may(me)


# ---- what parents ask for

class Request(BaseModel):
    id: UUID
    school_id: UUID
    school: str
    who: str  # the student, for the office of the school; "" for UAvatar, and when the student is deleted
    class_name: str
    kind: Literal["copy", "correct", "delete"]
    state: Literal["open", "agreed", "done", "refused"]
    asked_on: date
    until: date
    agreed_by: str
    closed_at: datetime | None


class NewRequest(BaseModel):
    student_id: UUID
    kind: Literal["copy", "correct", "delete"]


READ = """select r.id, r.school_id, (select name from core.school) as school, coalesce(trim(p.given_name || ' ' || p.family_name), '') as who, r.kind, r.state, r.asked_on, r.agreed_by, r.closed_at,
                 coalesce((select string_agg(k.name, ', ' order by k.grade, k.name) from core.class_student s join core.class k on k.id = s.class_id where s.person_id = r.person_id), '') as class_name
          from safety.request r left join core.person p on p.id = r.person_id"""


def _rows(c: psycopg.Connection, named: bool) -> list[Request]:
    rows = c.execute(f"{READ} order by r.state in ('open', 'agreed') desc, coalesce(r.closed_at, r.asked_on) desc limit 200").fetchall()
    return [Request(**(r | ({} if named else {"who": "", "class_name": ""})), until=r["asked_on"] + ANSWER_IN) for r in rows]


@router.get("/requests")
def requests(me: Person = need("school_admin", "platform_admin")) -> list[Request]:
    if me.is_a("school_admin") and me.school_id:
        with db.school(me) as c:
            return _rows(c, named=True)
    uavatar(me)
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active' order by name").fetchall()]
    found: list[Request] = []
    for id in schools:
        with db.school_by_id(id) as c:
            found += _rows(c, named=False)
    waits = lambda r: r.state in ("open", "agreed")
    return sorted((r for r in found if waits(r)), key=lambda r: (r.state != "agreed", r.until)) + sorted((r for r in found if not waits(r)), key=lambda r: r.closed_at, reverse=True)


@router.post("/requests", status_code=201)
def write_down(new: NewRequest, me: Person = need("school_admin")) -> list[Request]:
    with db.school(me) as c:
        who = c.execute("select id, uid from core.person where id = %s and kind = 'student'", (new.student_id,)).fetchone()
        if not who:
            raise Refused(404, "There is no such student.", code="no_student")
        if c.execute("select 1 from safety.request where person_id = %s and kind = %s and state in ('open', 'agreed')", (who["id"], new.kind)).fetchone():
            raise Refused(409, "This request is written down already.", code="request_there")
        c.execute("insert into safety.request (school_id, person_id, uid, kind, by_name) values (%s, %s, %s, %s, %s)", (me.school_id, who["id"], who["uid"], new.kind, me.name))
        events.audit(c, me, "safety.request_made", who["uid"], kind=new.kind)
        return _rows(c, named=True)


def _one(c: psycopg.Connection, id: UUID) -> dict:
    row = c.execute("select id, person_id, uid, kind, state from safety.request where id = %s for update", (id,)).fetchone()
    if not row:
        raise Refused(404, "There is no such request.", code="no_request")
    if row["state"] in ("done", "refused"):
        raise Refused(409, "This request has been answered already.", code="request_closed")
    return row


@router.get("/requests/{id}/file", response_class=Response, responses={200: {"content": {"application/octet-stream": {}}}})
def file(id: UUID, language: words.Language = "en", me: Person = need("school_admin")) -> Response:
    """Everything that every part of the platform holds about this student (each says it itself: export_person), for the parents to read, print and keep."""
    with db.school(me) as c:
        r = c.execute("select person_id, uid from safety.request where id = %s and kind = 'copy' and person_id is not null", (id,)).fetchone()
        if not r:
            raise Refused(404, "There is no such request.", code="no_request")
        found = everything(c, r["person_id"])
        events.audit(c, me, "safety.copy_made", r["uid"])
        school = c.execute("select name from core.school").fetchone()["name"]
    name = html.escape(f"{found['person']['given_name']} {found['person']['family_name']}".strip())
    parts = "".join(f"<h2>{html.escape(words.part(language, k))}</h2>{_shown(v)}" for k, v in found.items() if v and k != "person")
    page = f"""<!doctype html><html lang="{language}" dir="{direction(language)}"><meta charset="utf-8"><title>{name}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem}}table{{border-collapse:collapse;margin:.3rem 0 1rem}}td,th{{border:1px solid #ccc;padding:.25rem .6rem;text-align:start;vertical-align:top;font-weight:400}}th{{color:#555}}</style>
<h1 dir="auto">{name}</h1><p dir="auto">{html.escape(school)}, {date.today().isoformat()}</p>{_shown(found["person"])}{parts}</html>"""
    # never as text/html: a page with names and answers in it must not run at the address of the platform, only from the disk
    return Response(page.encode(), media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{r["uid"]}.html"', "X-Content-Type-Options": "nosniff"})


def everything(c: psycopg.Connection, person_id: object) -> dict[str, Any]:
    person = c.execute("""select p.uid, p.given_name, p.family_name, p.shown_name, p.email, p.language, p.since, p.left_on,
                                 (select string_agg(k.name, ', ') from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id) as classes,
                                 (select string_agg(trim(g.given_name || ' ' || g.family_name), ', ') from core.guardian_of o join core.person g on g.id = o.guardian_id where o.student_id = p.id) as parents
                          from core.person p where p.id = %s""", (person_id,)).fetchone()
    out: dict[str, Any] = {"person": person}
    for module in sorted(f.parent.name for f in MODULES.glob("*/offers.py")):
        if there(f"{module}.export_person"):
            out[module] = ask(f"{module}.export_person", c, str(person_id), stand_in={})
    return out


def _shown(v: Any) -> str:
    """Rows inside rows as plain tables: a list of rows with one line for each, everything else as a name and what stands there."""
    if isinstance(v, dict):
        return "<table>" + "".join(f"<tr><th>{html.escape(words.plain(str(k)))}</th><td dir='auto'>{_shown(x)}</td></tr>" for k, x in v.items() if x not in (None, "", [], {})) + "</table>"
    if isinstance(v, list):
        return "".join(_shown(x) if isinstance(x, dict) else f"{html.escape(str(x))}<br>" for x in v)
    return html.escape("" if v is None else str(v))


def take_out(c: psycopg.Connection, person_id: object) -> int:
    """Everything about a person, in the transaction of the caller. Also for a copy that came back with somebody who was deleted since (backup.py)."""
    c.execute("delete from classroom.question where person_id = %s", (person_id,))  # it would stay without a name; what was asked can say who it was
    return c.execute("delete from core.person where id = %s", (person_id,)).rowcount


class Word(BaseModel):
    school_id: UUID
    word: str = Field(max_length=20)


@router.post("/requests/{id}/erase")
def erase(id: UUID, typed: Word, me: Person = Depends(uavatar)) -> list[Request]:
    """The second yes. Everything about the student goes, in one transaction: the sign-in, the classes, the answers, the marks and the questions. The log keeps that it was done, without a name."""
    if typed.word.strip().upper() != "DELETE":
        raise Refused(422, "Write DELETE first.", code="erase_word", field="word")
    school = our_school(typed.school_id)
    with db.school_by_id(school) as c:
        r = _one(c, id)
        if r["kind"] != "delete" or r["state"] != "agreed" or not r["person_id"]:
            raise Refused(409, "The school has not said yes to this.", "Two people have to say yes.", code="not_agreed")
        since = c.execute("select clock_timestamp() as t").fetchone()["t"]
        try:
            with c.transaction():
                take_out(c, r["person_id"])
        except psycopg.errors.IntegrityError as e:
            raise Refused(409, "Something still needs this person, so nothing was deleted.", code="still_needed") from e
        rows = c.execute("select count(*) as n from core.tombstone where at >= %s", (since,)).fetchone()["n"]
        c.execute("update safety.request set state = 'done', closed_by = %s, closed_at = clock_timestamp() where id = %s", (me.name, id))
        events.audit(c, replace(me, school_id=school), "safety.person_erased", r["uid"], number=rows, by="uavatar")
    with db.platform() as c:
        events.audit(c, me, "safety.person_erased", str(id), school=school, number=rows)
    return requests(me)


class Answered(BaseModel):
    school_id: UUID | None = None  # UAvatar says which school


@router.post("/requests/{id}/{answer}")
def answer(id: UUID, answer: Literal["done", "yes", "no"], said: Answered, me: Person = need("school_admin", "platform_admin")) -> list[Request]:
    """The office answers its own requests. UAvatar can only say no to a deletion that waits for the second yes."""
    ours = me.is_a("school_admin") and bool(me.school_id)
    school = me.school_id if ours else our_school(said.school_id) if uavatar(me) and said.school_id else ""
    if not school or (not ours and answer != "no"):
        raise Refused(403, "You do not have the right for this.", code="no_right")
    with db.school(me) if ours else db.school_by_id(school) as c:
        r = _one(c, id)
        if not ours and r["state"] != "agreed":
            raise Refused(403, "You do not have the right for this.", code="no_right")
        if (answer == "yes" and (r["kind"] != "delete" or r["state"] != "open")) or (answer == "done" and r["kind"] == "delete"):
            raise Refused(409, "This answer does not fit this request.", code="request_answer")
        if answer == "yes":
            c.execute("update safety.request set state = 'agreed', agreed_by = %s, agreed_at = clock_timestamp() where id = %s", (me.name, id))
        else:
            c.execute("update safety.request set state = %s, closed_by = %s, closed_at = clock_timestamp() where id = %s", ("done" if answer == "done" else "refused", me.name, id))
        events.audit(c, replace(me, school_id=school), {"yes": "safety.request_agreed", "done": "safety.request_done", "no": "safety.request_refused"}[answer], r["uid"], kind=r["kind"])
    return requests(me)


# ---- incidents

class Incident(BaseModel):
    id: UUID
    kind: Literal["seen", "lost", "account", "other"]
    school_id: UUID | None
    school: str  # "": all schools
    words: str
    found_at: datetime
    by_name: str
    stopped_at: datetime | None
    told_at: datetime | None
    closed_at: datetime | None
    lesson: str


class NewIncident(BaseModel):
    kind: Literal["seen", "lost", "account", "other"]
    school_id: UUID | None = None
    words: str = Field(min_length=1, max_length=600, pattern=r"\S")


class Step(BaseModel):
    step: Literal["stopped", "told", "closed"]
    lesson: str = Field("", max_length=600)


@router.get("/incidents")
def incidents(me: Person = Depends(uavatar)) -> list[Incident]:
    with db.platform() as c:
        return c.execute("""select i.id, i.kind, i.school_id, coalesce(s.name, '') as school, i.words, i.found_at, i.by_name, i.stopped_at, i.told_at, i.closed_at, i.lesson
                            from safety.incident i left join core.school s on s.id = i.school_id order by i.closed_at is not null, i.found_at desc limit 200""").fetchall()


@router.post("/incidents", status_code=201)
def new_incident(new: NewIncident, me: Person = Depends(uavatar)) -> list[Incident]:
    school = our_school(new.school_id) if new.school_id else None
    with db.platform() as c:
        id = c.execute("insert into safety.incident (kind, school_id, words, by_name) values (%s, %s, %s, %s) returning id", (new.kind, school, new.words.strip(), me.name)).fetchone()["id"]
        events.audit(c, me, "safety.incident_written", str(id), kind="something" if new.kind == "other" else new.kind)  # "other" is the name of a plural form in the texts
    return incidents(me)


@router.post("/incidents/{id}/step")
def step(id: UUID, to: Step, me: Person = Depends(uavatar)) -> list[Incident]:
    """One step after the other. It is closed only when it was stopped, the school was told, and it stands there what is done so that it does not happen again."""
    with db.platform() as c:
        row = c.execute("select stopped_at, told_at, closed_at from safety.incident where id = %s for update", (id,)).fetchone()
        if not row:
            raise Refused(404, "There is no such incident.", code="no_incident")
        if row["closed_at"] or (to.step != "closed" and row[f"{to.step}_at"]):
            raise Refused(409, "This step is done already.", code="step_done")
        if to.step == "closed":
            if not row["stopped_at"] or not row["told_at"]:
                raise Refused(409, "First stop it and tell the school.", code="step_order")
            if not to.lesson.strip():
                raise Refused(422, "Write what is done so that it does not happen again.", code="wrong_input", field="lesson")
        c.execute(f"update safety.incident set {to.step}_at = clock_timestamp(), lesson = %s where id = %s", (to.lesson.strip(), id))
        events.audit(c, me, "safety.incident_step", str(id), step=to.step)
    return incidents(me)
