"""The channel to the screens of a session: one WebSocket each, `/classroom/live/<session>`.

A browser cannot send headers there, so `POST /classroom/ticket` gives a ticket that is valid once and for 30 seconds. Every message has a number and stays in
classroom.message: after a broken line a screen says the last number it got and receives the rest. A new message rings a bell, so a screen gets it at once;
without the bell it would still come within half a second.
"""
from __future__ import annotations

import asyncio
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass

import psycopg
from fastapi import WebSocket, WebSocketDisconnect
from psycopg.types.json import Jsonb

from school import db
from school.people import Person

SCREENS = ("board", "console", "student")
# Which messages a screen gets besides those for all.
FOR = {"board": ("all", "board"), "console": ("all", "teacher"), "student": ("all", "students")}
TICKET_SECONDS = 30


@dataclass(frozen=True)
class Ticket:
    person: Person
    session: str
    screen: str
    until: float


_tickets: dict[str, Ticket] = {}
_lock = threading.Lock()
# session id: the screens that listen now, each with its loop and its bell
_bells: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = {}


def ticket(person: Person, session: str, screen: str) -> str:
    """Valid once and for 30 seconds. Only its hash is kept, and only in memory."""
    plain = secrets.token_urlsafe(24)
    with _lock:
        now = time.monotonic()
        for key in [k for k, t in _tickets.items() if t.until < now]:
            del _tickets[key]
        _tickets[hashlib.sha256(plain.encode()).hexdigest()] = Ticket(person, session, screen, now + TICKET_SECONDS)
    return plain


def use(plain: str, session: str) -> Ticket | None:
    with _lock:
        found = _tickets.pop(hashlib.sha256(plain.encode()).hexdigest(), None)
    return found if found and found.session == session and found.until >= time.monotonic() else None


def send(c: psycopg.Connection, session_id: str, kind: str, data: dict | None = None, to: str = "all") -> int | None:
    """Into the channel of a session, in the transaction of the caller. Returns the number of the message; None: this session has no running class."""
    row = c.execute("update classroom.run set seq = seq + 1 where session_id = %s returning seq, school_id", (str(session_id),)).fetchone()
    if not row:
        return None
    c.execute("insert into classroom.message (school_id, session_id, n, kind, data, to_whom) values (%s, %s, %s, %s, %s, %s)",
              (row["school_id"], str(session_id), row["seq"], kind, Jsonb(data or {}), to))
    later(str(session_id))
    return int(row["seq"])


def ring(session_id: str) -> None:
    """After the transaction: every screen of the session looks at once."""
    for loop, bell in list(_bells.get(str(session_id), ())):
        try:
            loop.call_soon_threadsafe(bell.set)
        except RuntimeError:  # its loop has ended
            pass


def later(session_id: str) -> None:
    """For a caller that cannot ring after its own transaction (another module): the bell rings a moment later too."""
    for wait in (0.05, 0.25):
        threading.Timer(wait, ring, (session_id,)).start()


def since(person: Person, session_id: str, after: int, screen: str) -> list[dict]:
    with db.school(person) as c:
        rows = c.execute("""select n, kind, data, extract(epoch from clock_timestamp() - at)::float as age from classroom.message
                            where session_id = %s and n > %s and (to_whom = any(%s) or to_whom = %s) order by n limit 500""",
                         (session_id, after, list(FOR[screen]), person.id)).fetchall()
    # age: seconds since it was sent. A screen that comes back after a broken line gets what it missed, but does not play an old answer again.
    return [{"n": r["n"], "kind": r["kind"], "data": r["data"], "age": round(r["age"], 2)} for r in rows]


def newest(person: Person, session_id: str) -> int:
    """The number of the last message: a screen that opens begins after it, so nothing old plays again."""
    with db.school(person) as c:
        return c.execute("select coalesce(max(n), 0) as n from classroom.message where session_id = %s", (session_id,)).fetchone()["n"]


async def serve(socket: WebSocket, session_id: str, plain: str, after: int) -> None:
    found = use(plain, session_id)
    if not found:
        await socket.close(code=4401, reason="The ticket is not valid. Ask for a new one.")
        return
    await socket.accept()
    loop, bell, gone = asyncio.get_running_loop(), asyncio.Event(), asyncio.Event()
    _bells.setdefault(session_id, set()).add((loop, bell))

    async def listen() -> None:
        """A screen sends nothing but may close: then this one ends too."""
        try:
            while True:
                await socket.receive_text()
        except (WebSocketDisconnect, RuntimeError, OSError):
            gone.set()
            bell.set()

    ear = asyncio.create_task(listen())
    try:
        # after < 0: a screen that opens now. It loads the state of the lesson itself and gets only what comes from now on.
        last = after if after >= 0 else await asyncio.to_thread(newest, found.person, session_id)
        await socket.send_json({"n": 0, "kind": "hello", "data": {"screen": found.screen, "from": last}})
        while not gone.is_set():
            for message in await asyncio.to_thread(since, found.person, session_id, last, found.screen):
                await socket.send_json(message)
                last = message["n"]
            try:
                await asyncio.wait_for(bell.wait(), 0.5)
            except TimeoutError:
                pass
            bell.clear()
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        ear.cancel()
        _bells.get(session_id, set()).discard((loop, bell))
