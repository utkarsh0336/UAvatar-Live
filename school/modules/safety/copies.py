"""The copies, for UMaster's page "Health" (task 14.2): what really lies in the second place, and two wishes. The work itself is done by the keeper (school/keeper.py).

    GET  /safety/copies     the last good copy, the last proof that one came back, where they lie, and whether the keeper is here at all
    POST /safety/copies     a copy now, or the proof now

Nobody can take a copy out, look into one or delete one here: that needs the computer itself and the key.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel

from school import db, events
from school.people import Person, need
from school.problems import Refused

router = APIRouter()
HERE = timedelta(seconds=90)  # the keeper gives a sign of life every few seconds; while it copies, the running task says so
LATE = timedelta(hours=26)  # where a copy is made every night, an older one means that a night was missed


class Copy(BaseModel):
    at: datetime
    seconds: float
    rows: int
    files: int
    bytes: int


class Proof(BaseModel):
    at: datetime  # when it was tried
    of: datetime  # the moment of the copy that came back
    until_back: float
    seconds: float


class Running(BaseModel):
    what: Literal["copy", "proof"]
    since: datetime
    waits: bool  # nobody has begun yet


class Copies(BaseModel):
    keeper: bool
    last: Copy | None = None
    proof: Proof | None = None
    count: int = 0
    days: int = 0
    night: str = ""  # "": not by itself
    place: Literal["other_disk", "same_disk", "away", "unknown"] = "unknown"
    running: Running | None = None
    failed: str = ""  # why the newest try of today or yesterday failed, when no good one came after it
    state: Literal["good", "look", "bad"]


class Wish(BaseModel):
    what: Literal["copy", "proof"]


@router.get("/copies")
def copies(me: Person = need("platform_admin")) -> Copies:
    with db.platform() as c:
        return state(c)


@router.post("/copies", status_code=202)
def wish(what: Wish, me: Person = need("platform_admin")) -> Copies:
    with db.platform() as c:
        now = state(c)
        if not now.keeper:
            raise Refused(409, "The program that makes the copies does not run on this computer.", "It starts together with the service: python -m school, or python -m school keeper.", code="no_keeper")
        if what.what == "proof" and not now.last:
            raise Refused(409, "There is no copy yet.", "Make one first.", code="no_copy")
        try:
            with c.transaction():
                c.execute("insert into core.task (kind, asked_by) values (%s, %s)", (what.what, me.name))
        except psycopg.errors.UniqueViolation:
            return now  # somebody asked a moment ago: it is the same work
        events.audit(c, me, "safety.backup_asked" if what.what == "copy" else "safety.backup_tried")
        return state(c)


def state(c: psycopg.Connection) -> Copies:
    keeper = c.execute("select at, set_up from core.keeper").fetchone()
    running = c.execute("select kind, coalesce(started_at, asked_at) as since, state = 'asked' as waits from core.task where state in ('asked', 'running') and kind in ('copy', 'proof') order by asked_at limit 1").fetchone()
    newest = c.execute("select state, ended_at, said->>'why' as why from core.task where kind = 'copy' and ended_at is not null order by ended_at desc limit 1").fetchone()
    now, up = datetime.now(UTC), (keeper or {}).get("set_up", {})
    here = bool(keeper) and (now - keeper["at"] < HERE or bool(running and not running["waits"]))
    last, proof = up.get("last"), up.get("proof")
    failed = (newest["why"] or "") if newest and newest["state"] == "failed" and newest["ended_at"] > now - timedelta(days=2) and (not last or datetime.fromisoformat(last["at"]) < newest["ended_at"]) else ""
    place = "unknown" if not keeper else "away" if up.get("other_disk") is None else "other_disk" if up["other_disk"] else "same_disk"
    late = bool(up.get("night")) and (not last or now - datetime.fromisoformat(last["at"]) > LATE)
    return Copies(keeper=here, last=last, proof=proof, count=up.get("count", 0), days=up.get("days", 0), night=up.get("night", ""), place=place, failed=failed,
                  running=Running(what=running["kind"], since=running["since"], waits=running["waits"]) if running else None,
                  state="bad" if failed or late or place == "away" else "good" if here and last and proof and place == "other_disk" and up.get("night") else "look")
