"""The data map (module 14, task 14.1, PDF 9.2, 9.4, 9.6): every table and every column of every module, with what it holds, about whom, why, who can read it and how
long it stays.

The tables, their columns and the roles that can read them come from the database itself. The short word about each comes from docs/school/security/data.json and from
school/modules/<name>/data.json, so nobody has to change a file of another module. tests/test_data_map.py compares both: a table or a column without a word makes the
tests red. A module that is still on its own branch may have its words ready in docs/school/security/waiting; they count as soon as its tables are there.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import psycopg

from school.languages import CODES
from school.settings import MODULES, REPO

CENTRAL = REPO / "docs/school/security/data.json"
WAITING = REPO / "docs/school/security/waiting"
LANGUAGES = CODES
SYSTEM = ("pg_catalog", "information_schema", "pg_toast")
DATE_TYPES = ("date", "timestamp with time zone", "timestamp without time zone")
# Who the roles of the database are, for "who can read it"; the page has a text for each.
READERS = {"school_app": "school", "school_platform": "platform", "school_knowledge": "knowledge", "school_door": "door", "school_machines": "platform", "school_visitor": "visitor"}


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
    for file in sorted(WAITING.glob("*.json")):  # a module's own words count more than the ones prepared for it
        part = json.loads(file.read_text("utf-8"))
        for section, entries in whole.items():
            for name, value in part.get(section, {}).items():
                entries.setdefault(name, value | {"waiting": file.stem.partition("-")[2]} if section in ("tables", "files") else value)
    return whole


def keep_days(kind: str) -> int | None:
    """The proposal of module 14: days until data of this kind is deleted; None: it has no fixed end (it goes with the person, the contract or the licence).
    An unknown kind: the default, 365. What a school chose itself: keeping.days()."""
    keep = load()["keep"]
    return keep.get(kind, keep["default"])["days"]


def clocks(entry: dict) -> list[str]:
    """The columns from which the days count: the first one that is filled in."""
    clock = entry.get("clock") or []
    return [clock] if isinstance(clock, str) else list(clock)


def columns(c: psycopg.Connection) -> dict[str, dict[str, str]]:
    """What the database really has: {"core.person": {"given_name": "text", ...}}. From the catalogue, which every role can read; no row of a table is touched."""
    rows = c.execute("""select n.nspname || '.' || c.relname as t, a.attname as col, format_type(a.atttypid, null) as type
                        from pg_class c join pg_namespace n on n.oid = c.relnamespace join pg_attribute a on a.attrelid = c.oid
                        where c.relkind in ('r', 'p') and a.attnum > 0 and not a.attisdropped and n.nspname <> all(%s) and n.nspname not like 'pg\\_%%'
                        order by 1, a.attnum""", (list(SYSTEM),)).fetchall()
    found: dict[str, dict[str, str]] = {}
    for r in rows:
        found.setdefault(r["t"], {})[r["col"]] = r["type"]
    return found


def here(real: dict, name: str, entry: dict) -> bool:
    """Is this table, or the module of this file, in this copy? Words that wait for a module are not shown before it is there."""
    return name in real or "columns" not in entry and (not entry.get("waiting") or any(t.startswith(f"{entry['waiting']}.") for t in real))


def readers(c: psycopg.Connection) -> dict[str, list[str]]:
    """Which part of the program can read a table at all, as the database has it: {"core.person": ["school", "door"]}. The rows it sees there are fewer: only its own school."""
    rows = c.execute("""select n.nspname || '.' || c.relname as t, r.rolname as role from pg_class c join pg_namespace n on n.oid = c.relnamespace cross join pg_roles r
                        where c.relkind in ('r', 'p') and r.rolname = any(%s) and n.nspname <> all(%s) and n.nspname not like 'pg\\_%%'
                          and has_schema_privilege(r.oid, n.oid, 'USAGE') and has_any_column_privilege(r.oid, c.oid, 'SELECT') order by 1, 2""", (list(READERS), list(SYSTEM))).fetchall()
    found: dict[str, list[str]] = {}
    for r in rows:
        who = READERS[r["role"]]
        if who not in found.setdefault(r["t"], []):
            found[r["t"]].append(who)
    return found


def _texts(name: str, words: dict) -> list[str]:
    return [f"{name} has no text in {lang}" for lang in LANGUAGES if not str((words or {}).get(lang, "")).strip()]


def problems(c: psycopg.Connection) -> list[str]:
    """Everything in which the map and the database disagree, or the map is not complete. Empty: the map is true."""
    m, real, wrong = load(), columns(c), []
    for section, called in (("data_kinds", "data kind"), ("where", "place")):
        for k, v in m[section].items():
            wrong += _texts(f"{called} {k}", v)
    for name, group in m["groups"].items():
        for part in ("title", "whose", "why", "who"):
            wrong += _texts(f"group {name}: '{part}'", group.get(part, {}))
    for name, keep in m["keep"].items():
        wrong += _texts(f"how long {name}: 'name'", keep.get("name", {})) + _texts(f"how long {name}: 'note'", keep.get("note", {}))
        days, least, most = keep.get("days"), keep.get("least"), keep.get("most")
        if days is not None and not (all(isinstance(n, int) for n in (days, least, most)) and 1 <= least <= days <= most <= 3650):
            wrong.append(f"how long {name}: least, days and most must be whole numbers, 1 <= least <= days <= most <= 3650")
    for table, cols in real.items():
        entry = m["tables"].get(table)
        if not entry:
            wrong.append(f"{table} is not in the data map. Write it into school/modules/<your module>/data.json: what, group, where, keep and each column with its kind "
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
            if not entry.get("waiting"):
                wrong.append(f"{where}: the database has no such table")
            continue
        wrong += _texts(f"{where}: 'what'", entry.get("what", {}))
        if "self" in entry:
            wrong += _texts(f"{where}: 'self'", entry["self"])
        if entry.get("group") not in m["groups"]:
            wrong.append(f"{where}: no such group {entry.get('group')!r}")
        if entry.get("where") not in m["where"]:
            wrong.append(f"{where}: no such place {entry.get('where')!r}")
        keep = m["keep"].get(entry.get("keep", ""))
        if keep is None:
            wrong.append(f"{where}: no such 'keep' {entry.get('keep')!r}")
        elif keep.get("days") is not None and not clocks(entry):
            wrong.append(f"{where}: '{entry['keep']}' counts days, so it needs a 'clock': the column from which they count")
        for clock in clocks(entry):
            if real[table].get(clock) not in DATE_TYPES:
                wrong.append(f"{where}: the clock {clock} is no date or time column")
        for col, kind in entry.get("columns", {}).items():
            if kind not in m["data_kinds"]:
                wrong.append(f"{where}: {col} has the unknown kind {kind!r}")
    for name, f in m["files"].items():
        wrong += _texts(f"file {name}: 'what'", f.get("what", {})) + (_texts(f"file {name}: 'self'", f["self"]) if "self" in f else [])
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
    if column in ("email", "phone"):
        return "contact"
    if column == "uid":
        return "id_number"
    if any(w in column for w in ("password", "secret", "token", "hash", "code")):
        return "secret_hash"
    if type_ in ("boolean",) or column in ("state", "kind", "language", "mode"):
        return "setting"
    return "content"


def draft(c: psycopg.Connection) -> dict:
    """The tables that the map does not know yet, as a start for school/modules/<name>/data.json. What, group, where, keep and clock are only guesses."""
    known, out = load()["tables"], {}
    for table, cols in columns(c).items():
        if table in known:
            continue
        clock = next((col for col in ("at", "made_at", "created_at") if col in cols), None)
        out[table] = {"what": {lang: "?" for lang in LANGUAGES}, "group": "?", "where": "this_pc", "keep": "default", **({"clock": clock} if clock else {}),
                      "columns": {col: guess(col, t) for col, t in cols.items()}}
    return {"tables": out}
