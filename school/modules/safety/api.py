"""Safety (module 14): what we store and why, when it goes, and the audit log (PDF 9.2 to 9.5).

    GET  /safety/map          the data map, for everybody who signs in (PDF 9.3: privacy notices for students and teachers)
    GET  /safety/due          which rows are older than the map allows: a dry run, nothing is deleted
    POST /safety/due          the same, noted in safety.sweep and in the audit log
    GET  /safety/log          the audit log with filters, 50 lines a page
    GET  /safety/log/export   the same lines as a file for Excel (CSV); the export itself goes into the log (PDF 9.5: data exports)

Who reads the log and the deletions (PDF 2.3, 2.4, 15): the office of a school (school_admin) its own school; UAvatar's admin (platform_admin) every school and
UAvatar's own log, on a server only with his second factor. Everybody else is refused, call by call.
"""
from __future__ import annotations

import csv
import json
import io
from dataclasses import asdict
from datetime import date, datetime
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel

from school import db, events
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import practice

from . import datamap, sweep

router = APIRouter()
ALL = ("student", "teacher", "school_admin", "guardian", "platform_admin")
PAGE = 50
MOST_EXPORTED = 10_000


# ---- who may read the log and the deletions

def reader(me: Person = Depends(signed_in)) -> Person:
    """The office of a school, or UAvatar's admin with his second factor (on a PC a stand-in is enough)."""
    if me.is_a("school_admin") and me.school_id:
        return me
    if me.is_a("platform_admin") and not me.school_id and (me.factors >= 2 or practice()):
        return me
    raise Refused(403, "You do not have the right for this.", "Only the office of your school, or UAvatar's admin with the second factor.", code="no_right")


def uavatar(me: Person) -> bool:
    return me.is_a("platform_admin") and not me.school_id


def our_school(id: str | UUID) -> str:
    """The id of a school that exists, read from our own database: only then may db.school_by_id use it."""
    with db.platform() as c:
        row = c.execute("select id from core.school where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such school.", code="no_school")
    return str(row["id"])


def schools() -> list[dict]:
    with db.platform() as c:
        return c.execute("select id, uid, name from core.school order by name").fetchall()


# ---- the data map

class Column(BaseModel):
    name: str
    kind: str


class Table(BaseModel):
    name: str
    where: str
    keep: str
    days: int | None
    columns: list[Column]


class File(BaseModel):
    id: str
    what: dict[str, str]
    where: str
    keep: str
    days: int | None


class Group(BaseModel):
    id: str
    title: dict[str, str]
    whose: dict[str, str]
    why: dict[str, str]
    who: dict[str, str]
    tables: list[Table]
    files: list[File]


class Map(BaseModel):
    groups: list[Group]
    data_kinds: dict[str, dict[str, str]]
    where: dict[str, dict[str, str]]
    keep: dict[str, dict[str, Any]]


@router.get("/map")
def data_map(me: Person = need(*ALL)) -> Map:
    """What we store, whose it is, why, who sees it, where it lives and how long it stays. The same for everybody: it is a notice, not data of a person."""
    m = datamap.load()
    days = lambda kind: m["keep"].get(kind, m["keep"]["default"])["days"]
    groups = []
    for gid, g in m["groups"].items():
        tables = [Table(name=t, where=e["where"], keep=e["keep"], days=days(e["keep"]), columns=[Column(name=c, kind=k) for c, k in e["columns"].items()])
                  for t, e in sorted(m["tables"].items()) if e["group"] == gid]
        found = [File(id=f, what=e["what"], where=e["where"], keep=e["keep"], days=days(e["keep"])) for f, e in m["files"].items() if e["group"] == gid]
        groups.append(Group(id=gid, title=g["title"], whose=g["whose"], why=g["why"], who=g["who"], tables=tables, files=found))
    return Map(groups=groups, data_kinds=m["data_kinds"], where=m["where"], keep={k: {n: v for n, v in e.items()} for k, e in m["keep"].items()})


# ---- when data goes

class DueRow(BaseModel):
    table: str
    group: str
    keep: str
    days: int
    rows: int
    deletes: bool


class Check(BaseModel):
    at: datetime
    dry: bool
    by_uid: str
    total: int


class SchoolDue(BaseModel):
    school_id: str
    school: str
    rows: list[DueRow]
    total: int
    checks: list[Check]


class Due(BaseModel):
    practice: bool
    schools: list[SchoolDue]
    platform: list[DueRow]  # only for UAvatar's admin: what belongs to no school


def _school_due(c: psycopg.Connection, school_id: str, name: str) -> SchoolDue:
    rows = sweep.school_due(c)
    checks = c.execute("select at, dry, by_uid, total from safety.sweep order by at desc limit 5").fetchall()
    return SchoolDue(school_id=school_id, school=name, rows=[DueRow(**asdict(d)) for d in rows], total=sum(d.rows for d in rows), checks=checks)


def _due(me: Person, note: bool) -> Due:
    found = []
    if uavatar(me):
        for s in schools():
            with db.school_by_id(str(s["id"])) as c:
                if note:
                    sweep.note(c, me, str(s["id"]), sweep.school_due(c), dry=True)
                found.append(_school_due(c, str(s["id"]), s["name"]))
        platform = [DueRow(**asdict(d)) for d in sweep.platform_due()]
        if note:
            with db.platform() as c:
                events.audit(c, me, "safety.checked", "", total=sum(d.rows for d in platform), rows={d.table: d.rows for d in platform if d.rows})
    else:
        with db.school(me) as c:
            name = c.execute("select name from core.school").fetchone()["name"]
            if note:
                sweep.note(c, me, me.school_id, sweep.school_due(c), dry=True)
            found.append(_school_due(c, me.school_id, name))
        platform = []
    return Due(practice=practice(), schools=found, platform=platform)


@router.get("/due")
def due(me: Person = Depends(reader)) -> Due:
    """A dry run: what the deletion at night would take now. Nothing is deleted."""
    return _due(me, note=False)


@router.post("/due")
def check(me: Person = Depends(reader)) -> Due:
    """The same dry run, noted as a check of the school and in the audit log."""
    return _due(me, note=True)


# ---- the audit log

class Line(BaseModel):
    n: int
    at: datetime
    who: str
    who_uid: str
    what: str
    target: str
    detail: dict[str, Any]


class Place(BaseModel):
    id: str  # "uavatar" or the id of a school
    name: str


class Log(BaseModel):
    place: str
    places: list[Place]  # where this person may look
    lines: list[Line]
    total: int
    page: int
    pages: int
    whats: list[str]  # the kinds that stand in this log, for the filter
    whole: bool  # the chain of hashes is unbroken: no line was changed or taken away


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


SCHOOL_LOG = """from core.audit a left join core.person p on p.id = a.person_id
                where (%(what)s = '' or a.what = %(what)s or a.what like %(prefix)s)
                  and (%(since)s::date is null or a.at >= %(since)s::date) and (%(until)s::date is null or a.at < %(until)s::date + 1)
                  and (%(who)s = '' or p.shown_name ilike %(who_like)s or p.uid = upper(%(who)s))
                  and (%(text)s = '' or a.target ilike %(text_like)s or a.detail::text ilike %(text_like)s)"""
PLATFORM_LOG = SCHOOL_LOG.replace("core.audit a left join core.person p", "core.platform_audit a left join core.platform_person p")
SCHOOL_WHOLE = """select count(*) as n from (select a.*, lag(hash, 1, '') over (order by n) as real_before from core.audit a) a
                  where a.before_hash <> a.real_before or a.hash <> core.audit_hash(row(a.id, a.school_id, a.n, a.at, a.person_id, a.what, a.target, a.detail,
                  a.before_hash, a.hash, a.changed_at)::core.audit)"""
PLATFORM_WHOLE = """select count(*) as n from (select a.*, lag(hash, 1, '') over (order by n) as real_before from core.platform_audit a) a
                    where a.before_hash <> a.real_before or a.hash <> core.platform_audit_hash(row(a.id, a.n, a.at, a.person_id, a.what, a.target, a.detail, a.before_hash, a.hash)::core.platform_audit)"""


def _filters(what: str, who: str, text: str, since: date | None, until: date | None) -> dict:
    return {"what": what, "prefix": (what.rstrip(".") + ".%") if what.endswith(".") else "", "who": who.strip(), "who_like": _like(who.strip()),
            "text": text.strip(), "text_like": _like(text.strip()), "since": since, "until": until}


def _open(me: Person, place: str):
    """The connection for this log, after the rights: a school's own log, or for UAvatar's admin any school's or UAvatar's own."""
    if not uavatar(me):
        if place not in ("", me.school_id):
            raise Refused(404, "There is no such log.", code="no_log")
        return db.school(me), me.school_id, False
    if place in ("", "uavatar"):
        return db.platform(), "uavatar", True
    try:
        UUID(place)
    except ValueError:
        raise Refused(404, "There is no such log.", code="no_log") from None
    school = our_school(place)
    return db.school_by_id(school), school, False


def _places(me: Person, c: psycopg.Connection) -> list[Place]:
    if uavatar(me):
        return [Place(id="uavatar", name="UAvatar"), *(Place(id=str(s["id"]), name=s["name"]) for s in schools())]
    return [Place(id=me.school_id, name=c.execute("select name from core.school").fetchone()["name"])]


class Filters:
    def __init__(self, place: str = Query("", max_length=40), what: str = Query("", max_length=80), who: str = Query("", max_length=120),
                 text: str = Query("", max_length=200), since: date | None = None, until: date | None = None, page: int = Query(1, ge=1, le=100_000)) -> None:
        if "\x00" in place + what + who + text:  # PostgreSQL keeps no NUL byte in a text: say so instead of failing
            raise Refused(422, "A filter holds a sign that cannot be searched for.", code="wrong_input")
        self.place, self.what, self.who, self.text, self.since, self.until, self.page = place, what, who, text, since, until, page


def _lines(c: psycopg.Connection, own: bool, f: Filters, limit: int, offset: int) -> tuple[list[dict], int]:
    base = PLATFORM_LOG if own else SCHOOL_LOG
    values = _filters(f.what, f.who, f.text, f.since, f.until) | {"limit": limit, "offset": offset}
    total = c.execute(f"select count(*) as n {base}", values).fetchone()["n"]
    rows = c.execute(f"""select a.n, a.at, coalesce(p.shown_name, '') as who, coalesce(p.uid, '') as who_uid, a.what, a.target, a.detail {base}
                         order by a.n desc limit %(limit)s offset %(offset)s""", values).fetchall()
    return rows, total


@router.get("/log")
def log(f: Filters = Depends(), me: Person = Depends(reader)) -> Log:
    opened, place, own = _open(me, f.place)
    with opened as c:
        rows, total = _lines(c, own, f, PAGE, (f.page - 1) * PAGE)
        whats = [r["what"] for r in c.execute(f"select distinct what from {'core.platform_audit' if own else 'core.audit'} order by 1").fetchall()]
        whole = c.execute(PLATFORM_WHOLE if own else SCHOOL_WHOLE).fetchone()["n"] == 0
        places = _places(me, c)
    if uavatar(me) and not own:  # UAvatar's admin in the log of a school: the names of UAvatar's people are not in it
        for r in rows:
            r["who"] = r["who"] or ""
    return Log(place=place, places=places, lines=rows, total=total, page=f.page, pages=max(1, -(-total // PAGE)), whats=whats, whole=whole)


DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r", "\n")


def cell(value: object) -> str:
    """A cell that Excel would read as a formula gets a ' in front (CSV injection): a name like =HYPERLINK(...) stays a name."""
    text = value if isinstance(value, str) else ("" if value is None else str(value))
    text = text.replace("\x00", "")
    return "'" + text if text.startswith(DANGEROUS_START) else text


@router.get("/log/export")
def export(f: Filters = Depends(), me: Person = Depends(reader)) -> Response:
    """All lines of the filter, at most 10,000, as a CSV file for Excel. The export goes into the log (PDF 9.5: data exports)."""
    opened, place, own = _open(me, f.place)
    with opened as c:
        rows, total = _lines(c, own, f, MOST_EXPORTED, 0)
        detail = {"place": "uavatar" if own else place, "lines": len(rows), "of": total, "kind": f.what, "person": f.who, "text": f.text,
                  "since": str(f.since or ""), "until": str(f.until or "")}
        if own:
            events.audit(c, me, "safety.log_exported", "", **detail)
        else:
            events.audit(c, me if me.school_id == place else sweep._in(me, place), "safety.log_exported", "", **detail)
    if uavatar(me) and not own:  # and in UAvatar's own log, who of UAvatar looked into a school
        with db.platform() as c:
            events.audit(c, me, "safety.log_exported", place, **detail)
    out = io.StringIO()
    out.write("\ufeff")  # Excel reads the file as UTF-8: Hebrew and Arabic names stay right
    write = csv.writer(out, lineterminator="\r\n")
    write.writerow(["n", "at", "who", "who_uid", "what", "target", "detail"])
    for r in rows:
        write.writerow([r["n"], r["at"].isoformat(), *(cell(r[k]) for k in ("who", "who_uid", "what", "target")), cell(json.dumps(r["detail"], ensure_ascii=False))])
    name = f"audit-log-{'uavatar' if own else place[:8]}-{date.today().isoformat()}.csv"
    return Response(out.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
