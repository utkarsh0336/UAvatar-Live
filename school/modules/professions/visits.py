"""The visits of the demo class: one row for each, without a name, an address or a word that was asked. Who may begin how many, and when a row goes.

A visitor has no sign-in, so the limit for one visitor counts the beginnings from his address, in the memory of this service only and as a hash with a salt that
nobody knows and that is new after each start: the address itself is written nowhere. The limit for the whole app counts the rows.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import math
import secrets
import threading
import time
from collections import deque
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager, suppress
from uuid import UUID

import psycopg

from school import db
from school.problems import Refused

from . import demo

MOST_QUESTIONS = 30  # in one demo class
MOST_FROM_ONE = 40  # demo classes an hour from one address: a whole class behind one line can try it
MOST_VISITS_AN_HOUR = 600  # for this whole app: open calls must not fill the database
OPEN_HOURS = 3  # a demo class can be asked and ended this long after it began
KEEP_DAYS = 8  # then its row is deleted; the pages count the last 7 days
HOUR = 3600.0
MOST_ADDRESSES = 5000

_salt = secrets.token_bytes(16)
_begun: dict[bytes, deque[float]] = {}
_lock = threading.Lock()


def _key(address: str) -> bytes:
    try:
        ip = ipaddress.ip_address(address)
        if ip.version == 6 and not ip.ipv4_mapped:
            address = str(ipaddress.ip_network((ip, 64), strict=False))  # one house has a whole /64 of them
        elif ip.version == 6:
            address = str(ip.ipv4_mapped)
    except ValueError:
        pass
    return hashlib.blake2b(address.encode(), key=_salt, digest_size=16).digest()


def _too_many(say: str, code: str, seconds: float) -> Refused:
    wait = max(1, math.ceil(seconds))
    minutes = math.ceil(wait / 60)
    return Refused(429, say, f"Try again in {minutes} minute{'s' if minutes > 1 else ''}.", code=code, wait=wait)


@contextmanager
def _place(address: str) -> Iterator[None]:
    """One beginning of this visitor. It counts only if it really began."""
    key, now = _key(address), time.monotonic()
    with _lock:
        for k in [k for k, times in _begun.items() if not times or times[-1] < now - HOUR]:
            del _begun[k]
        times = _begun.setdefault(key, deque())
        while times and times[0] < now - HOUR:
            times.popleft()
        if len(times) >= MOST_FROM_ONE:
            raise _too_many("You began many demo classes in one hour.", "too_many_from_you", times[0] + HOUR - now)
        if len(_begun) > MOST_ADDRESSES:
            del _begun[min((k for k in _begun if k != key), key=lambda k: _begun[k][-1] if _begun[k] else 0)]
        times.append(now)
    try:
        yield
    except BaseException:
        with _lock:
            if now in times:
                times.remove(now)
        raise


def clear() -> int:
    """Deletes the rows that are older than KEEP_DAYS; how many they were."""
    with db.visitor() as c:
        return c.execute("delete from professions.visit where started_at < now() - make_interval(days => %s)", (KEEP_DAYS,)).rowcount


@asynccontextmanager
async def keeping(_):
    """At the start of the service and then every hour: what the page promises ("after 8 days this is deleted") does not wait for the next visitor. A mistake here never stops the service."""
    async def work() -> None:
        while True:
            try:
                await asyncio.to_thread(clear)
            except Exception:
                logging.getLogger("school.professions").exception("professions: the old demo classes could not be deleted")
            await asyncio.sleep(HOUR)

    task = asyncio.create_task(work())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def begin(address: str, language: str) -> dict:
    with _place(address), db.visitor() as c:
        full = c.execute("""select extract(epoch from started_at + interval '1 hour' - now())::float as wait from professions.visit
                            where started_at > now() - interval '1 hour' order by started_at desc offset %s limit 1""", (MOST_VISITS_AN_HOUR - 1,)).fetchone()
        if full:  # the place is free when the oldest of the last MOST_VISITS_AN_HOUR is an hour old
            raise _too_many("Too many demo classes at the moment.", "too_many_visits", full["wait"])
        return c.execute("insert into professions.visit (language) values (%s) returning id, language", (language,)).fetchone()


def _open(c: psycopg.Connection, id: UUID) -> dict:
    row = c.execute("""select id, questions, extract(epoch from now() - started_at)::float as seconds from professions.visit
                       where id = %s and started_at > now() - make_interval(hours => %s) for update""", (id, OPEN_HOURS)).fetchone()
    if not row:
        raise Refused(404, "This demo class has ended.", "Start a new one.", code="no_visit")
    return row


def question(id: UUID) -> int:
    """Counts one question; how many are left."""
    with db.visitor() as c:
        row = _open(c, id)
        if row["questions"] >= MOST_QUESTIONS:
            raise Refused(429, "That was the last question of this demo class.", "Start a new demo class to ask more.", code="too_many_questions")
        c.execute("update professions.visit set questions = questions + 1 where id = %s", (id,))
    return MOST_QUESTIONS - row["questions"] - 1


def end(id: UUID, steps: int) -> None:
    """How far the visitor came, as his page says, but never further than the time since the beginning allows."""
    with db.visitor() as c:
        steps = min(steps, demo.steps_in(_open(c, id)["seconds"]))
        c.execute("update professions.visit set ended_at = coalesce(ended_at, now()), steps = greatest(steps, %s) where id = %s", (steps, id))


def numbers() -> dict:
    """Only totals of the last 7 days."""
    with db.visitor() as c:
        return c.execute("""select count(*) as week, count(*) filter (where steps >= %s) as finished, coalesce(sum(questions), 0) as questions
                            from professions.visit where started_at > now() - interval '7 days'""", (len(demo.lesson()["steps"]),)).fetchone()
