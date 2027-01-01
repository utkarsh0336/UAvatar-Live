"""The report of the day goes up by itself (task 6.4): in the evening, at the time of the school, from every teacher to the class in charge and from there to the principal.

Until now somebody had to press a button for it; who wants to add a note still does, before or after. The report itself is never kept: it is counted whenever it is opened
(build.day), so a lesson that ends later is in it too. What is kept is that it went up, with the mark that nobody pressed the button (`by_itself`). The trustee reads the totals of a
day when it is over, as before, and no group under ten.

    GET/PUT /reports/evening    at what time, or not at all (the office)
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime, time

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel

from school import db, events
from school.people import Person, need
from school.problems import Refused

from . import count

router = APIRouter()
log = logging.getLogger("school")
EVERY = 600  # seconds between two looks
USUAL = time(18, 0)
_end = threading.Event()


class Evening(BaseModel):
    at: str = USUAL.strftime("%H:%M")
    on: bool = True


def setting(c: psycopg.Connection) -> Evening:
    row = c.execute("select starts, is_on from reports.evening").fetchone()
    return Evening(at=row["starts"].strftime("%H:%M"), on=row["is_on"]) if row else Evening()


@router.get("/evening")
def read(me: Person = need("teacher", "school_admin")) -> Evening:
    with db.school(me) as c:
        return setting(c)


@router.put("/evening")
def choose(new: Evening, me: Person = need("school_admin")) -> Evening:
    try:
        at = time.fromisoformat(new.at)
    except ValueError:
        at = time(0)
    if not time(12, 0) <= at <= time(23, 0):
        raise Refused(422, "Choose a time between 12:00 and 23:00.", code="wrong_hour")
    with db.school(me) as c:
        c.execute("insert into reports.evening (school_id, starts, is_on) values (%s, %s, %s) on conflict (school_id) do update set starts = excluded.starts, is_on = excluded.is_on", (me.school_id, at, new.on))
        events.audit(c, me, "report.evening", "", at=at.strftime("%H:%M"), kind="on" if new.on else "off")
        return setting(c)


def school(school_id: str, now: datetime) -> int:
    """Lets the reports of this day go up in one school; how many. Who sent his own by hand keeps it, with its note."""
    with db.school_by_id(school_id) as c:
        want = setting(c)
        clock = c.execute("select %s::timestamptz at time zone %s as at", (now, count.zone(c))).fetchone()["at"]
        if not want.on or clock.time() < time.fromisoformat(want.at):
            return 0
        day = clock.date()
        classes = [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()]
        held = count.held(c, classes, day, day)
        if not held:
            return 0
        teachers = {s["teacher"] for s in held if s["teacher"]}
        in_charge = {r["person"] for r in c.execute("select distinct in_charge::text as person from core.class where id = any(%s::uuid[]) and in_charge is not null", (sorted({s["class"] for s in held}),)).fetchall()}
        principal = c.execute("""select p.id::text as person from core.person p join core.role r on r.person_id = p.id where r.role = 'school_admin' and p.left_on is null
                                 order by r.position = 'principal' desc, p.id limit 1""").fetchone()
        rows = [("teacher", p) for p in teachers] + [("class", p) for p in in_charge] + ([("school", principal["person"])] if principal else [])
        return sum(c.execute("""insert into reports.sent (school_id, day, level, person_id, by_itself) select %(s)s, %(day)s, %(level)s, %(p)s, true
                                where %(level)s <> 'school' or not exists (select from reports.sent x where x.day = %(day)s and x.level = 'school')
                                on conflict (school_id, day, level, person_id) do nothing""", {"s": school_id, "day": day, "level": level, "p": p}).rowcount for level, p in rows)


def look(now: datetime | None = None) -> int:
    """All schools, one after the other; a fault in one never stops the others."""
    now, sent = now or datetime.now(UTC), 0
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active'").fetchall()]
    for id in schools:
        try:
            sent += school(id, now)
        except Exception:
            log.exception("reports: the reports of the day of a school could not go up")
    return sent


def _run() -> None:
    while not _end.wait(EVERY):
        try:
            look()
        except Exception:
            log.exception("reports: the look for the reports of the day failed")


@asynccontextmanager
async def start(_):
    """SCHOOL_DAILY=0 leaves it out (the tests call `look` themselves)."""
    thread = None
    if os.environ.get("SCHOOL_DAILY", "1") != "0":
        _end.clear()
        thread = threading.Thread(target=_run, name="reports-evening", daemon=True)
        thread.start()
    yield
    _end.set()
    if thread:
        await asyncio.to_thread(thread.join, 5)
