"""What happens in a class and what a student does: one row each, never changed. Reports (module 6) and the classroom boxes (module 9) live from it.

    record(c, me, "answer.given", session=session_id, person=student_id, data={"question": q, "choice": 2})

The kinds and their fields stand in core/events.json, or in events.json of a module's folder.
"""
from __future__ import annotations

import json
from functools import cache

import psycopg
from psycopg.types.json import Jsonb

from .people import Person
from .settings import MODULES, REPO


@cache
def kinds() -> dict[str, dict]:
    found: dict[str, dict] = {}
    for file in [REPO / "school/core/events.json", *sorted(MODULES.glob("*/events.json"))]:
        for kind, says in json.loads(file.read_text("utf-8")).items():
            if kind in found:
                raise ValueError(f"The kind {kind} stands in two files. One of them is {file.relative_to(REPO)}")
            found[kind] = says
    return found


def record(c: psycopg.Connection, me: Person, kind: str, *, person: str | None = None, session: str | None = None, device: str | None = None, data: dict | None = None,
           at: str | None = None, id: str | None = None) -> str:
    """`person`: whom it is about, not who wrote it. `id` and `at` only for what came later from a classroom box: the same id twice counts once."""
    data = data or {}
    says = kinds().get(kind)
    if says is None:
        raise ValueError(f"There is no kind {kind}. Write it into events.json of your module first.")
    if missing := [f for f in says["fields"] if f not in data and not says["fields"][f].startswith("(")]:
        raise ValueError(f"{kind} needs {', '.join(missing)}")
    row = c.execute("""insert into core.event (id, school_id, at, kind, session_id, person_id, device_id, data)
                       values (coalesce(%s::uuid, core.uuid7()), %s, coalesce(%s::timestamptz, clock_timestamp()), %s, %s, %s, %s, %s) on conflict (id) do nothing returning id""",
                    (id, me.school_id, at, kind, session, person, device, Jsonb(data))).fetchone()
    return str(row["id"]) if row else str(id)


def audit(c: psycopg.Connection, me: Person, what: str, target: str = "", **detail) -> None:
    """Sign-ins, changes of rights and settings, reading or exporting a student's data, deletions: who, what, whom. In the same transaction as the work itself.
    A person of UAvatar itself belongs to no school: the row goes into core.platform_audit, with the same chain of hashes."""
    if not me.school_id:
        c.execute("insert into core.platform_audit (person_id, what, target, detail, n, before_hash, hash) values (%s, %s, %s, %s, 0, '', '')", (me.id, what, target, Jsonb(detail)))
        return
    c.execute("insert into core.audit (school_id, person_id, what, target, detail, n, before_hash, hash) values (%s, %s, %s, %s, %s, 0, '', '')", (me.school_id, me.id, what, target, Jsonb(detail)))
