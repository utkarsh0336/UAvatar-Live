"""The keeper: a second program beside the service, and the only one with the owner's login. It makes the copies, tries them, and does the work of the night.

    python -m school keeper          a server: beside the service, always (docs/school/security/SERVER.md). On a PC `python -m school` starts it with the service
    python -m school night           the work of the night once, now: for a server that has a clock of its own (cron, a systemd timer)

The service cannot do any of this, and nobody can make it: it only writes a wish into core.task and reads what became of it. What the keeper can do stands in WORK.
At night, one after the other, and what fails never stops the rest:

    the copy, and once a week the proof that it comes back      backup.py
    files that still lie in plain are sealed                    vault.py
    what the modules do at night                                school/modules/<name>/nightly.py: `def run(at) -> dict`, found by itself
And once on each day, also on a PC without a night: `def daily(at) -> dict` of the same files, such as the signed mark of the audit logs.
"""
from __future__ import annotations

import importlib
import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import backup, db, keys, vault
from .settings import MODULES, backup_place, night

log = logging.getLogger("school.keeper")
EVERY = 3.0  # seconds between two looks for a wish
LOOK = 60.0  # seconds between two looks into the second place, which may be a network drive
PROOF_EVERY = timedelta(days=7)
BROKE_OFF = "The keeper was stopped in the middle of it."


class Told(RuntimeError):
    """A fault of some work whose sentence is made for the page; of any other fault only its kind is shown."""


def _copy(_: str) -> dict:
    return backup.make()


def _proof(name: str) -> dict:
    return backup.prove(name)


# A module adds its own in its nightly.py: WORK["kind"] = function(about) -> what is told about it. Only these can be asked for; anything else fails.
WORK: dict[str, Callable[[str], dict[str, Any]]] = {"copy": _copy, "proof": _proof}


def _modules() -> list[tuple[str, Any]]:
    return [(f.parent.name, importlib.import_module(f"school.modules.{f.parent.name}.nightly")) for f in sorted(MODULES.glob("*/nightly.py"))]


def _said(e: BaseException) -> str:
    """For UMaster's page: the sentence of a fault that we know, else only its kind. Never a value: it may be somebody's text."""
    return str(e)[:600] if isinstance(e, (Told, backup.NoCopy, keys.NoKey, vault.Locked)) else type(e).__name__


def _second_place() -> dict[str, Any]:
    named = backup_place()[1]
    try:
        if named and not backup.place().exists() and not backup.place().parent.exists():
            raise FileNotFoundError
        found, tried, other = backup.copies(), backup.proof(), backup.other_disk()
    except (OSError, StopIteration):
        found, tried, other = [], None, None  # the disk or the network drive is not there
    last = found[0] if found else None
    return {"night": night(), "named": named, "other_disk": other, "days": backup.DAYS, "count": len(found),
            "last": last and {"at": last["made_at"], "seconds": last["seconds"], "rows": last["rows"], "files": last["files"], "bytes": last["database"] + last["files_bytes"]},
            "proof": tried and {"at": tried["proven_at"], "of": tried["made_at"], "until_back": tried["until_back"], "seconds": tried["seconds"]}}


class Keeper:
    def __init__(self) -> None:
        self.stopping = threading.Event()
        self.done_on = ""  # the night that is over
        self.day = ""  # the day whose daily work is done
        self._gone_until: datetime | None = None
        self._seen: tuple[float, dict] | None = None

    def line(self) -> psycopg.Connection:
        return psycopg.connect(db.owner(), row_factory=dict_row, autocommit=True, connect_timeout=10)

    def begin(self) -> None:
        """What a keeper before this one left in the middle is told as what it is."""
        _modules()
        with self.line() as c:
            c.execute("update core.task set state = 'failed', ended_at = clock_timestamp(), said = %s where state = 'running'", (Jsonb({"why": BROKE_OFF}),))
            last = c.execute("select max(asked_at) as at from core.task where kind = 'night' and state = 'good'").fetchone()["at"]
        self.done_on = last.astimezone().date().isoformat() if last else ""

    def here(self, c: psycopg.Connection, look: bool = False) -> None:
        """A sign of life, and once a minute what really lies in the second place; never the name of a folder."""
        if look or not self._seen or time.monotonic() - self._seen[0] > LOOK:
            self._seen = (time.monotonic(), _second_place())
        c.execute("""insert into core.keeper (set_up) values (%s) on conflict (one) do update set at = clock_timestamp(), set_up = excluded.set_up""", (Jsonb(self._seen[1]),))

    def remember(self, c: psycopg.Connection) -> None:
        """Who was deleted is noted beside the copies within a minute, whoever deleted him: an old copy that comes back then loses him again."""
        since = self._gone_until or datetime.now(UTC) - timedelta(days=backup.DAYS)
        rows = c.execute("select row_id::text as id, at from core.tombstone where of_table = 'core.person' and at > %s order by at", (since,)).fetchall()
        if rows and backup.place().exists():
            known = {r["id"] for r in backup.gone()}
            for r in rows:
                if r["id"] not in known:
                    backup.remember_gone("person", r["id"], r["at"])
        if rows:
            self._gone_until = rows[-1]["at"]

    def take(self, c: psycopg.Connection) -> dict | None:
        """The oldest wish; with two keepers only one gets it."""
        return c.execute("""update core.task set state = 'running', started_at = clock_timestamp() where id = (select id from core.task where state = 'asked' order by asked_at limit 1 for update skip locked)
                            returning id, kind, about""").fetchone()

    def work(self, c: psycopg.Connection, task: dict, do: Callable[[str], dict] | None = None) -> bool:
        do = do or WORK.get(task["kind"])
        try:
            said, state = (do(task["about"]), "good") if do else ({"why": "Nobody does this."}, "failed")
        except Exception as e:  # noqa: BLE001 - one wish that fails never stops the keeper
            log.exception("keeper: %s failed", task["kind"])
            said, state = {"why": _said(e)}, "failed"
        c.execute("update core.task set state = %s, ended_at = clock_timestamp(), said = %s where id = %s", (state, Jsonb(json.loads(json.dumps(said, default=str))), task["id"]))
        return state == "good"

    def once(self) -> int:
        """One look: every wish that waits. Gives how many it did."""
        n = 0
        with self.line() as c:
            self.here(c)
            self.remember(c)
            while not self.stopping.is_set() and (task := self.take(c)):
                self.work(c, task)
                self.here(c, look=True)
                n += 1
        return n

    def by_clock(self, kind: str, do: Callable[[str], dict] | None = None) -> bool:
        """Something that the clock asks for, written down like a wish of a person."""
        with self.line() as c:
            row = c.execute("insert into core.task (kind, state, started_at) values (%s, 'running', clock_timestamp()) on conflict (kind, about) where state in ('asked', 'running') do nothing returning id, kind, about",
                            (kind,)).fetchone()
            good = bool(row) and self.work(c, row, do)
            self.here(c, look=True)
            return good

    def night(self) -> dict[str, bool]:
        """Everything of the night, one after the other. The copy is first: what is deleted afterwards is in it once more."""
        done = {"copy": self.by_clock("copy")}
        done["seal"] = self.by_clock("seal", lambda _: {"files": vault.take_over()})
        for name, module in _modules():
            if run := getattr(module, "run", None):
                done[name] = self.by_clock(f"night_{name}", lambda _, run=run: run(datetime.now(UTC)) or {})
        tried = backup.proof()
        if done["copy"] and (not tried or datetime.fromisoformat(tried["proven_at"]) < datetime.now(UTC) - PROOF_EVERY + timedelta(hours=1)):
            done["proof"] = self.by_clock("proof")
        self.once()  # what the modules asked for in this night, such as the end of a school
        self.by_clock("night", lambda _: {"done": done, "why": ", ".join(k for k, ok in done.items() if not ok)})
        return done

    def daily(self, now: datetime | None = None) -> None:
        """Once on each day on which the keeper is here, also on a PC: it deletes nothing."""
        now = now or datetime.now(UTC)
        if self.day == now.date().isoformat():
            return
        self.day = now.date().isoformat()
        for name, module in _modules():
            if run := getattr(module, "daily", None):
                self.by_clock(f"daily_{name}", lambda _, run=run: run(now) or {})

    def due(self, now: datetime | None = None) -> bool:
        """Is it night? Also when the computer slept at that time: then the work is done as soon as it is awake."""
        at, now = night(), now or datetime.now().astimezone()
        return bool(at) and now.strftime("%H:%M") >= at and self.done_on != now.date().isoformat()

    def run(self) -> None:
        began = False
        while not self.stopping.is_set():
            try:
                if not began:
                    self.begin()
                    began = True
                self.once()
                self.daily()
                if self.due():
                    self.done_on = datetime.now().astimezone().date().isoformat()  # also when something failed: it is written down, and tomorrow is another night
                    self.night()
            except Exception:  # noqa: BLE001 - a database that is away comes back
                log.exception("keeper: one look failed")
                self.stopping.wait(20)
            self.stopping.wait(EVERY)


def beside() -> Keeper:
    """On a PC: in the program that started the service, never in the service itself."""
    k = Keeper()
    threading.Thread(target=k.run, name="keeper", daemon=True).start()
    return k


def command(what: str) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    db.migrate()
    k = Keeper()
    if what == "night":
        k.begin()
        done = k.night()
        print(", ".join(f"{name}: {'done' if ok else 'FAILED'}" for name, ok in done.items()))
        return 0 if all(done.values()) else 1
    print("The keeper is here. It ends with Ctrl+C.", flush=True)
    try:
        k.run()
    except KeyboardInterrupt:
        k.stopping.set()
    return 0
