"""How long data stays, and the clean-up (module 14, task 14.1, PDF 9.4, 9.5).

The data map proposes a number of days for each kind of data, with the borders within which a school may choose another one. The clean-up deletes what is older.
It always comes in two steps: first a look, which deletes for real inside a transaction and puts everything back, so its numbers are exact, with all that goes along
(a lesson takes its questions with it); then, after a yes to exactly that look, the same once more and for good, with an entry in the audit log.

It works with the rights of the service of that school. What may only grow (the events of a lesson) it deletes in the role school_cleaner, which the database keeps from
taking a row of another school or a row that is younger than the shortest time of the map. The audit log and the list of what was deleted are never taken: page and map say so.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

import psycopg
from psycopg import sql

from school import db, events
from school.people import Person

from . import datamap

# Without a school: read and deleted by the door (module 3) or by the platform. people.session and people.attempt have a column school_id, but no school can read them.
OF_UAVATAR: dict[str, Callable] = {"people.session": db.door, "people.attempt": db.door, "safety.platform_refused": db.platform, "core.platform_audit": db.platform}
NOBODY = "00000000-0000-0000-0000-000000000000"
REFUSES = (psycopg.errors.IntegrityError, psycopg.errors.RaiseException)  # another row still needs this one


@dataclass
class Rule:
    """The rows of one table that end after some days."""
    table: str
    kind: str
    days: int
    entry: dict


@dataclass
class Found:
    table: str
    kind: str
    days: int
    rows: int
    oldest: datetime | None
    along: dict[str, int] = field(default_factory=dict)  # what goes with them, by table
    stuck: int = 0  # old enough, but they stay: something still needs them, or the school may not delete them (a proposal that UAvatar has decided)


# ---- the numbers of days

def fixed(kind: str) -> bool:
    """Nobody changes it here, and the clean-up does not take it."""
    return bool(datamap.load()["keep"].get(kind, {}).get("fixed"))


def chosen(c: psycopg.Connection, uavatar: bool) -> dict[str, int]:
    """What this school (or UAvatar for its own data) chose instead of the proposal."""
    return {r["kind"]: r["days"] for r in c.execute(f"select kind, days from safety.{'platform_keep' if uavatar else 'keep'}").fetchall()}


def _days(kind: str, own: dict[str, int]) -> int | None:
    """Its own number, never outside the borders: also when the map became stricter after the school had chosen."""
    k = datamap.load()["keep"].get(kind) or datamap.load()["keep"]["default"]
    if k["days"] is None or k.get("fixed"):
        return k["days"]
    return min(max(own.get(kind, k["days"]), k["least"]), k["most"])


def days(c: psycopg.Connection, kind: str, uavatar: bool = False) -> int | None:
    return _days(kind, chosen(c, uavatar))


def rules(c: psycopg.Connection, uavatar: bool, own: dict[str, int] | None = None) -> list[Rule]:
    """The tables that are here and whose rows end by the number of days; the shortest time first, so that nothing is counted twice."""
    own, there = chosen(c, uavatar) if own is None else own, datamap.columns(c)
    found = [Rule(t, e["keep"], n, e) for t, e in datamap.load()["tables"].items()
             if t in there and (t in OF_UAVATAR) == uavatar and ("school_id" in there[t] or uavatar) and datamap.clocks(e) and (n := _days(e["keep"], own))]
    return sorted(found, key=lambda r: (r.days, r.table))


# ---- the clean-up

def _name(table: str) -> sql.Identifier:
    return sql.Identifier(*table.split("."))


def _age(rule: Rule) -> sql.Composable:
    return sql.SQL("coalesce({})").format(sql.SQL(", ").join(sql.SQL("{}::timestamptz").format(sql.Identifier(col)) for col in datamap.clocks(rule.entry)))


def _old(rule: Rule, at: datetime) -> sql.Composed:
    return sql.SQL("{} < {}::timestamptz - make_interval(days => {})").format(_age(rule), sql.Literal(at.isoformat()), sql.Literal(rule.days))


def _may(c: psycopg.Connection, role: str, table: str) -> bool:
    return c.execute("""select has_schema_privilege(%(r)s, n.oid, 'USAGE') and has_table_privilege(%(r)s, c.oid, 'DELETE') as ok from pg_class c join pg_namespace n on n.oid = c.relnamespace
                        where n.nspname || '.' || c.relname = %(t)s""", {"r": role, "t": table}).fetchone()["ok"]


def takes(c: psycopg.Connection, rule: Rule) -> str:
    """In which role the clean-up deletes from this table; '' when it may not at all."""
    if rule.entry["keep"] and fixed(rule.kind):
        return ""
    if rule.table in OF_UAVATAR:
        return "itself"
    return next((role for role in ("school_app", "school_cleaner") if _may(c, role, rule.table)), "")


def _gone(c: psycopg.Connection, since: datetime) -> dict[str, int]:
    """What the triggers of the tables wrote down as deleted since then, also what went along (core.mark_gone)."""
    return {r["t"]: r["n"] for r in c.execute("select of_table as t, count(*) as n from core.tombstone where at >= %s group by 1", (since,)).fetchall()}


def _take(c: psycopg.Connection, rule: Rule, at: datetime) -> int:
    """Deletes the old rows of one table, and says how many went. What something else still needs, or what the service of a school may not delete, stays."""
    everything = sql.SQL("delete from {} where {}").format(_name(rule.table), _old(rule, at))
    try:
        with c.transaction():
            return c.execute(everything).rowcount
    except REFUSES:
        pass  # one of them is still needed: now one by one
    went = 0
    for row in c.execute(sql.SQL("select id from {} where {}").format(_name(rule.table), _old(rule, at))).fetchall():
        try:
            with c.transaction():
                went += c.execute(sql.SQL("delete from {} where id = %s").format(_name(rule.table)), (row["id"],)).rowcount
        except REFUSES:
            pass
    return went


def clean(c: psycopg.Connection, at: datetime, really: bool, only: list[Rule] | None = None, uavatar: bool = False) -> list[Found]:
    """Everything that is over its time at the moment `at`, in the connection of one school (or of the door or the platform, with `only`). Without `really` it is all put back."""
    found: list[Found] = []
    with c.transaction(force_rollback=not really):
        for rule in rules(c, uavatar) if only is None else only:
            role = takes(c, rule)
            if not role:
                continue
            if role == "school_cleaner":
                c.execute("select set_config('role', 'school_cleaner', true)")
            seen = c.execute(sql.SQL("select count(*) as n, min({}) as oldest from {} where {}").format(_age(rule), _name(rule.table), _old(rule, at))).fetchone()
            start = c.execute("select clock_timestamp() as t").fetchone()["t"]
            went = _take(c, rule, at) if seen["n"] else 0
            if role == "school_cleaner":
                c.execute("select set_config('role', 'school_app', true)")
            if seen["n"]:
                along = {} if uavatar else {t: n for t, n in _gone(c, start).items() if t != rule.table}
                found.append(Found(rule.table, rule.kind, rule.days, went, seen["oldest"], along, seen["n"] - went))
    return found


def total(found: list[Found]) -> int:
    return sum(f.rows + sum(f.along.values()) for f in found)


def by_table(found: list[Found]) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in found:
        for t, n in {f.table: f.rows, **{t: n for t, n in f.along.items()}}.items():
            out[t] = out.get(t, 0) + n
    return {t: n for t, n in sorted(out.items()) if n}


def mark(found: list[Found], at: datetime) -> str:
    """A yes counts only for what was shown: the same moment, the same numbers of days, the same rows by number."""
    return hashlib.sha256(json.dumps([at.isoformat(), [[f.table, f.days, f.rows, sorted(f.along.items()), f.stuck] for f in found]]).encode()).hexdigest()[:32]


def clean_uavatar(at: datetime, really: bool, by: Person | None = None, answer_for: Callable[[list[Found]], None] = lambda _: None) -> list[Found]:
    """The same for what belongs to UAvatar itself. The door and the platform each open what is theirs. `answer_for` may refuse before anything is deleted for good."""
    with db.platform() as c:
        todo = rules(c, True)
    found: list[Found] = []
    with db.door() as door, db.platform() as platform:  # both are saved together at the end, or neither
        for opened, c in ((db.door, door), (db.platform, platform)):
            found += clean(c, at, really, [r for r in todo if OF_UAVATAR[r.table] is opened], uavatar=True)
        answer_for(found)
        if really and total(found):
            note(platform, by or by_command(""), found)
    return found


def note(c: psycopg.Connection, me: Person, found: list[Found]) -> None:
    """In the same transaction as the deletion itself (PDF 9.5: data deletion operations)."""
    events.audit(c, me, "safety.data_deleted", "", rows=by_table(found), total=total(found), days={f.kind: f.days for f in found})


def by_command(school_id: str) -> Person:
    """The clean-up from the command line, as the one who deletes: no person."""
    return Person(id=NOBODY, uid="command", name="command", roles=frozenset(), school_id=school_id)
