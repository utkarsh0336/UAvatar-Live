"""Safety (module 14, PDF 9.2 to 9.6): the audit log, how long data stays, and what we store and why.

    GET  /safety/log          the audit log with filters (part, action, person, words, days), 50 lines a page
    GET  /safety/log/unusual  what stands out in the last two weeks: many refused calls, many wrong sign-ins, a changed knowledge set, changed rights, many exports
    GET  /safety/log/check    is the chain of the log whole, and does it say what its signed daily marks say (marks.py)
    GET  /safety/log/export   the same lines as a file for Excel (CSV); the export itself goes into the log (PDF 9.5: data exports)
    GET  /safety/keep         how many days each kind of data stays, and within which borders the number may change
    PUT  /safety/keep/{kind}  another number of days
    GET  /safety/clean-up     what is over its time now, with everything that goes along: a look, nothing is gone afterwards
    POST /safety/clean-up     the yes to exactly that look: now it is deleted, with an entry in the log
    GET  /safety/map          what we store, for everybody who signs in (PDF 9.3: privacy notices for students and teachers)

What the AI may do in a school, what parents ask for, and incidents: care.py. The copies: copies.py. The end of a contract: leaving.py. UAvatar looks closer: closer.py.

Who (PDF 2.3, 2.4, 9.4: the school owns its data and controls access to it): the office of a school its own school; UAvatar's admin, on a server only with his second
factor, what belongs to UAvatar itself: its own log, the tries to sign in, the sessions. Neither sees the other's. Everybody else is refused, call by call.
"""
from __future__ import annotations

import csv
import io
import re
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from school import db, events, people
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import practice

from . import care, closer, copies, datamap, keeping, leaving, logbook, looks, marks, starts, words

router = APIRouter(lifespan=starts.lifespan)
router.include_router(care.router)
router.include_router(copies.router)
router.include_router(leaving.router)
router.include_router(closer.router)
people.NO_RIGHT.append(logbook.count_refused)
people.LOOKED.append(looks.looked)

EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
MOST_EXPORTED = 10_000
LOOK_COUNTS = timedelta(minutes=30)  # a yes counts for a look that is not older


# ---- who may

def reader(me: Person = Depends(signed_in)) -> Person:
    """The office of a school, or UAvatar's admin with his second factor (on a PC a stand-in is enough)."""
    if me.is_a("school_admin") and me.school_id:
        return me
    if me.is_a("platform_admin") and not me.school_id and (me.factors >= 2 or practice()):
        return me
    raise Refused(403, "You do not have the right for this.", "Only the office of your school, or UAvatar's admin with the second factor.", code="no_right")


reader.roles = frozenset({"school_admin", "platform_admin"})  # the attack test reads it, as in people.need


def uavatar(me: Person) -> bool:
    return me.is_a("platform_admin") and not me.school_id


@contextmanager
def mine(me: Person):
    """The database as this reader may see it: his school, or what belongs to UAvatar itself. Never both, never another school."""
    with db.platform() if uavatar(me) else db.school(me) as c:
        yield c


# ---- the audit log

class Line(BaseModel):
    n: int
    at: datetime
    who: str
    who_uid: str
    by: str  # when who is not a person of this list: itself, key, uavatar, deleted, unknown (logbook.named)
    module: str
    what: str
    target: str
    target_name: str
    about: str  # the name of the target, or the target in words
    detail: dict[str, Any]
    said: list[dict[str, str]]  # the same in words of the reader's language: {"key", "value"}
    hidden: int  # details that are not shown: they may hold somebody's words
    practice: bool


class Log(BaseModel):
    whose: str  # the school's name, "" for UAvatar itself
    zone: str  # the clock by which the days are counted and shown
    lines: list[Line]
    total: int
    page: int
    pages: int
    modules: dict[str, list[str]]  # the parts that stand in this log, each with its actions, for the filters


def filters(module: str = Query("", max_length=40), what: str = Query("", max_length=80), who: str = Query("", max_length=120), text: str = Query("", max_length=200),
            since: date | None = None, until: date | None = None, group: Literal["", "seen", "signins", "rights", "changes"] = "") -> logbook.Filters:
    if "\x00" in module + what + who + text:  # PostgreSQL keeps no NUL byte in a text: say so instead of failing
        raise Refused(422, "A filter holds a sign that cannot be searched for.", code="wrong_input")
    return logbook.Filters(module, what, who, text, since, min(until, date(9000, 1, 1)) if until else None, group)


def _about(language: str, r: dict) -> str:
    return words.about(language, r["target"], r["target_name"], bool(logbook.AN_ID.fullmatch(r["target"])), r["what"])


def _clock(zone: str) -> tzinfo:
    try:
        return ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


@router.get("/log")
def log(f: logbook.Filters = Depends(filters), page: int = Query(1, ge=1, le=100_000), language: words.Language = "en", me: Person = Depends(reader)) -> Log:
    with mine(me) as c:
        rows, total = logbook.lines(c, uavatar(me), f, logbook.PAGE, (page - 1) * logbook.PAGE)
        modules: dict[str, list[str]] = {}
        for what in logbook.kinds(c, uavatar(me)):
            modules.setdefault(logbook.module_of(what), []).append(what)
        whose = "" if uavatar(me) else c.execute("select name from core.school").fetchone()["name"]
        zone = logbook.zone(c, uavatar(me))
    clock = _clock(zone)
    for r in rows:
        r["said"], r["about"] = words.details(language, r["detail"], clock), _about(language, r)
    return Log(whose=whose, zone=zone, lines=rows, total=total, page=page, pages=max(1, -(-total // logbook.PAGE)), modules=modules)


class Unusual(BaseModel):
    kind: str
    day: date
    n: int
    last: datetime
    who: str
    who_uid: str
    by: str
    address: str
    calls: list[str]
    module: str
    what: str
    practice: bool


@router.get("/log/unusual")
def unusual(me: Person = Depends(reader)) -> list[Unusual]:
    with mine(me) as c:
        # which addresses were asked for helps only UAvatar; an office reads what it means and what to do
        return [Unusual(**vars(u) | ({} if uavatar(me) else {"calls": []})) for u in logbook.unusual(c, uavatar(me))]


class Whole(BaseModel):
    whole: bool  # no line between is missing or changed, the newest is the one that was written last, and the log says what its daily marks say
    lines: int
    marks: str  # good, none (no mark yet), or what is wrong with them: marks.py
    marked_at: datetime | None  # the newest signed mark, outside the database


@router.get("/log/check")
def check(me: Person = Depends(reader)) -> Whole:
    with mine(me) as c:
        wrong, marked_at = marks.check(c, marks.OURS if uavatar(me) else me.school_id)
        return Whole(whole=logbook.whole(c, uavatar(me)) and wrong in ("", "none"), marks=wrong or "good", marked_at=marked_at,
                     lines=c.execute(f"select count(*) as n from core.{'platform_audit' if uavatar(me) else 'audit'}").fetchone()["n"])


# Where a cell begins, also for an Excel that cuts at another sign than the comma, and with the wide signs of a Japanese or Chinese keyboard.
FORMULA = re.compile(r"(^|[;,|\t\r\n])(?=\s*[=+\-@\uff1d\uff0b\uff0d\uff20])|^(?=[\t\r\n])")


def cell(value: object) -> str:
    """A cell that Excel would read as a formula gets a ' in front (CSV injection): a name like =HYPERLINK(...) stays a name."""
    text = (value if isinstance(value, str) else "" if value is None else str(value)).replace("\x00", "")
    return FORMULA.sub(lambda m: (m[1] or "") + "'", text)


@router.get("/log/export")
def export(f: logbook.Filters = Depends(filters), language: words.Language = "en", me: Person = Depends(reader)) -> Response:
    """All lines of the filter, the newest 10,000 at most, as a CSV file for Excel, in the language of the page and by the clock of the school. The export goes into the
    log (PDF 9.5: data exports)."""
    with mine(me) as c:
        rows, total = logbook.lines(c, uavatar(me), f, MOST_EXPORTED, 0)
        zone = logbook.zone(c, uavatar(me))
        events.audit(c, me, "safety.log_exported", "", lines=len(rows), of=total, module=f.module, action=f.what, who=f.who, since=str(f.since or ""), until=str(f.until or ""))
    clock = _clock(zone)
    zone = zone if clock is not UTC else "UTC"
    out = io.StringIO()
    out.write("\ufeff")  # Excel reads the file as UTF-8: Hebrew and Arabic names stay right
    write = csv.writer(out, lineterminator="\r\n")
    t = lambda key, **values: words.say(language, key, key, **values)
    write.writerow([t("safety.file.line"), t("safety.file.when", zone=zone), t("safety.log.person"), t("safety.file.uid"), t("safety.log.part"), t("safety.log.what"), t("safety.log.target"),
                    t("safety.log.detail"), t("safety.file.hidden"), t("safety.log.practice")])
    for r in rows:
        write.writerow([r["n"], r["at"].astimezone(clock).strftime("%Y-%m-%d %H:%M:%S"),
                        *(cell(v) for v in (words.doer(language, r["who"], r["by"]), r["who_uid"], words.part(language, r["module"]), words.what(language, r["what"]), _about(language, r),
                                            "; ".join(f"{d['key']}: {cell(d['value'])}" for d in words.details(language, r["detail"], clock)))), r["hidden"], words.value(language, r["practice"])])
    return Response(out.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="audit-log-{"uavatar" if uavatar(me) else "school"}-{date.today().isoformat()}.csv"'})


# ---- how long data stays

Words = dict[str, str]


class KeepRule(BaseModel):
    kind: str
    name: Words
    note: Words
    days: int
    proposal: int
    least: int
    most: int
    fixed: bool  # nobody changes it, and the clean-up does not take it
    tables: list[Words]


class Other(BaseModel):
    what: Words
    how: Words


class CleanedUp(BaseModel):
    at: datetime
    who: str
    by: str
    total: int


class Keep(BaseModel):
    whose: str
    practice: bool
    zone: str
    rules: list[KeepRule]
    by_itself: list[Other]  # what a module, a browser or the working memory deletes without the clean-up
    last: list[CleanedUp]


def _keep(me: Person, c) -> Keep:
    m, own, ours = datamap.load(), keeping.chosen(c, uavatar(me)), uavatar(me)
    by_kind: dict[str, list] = {}
    for r in keeping.rules(c, ours, own):
        by_kind.setdefault(r.kind, []).append(r)
    rules = [KeepRule(kind=k, name=m["keep"][k]["name"], note=m["keep"][k]["note"], days=found[0].days, proposal=m["keep"][k]["days"], least=m["keep"][k]["least"],
                      most=m["keep"][k]["most"], fixed=keeping.fixed(k), tables=[r.entry["what"] for r in found]) for k, found in by_kind.items()]
    order = list(m["keep"])
    there = datamap.columns(c)
    itself = [Other(what=e["what"], how=e["self"]) for t, e in [*m["tables"].items(), *m["files"].items()]
              if "self" in e and datamap.here(there, t, e) and (e["group"] == "sign_in" or not ours)]
    log = "core.platform_audit a left join core.platform_person p" if ours else "core.audit a left join core.person p"
    last = c.execute(f"""select a.at, coalesce(p.shown_name, '') as who, a.person_id::text as doer, coalesce((a.detail->>'total')::int, 0) as total from {log} on p.id = a.person_id
                         where a.what = 'safety.data_deleted' order by a.n desc limit 5""").fetchall()
    logbook.named(c, ours, last)
    return Keep(whose="" if ours else c.execute("select name from core.school").fetchone()["name"], practice=practice(), zone=logbook.zone(c, ours),
                rules=sorted(rules, key=lambda r: (r.fixed, order.index(r.kind))), by_itself=itself, last=last)


@router.get("/keep")
def keep(me: Person = Depends(reader)) -> Keep:
    with mine(me) as c:
        return _keep(me, c)


class NewDays(BaseModel):
    days: int = Field(ge=1, le=3650)


@router.put("/keep/{kind}")
def change(kind: str, new: NewDays, me: Person = Depends(reader)) -> Keep:
    """Another number of days, within the borders of the data map. It deletes nothing by itself: the next look shows what it means."""
    with mine(me) as c:
        rule = next((r for r in keeping.rules(c, uavatar(me)) if r.kind == kind), None)
        if not rule:
            raise Refused(404, "There is no such kind of data.", code="no_kind")
        k = datamap.load()["keep"][kind]
        if k.get("fixed"):
            raise Refused(409, "This number is fixed.", code="fixed_days")
        if not k["least"] <= new.days <= k["most"]:
            raise Refused(422, f"Between {k['least']} and {k['most']} days are allowed.", code="days_outside", field="days")
        if new.days != rule.days:
            if uavatar(me):
                c.execute("""insert into safety.platform_keep (kind, days) values (%s, %s) on conflict (kind) do update set days = excluded.days, at = clock_timestamp()""", (kind, new.days))
            else:
                c.execute("""insert into safety.keep (school_id, kind, days) values (%s, %s, %s) on conflict (school_id, kind) do update set days = excluded.days""", (me.school_id, kind, new.days))
            events.audit(c, me, "safety.days_changed", kind, before=rule.days, after=new.days)
        return _keep(me, c)


# ---- the clean-up

class Going(BaseModel):
    what: Words
    kind: Words
    days: int
    rows: int
    oldest: datetime | None
    along: list[dict[str, Any]]  # {"what": Words, "rows": n}
    people: list[dict[str, str]]  # for people: who would go, {"uid", "name"}, the first 20; `rows` says how many there are
    stuck: int  # old enough, but something still needs them


class Look(BaseModel):
    at: datetime
    mark: str
    total: int
    zone: str
    going: list[Going]


def _look(found: list[keeping.Found], at: datetime, zone: str) -> Look:
    m = datamap.load()
    what = lambda t: m["tables"].get(t, {}).get("what") or {"en": t}
    return Look(at=at, mark=keeping.mark(found, at), total=keeping.total(found), zone=zone,
                going=[Going(what=what(f.table), kind=m["keep"][f.kind]["name"], days=f.days, rows=f.rows, oldest=f.oldest, stuck=f.stuck, people=f.people[:keeping.NAMED],
                             along=[{"what": what(t), "rows": n} for t, n in sorted(f.along.items(), key=lambda x: -x[1])]) for f in found])


@router.get("/clean-up")
def look(me: Person = Depends(reader)) -> Look:
    """What would go now. It is deleted and put back in one transaction, so the numbers are exact; afterwards everything is still there."""
    at = datetime.now(UTC)
    if uavatar(me):
        found = keeping.clean_uavatar(at, really=False)
        with db.platform() as c:
            return _look(found, at, logbook.zone(c, True))
    with db.school(me) as c:
        return _look(keeping.clean(c, at, really=False), at, logbook.zone(c, False))


class Yes(BaseModel):
    at: datetime
    mark: str = Field(min_length=1, max_length=64)


class Done(BaseModel):
    total: int


@router.post("/clean-up")
def clean_up(yes: Yes, me: Person = Depends(reader)) -> Done:
    """Deletes exactly what the look showed. Something changed since then (another number of days, new rows over their time, somebody else was faster): nothing goes, look again."""
    if yes.at.tzinfo is None or not datetime.now(UTC) - LOOK_COUNTS <= yes.at <= datetime.now(UTC):
        raise Refused(409, "This look is too old.", "Look again what would go now.", code="look_again")

    def same(found: list[keeping.Found]) -> None:
        if not keeping.total(found) or keeping.mark(found, yes.at) != yes.mark:
            raise Refused(409, "Something has changed since you looked.", "Look again what would go now.", code="look_again")

    if uavatar(me):
        found = keeping.clean_uavatar(yes.at, really=True, answer_for=same, by=me)
    else:
        with db.school(me) as c:
            found = keeping.clean(c, yes.at, really=True)
            same(found)  # it refuses inside the transaction: then everything is still there
            keeping.note(c, me, found)
    return Done(total=keeping.total(found))


# ---- what we store

class Column(BaseModel):
    name: str
    kind: str


class Table(BaseModel):
    name: str
    what: Words
    where: str
    keep: str
    days: int | None
    self: Words | None = None
    readers: list[str]
    columns: list[Column]


class File(BaseModel):
    id: str
    what: Words
    where: str
    keep: str
    self: Words | None = None


class Group(BaseModel):
    id: str
    title: Words
    whose: Words
    why: Words
    who: Words
    tables: list[Table]
    files: list[File]


class Map(BaseModel):
    whose: str
    groups: list[Group]
    data_kinds: dict[str, Words]
    where: dict[str, Words]
    keep: dict[str, dict[str, Any]]


@router.get("/map")
def data_map(me: Person = need(*EVERYONE)) -> Map:
    """What we store, whose it is, why, who sees it, where it lives and how long it stays, with the numbers of days of the reader's own school.
    A notice, not data of a person. The tables, their columns and who can read them come from the database itself."""
    m = datamap.load()
    with mine(me) as c:
        real, can_read, own = datamap.columns(c), datamap.readers(c), keeping.chosen(c, uavatar(me))
        whose = "" if uavatar(me) else c.execute("select name from core.school").fetchone()["name"]
    days = lambda kind: keeping._days(kind, own) if kind in m["keep"] else None
    groups = []
    for gid, g in m["groups"].items():
        tables = [Table(name=t, what=e["what"], where=e["where"], keep=e["keep"], days=days(e["keep"]), self=e.get("self"), readers=can_read.get(t, []),
                        columns=[Column(name=col, kind=e["columns"].get(col, "content")) for col in real[t]]) for t, e in m["tables"].items() if e["group"] == gid and t in real]
        found = [File(id=f, what=e["what"], where=e["where"], keep=e["keep"], self=e.get("self")) for f, e in m["files"].items() if e["group"] == gid and datamap.here(real, f, e)]
        if tables or found:
            groups.append(Group(id=gid, title=g["title"], whose=g["whose"], why=g["why"], who=g["who"], tables=tables, files=found))
    return Map(whose=whose, groups=groups, data_kinds=m["data_kinds"], where=m["where"], keep=m["keep"])

