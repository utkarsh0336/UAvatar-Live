"""The classrooms: a device of the kind `classroom` (core.device) with what the office knows about its room (masters.room).

    GET   /masters/rooms              every classroom: its class, seats, what stands in it, when it was last seen
    POST  /masters/rooms              a new classroom, with the code for its computer
    PATCH /masters/rooms/{id}         name, class, seats, things
    DELETE /masters/rooms/{id}        a room added by mistake; one with lessons stays
    POST  /masters/rooms/{id}/code    a new code: the computer that was there is no longer known
    POST  /masters/rooms/join         open: the computer of the room gives the code and gets its key
    POST  /masters/rooms/here         open: the computer says that it is on

A room that was added elsewhere (the lists, Excel, a box) has no row in masters.room yet: its class is then that of the last lesson held there.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from school import db, events
from school.ids import SIGNS
from school.people import Person, need
from school.problems import Refused

from . import store as s

router = APIRouter()
OPEN = {"x-open": True}  # the computer on the wall is nobody who could sign in; it learns the name of its room, no more
HOURS = 24  # how long a code can be typed


class RoomIn(s.In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    class_id: UUID | None = None
    seats: Annotated[int, Field(ge=1, le=200)] | None = None
    things: list[Literal["board", "speakers", "mic", "camera"]] | None = None


class Room(BaseModel):
    id: UUID
    name: str
    blocked: bool
    last_seen: datetime | None
    on: bool  # seen in the last day, as on the start page of the school (home)
    class_id: UUID | None
    class_name: str
    seats: int | None
    things: list[str] | None  # None: nobody has said it yet
    waiting: bool  # its code can still be typed


class Made(BaseModel):
    id: UUID
    code: str
    hours: int = HOURS


class Typed(s.In):
    code: Annotated[str, StringConstraints(max_length=40)]


class Sign(s.In):
    sign: Annotated[str, StringConstraints(min_length=20, max_length=80)]


class Here(BaseModel):
    room: str
    school: str
    sign: str = ""  # only once, when the code was right


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _new_code(c, me: Person, id: object) -> Made:
    """Eight signs that can be read out: 40 bits for one day, and who guesses one learns the name of a room."""
    code = "-".join("".join(secrets.choice(SIGNS) for _ in range(4)) for _ in range(2))
    c.execute("update masters.room set code_hash = %s, code_until = now() + make_interval(hours => %s), sign_hash = null where device_id = %s", (_hash(code), HOURS, str(id)))
    events.audit(c, me, "masters.room_code_made", str(id))
    return Made(id=id, code=code)


def _keep(c, me: Person, id: object, new: RoomIn) -> None:
    if new.class_id:
        s.year_of(c, new.class_id)  # of this school, or 404
    c.execute("""insert into masters.room (school_id, device_id, class_id, seats, things) values (%(school)s, %(id)s, %(class)s, %(seats)s, %(things)s)
                 on conflict (device_id) do update set class_id = excluded.class_id, seats = excluded.seats, things = excluded.things""",
              {"school": me.school_id, "id": str(id), "class": new.class_id, "seats": new.seats, "things": None if new.things is None else sorted(set(new.things))})


def _rooms(c, id: object = None) -> list[Room]:
    return [Room(**r) for r in c.execute("""
        select d.id, d.name, d.blocked, d.last_seen, coalesce(d.last_seen > now() - interval '1 day' and not d.blocked, false) as on, k.id as class_id, coalesce(k.name, '') as class_name,
               coalesce(r.seats, (select nullif(count(*), 0) from core.class_student x where x.class_id = k.id and x.seat <> ''))::int as seats, r.things,
               coalesce(r.code_until > now(), false) as waiting
        from core.device d left join masters.room r on r.device_id = d.id
             left join lateral (select x.class_id from core.session x where x.device_id = d.id order by x.started_at desc nulls last limit 1) last on r.id is null
             left join core.class k on k.id = coalesce(r.class_id, last.class_id)
        where d.kind = 'classroom' and (%(id)s::uuid is null or d.id = %(id)s::uuid) order by d.name""", {"id": id and str(id)}).fetchall()]


def _room(c, id: object) -> Room:
    if not (found := _rooms(c, id)):
        raise Refused(404, "There is no such classroom.", code="no_room")
    return found[0]


@router.get("/rooms")
def rooms(me: Person = need("school_admin")) -> list[Room]:
    with s.school(me) as c:
        return _rooms(c)


@router.post("/rooms", status_code=201)
def add_room(new: RoomIn, me: Person = need("school_admin")) -> Made:
    with s.school(me) as c, s.plain():
        if c.execute("select 1 from core.device where lower(name) = lower(%s)", (new.name,)).fetchone():
            raise Refused(409, "There is a room with this name already.", "Choose another name.", code="twice", field="name")
        id, _ = s.save_device(c, me, s.DeviceIn(name=new.name))
        events.audit(c, me, "masters.device_added", id)
        _keep(c, me, id, new)
        return _new_code(c, me, id)


@router.patch("/rooms/{id}")
def change_room(id: UUID, new: RoomIn, me: Person = need("school_admin")) -> Room:
    with s.school(me) as c, s.plain():
        s.save_device(c, me, s.DeviceIn(name=new.name, blocked=_room(c, id).blocked), id)
        _keep(c, me, id, new)
        events.audit(c, me, "masters.room_changed", str(id))
        return _room(c, id)


@router.delete("/rooms/{id}", status_code=204)
def remove_room(id: UUID, me: Person = need("school_admin")) -> None:
    with s.school(me) as c:
        _room(c, id)
        if c.execute("select 1 from core.session where device_id = %(id)s union all select 1 from core.event where device_id = %(id)s limit 1", {"id": str(id)}).fetchone():
            raise Refused(409, "Lessons were held in this room, so it stays in the records.", "If nobody uses it any more, block it in the list of devices.", code="room_held")
        c.execute("delete from core.device where id = %s", (str(id),))
        events.audit(c, me, "masters.room_removed", str(id))


@router.post("/rooms/{id}/code")
def new_code(id: UUID, me: Person = need("school_admin")) -> Made:
    with s.school(me) as c:
        room = _room(c, id)
        _keep(c, me, id, RoomIn(name=room.name, class_id=room.class_id, seats=room.seats, things=room.things))  # a room of the lists has no row yet: it keeps its class
        return _new_code(c, me, id)


@router.post("/rooms/join", openapi_extra=OPEN)
def join(typed: Typed) -> Here:
    plain = re.sub(r"[\s-]", "", typed.code).upper().replace("O", "0").replace("I", "1").replace("L", "1")
    sign = secrets.token_urlsafe(32)
    with db.visitor() as c:
        row = c.execute("select * from masters.room_join(%s, %s)", (_hash(f"{plain[:4]}-{plain[4:]}"), _hash(sign))).fetchone()
    if not row:
        raise Refused(404, "This code is not right.", "Look at the code again. It works for one day; the office can make a new one.", code="wrong_room_code", field="code")
    return Here(**row, sign=sign)


@router.post("/rooms/here", openapi_extra=OPEN)
def here(me: Sign) -> Here:
    with db.visitor() as c:
        row = c.execute("select * from masters.room_here(%s)", (_hash(me.sign),)).fetchone()
    if not row:
        raise Refused(404, "This computer belongs to no classroom any more.", "Type a new code from the office.", code="no_room")
    return Here(**row)
