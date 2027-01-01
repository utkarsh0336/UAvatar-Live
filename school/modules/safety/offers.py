"""What module 14 does for the others (docs/school/CONTRACTS.md)."""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import psycopg

from . import care, datamap, keeping, leaving, logbook, marks, walls


def keep_days(kind: str, c: psycopg.Connection | None = None) -> int | None:
    """Days until data of this kind is deleted, from the data map (docs/school/security/data.json and the data.json of each module).
    None: it has no fixed end, it goes with the person, the contract or the licence. A kind that the map does not know: 365.
    With `c`, a connection of a school: the number that this school chose, within the borders of the map."""
    return datamap.keep_days(kind) if c is None else keeping.days(c, kind)


def keep_decided(kind: str) -> bool:
    """Whether the number of days is decided ("decided": true in the data map). False: it is still module 14's proposal, until the owner and a lawyer have said yes; the pages say so."""
    return datamap.load()["keep"].get(kind, {}).get("decided") is True


def may(c: psycopg.Connection, what: str) -> bool:
    """Does this school let the AI do this? `teach` in a lesson, `listen` to the questions of students, `marks`: propose them for texts, `parents`: show them the report of their child."""
    return care.may(c, what)


def asked(c: psycopg.Connection) -> int:
    """How many requests about data (a copy, a correction, a deletion) this school has not answered yet. One that waits for the second yes, UAvatar's, does not count: the school has done its part."""
    return c.execute("select count(*) as n from safety.request where state = 'open'").fetchone()["n"]


# ---- for the copies (school/backup.py), with the owner's connection of a database that has just come back

def wrong_walls(c: psycopg.Connection) -> list[str]:
    """Which walls of this database do not stand. Empty: all of them do."""
    return walls.problems(c)


def broken_logs(c: psycopg.Connection) -> list[str]:
    """Whose audit log is not whole."""
    wrong = []
    for school in [None, *(r["id"] for r in c.execute("select id::text as id from core.school").fetchall())]:
        with c.transaction():
            c.execute("select set_config('role', %s, true), set_config('app.school', %s, true)", ("school_app" if school else "school_platform", school or ""))
            if not logbook.whole(c, uavatar=not school):
                wrong.append(f"the audit log of {'the school ' + school if school else 'UAvatar'} is not whole")
            c.execute("select set_config('role', 'none', true)")
    return wrong


def forget_again(c: psycopg.Connection, rows: list[dict], folder: Path) -> int:
    """Who was deleted after that copy was made is deleted again, a person or a whole school: {"kind", "id", "at"}. Gives how many were there. Their files in this data folder go too."""
    n = 0
    for r in rows:
        if r["kind"] == "person":
            for made in c.execute("delete from studio.avatar where maker_id = %s returning avatar_id", (r["id"],)).fetchall():  # module 1 deleted them at that time
                c.execute("delete from core.avatar where id = %s", (made["avatar_id"],))
            n += care.take_out(c, r["id"])
        elif c.execute("select 1 from core.school where id = %s and state <> 'closed'", (r["id"],)).fetchone():
            leaving.erase(c, r["id"])
            c.execute("update safety.leaving set state = 'done', done_at = %s where school_id = %s and state = 'waiting'", (r["at"], r["id"]))
            n += 1
    leaving.sweep(c, folder, timedelta(0))
    return n


def log_came_back(c: psycopg.Connection, folder: Path) -> None:
    """A copy came back for good, into this data folder: the marks of the logs go on from where the copy ends."""
    before = os.environ.get("UAVATAR_SCHOOL_DATA")
    os.environ["UAVATAR_SCHOOL_DATA"] = str(folder)
    try:
        marks.came_back(c)
    finally:
        if before is None:
            del os.environ["UAVATAR_SCHOOL_DATA"]
        else:
            os.environ["UAVATAR_SCHOOL_DATA"] = before
