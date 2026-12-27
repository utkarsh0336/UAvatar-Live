"""When data goes (module 14, task 14.1): which rows are older than the data map allows, and their deletion.

A dry run only counts: that is what the page shows and what runs in practice. The deletion itself runs at night with the command
`python -m school.modules.safety sweep --really` (a server starts it with its task planner, module 15). It deletes only with the rights of the role that the
table belongs to, never as the owner of the database: what may only grow (the audit log, the events of a class) stays and is shown as "kept, needs a decision".
Every deletion goes into the audit log of the school (PDF 9.5: data deletion operations).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from school import db, events
from school.people import Person

from . import datamap

# What the deletion at night never takes, even when it is old: the chain of the audit log breaks when a row in the middle goes (PDF 9.5). A lawyer and module 3 decide how.
NEVER = {"audit"}


@dataclass
class Due:
    table: str
    group: str
    keep: str
    days: int
    rows: int
    deletes: bool  # the deletion at night takes them; False: kept, it needs a decision first


def _old(table: str, clock: str, days: int) -> sql.Composed:
    return sql.SQL("{} < now() - make_interval(days => {})").format(sql.Identifier(clock), sql.Literal(days))


def rules(with_school: bool) -> list[tuple[str, dict, int]]:
    """The tables whose rows end after a number of days: of a school (with_school) or of UAvatar itself."""
    m, found = datamap.load(), []
    for table, entry in sorted(m["tables"].items()):
        days = m["keep"].get(entry.get("keep", ""), {}).get("days")
        if not days or not entry.get("clock"):
            continue
        if ("school_id" in entry["columns"] and table not in PLATFORM_TABLES) == with_school:
            found.append((table, entry, days))
    return found


# Tables with a column school_id that the service of a school cannot read: only the door reads them (module 3).
PLATFORM_TABLES = {"people.session", "people.attempt"}


def _count(c: psycopg.Connection, table: str, entry: dict, days: int) -> int | None:
    schema, name = table.split(".")
    query = sql.SQL("select count(*) as n from {}.{} where {}").format(sql.Identifier(schema), sql.Identifier(name), _old(table, entry["clock"], days))
    try:
        with c.transaction():
            return c.execute(query).fetchone()["n"]
    except psycopg.errors.InsufficientPrivilege:
        return None  # a table that this role may not read: it is counted with another one


def _deletes(c: psycopg.Connection, table: str, entry: dict) -> bool:
    if entry["keep"] in NEVER:
        return False
    return c.execute("select has_table_privilege(current_user, %s, 'DELETE') as ok", (table,)).fetchone()["ok"]


def school_due(c: psycopg.Connection) -> list[Due]:
    """In a connection of one school (db.school or db.school_by_id): what of this school is older than allowed."""
    found = []
    for table, entry, days in rules(with_school=True):
        n = _count(c, table, entry, days)
        if n is not None:
            found.append(Due(table, entry["group"], entry["keep"], days, n, _deletes(c, table, entry)))
    return found


def platform_due() -> list[Due]:
    """What belongs to no school: the tries to sign in and the sessions (read by the door), UAvatar's own log (read by the platform)."""
    found = []
    for table, entry, days in rules(with_school=False) + [r for r in rules(with_school=True) if r[0] in PLATFORM_TABLES]:
        for opened in (db.door, db.platform):
            with opened() as c:
                n = _count(c, table, entry, days)
                if n is not None:
                    found.append(Due(table, entry["group"], entry["keep"], days, n, _deletes(c, table, entry)))
                    break
    return sorted(found, key=lambda d: d.table)


def note(c: psycopg.Connection, me: Person | None, school_id: str, due: list[Due], dry: bool) -> None:
    """One row in safety.sweep, and the audit log of the school (PDF 9.5)."""
    total = sum(d.rows for d in due)
    rows = {d.table: d.rows for d in due if d.rows}
    c.execute("insert into safety.sweep (school_id, dry, by_uid, due, total) values (%s, %s, %s, %s, %s)", (school_id, dry, me.uid if me else "", Jsonb(rows), total))
    if me is not None:
        events.audit(c, me if me.school_id == school_id else _in(me, school_id), "safety.checked" if dry else "safety.data_deleted", "", rows=rows, total=total)


def _in(me: Person, school_id: str) -> Person:
    """UAvatar's admin in the log of a school: the same person, written into that school's log."""
    from dataclasses import replace
    return replace(me, school_id=school_id)


def delete_school(c: psycopg.Connection, school_id: str) -> list[Due]:
    """The deletion at night for one school, in a connection of that school. Only rows that the rules allow and the role may delete."""
    done = []
    for d in school_due(c):
        if not (d.rows and d.deletes):
            continue
        entry = datamap.load()["tables"][d.table]
        schema, name = d.table.split(".")
        n = c.execute(sql.SQL("delete from {}.{} where {}").format(sql.Identifier(schema), sql.Identifier(name), _old(d.table, entry["clock"], d.days))).rowcount
        done.append(Due(**(asdict(d) | {"rows": n})))
    if done:
        events.audit(c, NIGHT(school_id), "safety.data_deleted", "", rows={d.table: d.rows for d in done}, total=sum(d.rows for d in done))
        c.execute("insert into safety.sweep (school_id, dry, by_uid, due, total) values (%s, false, 'night', %s, %s)",
                  (school_id, Jsonb({d.table: d.rows for d in done}), sum(d.rows for d in done)))
    return done


def NIGHT(school_id: str) -> Person:  # noqa: N802 - the job at night, as the one who deletes
    return Person(id="00000000-0000-0000-0000-000000000000", uid="night", name="night", roles=frozenset(), school_id=school_id)


def delete_platform() -> list[Due]:
    done = []
    for d in platform_due():
        if not (d.rows and d.deletes):
            continue
        entry = datamap.load()["tables"][d.table]
        schema, name = d.table.split(".")
        with db.door() as c:
            n = c.execute(sql.SQL("delete from {}.{} where {}").format(sql.Identifier(schema), sql.Identifier(name), _old(d.table, entry["clock"], d.days))).rowcount
        done.append(Due(**(asdict(d) | {"rows": n})))
    return done
