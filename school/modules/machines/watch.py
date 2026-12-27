"""The watch: every minute while the service runs it looks at everything (look.py), keeps the state and since when, counts the day, and raises the alarms.

An alarm is kept in machines.alarm and shown on the page, nowhere else: in this first version nothing is sent outside this PC.
One open alarm for each thing. When the thing is well again the alarm is marked "over", and still waits until our admin has read and acknowledged it.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from school import db
from school.people import Person

from . import look, money
from . import proof as proofs

EVERY = 60  # seconds between two looks
KEEP_DAYS = 400  # the counts of a day, then they go
_lock = threading.Lock()  # one look at a time in this service: the watch and "check now" never write at the same moment


@contextmanager
def connection(me: Person | None = None) -> Iterator[psycopg.Connection]:
    """Only after the guard of the page, or for the watch itself: the one role that reads and writes the tables of this module."""
    with db.platform() as c:
        c.execute("select set_config('role', 'school_machines', true), set_config('app.person', %s, true)", (me.id if me else "",))
        yield c


def wanted(seen: list[look.Seen], near: str) -> dict[tuple[str, str], tuple[str, str]]:
    """(kind, about) -> (level, why) of every alarm that the things now call for."""
    out: dict[tuple[str, str], tuple[str, str]] = {}
    for s in seen:
        if s.what == "memory" and s.state in ("slow", "down"):
            out[("memory", "memory")] = ("urgent" if s.state == "down" else "warn", s.why)
        elif s.what == "disk" and s.state in ("slow", "down"):
            out[("disk", "disk")] = ("urgent" if s.state == "down" else "warn", s.why)
        elif s.what == "modal" and s.why == "run_too_long":
            out[("gpu_long", "modal")] = ("urgent", s.why)
        elif s.state == "down" and s.group != "pc":
            out[("down", s.what)] = ("urgent", s.why)
    if near:
        out[("money", "modal")] = ("urgent" if near == "very_near" else "warn", near)
    return out


def save(seen: list[look.Seen], near: str = "", c: psycopg.Connection | None = None) -> None:
    """The states with since when, the count of the day, and the alarms: raised, made more urgent, over, or back again."""
    with _lock, (connection() if c is None else _same(c)) as c:
        for s in seen:
            c.execute("""insert into machines.state (what, state, why, since, checked_at, numbers) values (%(what)s, %(state)s, %(why)s, now(), now(), %(numbers)s)
                         on conflict (what) do update set state = excluded.state, why = excluded.why, numbers = excluded.numbers, checked_at = now(),
                           since = case when machines.state.state = excluded.state then machines.state.since else now() end""",
                      {"what": s.what, "state": s.state, "why": s.why, "numbers": Jsonb(s.numbers)})
            if s.state != "not_set_up":
                c.execute("""insert into machines.day (what, day, checks, good) values (%s, current_date, 1, %s)
                             on conflict (what, day) do update set checks = machines.day.checks + 1, good = machines.day.good + excluded.good""",
                          (s.what, int(s.state in ("works", "slow"))))
        c.execute("delete from machines.day where day < current_date - %s", (KEEP_DAYS,))
        now = wanted(seen, near)
        for (kind, about), (level, why) in now.items():
            c.execute("""insert into machines.alarm (kind, about, level, why) values (%s, %s, %s, %s)
                         on conflict (kind, about) where acknowledged_at is null do update
                           set level = case when excluded.level = 'urgent' then 'urgent' else machines.alarm.level end, why = excluded.why, cleared_at = null""",
                      (kind, about, level, why))
        looked = {s.what for s in seen} | {"modal"}
        for row in c.execute("select id, kind, about from machines.alarm where acknowledged_at is null and cleared_at is null and not practice").fetchall():
            if (row["kind"], row["about"]) not in now and (row["about"] in looked or row["kind"] in ("memory", "disk")):
                c.execute("update machines.alarm set cleared_at = now() where id = %s", (row["id"],))


@contextmanager
def _same(c: psycopg.Connection) -> Iterator[psycopg.Connection]:
    yield c


def look_now() -> list[look.Seen]:
    """Everything, saved: the watch, and "check now" on the page. With the newest real proof of Modal's lists, if there was one."""
    seen = look.everything(proofs.last())
    save(seen, money.nearness())
    return seen


class Watch:
    """A thread of the service. It ends with the service; a mistake in one look is written into the log of the service, and the next look comes all the same."""

    def __init__(self) -> None:
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> None:
        if self.thread or "pytest" in sys.modules or os.environ.get("MACHINES_WATCH") == "0":  # the tests look by themselves
            return
        self.thread = threading.Thread(target=self._run, name="machines-watch", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()

    def _run(self) -> None:
        while not self.stopping.is_set():
            try:
                look_now()
            except Exception:  # noqa: BLE001
                logging.getLogger("school").exception("machines: one look failed")
            self.stopping.wait(EVERY)


WATCH = Watch()


def stale(seconds: float = 90) -> bool:
    """True when nothing was looked at for so long: then a page that opens looks first."""
    with connection() as c:
        row = c.execute("select max(checked_at) as at from machines.state").fetchone()
    return row["at"] is None or (datetime.now(row["at"].tzinfo) - row["at"]).total_seconds() > seconds
