"""The data map (module 14, task 14.1, PDF 9.2, 9.4, 9.6): every column of every table with the kind of data, whose it is, why, who sees it, where it lives and how long it stays.

It lies in docs/school/security/data.json. A module adds its own tables in school/modules/<name>/data.json, in the same form, so that nobody has to change a file of
another module. tests/test_data_map.py compares the map with the database: a column without an entry makes the tests red.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import psycopg

from school.settings import MODULES, REPO

CENTRAL = REPO / "docs/school/security/data.json"
LANGUAGES = ("en", "he", "ar")
SYSTEM = ("pg_catalog", "information_schema", "pg_toast")
DATE_TYPES = ("date", "timestamp with time zone", "timestamp without time zone")


def files() -> list[Path]:
    return [CENTRAL, *sorted(MODULES.glob("*/data.json"))]


@cache
def load() -> dict:
    """The central map and the maps of the modules, together. A table, a group or a kind that stands twice is a mistake."""
    whole: dict = {"data_kinds": {}, "where": {}, "keep": {}, "groups": {}, "tables": {}, "files": {}}
    for file in files():
        part = json.loads(file.read_text("utf-8"))
        for section, entries in whole.items():
            for name, value in part.get(section, {}).items():
                if name in entries:
                    raise ValueError(f"{section} {name} stands twice in the data map, once in {file.relative_to(REPO)}")
                entries[name] = value
    return whole


def keep_days(kind: str) -> int | None:
    """Days until data of this kind is deleted; None: it has no fixed end (it goes with the person, the contract or the licence). An unknown kind: the default, 365."""
    keep = load()["keep"]
    return keep.get(kind, keep["default"])["days"]


def columns(c: psycopg.Connection) -> dict[str, dict[str, str]]:
    """What the database really has: {"core.person": {"given_name": "text", ...}}. Read with the owner's connection (the tests and the CLI)."""
    rows = c.execute("""select table_schema || '.' || table_name as t, column_name as col, data_type as type from information_schema.columns
                        where table_schema <> all(%s) and table_schema not like 'pg\\_%%' order by 1, ordinal_position""", (list(SYSTEM),)).fetchall()
    found: dict[str, dict[str, str]] = {}
    for r in rows:
        found.setdefault(r["t"], {})[r["col"]] = r["type"]
    return found


def problems(c: psycopg.Connection) -> list[str]:
    """Everything in which the map and the database disagree, or the map is not complete. Empty: the map is true."""
    m, real, wrong = load(), columns(c), []
    for name, text in [*(("data kind " + k, v) for k, v in m["data_kinds"].items()), *(("place " + k, v) for k, v in m["where"].items()),
                       *(("how long " + k, v) for k, v in m["keep"].items()), *(("file " + k, v["what"]) for k, v in m["files"].items())]:
        wrong += [f"{name} has no text in {lang}" for lang in LANGUAGES if not str(text.get(lang, "")).strip()]
    for name, group in m["groups"].items():
        for part in ("title", "whose", "why", "who"):
            wrong += [f"group {name}: '{part}' has no text in {lang}" for lang in LANGUAGES if not str(group.get(part, {}).get(lang, "")).strip()]
    for name, keep in m["keep"].items():
        if keep.get("days") is not None and (not isinstance(keep["days"], int) or keep["days"] < 1):
            wrong.append(f"how long {name}: days must be a whole number from 1 on, or null")
    for table, cols in real.items():
        entry = m["tables"].get(table)
        if not entry:
            wrong.append(f"{table} is not in the data map. Write it into school/modules/<your module>/data.json: group, where, keep and each column with its kind "
                         f"(python -m school.modules.safety draft prints a start)")
            continue
        for col in cols:
            if col not in entry.get("columns", {}):
                wrong.append(f"{table}.{col} is not in the data map: which kind of data is it?")
        for col in entry.get("columns", {}):
            if col not in cols:
                wrong.append(f"{table}.{col} stands in the data map, but the database has no such column")
    for table, entry in m["tables"].items():
        where = f"{table} in the data map"
        if table not in real:
            wrong.append(f"{where}: the database has no such table")
            continue
        if entry.get("group") not in m["groups"]:
            wrong.append(f"{where}: no such group {entry.get('group')!r}")
        if entry.get("where") not in m["where"]:
            wrong.append(f"{where}: no such place {entry.get('where')!r}")
        keep = m["keep"].get(entry.get("keep", ""))
        if keep is None:
            wrong.append(f"{where}: no such 'keep' {entry.get('keep')!r}")
        elif keep.get("days") is not None and not entry.get("clock"):
            wrong.append(f"{where}: '{entry['keep']}' counts days, so it needs a 'clock': the column from which they count")
        if clock := entry.get("clock"):
            if real[table].get(clock) not in DATE_TYPES:
                wrong.append(f"{where}: the clock {clock} is no date or time column")
        for col, kind in entry.get("columns", {}).items():
            if kind not in m["data_kinds"]:
                wrong.append(f"{where}: {col} has the unknown kind {kind!r}")
    for name, f in m["files"].items():
        if f.get("group") not in m["groups"] or f.get("where") not in m["where"] or f.get("keep") not in m["keep"]:
            wrong.append(f"file {name} in the data map: group, where or keep is unknown")
    return wrong


def guess(column: str, type_: str) -> str:
    """A first guess for a draft; a person decides."""
    if column in ("id", "school_id") or column.endswith("_id") or type_ == "uuid":
        return "key"
    if type_ in DATE_TYPES or column.endswith("_at") or column in ("at", "since"):
        return "time"
    if "name" in column:
        return "name"
    if column in ("email",):
        return "contact"
    if column == "uid":
        return "id_number"
    if any(w in column for w in ("password", "secret", "token", "hash", "code")):
        return "secret_hash"
    if type_ in ("boolean",) or column in ("state", "kind", "language", "mode"):
        return "setting"
    return "content"


def draft(c: psycopg.Connection) -> dict:
    """The tables that the map does not know yet, as a start for school/modules/<name>/data.json. Group, where, keep and clock are only guesses."""
    known, out = load()["tables"], {}
    for table, cols in columns(c).items():
        if table in known:
            continue
        clock = next((col for col in ("at", "made_at", "created_at") if col in cols), None)
        out[table] = {"group": "?", "where": "this_pc", "keep": "default", **({"clock": clock} if clock else {}), "columns": {col: guess(col, t) for col, t in cols.items()}}
    return {"tables": out}
