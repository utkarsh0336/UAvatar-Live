"""Links to other school software (module 11, PDF section 14: school management systems, LMS and SIS, Google and Microsoft, through documented and secure APIs).

    /links/keys ...        keys for other programs: the school office makes them (or UAvatar's admin, for one school), shown once, kept as a hash
    /links/v1/...          what another program may read with a key: the school, its classes, the students and teachers of a class, the OneRoster zip
    /links/lists ...       the student list in and out: OneRoster 1.2 (CSV in a zip) and Excel; in with a preview first, then all of it or nothing
    /links/accounts ...    Google Workspace and Microsoft 365, prepared: the settings are kept, nothing is sent, the state says "account needed"
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import re
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, field_validator

from school import db, events
from school.limits import takes_files
from school.offers import ask
from school.people import Person, need
from school.problems import Refused
from school.settings import port, practice

from . import excel, files, roster, wishes
from .keys import SCOPES, interface, make, program, revoke_seen, state, written

router = APIRouter()
router.include_router(wishes.router)


class Utf8(JSONResponse):
    """What another program reads, with the alphabet said in the header: Windows PowerShell 5.1 reads names in Hebrew and Arabic wrongly without it."""
    media_type = "application/json; charset=utf-8"


LIST_MB = 5  # a list of students: 5 MB as a file are tens of thousands of rows


# ---- who decides: the office of a school for its own school; UAvatar's admin (with the second factor) for the school he chooses

def _admin_ok(me: Person) -> None:
    if me.is_a("platform_admin") and not (me.factors >= 2 or practice()):
        raise Refused(403, "Sign in with your second factor first.", code="second_factor")


@contextmanager
def office(me: Person, school: UUID | None) -> Iterator[tuple[psycopg.Connection, Person]]:
    """The connection of the school, and the person as the audit log of that school names him. A school_admin always gets his own school."""
    if me.is_a("school_admin"):
        with db.school(me) as c:
            yield c, me
        return
    _admin_ok(me)
    if school is None:
        raise Refused(422, "Choose a school first.", code="no_school")
    with db.platform() as c:
        if not c.execute("select 1 from core.school where id = %s", (school,)).fetchone():
            raise Refused(404, "There is no such school.", code="no_school")
    with db.school_by_id(str(school)) as c:  # the id was checked against the list of schools above
        yield c, replace(me, school_id=str(school))


def _platform_note(me: Person, what: str, target: str, **detail) -> None:
    """UAvatar's own log also says what its admin did in a school."""
    if not me.is_a("school_admin") and me.is_a("platform_admin"):
        with db.platform() as c:
            events.audit(c, me, what, target, **detail)


Interface = Literal["on", "ended", "plan", "off"]  # may other programs read this school, or why not: keys.interface()


class School(BaseModel):
    id: UUID
    name: str
    interface: Interface
    keys_active: int
    last_used_at: datetime | None  # when a program last read this school
    linked: bool  # another program gives it its student list (OneRoster)
    zone: str  # its dates are shown by the clock of the school, not of the computer that looks at them


@router.get("/schools")
def schools(me: Person = need("platform_admin")) -> list[School]:
    """All schools for UAvatar's admin: which of them other programs may read, and with how many keys. Numbers only, no name of a person."""
    _admin_ok(me)
    with db.platform() as c:
        rows = c.execute("select id, name, time_zone as zone from core.school where state = 'active' order by name").fetchall()
    out = []
    for r in rows:
        with db.school_by_id(str(r["id"])) as c:
            seen = c.execute("""select count(*) filter (where revoked_at is null and expires_at > now()) as keys_active, max(last_used_at) as last_used_at,
                                       exists (select from links.outside) as linked from links.key""").fetchone()
            out.append(School(**r, **seen, interface=interface(c, str(r["id"]))))
    return out


# ---- keys

class NewKey(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    scopes: list[Literal["classes.read", "students.read", "teachers.read", "oneroster.read"]] = Field(min_length=1, max_length=4)
    days: int = Field(default=90, ge=1, le=365)
    per_minute: int = Field(default=60, ge=1, le=600)

    @field_validator("name")
    @classmethod
    def plain(cls, v: str) -> str:
        v = v.strip()
        if not v or files.bad(v):
            raise ValueError("a plain name")
        return v


class Key(BaseModel):
    id: UUID
    name: str
    prefix: str
    scopes: list[str]
    per_minute: int
    expires_at: datetime
    made_by_name: str
    made_at: datetime
    revoked_at: datetime | None
    revoked_by_name: str
    revoked_why: str
    last_used_at: datetime | None
    uses: int
    practice: bool
    state: Literal["active", "ended", "revoked"]
    zone: str


class MadeKey(Key):
    key: str  # shown this once


KEY_ROW = """select id, name, prefix, scopes, per_minute, expires_at, made_by_name, made_at, revoked_at, revoked_by_name, revoked_why, last_used_at, uses, practice,
                    (select time_zone from core.school) as zone from links.key"""


def _key(row: dict) -> dict:
    return row | {"state": state(row, datetime.now(UTC))}


@router.get("/keys")
def all_keys(school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> list[Key]:
    with office(me, school) as (c, _):
        return [_key(r) for r in c.execute(f"{KEY_ROW} order by revoked_at is not null, expires_at < now(), made_at desc").fetchall()]


@router.post("/keys", status_code=201)
def new_key(new: NewKey, school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> MadeKey:
    if seen := written(new.name):  # somebody pasted a key where its name belongs: it would stand in lists and in the log
        revoke_seen(seen)
        raise Refused(422, "A key never goes into a name. If it was a real key, it has just been revoked.", code="key_in_name", field="name")
    key, prefix, hashed = make()
    with office(me, school) as (c, who):
        if interface(c, who.school_id) != "on":
            raise Refused(403, "The licence of this school does not have the interface for other programs.", "The school office asks UAvatar for it.", code="no_interface")
        row = c.execute("""insert into links.key (school_id, name, prefix, hash, scopes, per_minute, expires_at, made_by, made_by_name)
                           values (%s, %s, %s, %s, %s, %s, now() + %s, %s, %s) returning id""",
                        (who.school_id, new.name, prefix, hashed, sorted(set(new.scopes)), new.per_minute, timedelta(days=new.days), me.id, me.name)).fetchone()
        events.audit(c, who, "key.made", str(row["id"]), name=new.name, scopes=sorted(set(new.scopes)), days=new.days, per_minute=new.per_minute,
                     by="uavatar" if who is not me else "office")
        made = _key(c.execute(f"{KEY_ROW} where id = %s", (row["id"],)).fetchone())
    _platform_note(me, "key.made", str(row["id"]), school=str(school), name=new.name)
    return made | {"key": key}


@router.post("/keys/{id}/revoke")
def revoke(id: UUID, school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> Key:
    with office(me, school) as (c, who):
        if not c.execute("update links.key set revoked_at = now(), revoked_by_name = %s, revoked_why = 'office' where id = %s and revoked_at is null", (me.name, id)).rowcount:
            if not c.execute("select 1 from links.key where id = %s", (id,)).fetchone():
                raise Refused(404, "There is no such key.", code="no_key")
        else:
            events.audit(c, who, "key.revoked", str(id), why="office")
        row = _key(c.execute(f"{KEY_ROW} where id = %s", (id,)).fetchone())
    _platform_note(me, "key.revoked", str(id), school=str(school))
    return row


# ---- what another program reads with a key (the description for people is the page /links/docs)

class V1School(BaseModel):
    id: str
    name: str
    country: str
    language: str


class V1Class(BaseModel):
    id: str
    name: str
    grade: int
    year: str
    students: int


class V1Student(BaseModel):
    id: str
    outside_id: str
    given_name: str
    family_name: str
    seat: str


class V1Teacher(BaseModel):
    id: str
    name: str
    subject: str


UID = re.compile(r"^C-[0-9A-Z]{4}-[0-9A-Z]{4}$")


def _class(c: psycopg.Connection, uid: str) -> dict:
    """A class of the key's own school, by its U Avatar ID. A class of another school is not there, whatever its ID."""
    row = c.execute("select id from core.class where uid = %s", (uid.upper(),)).fetchone() if UID.match(uid.upper()) else None
    if not row:
        raise Refused(404, "There is no such class.", code="no_class")
    return row


CLASSES = """select k.uid as id, k.name, k.grade, y.name as year, (select count(*) from core.class_student s join core.person p on p.id = s.person_id
             where s.class_id = k.id and p.left_on is null) as students from core.class k join core.year y on y.id = k.year_id"""


@router.get("/v1/school", response_class=Utf8)
def v1_school(me: Person = Depends(program("classes.read"))) -> V1School:
    with db.school(me) as c:
        return c.execute("select uid as id, name, country, language from core.school").fetchone()


@router.get("/v1/classes", response_class=Utf8)
def v1_classes(me: Person = Depends(program("classes.read"))) -> list[V1Class]:
    with db.school(me) as c:
        return c.execute(f"{CLASSES} order by y.starts_on desc, k.grade, k.name limit 1000").fetchall()


@router.get("/v1/classes/{uid}", response_class=Utf8)
def v1_class(uid: str, me: Person = Depends(program("classes.read"))) -> V1Class:
    with db.school(me) as c:
        return c.execute(f"{CLASSES} where k.id = %s", (_class(c, uid)["id"],)).fetchone()


@router.get("/v1/classes/{uid}/students", response_class=Utf8)
def v1_students(uid: str, me: Person = Depends(program("students.read"))) -> list[V1Student]:
    with db.school(me) as c:
        rows = c.execute("""select p.id as person, p.uid as id, coalesce(o.sourced_id, p.uid) as outside_id, p.given_name, p.family_name, s.seat
                            from core.class_student s join core.person p on p.id = s.person_id left join links.outside o on o.person_id = p.id
                            where s.class_id = %s and p.left_on is null order by p.family_name, p.given_name, p.uid limit 1000""", (_class(c, uid)["id"],)).fetchall()
        return [r for r in rows if ask("people.agreed", c, r["person"], "outside", stand_in=True)]  # only whose parents said yes to another program


@router.get("/v1/classes/{uid}/teachers", response_class=Utf8)
def v1_teachers(uid: str, me: Person = Depends(program("teachers.read"))) -> list[V1Teacher]:
    with db.school(me) as c:
        return c.execute("""select p.uid as id, p.shown_name as name, j.name as subject from core.teaches t join core.person p on p.id = t.person_id
                            join core.subject j on j.id = t.subject_id where t.class_id = %s and p.left_on is null order by p.shown_name, j.name""",
                         (_class(c, uid)["id"],)).fetchall()


def _file(data: bytes, name: str, media: str) -> Response:
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


ZIP, XLSX = "application/zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/v1/oneroster", response_class=Response, responses={200: {"content": {ZIP: {}}}})
def v1_oneroster(me: Person = Depends(program("oneroster.read"))) -> Response:
    with db.school(me) as c:
        data = files.write_oneroster(roster.read_school(c, outside=True))
        events.audit(c, me, "roster.exported", me.school_id, format="oneroster", by="key")
    return _file(data, "oneroster.zip", ZIP)


# ---- the student list in and out, for the school office

class Lists(BaseModel):
    students: int
    classes: int
    years: int
    current_year: str
    linked: int  # students with the id of another program
    last_import: datetime | None
    zone: str


@router.get("/lists")
def lists(me: Person = need("school_admin")) -> Lists:
    with db.school(me) as c:
        row = c.execute("""select (select count(*) from core.person where kind = 'student' and left_on is null) as students, (select count(*) from core.class) as classes,
                                  (select count(*) from core.year) as years, (select count(*) from links.outside where kind = 'person') as linked,
                                  (select max(at) from core.audit where what = 'roster.imported') as last_import, (select time_zone from core.school) as zone""").fetchone()
        return row | {"current_year": roster.current_year(c)}


@router.get("/lists/oneroster.zip", response_class=Response, responses={200: {"content": {ZIP: {}}}})
def oneroster_out(me: Person = need("school_admin")) -> Response:
    with db.school(me) as c:
        data = files.write_oneroster(roster.read_school(c))
        events.audit(c, me, "roster.exported", me.school_id, format="oneroster")
    return _file(data, "oneroster.zip", ZIP)


@router.get("/lists/students.xlsx", response_class=Response, responses={200: {"content": {XLSX: {}}}})
def excel_out(language: Literal["en", "he", "ar"] = "en", me: Person = need("school_admin")) -> Response:
    with db.school(me) as c:
        data = excel.write_excel(roster.read_school(c), language)
        events.audit(c, me, "roster.exported", me.school_id, format="excel")
    return _file(data, "students.xlsx", XLSX)


async def _read(file: UploadFile) -> bytes:
    data = await file.read(LIST_MB * 1024 * 1024 + 1)
    if len(data) > LIST_MB * 1024 * 1024:
        raise Refused(413, f"This is more than {LIST_MB} MB at once.", "Send fewer or smaller files.", code="body_too_large")
    if not data:
        raise Refused(422, "This file is empty.", code="file_empty")
    return data


def _plan(c: psycopg.Connection, data: bytes, answers: dict[str, str]) -> tuple[roster.Plan, str, str, str]:
    clock, kind, faults = files.Clock(), files.kind_of(data), files.Faults()
    r = files.read_oneroster(data, faults, roster.today(c), clock) if kind == "oneroster" else excel.read_excel(data, faults, roster.current_year(c), clock)
    return roster.plan(c, r, kind, faults, answers, clock), kind, r.where, files.shown(r.org_name)


# Lists are read and compared beside the calls of everybody else: two at the same time in the whole service, and one of each school. The others wait or hear "busy".
_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="links-list")
_busy: set[str] = set()


async def _aside(me: Person, work: Callable[[], dict | Response]) -> dict | Response:
    if me.school_id in _busy:  # only ever touched on the event loop
        raise Refused(429, "Another list of this school is being read right now.", "Wait until it is finished and send this one again.", code="list_busy")
    _busy.add(me.school_id)
    try:
        return await asyncio.get_running_loop().run_in_executor(_workers, contextvars.copy_context().run, work)
    finally:
        _busy.discard(me.school_id)


def _answers(text: str) -> dict[str, str]:
    """What the office has said to the questions of the preview: {"row:7": "S-1234-5678", "row:8": "new", "row:9": "=row:8"}."""
    try:
        said = json.loads(text)
    except (ValueError, RecursionError):
        said = None
    if not isinstance(said, dict) or not all(isinstance(v, str) for v in said.values()):
        raise Refused(422, "The answers to the questions cannot be read.", "Look at the preview again.", code="answers_wrong")
    return said


@router.post("/lists/preview")
@takes_files(megabytes=LIST_MB + 1)
async def preview(file: UploadFile = File(...), answers: str = Form("{}", max_length=900_000), me: Person = need("school_admin")) -> dict:
    """What the list would change, name by name and field by field, every question and every fault. Nothing is saved; but a list without faults and open questions has
    been saved for a trial and thrown away again, so what a clean preview shows can be done."""
    data, given = await _read(file), _answers(answers)

    def work() -> Response:  # written as JSON here too: thousands of names are not written while everybody else waits
        with db.school(me) as c:
            p, kind, where, source = _plan(c, data, given)
            if p.ready and p.ops:
                roster.tried(c, me, p, kind)
            said = p.shown(kind, where) | {"source": source}  # the school that a OneRoster list names, so that the office sees whose list it is
        return Utf8(said)

    return await _aside(me, work)


@router.post("/lists/import")
@takes_files(megabytes=LIST_MB + 1)
async def bring_in(file: UploadFile = File(...), plan: str = Form(..., max_length=64), answers: str = Form("{}", max_length=900_000), me: Person = need("school_admin")) -> dict:
    """The same file and the same answers once more, with the mark of their preview: all of it or nothing. If the school changed since the preview, nothing happens."""
    data, said = await _read(file), _answers(answers)
    changed = Refused(409, "Since the preview, something has changed. Nothing was saved.", "Look at the preview again.", code="list_changed")

    def work() -> dict:
        try:
            with db.school(me) as c:
                c.execute("select pg_advisory_xact_lock(hashtext('links.list'), hashtext(%s))", (me.school_id,))
                p, kind, where, _ = _plan(c, data, said)
                if p.faults:
                    raise Refused(422, f"The list has {len(p.faults)} faults. Nothing was saved.", "Look at the preview, repair the file and send it again.", code="list_faults")
                if p.mark != plan:
                    raise changed
                if p.open:
                    raise Refused(422, f"{p.open} questions of the list are still open. Nothing was saved.", "Answer them in the preview.", code="list_questions")
                return {"counts": roster.apply(c, me, p, kind), "kind": kind, "where": where}
        except psycopg.IntegrityError:  # somebody else has changed the school in this very moment
            raise changed from None

    return await _aside(me, work)


# ---- Google and Microsoft, prepared

PROVIDERS = ("google", "microsoft")


class Account(BaseModel):
    provider: Literal["google", "microsoft"]
    state: Literal["account_needed"]
    domain: str
    tenant: str
    client_id: str
    sign_in: bool
    rosters: bool
    classes: bool
    saved_by_name: str
    saved_at: datetime | None
    zone: str
    redirect: str  # the address that the owner enters at Google or Microsoft; on a server always https


class AccountSettings(BaseModel):
    domain: str = Field(default="", max_length=253)
    tenant: str = Field(default="", max_length=36)
    client_id: str = Field(default="", max_length=200)
    sign_in: bool = False
    rosters: bool = False
    classes: bool = False

    @field_validator("domain", "tenant", "client_id")
    @classmethod
    def trimmed(cls, v: str) -> str:
        v = v.strip()
        if files.bad(v) or " " in v:
            raise ValueError("no spaces or control signs")
        return v


DOMAIN = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
GOOGLE_CLIENT = re.compile(r"^[0-9]{6,30}-[0-9a-z]{10,64}\.apps\.googleusercontent\.com$")


def _redirect(request: Request, provider: str) -> str:
    """Where Google or Microsoft would send a person back after signing in. On a PC the own address; a server has only https."""
    host = request.headers.get("host", f"127.0.0.1:{port()}")
    return f"{'http' if practice() else 'https'}://{host}/links/accounts/{provider}/back"


class WayBack(BaseModel):
    provider: Literal["google", "microsoft"]
    redirect: str


@router.get("/ways-back")
def ways_back(request: Request, me: Person = need("platform_admin")) -> list[WayBack]:
    """The two addresses that UAvatar enters once at Google and at Microsoft: the same for every school."""
    return [{"provider": p, "redirect": _redirect(request, p)} for p in PROVIDERS]


def _accounts(c: psycopg.Connection, request: Request) -> list[dict]:
    rows = {r["provider"]: r for r in c.execute("select provider, state, domain, tenant, client_id, sign_in, rosters, classes, saved_by_name, saved_at from links.account").fetchall()}
    empty = {"state": "account_needed", "domain": "", "tenant": "", "client_id": "", "sign_in": False, "rosters": False, "classes": False, "saved_by_name": "", "saved_at": None}
    zone = c.execute("select time_zone from core.school").fetchone()["time_zone"]
    return [{"provider": p, **(rows.get(p) or empty), "redirect": _redirect(request, p), "zone": zone} for p in PROVIDERS]


@router.get("/accounts")
def accounts(request: Request, me: Person = need("school_admin")) -> list[Account]:
    with db.school(me) as c:
        return _accounts(c, request)


@router.put("/accounts/{provider}")
def save_account(provider: Literal["google", "microsoft"], settings: AccountSettings, request: Request, me: Person = need("school_admin")) -> Account:
    """Only kept: nothing is sent to Google or Microsoft, and the state stays "account needed" until the owner has made the free developer entry."""
    domain, tenant, client = settings.domain.lower(), settings.tenant.lower(), settings.client_id
    if domain and not DOMAIN.match(domain):
        raise Refused(422, "This is not a domain like school.example.org.", code="bad_domain", )
    if tenant and (provider != "microsoft" or not GUID.match(tenant)):
        raise Refused(422, "The tenant of Microsoft is a GUID like 00000000-0000-0000-0000-000000000000.", code="bad_tenant")
    if client and not (GOOGLE_CLIENT.match(client) if provider == "google" else GUID.match(client.lower())):
        raise Refused(422, "This is not a client ID of this provider.", code="bad_client")
    with db.school(me) as c:
        c.execute("""insert into links.account (school_id, provider, domain, tenant, client_id, sign_in, rosters, classes, saved_by_name, saved_at)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                     on conflict (school_id, provider) do update set domain = excluded.domain, tenant = excluded.tenant, client_id = excluded.client_id,
                       sign_in = excluded.sign_in, rosters = excluded.rosters, classes = excluded.classes, saved_by_name = excluded.saved_by_name, saved_at = now()""",
                  (me.school_id, provider, domain, tenant, client if provider == "google" else client.lower(), settings.sign_in, settings.rosters, settings.classes, me.name))
        events.audit(c, me, "account.saved", provider, domain=domain, tenant=tenant, client_id=bool(client), sign_in=settings.sign_in, rosters=settings.rosters, classes=settings.classes)
        return next(a for a in _accounts(c, request) if a["provider"] == provider)


# ---- the start page of this part

class Overview(BaseModel):
    interface: Interface
    keys_active: int
    keys_all: int
    students: int
    classes: int
    accounts_needed: int
    example_class: str  # a class of this school for the examples of the description
    address: str  # where another program sends its calls


@router.get("/overview")
def overview(request: Request, school: UUID | None = None, me: Person = need("school_admin", "platform_admin")) -> Overview:
    with office(me, school) as (c, who):
        row = c.execute("""select (select count(*) from links.key where revoked_at is null and expires_at > now()) as keys_active, (select count(*) from links.key) as keys_all,
                                  (select count(*) from core.person where kind = 'student' and left_on is null) as students, (select count(*) from core.class) as classes,
                                  coalesce((select k.uid from core.class k join core.year y on y.id = k.year_id order by y.starts_on desc, k.grade, k.name limit 1), '') as example_class""").fetchone()
        row["interface"] = interface(c, str(who.school_id))
    return {**row, "accounts_needed": len(PROVIDERS), "address": f"http://127.0.0.1:{port()}" if practice() else f"https://{request.headers.get('host', '')}"}


__all__ = ["router", "SCOPES"]
