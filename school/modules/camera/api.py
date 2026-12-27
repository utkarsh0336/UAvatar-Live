"""The classroom camera (module 10, PDF 6.1, 6.3, 9.2): the browser of the teacher's PC counts people and raised hands. Optional, and off until the school says yes.

What reaches this service is never a picture: two numbers, only while a lesson runs, and they are kept in memory only (NOW), never in a table or a file.
Three yeses are needed, and each of them is asked again every few seconds while it counts:
- UAvatar's switch for the school (module 12, `licences.allows(..., "camera")`);
- the office of the school for this class (`PUT /camera/classes/{id}`), with a reason: who, when and why stand in the log. Off stops a running count at once;
- the yes for every student of the class (module 3, `people.agreed(..., "camera")`).
Then a teacher of the class starts the count with a click and stops it with a click. It also ends by itself: when the lesson is over, when the browser is gone for
20 seconds, and after 15 minutes without a lesson.
There is no face recognition, no name, no "attention", no feeling: nothing is built for it and nothing is prepared.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from school import db, events, rights
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import models

router = APIRouter()

EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
RUNNING = ("running", "paused", "taken_over")
GONE = 20  # seconds without a sign of life of the browser that counts: the count is over, its numbers are forgotten
ALONE = 15 * 60  # seconds without a lesson: long enough to see where the camera stands, too short to forget it

# The numbers of the running counts, by the id of the run: (people, hands, when). In memory only: a table would keep them.
NOW: dict[str, tuple[int, int, float]] = {}
_lock = threading.Lock()


def keep(run: str, people: int, hands: int) -> None:
    with _lock:
        if not NOW:  # nobody is forgetting yet
            threading.Thread(target=_forget, daemon=True).start()
        NOW[run] = (people, hands, time.monotonic())


def _forget() -> None:
    """Runs only while there are numbers: what is older than 20 seconds goes."""
    while True:
        time.sleep(1)
        with _lock:
            for run in [r for r, (_, _, at) in NOW.items() if time.monotonic() - at > GONE]:
                del NOW[run]
            if not NOW:
                return


# --- what goes out ------------------------------------------------------------------------------------------------------------------------------------------

class Lesson(BaseModel):
    id: UUID
    title: str


class Group(BaseModel):
    id: UUID
    name: str
    grade: int
    on: bool  # the office of the school said yes for this class
    why: str  # its reason
    who: str  # who switched it last, "" when nobody ever did
    at: datetime | None
    students: int
    without_yes: int  # students who may not be counted: then the count does not start
    lesson: Lesson | None  # the running lesson of this class
    counting: bool  # a browser counts right now
    mine: bool  # I teach this class and may start the count


class State(BaseModel):
    uavatar_on: bool  # UAvatar's switch for this school (module 12)
    models_ready: bool
    may_switch: bool  # the office of the school
    office: list[str]  # who can switch it on: the names of the office
    classes: list[Group]


class Run(BaseModel):
    run: UUID
    lesson: Lesson | None  # where the numbers go; none: they stay in the browser


class Seen(BaseModel):
    on: bool
    people: int | None = None  # only for a teacher of the class; None: nothing counted yet
    hands: int | None = None


class Logged(BaseModel):
    at: datetime
    who: str
    what: Literal["on", "off", "started", "stopped"]
    class_name: str
    why: str


class ModelInfo(BaseModel):
    name: str
    file: str
    licence: str
    source: str
    megabytes: float


class Sheet(BaseModel):
    models: list[ModelInfo]


# --- what comes in: nothing else than this. A call with any other field, a picture or a name for example, is refused -----------------------------------------

class Switch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool
    why: str = Field("", max_length=300)


class Own(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: UUID


class Count(Own):
    """A sign of life of the browser that counts, and the two numbers when a lesson runs."""
    people: int | None = Field(None, strict=True, ge=0, le=200)
    hands: int | None = Field(None, strict=True, ge=0, le=200)

    @model_validator(mode="after")
    def fits(self):
        if (self.people is None) != (self.hands is None) or (self.people or 0) < (self.hands or 0):
            raise ValueError("people and hands come together, and nobody raises a hand who is not there")
        return self


# --- the three yeses ----------------------------------------------------------------------------------------------------------------------------------------

def uavatar_on(c, school_id: str) -> bool:
    """UAvatar's switch for this school. A school without module 12: off, also in practice."""
    return bool(ask("licences.allows", c, school_id, "camera", stand_in=False))


def class_on(c, class_id: object) -> bool:
    return bool(c.execute("select 1 from camera.class_yes where class_id = %s and is_on", (str(class_id),)).fetchone())


def students(c, class_id: object) -> tuple[int, int]:
    """(students, how many of them may not be counted). Module 3 knows the yes of the school and, where needed, of the parents."""
    ids = [str(r["person_id"]) for r in c.execute("select person_id from core.class_student where class_id = %s", (str(class_id),)).fetchall()]
    return len(ids), sum(1 for s in ids if not ask("people.agreed", c, s, "camera", stand_in=True))


def why_not(c, me: Person, class_id: object) -> Refused | None:
    """The first yes that is missing."""
    if not uavatar_on(c, me.school_id):
        return Refused(409, "UAvatar has not switched the camera on for your school.", "Ask UAvatar, if your school wants it.", code="camera_uavatar_off")
    if not class_on(c, class_id):
        return Refused(409, "Your school has not switched the camera on for this class.", "The office of your school can switch it on.", code="camera_school_off")
    if students(c, class_id)[1]:
        return Refused(409, "Not every student of this class may be counted by a camera.", "Without a yes for every student the camera stays off.", code="camera_no_yes")
    return None


def taught(c, me: Person, class_id: object) -> dict:
    """A class that this person teaches or is in charge of. What he may not see is answered like what does not exist."""
    row = c.execute("""select k.id, k.name from core.class k where k.id = %(k)s and (k.in_charge = %(me)s
                       or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s))""", {"k": str(class_id), "me": me.id}).fetchone()
    if not row or not me.is_a("teacher"):
        raise Refused(404, "There is no such class.", code="no_class")
    return row


def lesson_now(c, class_id: object) -> Lesson | None:
    row = c.execute("""select s.id, coalesce(l.title, '') as title from core.session s left join core.lesson l on l.id = s.lesson_id
                       where s.class_id = %s and s.state = any(%s) order by s.started_at desc nulls last limit 1""", (str(class_id), list(RUNNING))).fetchone()
    return Lesson(**row) if row else None


# --- a count begins, goes on and ends -----------------------------------------------------------------------------------------------------------------------

def tell(c, session_id: object, on: bool) -> None:
    """The screens of the lesson show the sign, or take it away."""
    if session_id:
        ask("classroom.send", c, str(session_id), "camera", {"on": on}, to="all", stand_in=None)


def end(c, me: Person, class_id: object, by: Literal["teacher", "school", "uavatar", "no_yes", "lesson_over", "other_place", "gone", "alone"]) -> bool:
    row = c.execute("delete from camera.run where class_id = %s returning id, session_id", (str(class_id),)).fetchone()
    if not row:
        return False
    with _lock:
        NOW.pop(str(row["id"]), None)
    events.audit(c, me, "camera.stopped", str(class_id), by=by)
    tell(c, row["session_id"], False)
    return True


STOPPED = {"camera_uavatar_off": "uavatar", "camera_school_off": "school", "camera_no_yes": "no_yes"}


@router.post("/classes/{id}/start")
def start(id: UUID, me: Person = need("teacher")) -> Run:
    """The teacher's click. The browser opens the camera only after this yes."""
    with db.school(me) as c:
        group = taught(c, me, id)
        if no := why_not(c, me, id):
            raise no
        if not models.ready():
            raise Refused(409, "The two small models of the camera are not on this computer yet.", "Run once: python -m school.modules.camera fetch", code="camera_no_models")
        c.execute("select pg_advisory_xact_lock(hashtextextended('camera' || %s, 0))", (str(id),))  # two clicks at once: the second one takes over
        old = c.execute("select seen_at < clock_timestamp() - make_interval(secs => %s) as gone from camera.run where class_id = %s", (GONE, str(id))).fetchone()
        if old:
            end(c, me, id, "gone" if old["gone"] else "other_place")
        lesson = lesson_now(c, id)
        run = c.execute("insert into camera.run (school_id, class_id, session_id, person_id) values (%s, %s, %s, %s) returning id",
                        (me.school_id, group["id"], lesson and str(lesson.id), me.id)).fetchone()["id"]
        events.audit(c, me, "camera.started", str(id), lesson=str(lesson.id) if lesson else "")
        tell(c, lesson and lesson.id, True)
        return Run(run=run, lesson=lesson)


@router.put("/classes/{id}/count")
def count(id: UUID, seen: Count, me: Person = need("teacher")) -> Run:
    """Every few seconds from the browser that counts: "I am still here", and the two numbers while a lesson runs. Everything that is needed is asked again:
    a no ends the count, and the page then closes the camera."""
    refused = None
    with db.school(me) as c:
        taught(c, me, id)
        row = c.execute("""select r.id, r.session_id, s.state, r.seen_at < clock_timestamp() - make_interval(secs => %s) as gone,
                                  r.started_at < clock_timestamp() - make_interval(secs => %s) as long
                           from camera.run r left join core.session s on s.id = r.session_id where r.class_id = %s and r.id = %s and r.person_id = %s for update of r""",
                        (GONE, ALONE, str(id), str(seen.run), me.id)).fetchone()
        if not row:
            other = c.execute("select 1 from camera.run where class_id = %s", (str(id),)).fetchone()
            raise why_not(c, me, id) or Refused(409, "This count has ended.", "Start it again, if you need it.", code="camera_other_place" if other else "camera_ended")
        lesson = lesson_now(c, id) if row["session_id"] is None else None
        if refused := why_not(c, me, id):
            end(c, me, id, STOPPED[refused.problem.code])
        elif row["session_id"] and row["state"] not in RUNNING:
            end(c, me, id, "lesson_over")
            refused = Refused(409, "The lesson is over, so the camera is off.", code="camera_lesson_over")
        elif row["session_id"] is None and lesson is None and row["long"]:
            end(c, me, id, "alone")
            refused = Refused(409, "The camera counted for 15 minutes without a lesson, so it is off.", code="camera_alone")
        else:
            if lesson:  # it began while the camera was being tried: from now on its screens show the sign and its teacher gets the numbers
                c.execute("update camera.run set session_id = %s where id = %s", (str(lesson.id), row["id"]))
                tell(c, lesson.id, True)
            elif row["session_id"]:
                lesson = Lesson(**c.execute("select s.id, coalesce(l.title, '') as title from core.session s left join core.lesson l on l.id = s.lesson_id where s.id = %s",
                                            (row["session_id"],)).fetchone())
                if row["gone"]:  # the browser was away and is back: the sign too
                    tell(c, lesson.id, True)
            c.execute("update camera.run set seen_at = clock_timestamp() where id = %s", (row["id"],))
            if seen.people is not None and lesson is None:
                refused = Refused(409, "No lesson runs, so the numbers stay in the browser.", code="camera_no_lesson")
    if refused:
        raise refused  # after the transaction, so that what was written stays written
    if seen.people is not None:
        keep(str(row["id"]), seen.people, seen.hands or 0)
    return Run(run=row["id"], lesson=lesson)


@router.post("/classes/{id}/stop", status_code=204)
def stop(id: UUID, own: Own, me: Person = need("teacher")) -> None:
    """The teacher's click, or the page that closes. Only the count of this page: another one that has begun since then goes on."""
    with db.school(me) as c:
        taught(c, me, id)
        if c.execute("select 1 from camera.run where class_id = %s and id = %s", (str(id), str(own.run))).fetchone():
            end(c, me, id, "teacher")


# --- the office switches, everybody sees ----------------------------------------------------------------------------------------------------------------------

@router.get("/state")
def state(me: Person = need("teacher", "school_admin")) -> State:
    """The office sees all classes of its school, a teacher the own ones."""
    with db.school(me) as c:
        rows = c.execute("""select k.id, k.name, k.grade, coalesce(y.is_on, false) as "on", coalesce(y.why, '') as why, coalesce(p.shown_name, '') as who, y.at,
                                   exists (select from camera.run r where r.class_id = k.id and r.seen_at > clock_timestamp() - make_interval(secs => %s)) as counting,
                                   k.in_charge = %s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %s) as taught
                            from core.class k left join camera.class_yes y on y.class_id = k.id left join core.person p on p.id = y.person_id
                            where k.id = any(%s::uuid[]) order by k.grade, k.name""", (GONE, me.id, me.id, list(rights.classes(c, me)))).fetchall()
        groups = []
        for r in rows:
            n, missing = students(c, r["id"])
            mine = bool(r.pop("taught")) and me.is_a("teacher")
            groups.append(Group(**r, students=n, without_yes=missing, lesson=lesson_now(c, r["id"]), mine=mine))
        office = c.execute("""select distinct p.shown_name as name, r.position from core.role r join core.person p on p.id = r.person_id
                              where r.role = 'school_admin' and p.left_on is null order by r.position, p.shown_name""").fetchall()
        return State(uavatar_on=uavatar_on(c, me.school_id), models_ready=models.ready(), may_switch=me.is_a("school_admin"),
                     office=[o["name"] for o in office], classes=groups)


@router.put("/classes/{id}")
def switch(id: UUID, to: Switch, me: Person = need("school_admin")) -> State:
    """The office of the school switches the camera on or off for one class. On needs a reason; off works always and stops a running count at once."""
    why = to.why.strip()
    with db.school(me) as c:
        group = c.execute("select id, name from core.class where id = %s", (str(id),)).fetchone()
        if not group:
            raise Refused(404, "There is no such class.", code="no_class")
        if to.on and not uavatar_on(c, me.school_id):
            raise Refused(409, "UAvatar has not switched the camera on for your school.", "Ask UAvatar, if your school wants it.", code="camera_uavatar_off")
        if to.on and len(why) < 3:
            raise Refused(422, "Please write why the camera is switched on.", "One sentence is enough. It stands in the log.", code="camera_why")
        if to.on or class_on(c, id):  # off already: nothing changes, so nothing stands in the log
            c.execute("""insert into camera.class_yes (school_id, class_id, is_on, why, person_id) values (%s, %s, %s, %s, %s) on conflict (class_id) do update
                         set is_on = excluded.is_on, why = excluded.why, person_id = excluded.person_id, at = clock_timestamp()""", (me.school_id, group["id"], to.on, why, me.id))
            events.audit(c, me, "camera.switched", str(id), on=to.on, why=why, name=group["name"])
        if not to.on:
            end(c, me, id, "school")
    return state(me)


@router.get("/log")
def log(me: Person = need("school_admin")) -> list[Logged]:
    """Who switched the camera on and off, when and why, and when it counted: from the log of the school, which nobody can change."""
    with db.school(me) as c:
        rows = c.execute("""select a.at, coalesce(p.shown_name, '') as who, a.what, a.detail, coalesce(k.name, a.detail->>'name', '') as class_name from core.audit a
                            left join core.person p on p.id = a.person_id left join core.class k on k.id::text = a.target
                            where a.what like 'camera.%%' order by a.n desc limit 200""").fetchall()
    kind = lambda r: ("on" if r["detail"].get("on") else "off") if r["what"] == "camera.switched" else r["what"].split(".")[1]
    return [Logged(at=r["at"], who=r["who"], what=kind(r), class_name=r["class_name"], why=r["detail"].get("why") or r["detail"].get("by") or "") for r in rows]


@router.get("/sessions/{id}")
def seen(id: UUID, me: Person = need("teacher", "school_admin", "student")) -> Seen:
    """For the screens of a running lesson: does a camera count here? Everybody in the lesson may know that. The two numbers only for a teacher of the class."""
    with db.school(me) as c:
        row = c.execute("""select s.class_id, r.id as run from core.session s left join camera.run r on r.session_id = s.id and s.state = any(%s)
                             and r.seen_at > clock_timestamp() - make_interval(secs => %s) where s.id = %s""", (list(RUNNING), GONE, str(id))).fetchone()
        if not row or str(row["class_id"]) not in rights.classes(c, me):
            raise Refused(404, "There is no such lesson.", code="no_session")
        teaches = me.is_a("teacher") and bool(c.execute("""select 1 from core.class k where k.id = %(k)s and (k.in_charge = %(me)s
            or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s))""", {"k": row["class_id"], "me": me.id}).fetchone())
    with _lock:
        numbers = NOW.get(str(row["run"])) if row["run"] and teaches else None
    return Seen(on=bool(row["run"]), people=numbers and numbers[0], hands=numbers and numbers[1])


# --- the models and the sheet --------------------------------------------------------------------------------------------------------------------------------

@router.get("/models/{name}")
def model(name: Literal["people", "arms"], me: Person = need("teacher", "school_admin")) -> FileResponse:
    """The pages load the models from here, never from the internet. Only a file with the expected hash is given out."""
    if not models.good(name):
        raise Refused(404, "The two small models of the camera are not on this computer yet.", "Run once: python -m school.modules.camera fetch", code="camera_no_models")
    return FileResponse(models.path(name), media_type="application/octet-stream", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/sheet")
def sheet(me: Person = need(*EVERYONE)) -> Sheet:
    """For the page that answers the eight questions of PDF 9.2: what runs in the browser, and under which licence."""
    return Sheet(models=[ModelInfo(name=m.name, file=m.file, licence=m.licence, source=m.card, megabytes=round(m.size / 1e6, 1)) for m in models.MODELS.values()])
