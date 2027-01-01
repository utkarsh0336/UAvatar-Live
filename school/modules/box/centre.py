"""The centre's side of the classroom boxes (module 9, tasks 9.1 and 9.2): the office sets a box up, the box comes with its key, gets its rows and brings back what happened.

For the office of the school:
    GET    /box/boxes              the boxes: room, classes, when each came last, what still waits there, whose data lies there
    POST   /box/boxes              a new box, with the code for it (valid once, for a day)
    PATCH  /box/boxes/{id}         its name, room, classes, and for how many days it keeps what is saved here
    POST   /box/boxes/{id}/code    a new code: the PC that was the box is not known any more
    POST   /box/boxes/{id}/block   blocked: when that PC comes the next time, it deletes everything it holds
    GET    /box/boxes/{id}/log     the log of every sync
    GET    /box/state              for the pages: which boxes there are for my classes, and how they stand. On a box itself: how it stands

For a box, with the header X-Box-Key (its name and its key, of which only the hash is kept here):
    POST /box/centre/join          open: the code, and the hash of the key that the box made for itself
    POST /box/centre/up            what happened in its classes; the answer names every row that is saved here, and only those may be deleted there
    POST /box/centre/down          the rows of its classes that changed since the last time, and the list of all that belong there
    GET  /box/centre/lessons, /box/centre/file   the lessons as packages: his voice, pictures, clips and films (package.py)

What a box may do: it reads the rows of its own classes (rows.DOWN), and adds what happened in them (rows.UP). It can change no master data, no marks of a teacher and nothing of another class.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from school import db, events, offers, people, rights
from school.ids import SIGNS, tidy
from school.limits import takes_files
from school.people import Person, need, signed_in
from school.problems import Refused

from . import package
from . import rows as r

router = APIRouter()
OPEN = "/box/centre/"
ROLE = "box"  # not a role of a person: need() never lets a box in, only box_only() below
HOURS = 24  # how long a code can be typed
MOST = 400  # rows in one answer
JITTER = 5  # seconds: the clocks of two PCs are never quite the same
AWAY = 180  # seconds without a word: the box has no line, or it is switched off

Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def tidy_id(text: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", text))


def of_code(code: str) -> str:
    """What is kept of a code. Eight signs can be searched by whoever reads the database, so the key of the sign-in, which lies outside it, goes in too (people.keyed)."""
    return offers.ask("people.keyed", "box", code, stand_in=digest(code))


# ---- who comes: the way of a box


def by_key(request: Request) -> Person | None:
    """The way of a classroom box in people.WAYS. Only for the calls under /box/centre/: with its key nobody reaches any other call of the school."""
    if not request.scope.get("path", "").startswith(OPEN):
        return None
    uid, _, key = request.headers.get("x-box-key", "").partition(".")
    if not key or not tidy(uid):
        return None
    with db.door() as c:
        row = c.execute("select * from box.by_key(%s, %s)", (tidy(uid), digest(key))).fetchone()
    if not row:
        return None
    request.state.box, request.state.box_blocked = str(row["box_id"]), row["blocked"]  # said by box_only: a refusal from here would come back as 400 (school/limits.py asks the ways while it reads the body)
    return Person(str(row["device_id"]), tidy(uid), row["name"], frozenset({ROLE}), str(row["school_id"]))


people.WAYS.append(by_key)


def box_only():
    def allowed(request: Request, me: Person = Depends(signed_in)) -> Person:
        if not me.is_a(ROLE):
            raise Refused(403, "You do not have the right for this.", "Only a classroom box comes here.", code="no_right")
        if request.state.box_blocked:
            raise Refused(403, "The school has blocked this box. It deletes what it holds.", code="box_blocked")
        return me

    allowed.roles = frozenset({ROLE})  # the attack test of module 14 reads it, as in people.need
    return Depends(allowed)


# ---- the office


class BoxIn(BaseModel):
    name: Name
    room_id: UUID | None = None
    class_ids: list[UUID] = Field(min_length=1, max_length=20)
    keep_days: int = Field(default=14, ge=1, le=90)


class Code(BaseModel):
    id: UUID
    code: str
    hours: int = HOURS


class OfClass(BaseModel):
    id: UUID
    name: str


class Box(BaseModel):
    id: UUID
    uid: str
    name: str
    room_id: UUID | None
    room: str
    classes: list[OfClass]
    keep_days: int
    state: Literal["code", "new", "here", "away", "blocked"]  # code: waits for its code to be typed; new: no code and never here
    last_seen: datetime | None
    up_at: datetime | None
    down_at: datetime | None
    waiting: int  # what it said the last time
    refused: int
    clock_off: int
    disk: Literal["yes", "no", "unknown"]
    people: int  # whose data lies there


class Sync(BaseModel):
    at: datetime
    way: str
    sent: int
    saved: int
    had: int
    later: int
    refused: int
    waiting: int
    bytes: int
    ms: int
    why: dict[str, int]


def _boxes(c: psycopg.Connection, id: object = None, classes: set[str] | None = None) -> list[Box]:
    rows = c.execute("""
        select b.id, d.uid, d.name, b.room_id, coalesce(m.name, '') as room, b.keep_days, d.last_seen, b.up_at, b.down_at, b.waiting, b.refused, b.clock_off, b.disk,
               case when d.blocked then 'blocked' when b.joined_at is null and b.code_until > now() then 'code' when d.last_seen is null or b.joined_at is null then 'new'
                    when d.last_seen > now() - make_interval(secs => %(away)s) then 'here' else 'away' end as state,
               (select coalesce(jsonb_agg(jsonb_build_object('id', k.id, 'name', k.name) order by k.name), '[]') from box.room_class x join core.class k on k.id = x.class_id where x.box_id = b.id) as classes,
               (select count(*) from box.holds h where h.box_id = b.id and h.gone_at is null)::int as people
        from box.box b join core.device d on d.id = b.device_id left join core.device m on m.id = b.room_id
        where (%(id)s::uuid is null or b.id = %(id)s::uuid) and (%(classes)s::uuid[] is null or exists (select from box.room_class x where x.box_id = b.id and x.class_id = any(%(classes)s::uuid[])))
        order by d.name""", {"id": id and str(id), "classes": None if classes is None else list(classes), "away": AWAY}).fetchall()
    return [Box(**x) for x in rows]


def _box(c: psycopg.Connection, id: object) -> Box:
    if not (found := _boxes(c, id)):
        raise Refused(404, "There is no such box.", code="no_box")
    return found[0]


def _classes(c: psycopg.Connection, me: Person, box_id: str, new: BoxIn) -> None:
    chosen = {str(k) for k in new.class_ids}
    if c.execute("select count(*) as n from core.class where id = any(%s::uuid[])", (list(chosen),)).fetchone()["n"] != len(chosen):
        raise Refused(404, "There is no such class.", code="no_class")
    if new.room_id and not c.execute("select 1 as here from core.device where id = %s and kind = 'classroom'", (str(new.room_id),)).fetchone():
        raise Refused(404, "There is no such classroom.", code="no_room")
    c.execute("delete from box.room_class where box_id = %s and class_id <> all(%s::uuid[])", (box_id, list(chosen)))
    for k in chosen:
        c.execute("insert into box.room_class (school_id, box_id, class_id) values (%s, %s, %s) on conflict do nothing", (me.school_id, box_id, k))


def _code(c: psycopg.Connection, me: Person, id: object) -> Code:
    """Eight signs that can be read out. From now on the key of the PC that was this box opens nothing."""
    code = "-".join("".join(secrets.choice(SIGNS) for _ in range(4)) for _ in range(2))
    c.execute("update box.box set code_hash = %s, code_until = now() + make_interval(hours => %s), joined_at = null where id = %s", (of_code(code), HOURS, str(id)))
    c.execute("update core.device set key_hash = null where id = (select device_id from box.box where id = %s)", (str(id),))
    events.audit(c, me, "box.code_made", str(id))
    return Code(id=id, code=code)


def _named(c: psycopg.Connection, name: str, but: object = None) -> None:
    if c.execute("select 1 as here from core.device d left join box.box b on b.device_id = d.id where lower(d.name) = lower(%s) and b.id is distinct from %s", (name, but and str(but))).fetchone():
        raise Refused(409, "There is a device with this name already.", "Choose another name.", code="twice", field="name")


@router.get("/boxes")
def boxes(me: Person = need("school_admin")) -> list[Box]:
    with db.school(me) as c:
        return _boxes(c)


@router.post("/boxes", status_code=201)
def add_box(new: BoxIn, me: Person = need("school_admin")) -> Code:
    with db.school(me) as c:
        _named(c, new.name)
        device = c.execute("insert into core.device (school_id, name, kind) values (%s, %s, 'box') returning id", (me.school_id, new.name)).fetchone()["id"]
        id = str(c.execute("insert into box.box (school_id, device_id, keep_days) values (%s, %s, %s) returning id", (me.school_id, device, new.keep_days)).fetchone()["id"])
        _classes(c, me, id, new)
        c.execute("update box.box set room_id = %s where id = %s", (new.room_id, id))
        events.audit(c, me, "box.added", id)
        return _code(c, me, id)


@router.patch("/boxes/{id}")
def change_box(id: UUID, new: BoxIn, me: Person = need("school_admin")) -> Box:
    with db.school(me) as c:
        _box(c, id)
        _named(c, new.name, id)
        _classes(c, me, str(id), new)
        c.execute("update box.box set room_id = %s, keep_days = %s where id = %s", (new.room_id, new.keep_days, str(id)))
        c.execute("update core.device set name = %s where id = (select device_id from box.box where id = %s)", (new.name, str(id)))
        events.audit(c, me, "box.changed", str(id))
        return _box(c, id)


@router.post("/boxes/{id}/code")
def new_code(id: UUID, me: Person = need("school_admin")) -> Code:
    with db.school(me) as c:
        if _box(c, id).state == "blocked":
            c.execute("update core.device set blocked = false where id = (select device_id from box.box where id = %s)", (str(id),))  # the PC is there again: with a new code it begins anew
        return _code(c, me, id)


@router.post("/boxes/{id}/block")
def block(id: UUID, me: Person = need("school_admin")) -> Box:
    with db.school(me) as c:
        _box(c, id)
        c.execute("update core.device set blocked = true where id = (select device_id from box.box where id = %s)", (str(id),))
        c.execute("update box.box set code_hash = null, code_until = null where id = %s", (str(id),))
        events.audit(c, me, "box.blocked", str(id))
        return _box(c, id)


@router.get("/boxes/{id}/log")
def log(id: UUID, me: Person = need("school_admin")) -> list[Sync]:
    with db.school(me) as c:
        _box(c, id)
        return [Sync(**x) for x in c.execute("select at, way, sent, saved, had, later, refused, waiting, bytes, ms, why from box.sync where box_id = %s order by at desc limit 100", (str(id),)).fetchall()]


# ---- how the boxes stand, for the pages


class Here(BaseModel):
    """What a box says about itself: on its own pages."""
    name: str
    room: str
    school: str
    waiting: int
    refused: int
    last: datetime | None  # the last time that the centre answered
    tried: datetime | None
    line: bool  # the last try reached the centre
    lessons: int  # packages that lie here
    lessons_missing: int
    disk: str


class State(BaseModel):
    here: Here | None = None  # this service is a box
    boxes: list[Box] = []


@router.get("/state")
def state(me: Person = need("teacher", "school_admin")) -> State:
    """Which boxes there are for my classes, and how they stand. An administrator sees all boxes of the school."""
    with db.school(me) as c:
        if package.on_a_box():
            row = c.execute("select name, room, school, waiting, refused, last, tried, line, lessons, lessons_missing, disk from boxed.state").fetchone()
            return State(here=Here(**row) if row else None)
        return State(boxes=_boxes(c, classes=None if me.is_a("school_admin") else rights.classes(c, me)))


# ---- a box comes


class Join(BaseModel):
    code: Annotated[str, StringConstraints(max_length=40)]
    key_hash: Hash


class Joined(BaseModel):
    uid: str
    name: str
    school: str
    time: datetime


@router.post("/centre/join", openapi_extra={"x-open": True})  # open: the PC has no key yet; the code opens this once, and is then gone
def join(new: Join, request: Request) -> Joined:
    offers.ask("people.slow", request, "box", stand_in=None)  # too many wrong codes from one address: 429
    plain = re.sub(r"[\s-]", "", new.code).upper().replace("O", "0").replace("I", "1").replace("L", "1")
    with db.visitor() as c:
        row = c.execute("select * from box.join_up(%s, %s)", (of_code(f"{plain[:4]}-{plain[4:]}"), new.key_hash)).fetchone()
    if not row:
        offers.ask("people.slow", request, "box", wrong=True, stand_in=None)
        raise Refused(404, "This code is not right.", "Look at the code again. It works once and for one day; the office of the school can make a new one.", code="wrong_box_code", field="code")
    with db.school_by_id(str(row["school_id"])) as c:
        made = c.execute("select d.uid, d.name, s.name as school from core.device d join core.school s on s.id = d.school_id where d.id = %s", (row["device_id"],)).fetchone()
        events.audit(c, Person(str(row["device_id"]), made["uid"], made["name"], frozenset({ROLE}), str(row["school_id"])), "box.joined", str(row["box_id"]))
        c.execute("insert into box.sync (school_id, box_id, way) values (%s, %s, 'join')", (row["school_id"], row["box_id"]))
    return Joined(**made, time=datetime.now(UTC))


class Word(BaseModel):
    """What a box says with every round."""
    now: AwareDatetime
    waiting: int = Field(default=0, ge=0, description="what still waits on the box besides this round")
    refused: int = Field(default=0, ge=0)
    disk: Literal["yes", "no", "unknown"] = "unknown"
    version: str = Field(default="", max_length=40)


class UpIn(Word):
    rows: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


class UpOut(BaseModel):
    saved: dict[str, list[str]]
    had: dict[str, list[str]]
    later: dict[str, list[str]]
    refused: dict[str, dict[str, str]]  # table -> id -> why
    time: datetime


class Have(BaseModel):
    at: AwareDatetime | None = None  # the newest change that the box has of this table
    after: UUID | None = None  # and the row it was
    mark: str = Field(default="", max_length=40)  # of the list of all its rows
    want: list[UUID] = Field(default_factory=list, max_length=MOST)


class DownIn(Word):
    have: dict[str, Have] = Field(default_factory=dict)


class TableOut(BaseModel):
    rows: list[dict[str, Any]] = []
    at: datetime | None = None
    after: UUID | None = None
    ids: list[str] | None = None  # all that belong on the box, when its list is another one


class DownOut(BaseModel):
    tables: dict[str, TableOut]
    more: bool
    keep_days: int
    room: str
    time: datetime


def _mine(c: psycopg.Connection, me: Person, request: Request, word: Word) -> dict:
    """The box that asks, with its classes; and what it says about itself is written down."""
    off = round((datetime.now(UTC) - word.now).total_seconds())
    box = c.execute("""update box.box set waiting = %s, refused = %s, clock_off = %s, disk = %s, version = %s where id = %s
                       returning id::text as id, joined_at, keep_days, device_id::text as device_id, room_id::text as room_id, (select coalesce(array_agg(class_id::text), '{}') from box.room_class x where x.box_id = box.id) as classes""",
                    (min(word.waiting, 2**31 - 1), min(word.refused, 2**31 - 1), max(-2**31, min(off, 2**31 - 1)), word.disk, word.version, request.state.box)).fetchone()
    c.execute("update core.device set last_seen = now() where id = %s", (me.id,))
    return box


@router.post("/centre/up")
@takes_files(megabytes=7)  # a round has at most 200 rows; a question with a picture can be large
def up(new: UpIn, request: Request, me: Person = box_only()) -> UpOut:
    """Each row is looked at by itself: one that is refused takes nothing else with it. What is here already is named again, so an answer that got lost on the way costs nothing."""
    began, out = time.perf_counter(), UpOut(saved={}, had={}, later={}, refused={}, time=datetime.now(UTC))
    off = (out.time - new.now).total_seconds()
    off = 0.0 if abs(off) <= JITTER else off
    if sum(len(v) for v in new.rows.values()) > 500:
        raise Refused(413, "At most 500 rows in one round.", code="too_many")
    why: dict[str, int] = {}
    with db.school(me) as c:
        box = _mine(c, me, request, new)
        taker = Taker(c, me, box, off)
        for u in r.UP:  # in this order: first the lesson, then what happened in it
            for row in new.rows.get(u.table, []):
                id = str(row.get("id", ""))
                try:
                    with c.transaction():
                        said, code = taker.take(u, row)
                except psycopg.errors.ForeignKeyViolation:
                    said, code = "later", "not_there_yet"
                except (psycopg.errors.IntegrityError, psycopg.errors.DataError):
                    said, code = "refused", "wrong_input"
                if said == "refused":
                    out.refused.setdefault(u.table, {})[id] = code
                else:
                    getattr(out, said).setdefault(u.table, []).append(id)
                if code:
                    why[code] = why.get(code, 0) + 1
        n = {k: sum(len(v) for v in getattr(out, k).values()) for k in ("saved", "had", "later", "refused")}
        c.execute("update box.box set up_at = now() where id = %s", (box["id"],))
        if new.rows:
            c.execute("""insert into box.sync (school_id, box_id, way, sent, saved, had, later, refused, waiting, bytes, ms, why) values (%s, %s, 'up', %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                      (me.school_id, box["id"], sum(n.values()), *n.values(), new.waiting, int(request.headers.get("content-length") or 0), round((time.perf_counter() - began) * 1000), Jsonb(why)))
    return out


class Taker:
    """Stores the rows of one round of one box. The connection sees only the rows of its school; this checks the rest: its own classes, and the people whose data it holds."""

    def __init__(self, c: psycopg.Connection, me: Person, box: dict, off: float) -> None:
        self.c, self.me, self.box, self.off = c, me, box, off
        self.holds = {str(x["person_id"]) for x in c.execute("select person_id from box.holds where box_id = %s", (box["id"],)).fetchall()}
        self.columns: dict[str, dict[str, str]] = {}
        self.ours: dict[str, str] = {}
        self.first, self.now = (box["joined_at"] or datetime.now(UTC)) - timedelta(days=1), datetime.now(UTC)

    def take(self, u: r.Up, row: dict) -> tuple[str, str]:
        self.columns.setdefault(u.table, r._columns(self.c, u.table))
        row = {k: v for k, v in r.by_our_clock(row, u, self.off).items() if k in self.columns[u.table]} | {"school_id": self.me.school_id}
        row.pop("changed_at", None)  # the centre's own times: another box asks for what changed here
        row.pop("came_at", None)
        try:
            row = self.in_time(row, u)
        except (TypeError, ValueError):
            return "refused", "wrong_input"
        person = row.get(u.person) if u.person else None
        if person and str(person) not in self.holds:
            return "refused", "not_of_this_room"
        if u.table == "core.session":
            return self.session(u, row)
        if u.session and row.get(u.session) and (no := self.of_a_lesson(str(row[u.session]))):
            return no
        return getattr(self, u.table.replace(".", "_"), self.plain)(u, row)

    def in_time(self, row: dict, u: r.Up) -> dict:
        """Nothing happened on this box before it was one, and nothing tomorrow. A time from a wrong clock is moved to the nearest one that can be: what happened is not lost for it."""
        for k in u.times:
            if row.get(k):
                at = datetime.fromisoformat(row[k])
                row[k] = max(at, self.first).isoformat() if k == "until" else min(max(at, self.first), self.now).isoformat()
        return row

    def of_a_lesson(self, id: str) -> tuple[str, str] | None:
        """May the box say something about this lesson? None: yes."""
        if id not in self.ours:
            found = self.c.execute("select class_id::text as class from core.session where id = %s", (id,)).fetchone()
            self.ours[id] = "later" if not found else "yes" if found["class"] in self.box["classes"] else "no"
            if self.ours[id] == "no" and self.c.execute("select 1 as here from box.held where session_id = %s and box_id = %s", (id, self.box["id"])).fetchone():
                self.ours[id] = "yes"  # it was held there while the class still belonged to this room
        says = self.ours[id]
        if says == "later":
            self.ours.pop(id)
            return "later", "not_there_yet"
        return None if says == "yes" else ("refused", "not_of_this_room")

    def session(self, u: r.Up, row: dict) -> tuple[str, str]:
        c, id, started = self.c, row["id"], row["state"] != "planned"
        if row.get("teacher_id") and str(row["teacher_id"]) not in self.holds:
            row["teacher_id"] = None
        row["device_id"] = self.box["room_id"] or self.box["device_id"]
        there = c.execute("select s.state, s.class_id::text as class, h.box_id::text as box from core.session s left join box.held h on h.session_id = s.id where s.id = %s for update of s", (id,)).fetchone()
        if str(row["class_id"]) not in self.box["classes"] and not (there and there["box"] == str(self.box["id"])):
            return "refused", "not_of_this_room"
        if row["state"] not in ("planned", "ended") and row.get("lesson_id") and not c.execute("select 1 as here from core.lesson where id = %s and state = 'approved'", (row["lesson_id"],)).fetchone():
            return "later", "lesson_withdrawn"  # taken back meanwhile. The class was held: it is stored as soon as it has ended
        if not there:
            self.insert(u, row)
        elif there["box"] == str(self.box["id"]) or there["state"] == "planned":
            self.update(u, row)
        else:
            c.execute("insert into box.held (school_id, session_id, box_id, both_places) values (%s, %s, %s, true) on conflict (session_id) do update set both_places = true", (self.me.school_id, id, self.box["id"]))
            return "had", "both_places"  # begun in the centre as well: that one stays as it is, and what happened on the box is added to it
        if started:
            c.execute("insert into box.held (school_id, session_id, box_id) values (%s, %s, %s) on conflict (session_id) do nothing", (self.me.school_id, id, self.box["id"]))
        return "saved", ""

    def held_here(self, id: object) -> bool:
        return bool(self.c.execute("select 1 as here from box.held where session_id = %s and box_id = %s and not both_places", (str(id), self.box["id"])).fetchone())

    def classroom_run(self, u: r.Up, row: dict) -> tuple[str, str]:
        there = self.c.execute("select id::text as id from classroom.run where session_id = %s", (row["session_id"],)).fetchone()
        state = self.c.execute("select state from core.session where id = %s", (row["session_id"],)).fetchone()["state"]
        if there and not (self.held_here(row["session_id"]) or state == "planned"):
            return "had", ""
        if there:
            self.update(u, row | {"id": there["id"]})
            return "saved", ""
        if self.c.execute("select 1 as here from classroom.run where code = %s", (row["code"],)).fetchone():
            row["code"] = "".join(secrets.choice(SIGNS) for _ in range(6))  # two places made the same code: the class is over there by now, or nobody joins it here
        self.insert(u, row)
        return "saved", ""

    def classroom_talk(self, u: r.Up, row: dict) -> tuple[str, str]:
        there = self.c.execute("select id::text as id from classroom.talk where session_id = %s", (row["session_id"],)).fetchone()
        if there and not self.held_here(row["session_id"]):
            return "had", ""
        self.update(u, row | {"id": there["id"]}) if there else self.insert(u, row)
        return "saved", ""

    def classroom_answer(self, u: r.Up, row: dict) -> tuple[str, str]:
        return self.newest(u, row)

    def classroom_participant(self, u: r.Up, row: dict) -> tuple[str, str]:
        return self.newest(u, row)

    def classroom_question(self, u: r.Up, row: dict) -> tuple[str, str]:
        return self.newest(u, row)

    def learning_attempt(self, u: r.Up, row: dict) -> tuple[str, str]:
        if no := self.of_a_quiz(row["quiz_id"]):
            return no
        there = self.c.execute("select id::text as id, sent_at from learning.attempt where quiz_id = %s and person_id = %s", (row["quiz_id"], row["person_id"])).fetchone()
        if there and there["id"] != row["id"]:  # he began the same quiz in the centre too: one turn, and handed in is handed in
            if row.get("sent_at") and not there["sent_at"]:
                self.c.execute("update learning.attempt set sent_at = %s where id = %s", (row["sent_at"], there["id"]))
            return "had", ""
        return self.newest(u, row)

    def learning_quiz(self, u: r.Up, row: dict) -> tuple[str, str]:
        """A box shows a quiz question by question and closes it. It makes none, and it opens none again."""
        there = self.c.execute("select state, place, class_id::text as class from learning.quiz where id = %s for update", (row["id"],)).fetchone()
        if not there:
            return "refused", "no_quiz"
        if there["class"] not in self.box["classes"]:
            return "refused", "not_of_this_room"
        if there["place"] != "class" or there["state"] == "closed":
            return "had", ""
        self.update(u, row)
        return "saved", ""

    def of_a_quiz(self, id: object) -> tuple[str, str] | None:
        quiz = self.c.execute("select class_id::text as class from learning.quiz where id = %s", (str(id),)).fetchone()
        return None if quiz and quiz["class"] in self.box["classes"] else ("refused", "not_of_this_room" if quiz else "no_quiz")

    def learning_answer(self, u: r.Up, row: dict) -> tuple[str, str]:
        if no := self.of_a_quiz(row["quiz_id"]):
            return no
        if self.insert(u, row):
            return "saved", ""
        mine = self.c.execute("select 1 as here from learning.answer where id = %s and person_id = %s", (row["id"], row["person_id"])).fetchone()
        return ("had", "") if mine else ("refused", "answered")  # he answered the same question in the centre first: the first answer counts

    def learning_mark(self, u: r.Up, row: dict) -> tuple[str, str]:
        of = self.c.execute("select a.person_id::text as person, z.class_id::text as class from learning.answer a join learning.quiz z on z.id = a.quiz_id where a.id = %s", (row["answer_id"],)).fetchone()
        if not of:
            return "later", "not_there_yet"
        if of["class"] not in self.box["classes"] or of["person"] not in self.holds:
            return "refused", "not_of_this_room"
        if row.get("how") == "teacher":
            return "refused", "only_centre"  # marks by hand are given in the centre (school/boxed/app.py allows none on a box)
        if self.c.execute("select 1 as here from learning.mark where answer_id = %s and how = 'teacher'", (row["answer_id"],)).fetchone():
            return "had", "marked_here"  # the newest mark counts: that of the box would lie over the word of the teacher
        return self.plain(u, row)

    def core_event(self, u: r.Up, row: dict) -> tuple[str, str]:
        row["device_id"] = self.box["device_id"]
        if row.get("kind") not in r.HAPPENS or row["kind"] not in events.kinds():
            return "refused", "no_kind"
        data = row.get("data") or {}
        if row["kind"] == "answer.given" and data.get("quiz") and data.get("question"):
            other = self.c.execute("""select abs(extract(epoch from at - %s::timestamptz)) > 5 as other from learning.answer where quiz_id::text = %s and question_id::text = %s and person_id = %s""",
                                   (row["at"], str(data["quiz"]), str(data["question"]), row["person_id"])).fetchone()
            if other and other["other"] and not self.c.execute("select 1 as here from core.event where id = %s", (row["id"],)).fetchone():
                return "refused", "answered"  # the answer of the centre counts, and it has its own event
        return self.plain(u, row)

    def core_audit(self, u: r.Up, row: dict) -> tuple[str, str]:
        """The log of the centre is one chain: the line gets its place there when it arrives. When it was written on the box stands in it."""
        if self.c.execute("select 1 as here from core.audit where id = %s", (row["id"],)).fetchone():
            return "had", ""
        if row.get("what") not in r.LOGGED or len(json.dumps(row.get("detail") or {})) > 4000:
            return "refused", "no_kind"  # a box writes only what is done on a box into the log of the school
        detail = (row.get("detail") or {}) | {"device": self.me.name, "written": row.get("at")}
        self.c.execute("insert into core.audit (id, school_id, person_id, what, target, detail, n, before_hash, hash) values (%s, %s, %s, %s, %s, %s, 0, '', '')",
                       (row["id"], self.me.school_id, row.get("person_id") if str(row.get("person_id")) in self.holds else None, row["what"], row.get("target", ""), Jsonb(detail)))
        return "saved", ""

    def safety_refused(self, u: r.Up, row: dict) -> tuple[str, str]:
        """A count for each person, hour and call. If the centre has counted the same one too, the greater number stays: what is sent twice would be counted twice if they were added."""
        self.c.execute("""insert into safety.refused as t (id, school_id, person_id, hour, call, n) values (%s, %s, %s, date_trunc('hour', %s::timestamptz), %s, least(greatest(%s::int, 1), 10000))
                          on conflict (school_id, person_id, hour, call) do update set n = greatest(t.n, excluded.n)""",
                       (row["id"], self.me.school_id, row.get("person_id"), row.get("hour"), row.get("call"), row.get("n")))
        return "saved", ""

    def plain(self, u: r.Up, row: dict) -> tuple[str, str]:
        """What happened: once, and never changed."""
        if self.insert(u, row):
            return "saved", ""
        return ("had", "") if self.c.execute(f"select 1 as here from {u.table} where id = %s", (row["id"],)).fetchone() else ("refused", "id_taken")

    def newest(self, u: r.Up, row: dict) -> tuple[str, str]:
        """How something stands on the box now. In a lesson that the centre holds too it is only added, never changed."""
        if self.insert(u, row):
            return "saved", ""
        mine = self.c.execute(f"select 1 as here from {u.table} where id = %s", (row["id"],)).fetchone()
        if mine and (not u.session or self.held_here(row[u.session])):
            self.update(u, row)
            return "saved", ""
        return "had", ""

    def insert(self, u: r.Up, row: dict) -> bool:
        columns = ", ".join(row)
        return self.c.execute(f"insert into {u.table} ({columns}) select {columns} from jsonb_populate_record(null::{u.table}, %s) on conflict do nothing", (Jsonb(row),)).rowcount > 0

    def update(self, u: r.Up, row: dict) -> None:
        sets = [k for k in u.sets if k in row]
        self.c.execute(f"update {u.table} t set ({', '.join(sets)}) = (select {', '.join(sets)} from jsonb_populate_record(null::{u.table}, %s)) where t.id = %s", (Jsonb(row), row["id"]))


@router.post("/centre/down")
@takes_files(megabytes=7)  # the list of what it wants can be long
def down(asks: DownIn, request: Request, me: Person = box_only()) -> DownOut:
    """Table by table, until the answer is full: then the box asks again. A list of ids comes only when the box has another one: it finds what was deleted here (core.tombstone holds the
    same), and also what no longer belongs there because a student left the class."""
    began, tables, room, bytes_ = time.perf_counter(), {}, MOST, 0
    with db.school(me) as c:
        box = _mine(c, me, request, asks)
        inside = r.scope(c, box["classes"], [str(x) for x in (box["device_id"], box["room_id"]) if x])
        _holds(c, me, box, inside)
        name = c.execute("select coalesce((select name from core.device where id = %s), '') as name", (box["room_id"],)).fetchone()["name"]
        for d in r.DOWN:
            have = asks.have.get(d.table, Have())
            if room <= 0:
                break
            if d.door:
                with db.door() as door:
                    tables[d.table] = _table(door, d, inside, have, room)
            else:
                tables[d.table] = _table(c, d, inside, have, room)
            room -= len(tables[d.table].rows)
            bytes_ += sum(r.size(x) for x in tables[d.table].rows)
            if bytes_ > 2_000_000:
                room = 0
        sent = sum(len(t.rows) for t in tables.values())
        c.execute("update box.box set down_at = now() where id = %s", (box["id"],))
        if sent:
            c.execute("insert into box.sync (school_id, box_id, way, sent, saved, waiting, bytes, ms) values (%s, %s, 'down', %s, %s, %s, %s, %s)",
                      (me.school_id, box["id"], sent, sent, asks.waiting, bytes_, round((time.perf_counter() - began) * 1000)))
    return DownOut(tables=tables, more=room <= 0, keep_days=box["keep_days"], room=name, time=datetime.now(UTC))


def _table(c: psycopg.Connection, d: r.Down, inside: dict, have: Have, most: int) -> TableOut:
    out = TableOut()
    if have.want:
        out.rows = [x["row"] for x in r.wanted(c, d, inside, [str(w) for w in have.want[:most]])]
    if len(out.rows) < most and (found := r.changed(c, d, inside, have.at and have.at.isoformat(), have.after and str(have.after), most - len(out.rows))):
        out.rows += [x["row"] for x in found]
        out.at, out.after = found[-1]["at"], UUID(found[-1]["id"])
    mark, ids = r.ids(c, d, inside)
    if mark != have.mark:
        out.ids = ids
    return out


def _holds(c: psycopg.Connection, me: Person, box: dict, inside: dict) -> None:
    """Whose data goes to this box from now on, and whose does not any more."""
    c.execute("insert into box.holds (school_id, box_id, person_id) select %s, %s, unnest(%s::uuid[]) on conflict (box_id, person_id) do update set gone_at = null where box.holds.gone_at is not null",
              (me.school_id, box["id"], inside["people"]))
    c.execute("update box.holds set gone_at = now() where box_id = %s and gone_at is null and person_id <> all(%s::uuid[])", (box["id"], inside["people"]))


# ---- lessons as packages


@router.get("/centre/lessons")
def lessons(request: Request, me: Person = box_only()) -> list[package.Package]:
    """What each approved lesson of its classes needs so that it can be taught without internet. A file is named by its content: the box loads each only once."""
    with db.school(me) as c:
        box = c.execute("select id, (select coalesce(array_agg(class_id::text), '{}') from box.room_class x where x.box_id = box.id) as classes from box.box where id = %s", (request.state.box,)).fetchone()
        return package.packages(c, r.scope(c, box["classes"], [])["lessons"])


@router.get("/centre/file")
def file(avatar: str, path: str, me: Person = box_only()) -> Response:
    """One file of an avatar of this school. It can be loaded in pieces (Range): on a slow line the box goes on where it stopped."""
    with db.school(me) as c:
        if not c.execute("select 1 as here from core.avatar where trainer_id = %s and active", (avatar,)).fetchone():
            raise Refused(404, "There is no such avatar.", code="no_avatar")
        of = re.match(r"school/([^/]+)/", path)  # a lesson of a school that he has spoken: only of this school
        if of and not (tidy_id(of[1]) and c.execute("select 1 as here from core.lesson where id = %s and state = 'approved'", (of[1],)).fetchone()):
            raise Refused(404, "There is no such file.", code="no_file")
        text = package.made(c, avatar, path)
    if text is not None:
        return Response(text, media_type="application/octet-stream")
    found = package.file(avatar, path)
    if not found:
        raise Refused(404, "There is no such file.", code="no_file")
    return FileResponse(found, media_type="application/octet-stream")
