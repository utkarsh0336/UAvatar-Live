"""The watch: twice a minute while the service runs it looks at everything (look.py), keeps the state and since when, counts the day, and raises the alarms.

An alarm is one event with a beginning and an end. It begins when something falls and ends when that is really well again; our admin reads and acknowledges it in
between or afterwards, and it stays acknowledged as long as the same fault lasts. The next time is a new event and a new alarm. Kept in machines.alarm and shown on
the page and as a number on his start page; in this first version nothing is sent outside this PC.

While the database is away nothing can be written into it. Then each look goes into a small file beside it (keep.py: outage.jsonl) and is taken in as soon as it is
back, with its own time: so an outage of the database itself is counted, and its alarm says when it really began and ended.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import PoolTimeout

from school import db
from school.people import Person
from school.settings import practice

from . import keep, look, money, places
from . import proof as proofs

EVERY = 30  # seconds between two looks: together with the page, which asks four times a minute, what falls is seen there within a minute
KEEP_DAYS = 400  # the counts of a day and the places that have ended, then they go
WAS_ON = 600  # seconds: a service that was on so short a while ago and does not answer now has fallen; otherwise it is only off
OUTAGE = "outage.jsonl"
COUNTED = ("school", "module1")  # the groups whose answers count for the availability
SHORT, SHORT_ON_A_SERVER = 300, 60  # seconds without a pause until a shortage of memory is an alarm, and until it is over: on a practice PC it comes and goes all day
PAUSE = 150  # seconds without any look: then nobody knows whether there was a pause
MARGIN = 0.03  # memory and disk are well again only a little above the line, so that one shortage is one alarm and not twenty
MAY_RUN = ("run_too_long", "something_runs", "end_not_proven", "look_unclear")
_lock = threading.RLock()  # one look at a time in this service: the watch and "check now" never write at the same moment
_before: dict[str, tuple[str, datetime]] = {}  # what -> state and time of the last look, also while the database is away

log = logging.getLogger("school")


@contextmanager
def connection(me: Person | None = None) -> Iterator[psycopg.Connection]:
    """Only after the guard of the page, or for the watch itself: the one role that reads and writes the tables of this module."""
    with db.platform() as c:
        c.execute("select set_config('role', 'school_machines', true), set_config('app.person', %s, true)", (me.id if me else "",))
        yield c


# --- the alarms ----------------------------------------------------------------------------------------------------------------------------------
def wanted(seen: list[look.Seen], near: str | None) -> dict[tuple[str, str], tuple[str, str]]:
    """(kind, about) -> (level, why) of every alarm that the things now call for."""
    out: dict[tuple[str, str], tuple[str, str]] = {}
    for s in seen:
        if s.what in ("memory", "disk"):
            if s.state in ("slow", "down") and s.why != "check_failed":
                out[(s.what, s.what)] = ("urgent" if s.state == "down" else "warn", s.why)
        elif s.state != "down" or s.group == "pc":
            continue
        elif s.what == "modal" and s.why in MAY_RUN:
            out[("may_run", "modal")] = ("urgent", s.why)
        elif s.what == "ledger":
            out[("ledger", "ledger")] = ("urgent", s.why)
        else:
            out[("down", s.what)] = ("urgent", s.why)
    if near:
        out[("money", "modal")] = ("urgent" if near == "very_near" else "warn", near)
    return out


def over(kind: str, about: str, things: dict[str, look.Seen], near: str | None) -> bool:
    """An alarm that nothing calls for any more has ended only if somebody really looked and found it well: "not checked" ends nothing."""
    if kind == "money":
        return near == ""
    s = things.get(about)
    if s is None or s.state in ("not_checked", "down") and s.what != "modal":
        return False
    if kind in ("memory", "disk"):
        share, line = s.numbers.get("free_share"), look.MEMORY_LOW if kind == "memory" else look.DISK_LOW[0]
        return s.state == "works" and (share is None or share >= line + MARGIN)
    if s.what == "modal":  # modal.py has decided it: "may still run" is gone only after a real look; "not checked" is then its normal state
        return s.state != "down"
    return True


def _alarms(c: psycopg.Connection, seen: list[look.Seen], near: str | None, at: datetime, until: datetime | None = None) -> None:
    now, things = wanted(seen, near), {s.what: s for s in seen}
    if memory := things.get("memory"):  # one trouble is one alarm: it begins after five minutes without a pause, and is over after five good minutes
        low, well = (_long_enough(memory.numbers.get(k), until or at) for k in ("low_since", "well_since"))
        if not low:
            now.pop(("memory", "memory"), None)
    still = {(r["kind"], r["about"]): r for r in c.execute("select id, kind, about, level, acknowledged_at from machines.alarm where cleared_at is null and not practice").fetchall()}
    for key, row in still.items():
        # the same fault got worse after it was acknowledged as a warning: that is news, so the warning ends here and an urgent alarm begins
        worse = key in now and now[key][0] == "urgent" and row["level"] == "warn" and row["acknowledged_at"]
        if key[0] == "memory" and not worse and not (memory and well):
            continue
        if worse or (key not in now and over(*key, things, near)):
            end = well if key[0] == "memory" and not worse else at
            c.execute("update machines.alarm set cleared_at = greatest(%s, raised_at) where id = %s", (end, row["id"]))
    for (kind, about), (level, why) in now.items():
        c.execute("""insert into machines.alarm (kind, about, level, why, raised_at) values (%s, %s, %s, %s, %s)
                     on conflict (kind, about) where cleared_at is null and not practice do update
                       set level = case when excluded.level = 'urgent' then 'urgent' else machines.alarm.level end, why = excluded.why""", (kind, about, level, why, low if kind == "memory" and not any(k[0] == "memory" for k in still) else at))


def _long_enough(since: str | None, at: datetime) -> datetime | None:
    """Since when it lasts, once it has lasted long enough."""
    if not since or (at - datetime.fromisoformat(since)).total_seconds() < (SHORT if practice() else SHORT_ON_A_SERVER):
        return None
    return datetime.fromisoformat(since)


def _streak(c: psycopg.Connection, s: look.Seen, at: datetime) -> None:
    """Since when memory is short, or well, without a pause: kept with its state, so a new start of the service does not begin to count again."""
    row = c.execute("select numbers, checked_at from machines.state where what = %s", (s.what,)).fetchone()
    before = row["numbers"] if row and (at - row["checked_at"]).total_seconds() < PAUSE else {}
    share = s.numbers.get("free_share")
    low = s.state in ("slow", "down") and s.why != "check_failed"
    well = s.state == "works" and (share is None or share >= look.MEMORY_LOW + MARGIN)
    s.numbers = s.numbers | {"low_since": (before.get("low_since") or at.isoformat()) if low else None, "well_since": (before.get("well_since") or at.isoformat()) if well else None}


# --- into the database, or beside it ----------------------------------------------------------------------------------------------------------------
def save(seen: list[look.Seen], near: str | None = "", c: psycopg.Connection | None = None, at: datetime | None = None, until: datetime | None = None, times: int = 1) -> None:
    """The states with since when, the count of the day, and the alarms. `at`, `until`, `times`: looks of an outage that all saw the same, taken in as one."""
    at = at or datetime.now(UTC)
    with _lock, (connection() if c is None else _same(c)) as c:
        for s in seen:
            if s.what == "memory":
                _streak(c, s, at)
            c.execute("""insert into machines.state as old (what, state, why, since, checked_at, answered_at, numbers)
                           values (%(what)s, %(state)s, %(why)s, %(at)s, %(until)s, %(answered)s, %(numbers)s)
                         on conflict (what) do update set state = excluded.state, why = excluded.why, numbers = excluded.numbers, checked_at = excluded.checked_at,
                           answered_at = coalesce(excluded.answered_at, old.answered_at), since = case when old.state = excluded.state then old.since else excluded.since end""",
                      {"what": s.what, "state": s.state, "why": s.why, "at": at, "until": until or at, "answered": s.answered, "numbers": Jsonb(s.numbers)})
            if times and s.group in COUNTED and s.state in ("works", "slow", "down"):
                c.execute("""insert into machines.day as d (what, day, checks, good) values (%(what)s, %(at)s::timestamptz::date, %(n)s, %(good)s)
                             on conflict (what, day) do update set checks = d.checks + excluded.checks, good = d.good + excluded.good""",
                          {"what": s.what, "at": at, "n": times, "good": 0 if s.state == "down" else times})
        c.execute("delete from machines.day where day < current_date - %s", (KEEP_DAYS,))
        places.old(c, KEEP_DAYS)
        _alarms(c, seen, near, at, until)


@contextmanager
def _same(c: psycopg.Connection) -> Iterator[psycopg.Connection]:
    yield c


def _beside(seen: list[look.Seen], near: str | None, at: datetime, counts: bool) -> None:
    """The database is away: one line into the small file, with the states only."""
    file = keep.folder() / OUTAGE
    line = {"at": at.isoformat(), "counts": counts, "near": near, "seen": {s.what: [s.state, s.why, s.answered.isoformat() if s.answered else None] for s in seen}}
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        first = "" if file.exists() else json.dumps({"file": str(uuid.uuid4())}) + "\n"
        with open(file, "a", encoding="utf-8") as f:
            f.write(first + json.dumps(line) + "\n")
    except OSError:
        log.exception("machines: a look could not be kept, neither in the database nor beside it")


def _lines() -> tuple[str, list[dict]]:
    """The number of the file and its looks, oldest first; a line that was cut off by the end of the service is left out."""
    try:
        text = (keep.folder() / OUTAGE).read_text("utf-8")
    except OSError:
        return "", []
    out = []
    for row in text.splitlines():
        try:
            out.append(json.loads(row))
        except ValueError:
            continue
    number = next((str(r["file"]) for r in out if "file" in r), "")
    return number, [r for r in out if "seen" in r and "at" in r]


def _day(line: dict) -> str:
    return f"{datetime.fromisoformat(line['at']).astimezone():%Y-%m-%d}"


def _take_in(c: psycopg.Connection) -> bool:
    """What was seen while the database was away, in the same transaction as the look of now. Each file counts once, also if this service ends before it is deleted."""
    number, lines = _lines()
    if not lines:
        return bool(number)
    if number and not c.execute("insert into machines.taken_in (file) values (%s) on conflict do nothing returning file", (number,)).fetchone():
        return True
    group: list[dict] = []
    same = lambda a, b: {k: v[:2] for k, v in a["seen"].items()} == {k: v[:2] for k, v in b["seen"].items()} and a["near"] == b["near"] and _day(a) == _day(b)
    for line in [*lines, None]:
        if group and (line is None or not same(group[-1], line)):
            things = [look.Seen(what, look.GROUP[what], state, why, answered=datetime.fromisoformat(answered) if answered else None)
                      for what, (state, why, answered) in group[-1]["seen"].items() if what in look.GROUP]
            save(things, group[0]["near"], c, datetime.fromisoformat(group[0]["at"]), datetime.fromisoformat(group[-1]["at"]), sum(1 for g in group if g["counts"]))
            group = []
        if line:
            group.append(line)
    return True


def alone() -> threading.RLock:
    """Held while a state changes by hand: no look writes at the same moment."""
    return _lock


def _fallen(seen: list[look.Seen]) -> None:
    """A service that is normally off on this PC is "off". It is "down" only when it was on in this run of the service, a short while ago, or fell and has not come back."""
    for s in seen:
        state, at = _before.get(s.what, ("", datetime.now(UTC)))
        if s.state == "off" and (state == "down" or (state in ("works", "slow") and datetime.now(UTC) - at < timedelta(seconds=WAS_ON))):
            s.state, s.why = "down", "trainer_fell"


def ended_on_purpose(c: psycopg.Connection, alarm: dict) -> None:
    """Our admin has seen that a service of module 1 fell: then it was ended on purpose or he knows it. It is simply off from now on, no outage, until it answers again."""
    c.execute("update machines.alarm set cleared_at = greatest(now(), raised_at) where id = %s and cleared_at is null", (alarm["id"],))
    c.execute("update machines.state set state = 'off', why = 'trainer_off', since = now() where what = %s and state = 'down'", (alarm["about"],))
    _before[alarm["about"]] = ("off", datetime.now(UTC))


def look_now(counts: bool = False) -> list[look.Seen]:
    """Everything, saved: the watch (`counts`), "check now" on the page, and after a look at Modal's lists."""
    with _lock:
        seen, at = look.everything(), datetime.now(UTC)
        _fallen(seen)
        near = money.nearness(bill=proofs.REAL.bill)
        _before.update({s.what: (s.state, at) for s in seen if s.state != "not_checked"})
        if any(s.what == "database" and s.state == "down" for s in seen):
            _beside(seen, near, at, counts)
            return seen
        for once_more in (True, False):
            try:
                with connection() as c:
                    done = _take_in(c)
                    save(seen, near, c, at, times=int(counts))
                if done:
                    (keep.folder() / OUTAGE).unlink(missing_ok=True)
                return seen
            except (psycopg.OperationalError, psycopg.InterfaceError, PoolTimeout):
                if once_more:  # lines of the pool that died with the database: they are exchanged
                    _fresh_lines()
        _beside(seen, near, at, counts)
        return seen


def _fresh_lines() -> None:
    try:
        db.front().check()
    except Exception:  # noqa: BLE001 - then the next try says it
        log.info("machines: the lines to the database are not fresh yet")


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
            began = time.monotonic()
            try:
                look_now(counts=True)
            except Exception:  # noqa: BLE001
                log.exception("machines: one look failed")
            self.stopping.wait(max(5.0, EVERY - (time.monotonic() - began)))


WATCH = Watch()


def stale(seconds: float = 2.5 * EVERY) -> bool:
    """True when nothing was looked at for so long: then a page that opens looks first."""
    with connection() as c:
        row = c.execute("select max(checked_at) as at from machines.state").fetchone()
    return row["at"] is None or (datetime.now(row["at"].tzinfo) - row["at"]).total_seconds() > seconds


def _reset() -> None:
    """Only for the tests."""
    with _lock:
        _before.clear()
        keep._reset()
