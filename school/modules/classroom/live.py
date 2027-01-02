"""The channel to the screens of a session: one WebSocket each, `/classroom/live/<session>`.

A browser cannot send headers there, so `POST /classroom/ticket` gives a ticket that is valid once and for 30 seconds. Every message has a number and stays in
classroom.message: after a broken line a screen says the last number it got and receives the rest.

A message is heard in every copy of the service: the database itself calls out the session when the transaction of the message is saved (NOTIFY), and one line of each copy listens.
Then one look into the database serves all screens of this class (Room). While that line is away, every room looks by itself twice a second.

The pictures of his live face go the same way, outside of the numbers: {"n": 0, "kind": "face", "data": {...}}, then the JPEG. A screen gets them only after it has said
{"face": "full"} or {"face": "half"} (small ones, half as many, for a phone or a weak line); nothing of them is kept, and a slow screen loses the oldest ones first.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import psycopg
from fastapi import WebSocket, WebSocketDisconnect
from psycopg.types.json import Jsonb

from school import db
from school.people import Person

log = logging.getLogger("school.classroom")
SCREENS = ("board", "console", "student")
# Which messages a screen gets besides those for all.
FOR = {"board": ("all", "board"), "console": ("all", "teacher"), "student": ("all", "students")}
TICKET_SECONDS = 30
CALL = "school_live"
DEAF, HEARS = 0.5, 10.0  # seconds after which a room looks by itself: without the line that listens, and with it
MOST = 500  # messages in one look


@dataclass(frozen=True)
class Ticket:
    person: Person
    session: str
    screen: str


@dataclass(eq=False)
class Listener:
    """A screen that listens now."""

    loop: asyncio.AbstractEventLoop
    bell: asyncio.Event
    face: str = "none"
    pictures: deque = field(default_factory=lambda: deque(maxlen=150))
    who: tuple[str, ...] = ()  # the messages for it: to all, to its kind of screen, to this person
    waiting: deque = field(default_factory=deque)  # (number, text)


_lock = threading.Lock()
_bells: dict[str, set[Listener]] = {}  # by session
_others: dict[str, list[Callable[[], None]]] = {}  # by session: who else hears the bell (bridge.py)
on_open: list[Callable[[Person, str], None]] = []  # told when the big screen or the console of a class opens in this copy of the service (bridge.py)


def ticket(person: Person, session: str, screen: str) -> str:
    """Valid once and for 30 seconds, in every copy of the service. Only its hash is kept."""
    plain = secrets.token_urlsafe(24)
    who = asdict(person) | {"roles": sorted(person.roles), "positions": sorted(person.positions)}
    with db.door() as c:
        c.execute("delete from classroom.ticket where until < now()")
        c.execute("insert into classroom.ticket (token, session_id, screen, person, until) values (%s, %s, %s, %s, now() + make_interval(secs => %s))",
                  (hashlib.sha256(plain.encode()).hexdigest(), session, screen, Jsonb(who), TICKET_SECONDS))
    return plain


def use(plain: str, session: str) -> Ticket | None:
    with db.door() as c:
        found = c.execute("delete from classroom.ticket where token = %s returning session_id, screen, person, until >= now() as valid", (hashlib.sha256(plain.encode()).hexdigest(),)).fetchone()
    if not found or not found["valid"] or str(found["session_id"]) != session:
        return None
    who = found["person"]
    return Ticket(Person(**who | {"roles": frozenset(who["roles"]), "positions": frozenset(who["positions"])}), session, found["screen"])


def send(c: psycopg.Connection, session_id: str, kind: str, data: dict | None = None, to: str = "all") -> int | None:
    """Into the channel of a session, in the transaction of the caller. Returns the number of the message; None: this session has no running class."""
    row = c.execute("update classroom.run set seq = seq + 1 where session_id = %s returning seq, school_id", (str(session_id),)).fetchone()
    if not row:
        return None
    c.execute("insert into classroom.message (school_id, session_id, n, kind, data, to_whom) values (%s, %s, %s, %s, %s, %s)",
              (row["school_id"], str(session_id), row["seq"], kind, Jsonb(data or {}), to))
    c.execute("select pg_notify(%s, %s)", (CALL, str(session_id)))  # heard when the caller's transaction is saved, and not at all when it is not
    return int(row["seq"])


def ring(session_id: str) -> None:
    """After the transaction: every screen of the session in this copy looks at once, a moment before the database calls."""
    with _lock:
        room, others = _rooms.get(str(session_id)), list(_others.get(str(session_id), ()))
    if room:
        _wake(room)
    for bell in others:
        bell()


def _wake(one: Listener | Room) -> None:
    try:
        one.loop.call_soon_threadsafe(one.bell.set)
    except RuntimeError:  # its loop has ended
        pass


def listen(session_id: str, bell: Callable[[], None]) -> None:
    with _lock:
        _others.setdefault(str(session_id), []).append(bell)
    _ear.open()


def unlisten(session_id: str, bell: Callable[[], None]) -> None:
    with _lock:
        there = _others.get(str(session_id), [])
        if bell in there:
            there.remove(bell)
        if not there:
            _others.pop(str(session_id), None)


def watched(session_id: str) -> bool:
    """Whether a screen of this class is open in this copy of the service. All of one class are in the same one (deploy/school/Caddyfile)."""
    return bool(_bells.get(str(session_id)))


def push(session_id: str, words: dict, jpeg: bytes) -> None:
    """One picture of his live face to every screen that wants it in this size."""
    size = "half" if words.get("small") else "full"
    for one in list(_bells.get(str(session_id), ())):
        if one.face == size:
            one.pictures.append((words, jpeg))
            _wake(one)


class Ear(threading.Thread):
    """The line of this copy that hears the calls of the database. It is there only while a screen or a face is."""

    def __init__(self) -> None:
        super().__init__(name="classroom-ear", daemon=True)
        self.hears = False

    def run(self) -> None:
        while _rooms or _others:
            try:
                # not one of the pool: this line stays open for the whole day and belongs to no school
                with psycopg.connect(db.address(), autocommit=True) as c:
                    c.execute(f"listen {CALL}")
                    self.hears = True
                    for session in {*list(_rooms), *list(_others)}:  # what was said before this line was there
                        ring(session)
                    while _rooms or _others:
                        for call in c.notifies(timeout=5):
                            ring(call.payload)
            except psycopg.Error as e:
                log.warning("the line that hears the live messages is away, every class looks by itself: %s", type(e).__name__)
                self.hears = False
                time.sleep(2)
        self.hears = False


class _Ear:
    """The one that listens now, or none."""

    def __init__(self) -> None:
        self.now: Ear | None = None

    def open(self) -> None:
        with _lock:
            if self.now is None or not self.now.is_alive():
                self.now = Ear()
                self.now.start()

    @property
    def hears(self) -> bool:
        if self.now is not None and not self.now.is_alive():
            self.open()  # it ended in the moment in which this class began
        return bool(self.now and self.now.hears)


_ear = _Ear()


class Room:
    """All screens of one class in this copy of the service, and the one look into the database for all of them."""

    def __init__(self, session: str, school: str, read: int) -> None:
        self.session, self.school, self.read = session, school, read  # read: the number of the last message that was handed out
        self.loop, self.bell = asyncio.get_running_loop(), asyncio.Event()
        self.task = self.loop.create_task(self._work())

    def close(self) -> None:
        try:
            self.loop.call_soon_threadsafe(self.task.cancel)
        except RuntimeError:  # its loop has ended, and the task with it
            pass

    def _look(self) -> list[dict]:
        with db.school_by_id(self.school) as c:
            return _rows(c, self.session, self.read)

    async def _work(self) -> None:
        while True:  # until the last screen closes it (serve)
            self.bell.clear()
            try:
                rows = await asyncio.to_thread(self._look)
            except Exception as e:  # noqa: BLE001 - the screens keep their line; what was said meanwhile comes when the database is there again
                log.warning("a class could not read its messages: %s", type(e).__name__)
                rows = []
            for r in rows:
                text, self.read = _text(r), r["n"]
                for one in list(_bells.get(self.session, ())):
                    if r["to_whom"] in one.who:
                        one.waiting.append((r["n"], text))
                        _wake(one)
            if len(rows) < MOST:
                try:
                    await asyncio.wait_for(self.bell.wait(), HEARS if _ear.hears else DEAF)
                except TimeoutError:
                    pass


_rooms: dict[str, Room] = {}  # by session


def _rows(c: psycopg.Connection, session_id: str, after: int) -> list[dict]:
    return c.execute("""select n, kind, data, to_whom, extract(epoch from clock_timestamp() - at)::float as age from classroom.message
                        where session_id = %s and n > %s order by n limit %s""", (session_id, after, MOST)).fetchall()


def _message(r: dict) -> dict:
    # age: seconds since it was sent. A screen that comes back after a broken line gets what it missed, but does not play an old answer again.
    return {"n": r["n"], "kind": r["kind"], "data": r["data"], "age": round(r["age"], 2)}


def _text(r: dict) -> str:
    return json.dumps(_message(r), separators=(",", ":"), ensure_ascii=False)


def since(person: Person, session_id: str, after: int, screen: str) -> list[dict]:
    """What one screen missed: when it comes back, and for the face (bridge.py)."""
    with db.school(person) as c:
        return [_message(r) for r in c.execute("""select n, kind, data, extract(epoch from clock_timestamp() - at)::float as age from classroom.message
                                                  where session_id = %s and n > %s and to_whom = any(%s) order by n limit %s""",
                                               (session_id, after, [*FOR[screen], person.id], MOST)).fetchall()]


def newest(person: Person, session_id: str) -> int:
    """The number of the last message: a screen that opens begins after it, so nothing old plays again."""
    with db.school(person) as c:
        return c.execute("select coalesce(max(n), 0) as n from classroom.message where session_id = %s", (session_id,)).fetchone()["n"]


async def serve(socket: WebSocket, session_id: str, plain: str, after: int) -> None:
    found = await asyncio.to_thread(use, plain, session_id)
    if not found:
        await socket.close(code=4401, reason="The ticket is not valid. Ask for a new one.")
        return
    await socket.accept()
    loop, bell, gone = asyncio.get_running_loop(), asyncio.Event(), asyncio.Event()
    me = Listener(loop, bell, who=(*FOR[found.screen], found.person.id))

    async def listen() -> None:
        """A screen says only how it wants his face. It may close: then this one ends too."""
        try:
            while True:
                try:
                    said = json.loads(await socket.receive_text())
                except ValueError:
                    continue
                if isinstance(said, dict) and said.get("face") in ("full", "half", "none"):
                    me.face = said["face"]
                    me.pictures.clear()
        except (WebSocketDisconnect, RuntimeError, OSError):
            gone.set()
            bell.set()

    ear = asyncio.create_task(listen())
    try:
        there = await asyncio.to_thread(newest, found.person, session_id)
        # after < 0: a screen that opens now. It loads the state of the lesson itself and gets only what comes from now on.
        last = after if after >= 0 else there
        _bells.setdefault(session_id, set()).add(me)  # from here to the next `await` nobody else has a turn: the room is there, and it has this screen
        if not (room := _rooms.get(session_id)):
            room = _rooms[session_id] = Room(session_id, found.person.school_id, there)
        handed = room.read
        _ear.open()
        await socket.send_json({"n": 0, "kind": "hello", "data": {"screen": found.screen, "from": last}})
        if found.screen != "student":
            for tell in on_open:
                loop.run_in_executor(None, tell, found.person, session_id)
        while last < handed and not gone.is_set():  # what the room had handed out before this screen came
            rows = await asyncio.to_thread(since, found.person, session_id, last, found.screen)
            for message in rows:
                await socket.send_json(message)
                last = message["n"]
            if len(rows) < MOST:
                break
        while not gone.is_set():
            bell.clear()
            while me.waiting:
                n, text = me.waiting.popleft()
                if n > last:
                    await socket.send_text(text)
                    last = n
            for _ in range(min(len(me.pictures), 10)):
                words, jpeg = me.pictures.popleft()
                await socket.send_json({"n": 0, "kind": "face", "data": words})
                await socket.send_bytes(jpeg)
            if not me.waiting and not me.pictures:
                await bell.wait()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        ear.cancel()
        screens = _bells.get(session_id, set())
        screens.discard(me)
        if not screens:  # the last one out closes the room
            _bells.pop(session_id, None)
            if room := _rooms.pop(session_id, None):
                room.close()
