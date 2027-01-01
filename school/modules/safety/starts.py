"""At each start of the service: with which program, models and settings, and what is different from the last time (task 14.4, PDF 9.5: changes of models and settings).

The line goes into UAvatar's own log. Of a setting only its name is told; whether it changed says a keyed hash, so that a password or a key can neither be read nor guessed there.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
from contextlib import asynccontextmanager

import psycopg
from psycopg.types.json import Jsonb
from starlette.concurrency import run_in_threadpool

from school import db, events, keys
from school.offers import ask, there
from school.people import Person
from school.settings import REPO

from . import logbook

log = logging.getLogger("school.safety")
SETTINGS = re.compile(r"(SCHOOL|CLASSROOM|STUDIO|TRAINER|MACHINES|HOME|LEARNING|UAVATAR|KNOWLEDGE)_[A-Z_]+")
OF_THE_TESTS = {"SCHOOL_ATTACK", "SCHOOL_PORT", "SCHOOL_PAGE", "SCHOOL_DATABASE"}  # the port of a PC's own database is another one at each start


def _version() -> str:
    """What the program is, without asking git: a server may not have it."""
    h = hashlib.sha256()
    for f in sorted([*(REPO / "school").rglob("*.py"), *(REPO / "school").rglob("*.sql")]):
        if "tests" not in f.parts:
            h.update(f.relative_to(REPO).as_posix().encode() + b"\0" + f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:12]


def now() -> dict:
    key = keys.part(keys.ring("marks")[0], b"settings")
    hidden = lambda v: hmac.digest(key, v.encode(), "sha256").hex()[:16]
    return {"version": _version(), "models": ask("um.models", stand_in={}) if there("um.models") else {}, "settings": {k: hidden(v) for k, v in sorted(os.environ.items()) if SETTINGS.fullmatch(k) and v and k not in OF_THE_TESTS}}


def _different(before: dict, after: dict) -> str:
    return ", ".join(sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k)))


def note() -> None:
    it, me = now(), Person(id=logbook.NOBODY, uid="service", name="service", roles=frozenset(), school_id="")
    with db.platform() as c:
        last = c.execute("select version, models, settings from safety.started").fetchone()
        c.execute("""insert into safety.started (version, models, settings) values (%s, %s, %s)
                     on conflict (one) do update set at = clock_timestamp(), version = excluded.version, models = excluded.models, settings = excluded.settings""",
                  (it["version"], Jsonb(it["models"]), Jsonb(it["settings"])))
        changed = {k: v for k, v in {"settings": last and _different(last["settings"], it["settings"]), "models": last and _different(last["models"], it["models"])}.items() if v}
        if last and last["version"] != it["version"]:
            changed["before"] = last["version"]
        events.audit(c, me, "safety.setup_changed" if changed else "safety.started", "", version=it["version"], **changed)


@asynccontextmanager
async def lifespan(_):
    try:
        await run_in_threadpool(note)
    except (psycopg.Error, keys.NoKey, OSError):
        log.exception("the start of the service could not be written into the log")
    yield
