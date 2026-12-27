"""The classroom camera (module 10, PDF 6.1, 6.3, 9.2): it counts people and raised hands in the browser of the class's PC. Optional, and off until the school says yes.

What reaches this service is never a picture: the pages count on the spot and send at most the number of raised hands, as a number, while a lesson runs.
Everything here is switches, times and that one number:
- UAvatar's switch for the school (module 12, `licences.allows(..., "camera")`) must allow it; until module 12 is there it is off (stand-in False).
- The office of the school switches it on for its school (`PUT /camera/school`) and off again; off stops every camera of the school at once.
- A teacher switches it on for one running lesson of his class, when every student of the class may be counted (`people.agreed(..., "camera")`).
- A teacher may also try it without a lesson, to see where the camera stands: then nothing at all goes to the service.
There is no face recognition, no name, no "attention", no feeling: nothing is built for it and nothing is prepared.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from school import db, events, rights
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import models

router = APIRouter()

EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
RUNNING = ("running", "paused", "taken_over")
# A raised hand is sent at most this often for one lesson; the page itself sends only when the number goes up.
SECONDS_BETWEEN_HANDS = 2


class Lesson(BaseModel):
    session_id: UUID
    class_name: str
    lesson_title: str
    state: str
    camera_on: bool
    students: int
    without_yes: int  # students of the class who may not be counted: no yes of the school or of the parents


class State(BaseModel):
    uavatar_on: bool  # UAvatar's switch for this school (module 12)
    school_on: bool  # the school's own yes
    models_ready: bool
    may_switch_school: bool  # the office of the school
    changed_at: datetime | None
    trying: bool  # this teacher tries the camera without a lesson right now
    lessons: list[Lesson]


class Switch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool


class LessonCamera(BaseModel):
    session_id: UUID
    class_name: str
    lesson_title: str
    state: str
    on: bool
    started_at: datetime | None
    why_off: Literal["", "not_running", "school_off", "uavatar_off", "stopped"]


class Hands(BaseModel):
    """Only numbers, and nothing else is taken: a call with any other field is refused."""
    model_config = ConfigDict(extra="forbid")
    hands: int = Field(ge=1, le=60)
    people: int = Field(ge=0, le=80)
    sure: float = Field(ge=0, le=0.95)  # never 1: what the camera sees is always uncertain (PDF 6.3)


class ModelInfo(BaseModel):
    name: str
    file: str
    licence: str
    source: str
    card: str
    megabytes: float
    here: bool


class Sheet(BaseModel):
    school: str
    uavatar_on: bool | None
    school_on: bool | None
    keep_days: int
    models: list[ModelInfo]


# --- the switches -------------------------------------------------------------------------------------------------------------------------------------------

def uavatar_on(c, school_id: str) -> bool:
    """UAvatar's switch for this school. Until module 12 is there: off, also in practice."""
    return bool(ask("licences.allows", c, school_id, "camera", stand_in=False))


def school_on(c) -> tuple[bool, datetime | None]:
    row = c.execute("select is_on, at from camera.school_yes").fetchone()
    return (bool(row["is_on"]), row["at"]) if row else (False, None)


def stop_all(c, me: Person, by: str, session_id: object = None) -> int:
    """Ends the running cameras of the school (or of one lesson) and tells the screens of their lessons."""
    rows = c.execute("""update camera.run set stopped_at = clock_timestamp(), stopped_by = %s where stopped_at is null and (%s::uuid is null or session_id = %s)
                        returning session_id""", (by, session_id, session_id)).fetchall()
    for r in rows:
        if r["session_id"]:
            ask("classroom.send", c, str(r["session_id"]), "camera", {"on": False}, to="all", stand_in=None)
    if rows:
        events.audit(c, me, "camera.stopped", str(session_id or ""), by=by, runs=len(rows))
    return len(rows)


def students_without_yes(c, class_id: object) -> tuple[int, int]:
    """(students, how many of them may not be counted). Module 3 knows the yes of the school and, where needed, of the parents."""
    ids = [str(r["person_id"]) for r in c.execute("select person_id from core.class_student where class_id = %s", (str(class_id),)).fetchall()]
    return len(ids), sum(1 for s in ids if not ask("people.agreed", c, s, "camera", stand_in=True))


READ = """select s.id, s.class_id, s.state, k.name as class_name, coalesce(l.title, '') as lesson_title,
                 (select r.started_at from camera.run r where r.session_id = s.id and r.stopped_at is null) as started_at
          from core.session s join core.class k on k.id = s.class_id left join core.lesson l on l.id = s.lesson_id"""


def lesson_of(c, me: Person, session_id: object) -> dict:
    """A lesson that this teacher leads. What he may not see is answered like what does not exist."""
    row = c.execute(f"{READ} where s.id = %s", (str(session_id),)).fetchone()
    if not row or str(row["class_id"]) not in rights.classes(c, me) or not c.execute(
            "select 1 from core.class k where k.id = %(k)s and (k.in_charge = %(me)s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s))",
            {"k": row["class_id"], "me": me.id}).fetchone():
        raise Refused(404, "There is no such lesson.", code="no_session")
    return row


def view(c, me: Person, row: dict) -> LessonCamera:
    """`on` only while everything allows it; a camera of a lesson that ended, or of a school that switched off, is stopped right here."""
    why = ""
    if row["state"] not in RUNNING:
        why = "not_running"
    elif not uavatar_on(c, me.school_id):
        why = "uavatar_off"
    elif not school_on(c)[0]:
        why = "school_off"
    elif row["started_at"] is None:
        why = "stopped"
    if why and row["started_at"] is not None:
        stop_all(c, me, {"not_running": "lesson_end", "uavatar_off": "licence", "school_off": "school"}[why], row["id"])
    return LessonCamera(session_id=row["id"], class_name=row["class_name"], lesson_title=row["lesson_title"], state=row["state"], on=not why,
                        started_at=None if why else row["started_at"], why_off=why)


# --- the calls ----------------------------------------------------------------------------------------------------------------------------------------------

@router.get("/state")
def state(me: Person = need("teacher", "school_admin")) -> State:
    with db.school(me) as c:
        on, at = school_on(c)
        lessons = []
        if me.is_a("teacher"):
            rows = c.execute(f"""{READ} where s.state = any(%(running)s) and (exists (select from core.teaches t where t.class_id = s.class_id and t.person_id = %(me)s)
                                 or k.in_charge = %(me)s) order by s.started_at desc nulls last limit 20""", {"running": list(RUNNING), "me": me.id}).fetchall()
            for r in rows:
                n, missing = students_without_yes(c, r["class_id"])
                lessons.append(Lesson(session_id=r["id"], class_name=r["class_name"], lesson_title=r["lesson_title"], state=r["state"],
                                      camera_on=r["started_at"] is not None, students=n, without_yes=missing))
        trying = bool(c.execute("select 1 from camera.run where person_id = %s and session_id is null and stopped_at is null", (me.id,)).fetchone())
        return State(uavatar_on=uavatar_on(c, me.school_id), school_on=on, models_ready=models.ready(), may_switch_school=me.is_a("school_admin"),
                     changed_at=at, trying=trying, lessons=lessons)


@router.put("/school")
def switch_school(switch: Switch, me: Person = need("school_admin")) -> State:
    """The school's own yes. On only when UAvatar allows the camera for this school; off stops every camera of the school at once."""
    with db.school(me) as c:
        if switch.on and not uavatar_on(c, me.school_id):
            raise Refused(409, "UAvatar has not switched the camera on for your school.", "Ask UAvatar, if your school wants it.", code="uavatar_off")
        c.execute("""insert into camera.school_yes (school_id, is_on, person_id, at) values (%s, %s, %s, now())
                     on conflict (school_id) do update set is_on = excluded.is_on, person_id = excluded.person_id, at = excluded.at""", (me.school_id, switch.on, me.id))
        events.audit(c, me, "camera.school_switched", "", on=switch.on)
        if not switch.on:
            stop_all(c, me, "school")
    return state(me)


def allowed(c, me: Person) -> None:
    if not uavatar_on(c, me.school_id):
        raise Refused(409, "UAvatar has not switched the camera on for your school.", code="uavatar_off")
    if not school_on(c)[0]:
        raise Refused(409, "Your school has not switched the camera on.", "The office of your school can switch it on.", code="school_off")
    if not models.ready():
        raise Refused(409, "The two small models of the camera are not on this computer yet.", "Ask the person who set up the school's computer.", code="no_models")


@router.get("/sessions/{id}")
def lesson(id: UUID, me: Person = need("teacher")) -> LessonCamera:
    with db.school(me) as c:
        return view(c, me, lesson_of(c, me, id))


@router.post("/sessions/{id}/on")
def lesson_on(id: UUID, me: Person = need("teacher")) -> LessonCamera:
    """The teacher's switch for this lesson. The browser asks for the camera only after this yes."""
    with db.school(me) as c:
        row = lesson_of(c, me, id)
        if row["state"] not in RUNNING:
            raise Refused(409, "This lesson is not running.", "Start the lesson first.", code="not_running")
        allowed(c, me)
        n, missing = students_without_yes(c, row["class_id"])
        if missing:
            raise Refused(409, f"{missing} students of this class may not be counted by a camera.", "Without a yes for every student the camera stays off.", code="no_yes")
        if row["started_at"] is None:
            c.execute("insert into camera.run (school_id, session_id, person_id) values (%s, %s, %s)", (me.school_id, row["id"], me.id))
            events.audit(c, me, "camera.on", str(row["id"]))
            ask("classroom.send", c, str(row["id"]), "camera", {"on": True}, to="all", stand_in=None)
        return view(c, me, c.execute(f"{READ} where s.id = %s", (row["id"],)).fetchone())


@router.post("/sessions/{id}/off")
def lesson_off(id: UUID, me: Person = need("teacher")) -> LessonCamera:
    with db.school(me) as c:
        row = lesson_of(c, me, id)
        stop_all(c, me, "teacher", row["id"])
        return view(c, me, c.execute(f"{READ} where s.id = %s", (row["id"],)).fetchone())


@router.post("/sessions/{id}/hands", status_code=204)
def hands(id: UUID, seen: Hands, me: Person = need("teacher")) -> None:
    """Raised hands that the camera saw: numbers only. They become the event hand.raised (seen_by camera, never sure) and go to the teacher's screen."""
    with db.school(me) as c:
        row = lesson_of(c, me, id)
        if not view(c, me, row).on:
            raise Refused(409, "The camera is off for this lesson.", code="camera_off")
        if c.execute("""select 1 from core.event where session_id = %s and kind = 'hand.raised' and data->>'seen_by' = 'camera'
                        and at > clock_timestamp() - make_interval(secs => %s)""", (row["id"], SECONDS_BETWEEN_HANDS)).fetchone():
            raise Refused(429, "Raised hands were sent a moment ago.", code="too_often")
        events.record(c, me, "hand.raised", session=str(row["id"]), data={"seen_by": "camera", "sure": round(seen.sure, 2), "hands": seen.hands, "people": seen.people})
        ask("classroom.send", c, str(row["id"]), "camera", {"hands": seen.hands, "people": seen.people, "sure": round(seen.sure, 2)}, to="teacher", stand_in=None)


@router.put("/try")
def try_it(switch: Switch, me: Person = need("teacher")) -> State:
    """Without a lesson: the teacher sees where the camera stands and what it counts. Nothing at all goes to the service then, only this switch."""
    with db.school(me) as c:
        if switch.on:
            allowed(c, me)
            if not c.execute("select 1 from camera.run where person_id = %s and session_id is null and stopped_at is null", (me.id,)).fetchone():
                c.execute("insert into camera.run (school_id, person_id) values (%s, %s)", (me.school_id, me.id))
                events.audit(c, me, "camera.tried", "")
        else:
            c.execute("update camera.run set stopped_at = clock_timestamp(), stopped_by = 'teacher' where person_id = %s and session_id is null and stopped_at is null", (me.id,))
    return state(me)


@router.get("/models/{name}")
def model(name: Literal["people", "arms"], me: Person = need("teacher")) -> FileResponse:
    """The pages load the models from here, never from the internet. Only a file with the expected hash is given out."""
    if not models.good(name):
        raise Refused(404, "The model is not on this computer yet.", "Ask the person who set up the school's computer.", code="no_models")
    return FileResponse(models.path(name), media_type="application/octet-stream", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/sheet")
def sheet(me: Person = need(*EVERYONE)) -> Sheet:
    """For the page that answers the eight questions of PDF 9.2. A person of UAvatar has no school: then the switches are unknown."""
    keep = int(ask("safety.keep_days", "event", stand_in=365))
    infos = [ModelInfo(name=m.name, file=m.file, licence=m.licence, source=m.url, card=m.card, megabytes=round(m.size / 1e6, 1), here=models.good(m.name))
             for m in models.MODELS.values()]
    if not me.school_id:
        return Sheet(school="", uavatar_on=None, school_on=None, keep_days=keep, models=infos)
    with db.school(me) as c:
        name = c.execute("select name from core.school").fetchone()["name"]
        return Sheet(school=name, uavatar_on=uavatar_on(c, me.school_id), school_on=school_on(c)[0], keep_days=keep, models=infos)
