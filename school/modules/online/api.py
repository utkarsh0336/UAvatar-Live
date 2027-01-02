"""Online classes (plan 1.10, prompt 17). Mounted under /online. The class itself, the code to join, the questions and the teacher's console are module 2
(school/modules/classroom); here is only what an online class needs besides:

- GET  /online/sessions/{id}/door              what the class waits for, for the page at the door: how long until it begins, and how it is with his live face (door.py)
- POST /online/sessions/{id}/seat?screen=      a seat on the line of the picture: a pass for this one screen, or "own" (line.py)
- POST /online/sessions/{id}/voice             the teacher lets one student speak to the class, or ends it
- GET  /online/state                           for UAvatar's admin: which line is set, whether it is there, and how many rooms are open

Nothing is recorded here or by LiveKit, and no name leaves this service: on the line of the picture a person is a number that is another one in every lesson.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from school import db, rights
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import calm, door, line, rooms

router = APIRouter(on_startup=[rooms.WORK.start], on_shutdown=[rooms.WORK.stop])
Screen = Literal["board", "console", "student"]


class Door(BaseModel):
    lesson: Literal["planned", "running", "paused", "taken_over", "ended"]
    begins_in: int | None  # seconds until the planned time; below zero: it should have begun
    face: Literal["soon", "starting", "ready", "waiting", "full", "limit", "none", "over"]
    seconds: int  # how long "starting" still takes


class Seat(BaseModel):
    line: Literal["own", "livekit"]
    url: str = ""
    token: str = ""
    seconds: int = 0  # so long the pass opens the door; who is inside stays
    speaks: bool = False
    again: int = 0  # the other line is set but away: ask again after so many seconds. 0: the own line is what is set


class Voice(BaseModel):
    person_id: UUID
    on: bool


class Speaks(BaseModel):
    speaker: UUID | None


class State(BaseModel):
    wanted: Literal["own", "livekit"]
    line: Literal["own", "livekit"]
    state: Literal["own", "on", "away", "not_set"]
    rooms: int


def session_of(c, me: Person, id: object, lead: bool = False) -> dict:  # noqa: ANN001
    """The lesson, if this person belongs to its class. Another one is answered like one that does not exist."""
    row = c.execute("""select s.id, s.school_id, s.class_id, s.state, extract(epoch from s.planned_at - now())::float as begins_in from core.session s where s.id = %s""", (str(id),)).fetchone()
    leads = bool(row) and me.is_a("teacher") and str(row["class_id"]) in rights.classes(c, me) and not _sits(c, me, row["class_id"])
    sits = bool(row) and me.is_a("student") and _sits(c, me, row["class_id"])
    if not (leads or sits) or (lead and not leads):
        raise Refused(404, "There is no such lesson.", code="no_session")
    if sits and not rights.students_may_use(c, row["class_id"]):
        raise Refused(403, "In your class only the teacher works with the AI teacher.", code="not_for_class")
    return row | {"leads": leads}


def _sits(c, me: Person, class_id: object) -> bool:  # noqa: ANN001
    return bool(c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (str(class_id), me.id)).fetchone())


@router.get("/sessions/{id}/door")
def at_the_door(id: UUID, me: Person = need("teacher", "student")) -> Door:
    calm.calm(me.id, "door", 60, 60)
    with db.school(me) as c:
        row = session_of(c, me, id)
        said = door.of(c, str(id), row["state"], row["begins_in"], row["leads"])
    return Door(lesson=row["state"], begins_in=None if row["begins_in"] is None else round(row["begins_in"]), **said)


@router.post("/sessions/{id}/seat")
def seat(id: UUID, screen: Screen = Query("student"), me: Person = need("teacher", "student")) -> Seat:
    """Only while the lesson runs: before it and after it there is no room, and no pass is given."""
    calm.calm(me.id, "seat", 30, 60)
    with db.school(me) as c:
        row = session_of(c, me, id, lead=screen != "student")
        if screen == "student" and row["leads"]:
            raise Refused(403, "This screen is for students.", code="no_right")
        if row["state"] not in rooms.RUNS:
            raise Refused(409, "This lesson does not run now.", code="not_now")
        speaker = c.execute("select speaker_id from online.room where session_id = %s and closed_at is null", (str(id),)).fetchone()
        speaks = bool(speaker) and str(speaker["speaker_id"]) == me.id and rooms.may_speak(c, me.id)
    way = line.line()
    if way is line.OWN or not (room := rooms.opened(me.school_id, id, way)):
        return Seat(line="own", again=0 if way is line.OWN else 60)
    return Seat(line="livekit", speaks=speaks, **way.seat(room, rooms.who(id, me.id, screen), speaks))


@router.post("/sessions/{id}/voice")
def voice(id: UUID, whom: Voice, me: Person = need("teacher")) -> Speaks:
    """One student speaks to the class, until the teacher ends it or lets another one speak. His microphone opens only when he himself presses the button on his page."""
    calm.calm(me.id, "voice", 60, 60)
    way, person = line.line(), str(whom.person_id)
    with db.school(me) as c:
        row = session_of(c, me, id, lead=True)
        if row["state"] not in rooms.RUNS:
            raise Refused(409, "This lesson does not run now.", code="not_now")
        if not c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (str(row["class_id"]), person)).fetchone():
            raise Refused(404, "There is no such student.", code="no_student")
        if whom.on:
            if not way.voices:
                raise Refused(409, "Students cannot speak to the class on this line.", "They can ask by voice: the AI teacher hears the question and reads it out.", code="no_voice_line")
            if not rooms.may_speak(c, person):
                raise Refused(409, "The parents have not said yes to the voice of this student.", "The student can type the question.", code="no_yes")
    if not whom.on and way is line.OWN:
        return Speaks(speaker=None)
    if not (room := rooms.opened(me.school_id, id, way)):
        if whom.on:
            raise Refused(503, "The line for voices is away.", "Try it again in a moment.", code="line_away")
        room = rooms.name_of(id)
    with db.school(me) as c:
        before = c.execute("select speaker_id from online.room where session_id = %s for update", (str(id),)).fetchone()["speaker_id"]
        now = person if whom.on else None if str(before) == person else before
        c.execute("update online.room set speaker_id = %s where session_id = %s and closed_at is null", (now, str(id)))
        changes = [(str(before), False)] * bool(before and str(before) != str(now)) + [(person, True)] * whom.on
        if not all(way.let(room, rooms.who(id, one, "student"), on) for one, on in changes if not on):  # an end that did not arrive is none: the teacher reads it and presses again
            raise Refused(503, "The microphone could not be closed: the line for voices does not answer.", "Try it again in a moment.", code="line_away")
        for one, on in changes:
            ask("classroom.send", c, str(id), "may_speak", {"on": on}, to=one, stand_in=None)
    if whom.on:
        way.let(room, rooms.who(id, person, "student"), True)
    return Speaks(speaker=now)


@router.get("/state")
def state(me: Person = need("platform_admin")) -> State:
    """Never an address, a key or a pass."""
    way, wanted = line.line(), line.wanted()
    with db.platform() as c:
        open_ = c.execute("select count(*)::int as n from online.room where closed_at is null").fetchone()["n"]
    return State(wanted=wanted, line=way.name, state="not_set" if wanted != way.name else way.state(), rooms=open_)
