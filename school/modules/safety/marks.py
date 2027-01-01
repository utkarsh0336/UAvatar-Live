"""The daily mark of each audit log, and the end of its old lines (task 14.4).

The chain of hashes in the database shows a line that was changed or taken away. But who owns the database could build a whole new chain. So once a day the keeper writes down,
outside the database, how far each log had come: number and hash of its newest line, signed with a key that the database never sees (keys.py, "marks"), each mark over the one
before. It lies twice: in the folder marks/ of the data, and in the second place of the copies. check() finds:

    a log that was written anew                 the line of that number has another hash
    lines that were taken away                  the line of a mark is missing
    lines that were put in afterwards           a line with a later number but a time before the mark
    marks that were changed or taken away       the signature is wrong, or the two places do not say the same

What it cannot see: what somebody changes between two marks, on the same day, with the database, its owner's login and all the time he needs.

Lines older than their time (the data map: 730 days) leave the database: archive() seals them into a file under logs/, where they stay ARCHIVED days more, and notes where the log
begins now, also in a signed mark.
"""
from __future__ import annotations

import hmac
import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg

from school import backup, db, keys, vault
from school.settings import data

from . import datamap

OURS = "uavatar"
ARCHIVED = 365  # days that the sealed lines stay after they have left the database: three years in all. A proposal, for a lawyer to check before real students
LATE = timedelta(hours=1)  # a line may have waited so long for its transaction to end
AT_ONCE = 50_000


def _places() -> list[Path]:
    """Here, and in the second place if it is there."""
    second = backup.place()
    return [data() / "marks", *([second / "marks"] if second.exists() else [])]


def _sign(row: dict, before: str, key: bytes) -> str:
    return hmac.digest(keys.part(key, b"mark"), json.dumps([before, *(row[k] for k in ("of", "kind", "at", "n", "hash"))]).encode(), "sha256").hex()


def _rows(folder: Path, of: str) -> list[dict]:
    try:
        return [json.loads(line) for line in vault.read(folder / f"{of}.jsonl").decode("utf-8").splitlines() if line]
    except FileNotFoundError:
        return []


def _signed(rows: list[dict], of: str) -> bool:
    before, ring = "", keys.ring("marks")
    for r in rows:
        if r.get("of") != of or not any(hmac.compare_digest(str(r.get("sign")), _sign(r, before, k)) for k in ring):
            return False
        before = r["sign"]
    return True


def read(of: str) -> tuple[list[dict], str]:
    """The marks, and what is wrong with them: '' or changed (a signature is wrong), missing (one place has fewer, or other ones)."""
    try:
        found = [_rows(p, of) for p in _places()]
        if not all(_signed(rows, of) for rows in found):
            return [], "changed"
    except (ValueError, KeyError, TypeError, AttributeError, vault.Locked):
        return [], "changed"
    longest = max(found, key=len)
    return longest, "" if all(rows == longest[:len(rows)] for rows in found) and len(found[0]) == len(longest) else "missing"


def _add(of: str, kind: str, n: int, hash_: str, at: datetime) -> None:
    rows, _ = read(of)
    row = {"of": of, "kind": kind, "at": at.isoformat(), "n": n, "hash": hash_}
    rows.append(row | {"sign": _sign(row, rows[-1]["sign"] if rows else "", keys.ring("marks")[0])})
    text = "".join(json.dumps(r) + "\n" for r in rows).encode()
    for folder in _places():
        folder.mkdir(parents=True, exist_ok=True)
        half = folder / f"{of}.part"
        with open(half, "wb") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        vault.again(lambda half=half, folder=folder: os.replace(half, folder / f"{of}.jsonl"))


def _table(of: str) -> tuple[str, str, str, tuple]:
    return ("core.platform_audit", "safety.platform_log_start", "true", ()) if of == OURS else ("core.audit", "safety.log_start", "school_id = %s", (of,))


def everybody(c: psycopg.Connection) -> list[str]:
    return [OURS, *(r["id"] for r in c.execute("select id::text as id from core.school order by 1").fetchall())]


def mark_all(c: psycopg.Connection) -> int:
    """One mark for each log, with the owner's line. A log whose marks are not in order gets none: it would cover what is wrong there."""
    n = 0
    for of in everybody(c):
        if read(of)[1]:
            continue
        table, _, where, values = _table(of)
        if end := c.execute(f"select n, hash, clock_timestamp() as at from {table} where {where} order by n desc limit 1", values).fetchone():  # noqa: S608 - fixed names
            _add(of, "day", end["n"], end["hash"], end["at"])
            n += 1
    return n


def check(c: psycopg.Connection, of: str) -> tuple[str, datetime | None]:
    """Does the log in the database say what its marks say? '' or none, changed, missing, other_line, line_gone, put_in, start; and when the last mark was made."""
    rows, wrong = read(of)
    if wrong or not rows:
        return wrong or "none", None
    last, valid, start = datetime.fromisoformat(rows[-1]["at"]), [], None
    for r in rows:
        if r["kind"] == "back":  # a copy came back: what had been written after it is gone, and everybody can see that it is
            valid = [v for v in valid if v["n"] <= r["n"]]
            start = start if start and start["n"] <= r["n"] else None
        if r["kind"] == "start":
            start = r
        else:
            valid.append(r)
    table, starts, where, values = _table(of)
    begins = c.execute(f"select n, hash from {starts} where {where}", values).fetchone()  # noqa: S608
    if (begins and (begins["n"], begins["hash"])) != (start and (start["n"], start["hash"])):
        return "start", last
    valid = [v for v in valid if not start or v["n"] > start["n"]]
    found = c.execute(f"""select bool_or(a.n is null) as gone, bool_or(a.hash <> m.hash) as other from unnest(%s::bigint[], %s::text[]) m (n, hash)
                          left join (select n, hash from {table} where {where}) a on a.n = m.n""", ([v["n"] for v in valid], [v["hash"] for v in valid], *values)).fetchone()  # noqa: S608
    if found["gone"] or found["other"]:
        return "line_gone" if found["gone"] else "other_line", last
    put_in = c.execute(f"""select exists (select from unnest(%s::bigint[], %s::timestamptz[]) m (n, at) where exists (select from {table} a where {where} and a.n > m.n and a.at < m.at - %s)) as yes""",
                       ([v["n"] for v in valid], [v["at"] for v in valid], *values, LATE)).fetchone()["yes"]  # noqa: S608
    return "put_in" if put_in else "", last


def came_back(c: psycopg.Connection) -> None:
    """After a copy came back for good (python -m school restore): each log begins again where the copy ends, and its marks say so, signed."""
    for of in everybody(c):
        table, _, where, values = _table(of)
        end = c.execute(f"select n, hash, clock_timestamp() as at from {table} where {where} order by n desc limit 1", values).fetchone()  # noqa: S608
        if end and read(of)[0]:
            _add(of, "back", end["n"], end["hash"], end["at"])


# ---- the old end

def archive(c: psycopg.Connection, at: datetime) -> dict[str, int]:
    """Lines over their time: first sealed into a file, which is read again, and only then deleted here. The newest line always stays: the chain goes on from it."""
    border, moved = at - timedelta(days=datamap.keep_days("audit") or 730), {}
    for of in everybody(c):
        table, starts, where, values = _table(of)
        while True:
            last = c.execute(f"select max(n) as n from {table} where {where}", values).fetchone()["n"]  # noqa: S608
            lines = c.execute(f"select * from {table} where {where} and at < %s and n < %s order by n limit {AT_ONCE}", (*values, border, last or 0)).fetchall()  # noqa: S608
            if not lines or read(of)[1]:
                break
            path = data() / "logs" / of / f"{lines[-1]['at'].date().isoformat()}-{lines[0]['n']}-{lines[-1]['n']}.sealed"
            content = "".join(json.dumps(r, default=str, ensure_ascii=False) + "\n" for r in lines).encode()
            vault.write(path, content)
            if vault.read(path) != content:
                raise vault.Locked("The old lines of the log could not be read again, so they stay where they are.")
            with c.transaction():
                end = (lines[-1]["n"], lines[-1]["hash"])
                if of == OURS:
                    c.execute(f"insert into {starts} (n, hash) values (%s, %s) on conflict (one) do update set n = excluded.n, hash = excluded.hash, at = clock_timestamp()", end)
                else:
                    c.execute(f"insert into {starts} (school_id, n, hash) values (%s, %s, %s) on conflict (school_id) do update set n = excluded.n, hash = excluded.hash, at = clock_timestamp()", (of, *end))
                c.execute(f"delete from {table} where {where} and n <= %s", (*values, end[0]))  # noqa: S608
                _add(of, "start", *end, at)
            moved[of] = moved.get(of, 0) + len(lines)
    return moved


def forget_old(at: datetime) -> int:
    """Archived lines whose time is over too."""
    n, border = 0, (at - timedelta(days=(datamap.keep_days("audit") or 730) + ARCHIVED)).date()
    for f in (data() / "logs").glob("*/*.sealed"):
        if date.fromisoformat(f.name[:10]) < border:
            vault.forget(f)
            n += 1
    return n
