"""Lists by themselves (points 265 and 267): the school's own program gives its lists over the line, each night only what changed, once a week the whole list.

- The first time always with a look: the office sees name by name what would change, answers what is open and brings it in. Before that nothing comes by itself. After a change of the
  address, or when teachers or parents are switched on, it looks once more.
- A run that would take away more people than the office allows (most_gone), that has an open question or a fault in the list changes nothing at all: it stops and waits for the office.
- All of a run is one transaction, under the same lock as a list that somebody sends as a file, and every change stands in the audit log with the name of the source.

    /links/source            the settings (the secret goes in and never comes out), PUT, DELETE
    /links/source/look       what a whole list would change; nothing is saved
    /links/source/bring      the same again with the mark of the look: all of it or nothing
    /links/source/now        what the night does, now
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from school import db, events
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import crew, oneroster, out, roster, sealed, stand_roster
from .aside import aside
from .files import Clock, Faults, bad

router = APIRouter()
log = logging.getLogger("school.links")
WHOLE_EVERY = timedelta(days=7)
KEEP_RUNS = 60


@dataclass(frozen=True)
class Source:
    id: str
    school_id: str
    address: str
    token_address: str
    client_id: str
    secret: str
    org: str
    staff: bool
    parents: bool
    marks_back: bool
    most_gone: int
    practice: bool
    accepted_at: datetime | None
    changes_at: datetime | None
    full_at: datetime | None

    def line(self) -> oneroster.Line:
        return oneroster.Line(self.address, self.token_address, self.client_id, sealed.open_(self.secret, f"source/{self.school_id}"))

    def me(self) -> Person:
        """Who stands in the audit log for what comes at night: the source itself, with no right of a person."""
        return Person(self.id, "", "Lists by themselves", frozenset({"program"}), self.school_id)


def source(c: psycopg.Connection) -> Source:
    row = c.execute("select id::text, school_id::text, address, token_address, client_id, secret, org, staff, parents, marks_back, most_gone, practice, accepted_at, changes_at, full_at from links.source").fetchone()
    if not row:
        raise Refused(404, "No program is connected yet.", "Type its address first.", code="no_source")
    return Source(**row)


def _begin(c: psycopg.Connection, school_id: str, how: str, by: str) -> str:
    c.execute("update links.run set state = 'failed', code = 'broke_off', ended_at = now() where state = 'running' and at < now() - interval '15 minutes'")
    c.execute("delete from links.run where id in (select id from links.run order by at desc offset %s)", (KEEP_RUNS,))
    return str(c.execute("insert into links.run (school_id, how, by_name) values (%s, %s, %s) returning id", (school_id, how, by)).fetchone()["id"])


def _end(school_id: str, run: str, state: str, code: str = "", counts: dict | None = None, whole: bool = True) -> None:
    with db.school_by_id(school_id) as c:
        c.execute("update links.run set state = %s, code = %s, counts = %s, whole = %s, ended_at = clock_timestamp() where id = %s", (state, code, Jsonb(counts or {}), whole, run))


def _compare(c: psycopg.Connection, s: Source, pulled: oneroster.Pulled, faults: Faults, answers: dict[str, str], clock: Clock) -> roster.Plan:
    day = roster.today(c)
    r = oneroster.roster(pulled, faults, clock, day, s.staff, s.parents)
    if not pulled.whole:
        answers = {"list:classes": "leave"} | answers  # of somebody whose places changed the list says all of them, also none
    x = roster.compared(c, r, "oneroster", faults, answers, clock)
    if not faults:
        crew.add(x, whole=pulled.whole, gone=pulled.gone, staff=s.staff, parents=s.parents, day=day)
    return x.p


def _fault(no: Exception) -> tuple[str, str]:
    """-> (the word for the page, what it is). A fault of ours keeps its own name."""
    if isinstance(no, out.NoAnswer):
        return no.code, "failed"
    if isinstance(no, sealed.Locked):
        return "secret_locked", "failed"
    raise no


SAYS = {
    "no_https": "The address must begin with https://.", "bad_address": "This is not an address of a program on the internet.", "inside": "This address leads into a closed network, not to a program on the internet.",
    "no_such_name": "There is no server with this name.", "no_line": "The other program does not answer.", "too_slow": "The other program takes too long.", "certificate": "The other program cannot prove who it is (its certificate).",
    "redirect": "The address leads on to another one. Type the address where it ends.", "too_large": "The answer of the other program is far too large.", "too_many": "The other program sends more people than a school has.",
    "not_json": "What answers there is not a program of this kind.", "strange": "The other program answers in a way that we do not know.", "not_let_in": "The other program does not know this client ID or secret.",
    "not_allowed": "The other program does not give us this right.", "not_there": "There is nothing at this address.", "too_often": "The other program wants to be asked more slowly.", "said_no": "The other program could not answer.",
    "secret_locked": "The secret cannot be opened any more. Type it again.",
}


def refused(code: str) -> Refused:
    """424 and not 502: we are well, the other program is not. A proxy of a server would put a page of its own in the place of a 502, and nobody would read our sentence."""
    return Refused(424 if code not in ("no_https", "bad_address", "inside", "secret_locked") else 422, SAYS.get(code, "It did not work."), "Check the address and the values, or ask whoever looks after that program.", code=f"far_{code}")


# ---- with a look, by the office

def look(me: Person, answers: dict[str, str]) -> dict:
    with db.school(me) as c:
        s, run = source(c), _begin(c, me.school_id, "look", me.name)
    try:
        faults, clock = Faults(), Clock()
        pulled = oneroster.pull(s.line(), faults, clock, s.org)
        with db.school(me) as c:
            p = _compare(c, s, pulled, faults, answers, clock)
            if p.ready and p.ops:
                roster.tried(c, me, p, "oneroster")
            said = p.shown("oneroster", "") | {"taken": crew.taken(p), "most_gone": s.most_gone, "source": (pulled.tables["orgs"] or [{"name": ""}])[0]["name"]}
    except Exception as e:
        _end(me.school_id, run, "failed", _fault(e)[0] if isinstance(e, (out.NoAnswer, sealed.Locked)) else "mistake")
        if isinstance(e, (out.NoAnswer, sealed.Locked)):
            raise refused(_fault(e)[0]) from None
        raise
    _end(me.school_id, run, "good" if p.ready else "stopped", "faults" if p.faults else "questions" if p.open else "", p.counts())
    return said


def bring(me: Person, mark: str, answers: dict[str, str]) -> dict:
    """What the office saw, and nothing else. It has seen how many would go, so the limit does not stop it here."""
    with db.school(me) as c:
        s, run = source(c), _begin(c, me.school_id, "hand", me.name)
    began = datetime.now(UTC)
    changed = Refused(409, "Since the look, something has changed. Nothing was saved.", "Look once more.", code="list_changed")
    try:
        faults, clock = Faults(), Clock()
        pulled = oneroster.pull(s.line(), faults, clock, s.org)
        with db.school(me) as c:
            c.execute("select pg_advisory_xact_lock(hashtext('links.list'), hashtext(%s))", (me.school_id,))
            p = _compare(c, s, pulled, faults, answers, clock)
            if p.faults or p.open or p.mark != mark or source(c) != s:
                raise changed
            counts = roster.apply(c, me, p, "oneroster")
            c.execute("update links.source set accepted_at = coalesce(accepted_at, now()), accepted_by_name = case when accepted_at is null then %s else accepted_by_name end, changes_at = %s, full_at = %s", (me.name, began, began))
            if not s.accepted_at:
                events.audit(c, me, "source.accepted", s.id, practice=s.practice)
    except Exception as e:
        code = _fault(e)[0] if isinstance(e, (out.NoAnswer, sealed.Locked)) else "changed" if isinstance(e, (Refused, psycopg.IntegrityError)) else "mistake"
        _end(me.school_id, run, "failed", code)
        if isinstance(e, (out.NoAnswer, sealed.Locked)):
            raise refused(code) from None
        raise changed from None if isinstance(e, psycopg.IntegrityError) else e
    _end(me.school_id, run, "good" if p.ops else "nothing", "", counts)
    return {"counts": counts}


# ---- by itself

def by_itself(school_id: str, how: Literal["night", "hand"] = "night", by: str = "", whole: bool = False) -> dict:
    """One run without a look: only what changed, or once a week everything. -> {"state", "code"}. It never raises for what the other program does."""
    with db.school_by_id(school_id) as c:
        s = source(c)
        if not s.accepted_at:
            return {"state": "stopped", "code": "look_first"}
        run = _begin(c, school_id, how, by)
    me, began = s.me(), datetime.now(UTC)
    state, code, counts = "failed", "mistake", {}
    try:
        faults, clock, line = Faults(), Clock(), s.line()

        def linked(sids: list[str]) -> dict[str, dict]:
            with db.school_by_id(school_id) as c:
                return oneroster.mine(c, sids)

        pulled = None
        if not whole and s.changes_at and s.full_at and began - s.full_at < WHOLE_EVERY:
            pulled = oneroster.changes(line, faults, clock, s.changes_at, linked, s.org)
        pulled = pulled or oneroster.pull(line, faults, clock, s.org)
        whole = pulled.whole
        with db.school_by_id(school_id) as c:
            c.execute("select pg_advisory_xact_lock(hashtext('links.list'), hashtext(%s))", (school_id,))
            p = _compare(c, s, pulled, faults, {}, clock)
            counts = p.counts() | {"unclear": len(p.unclear), "taken": crew.taken(p)}
            if p.faults:
                state, code = "stopped", "faults"
            elif p.open:
                state, code = "stopped", "questions"
            elif crew.taken(p) > s.most_gone:
                state, code = "stopped", "too_many_gone"
            elif source(c) != s:
                state, code = "stopped", "changed"
            else:
                if p.ops:
                    roster.apply(c, me, p, "oneroster")
                c.execute("update links.source set changes_at = %s, full_at = case when %s then %s else full_at end", (began, whole, began))
                state, code = "good" if p.ops else "nothing", ""
            if state == "stopped":
                events.audit(c, me, "source.stopped", s.id, why=code, n=crew.taken(p))
    except (out.NoAnswer, sealed.Locked) as e:
        state, code = "failed", _fault(e)[0]
    except psycopg.IntegrityError:
        state, code = "failed", "changed"
    except Exception as e:  # noqa: BLE001 - one school's list never stops the night of the others
        log.error("the lists of a school broke off: %s", type(e).__name__)
    _end(school_id, run, state, code, counts, whole)
    return {"state": state, "code": code}


# ---- the calls

class SourceIn(BaseModel):
    address: str = Field(min_length=10, max_length=2000)
    token_address: str = Field(min_length=10, max_length=2000)
    client_id: str = Field(min_length=1, max_length=255)
    secret: str = Field(default="", max_length=2000)  # empty: the one that is kept stays
    org: str = Field(default="", max_length=255)
    staff: bool = False
    parents: bool = False
    marks_back: bool = False
    nightly: bool = False
    most_gone: int = Field(default=10, ge=0, le=500)

    @field_validator("address", "token_address", "client_id", "secret", "org")
    @classmethod
    def plain(cls, v: str) -> str:
        v = v.strip()
        if bad(v):
            raise ValueError("no control signs")
        return v


class Run(BaseModel):
    at: datetime
    ended_at: datetime | None
    how: Literal["look", "hand", "night"]
    whole: bool
    state: Literal["running", "good", "nothing", "stopped", "failed"]
    code: str
    counts: dict[str, int]
    by_name: str


class SourceOut(BaseModel):
    connected: bool
    address: str = ""
    token_address: str = ""
    client_id: str = ""
    has_secret: bool = False  # never the secret itself
    org: str = ""
    staff: bool = False
    parents: bool = False
    marks_back: bool = False
    nightly: bool = False
    most_gone: int = 10
    practice: bool = False
    accepted_at: datetime | None = None
    accepted_by_name: str = ""
    saved_by_name: str = ""
    runs: list[Run] = []
    can_practise: bool = False
    zone: str


def _shown(c: psycopg.Connection) -> SourceOut:
    zone = c.execute("select time_zone from core.school").fetchone()["time_zone"]
    row = c.execute("""select address, token_address, client_id, secret <> '' as has_secret, org, staff, parents, marks_back, nightly, most_gone, practice, accepted_at, accepted_by_name, saved_by_name from links.source""").fetchone()
    runs = c.execute("select at, ended_at, how, whole, state, code, counts, by_name from links.run order by at desc limit 10").fetchall() if row else []
    return SourceOut(connected=bool(row), **(row or {}), runs=runs, can_practise=practice(), zone=zone)


@router.get("/source")
def the_source(me: Person = need("school_admin")) -> SourceOut:
    with db.school(me) as c:
        return _shown(c)


def _checked(address: str, field: str) -> str:
    try:
        good = out.tidy(address).rstrip("/")
    except out.NoAnswer as no:
        raise Refused(422, SAYS[no.code], code=f"far_{no.code}", field=field) from None
    if "?" in good:
        raise Refused(422, SAYS["bad_address"], code="far_bad_address", field=field)
    return good


def _save(c: psycopg.Connection, me: Person, new: SourceIn, is_practice: bool) -> None:
    address, token = _checked(new.address, "address"), _checked(new.token_address, "token_address")
    old = c.execute("select id::text, address, token_address, client_id, secret, org, staff, parents from links.source").fetchone()
    moved = not old or (old["address"], old["token_address"], old["client_id"]) != (address, token, new.client_id)
    if not new.secret and moved:  # else somebody could send the secret that we keep to a server of his own
        raise Refused(422, "Type the secret again: it is only ever sent to the address for which it was typed.", code="secret_again", field="secret")
    again = moved or old["org"] != new.org or new.staff > old["staff"] or new.parents > old["parents"]
    secret = sealed.close(new.secret, f"source/{me.school_id}") if new.secret else old["secret"]
    if old and new.secret:
        sealed.forget(old["secret"])
    c.execute("""insert into links.source (school_id, address, token_address, client_id, secret, org, staff, parents, marks_back, nightly, most_gone, practice, saved_by_name, saved_at)
                 values (%(school)s, %(address)s, %(token)s, %(client)s, %(secret)s, %(org)s, %(staff)s, %(parents)s, %(marks)s, %(nightly)s, %(most)s, %(practice)s, %(by)s, now())
                 on conflict (school_id) do update set address = excluded.address, token_address = excluded.token_address, client_id = excluded.client_id, secret = excluded.secret, org = excluded.org,
                   staff = excluded.staff, parents = excluded.parents, marks_back = excluded.marks_back, nightly = excluded.nightly, most_gone = excluded.most_gone, practice = excluded.practice,
                   saved_by_name = excluded.saved_by_name, saved_at = now(), accepted_at = case when %(again)s then null else links.source.accepted_at end,
                   changes_at = case when %(again)s then null else links.source.changes_at end, full_at = case when %(again)s then null else links.source.full_at end""",
              {"school": me.school_id, "address": address, "token": token, "client": new.client_id, "secret": secret, "org": new.org, "staff": new.staff, "parents": new.parents, "marks": new.marks_back,
               "nightly": new.nightly, "most": new.most_gone, "practice": is_practice, "by": me.name, "again": again})
    events.audit(c, me, "source.saved", me.school_id, address=out.origin(address), staff=new.staff, parents=new.parents, marks_back=new.marks_back, nightly=new.nightly, most_gone=new.most_gone, practice=is_practice,
                 new_secret=bool(new.secret))


@router.put("/source")
def save_source(new: SourceIn, me: Person = need("school_admin")) -> SourceOut:
    """Kept, and nothing is asked yet. The secret is sealed and never comes out again, not for the office either."""
    with db.school(me) as c:
        _save(c, me, new, out.here((out.urlsplit(new.address).hostname or "")))
        return _shown(c)


@router.post("/source/practice")
def practise(me: Person = need("school_admin")) -> SourceOut:
    """On a PC: connects the practice program (stand_roster.py), with invented people."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    with db.school(me) as c:
        if c.execute("select 1 from links.source where not practice").fetchone():
            raise Refused(409, "A real program is connected already.", "Take it away first.", code="source_there")
        _save(c, me, SourceIn(**stand_roster.address(me.school_id), staff=True, parents=True, marks_back=True, nightly=True), True)
        return _shown(c)


@router.post("/source/practice/day", status_code=204)
def practice_day(me: Person = need("school_admin")) -> None:
    """Lets a day pass in the practice program: somebody comes, somebody goes, somebody changes the class."""
    with db.school(me) as c:
        if not practice() or not source(c).practice:
            raise Refused(404, "There is no such call.", code="no_call")
    stand_roster.a_day_passes(me.school_id)


@router.delete("/source", status_code=204)
def no_source(me: Person = need("school_admin")) -> None:
    """Takes the program away: its secret is gone, nothing comes by itself any more. The people and classes that it brought stay."""
    with db.school(me) as c:
        if row := c.execute("delete from links.source returning id::text, secret").fetchone():
            sealed.forget(row["secret"])
            events.audit(c, me, "source.removed", row["id"])


class Look(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict, max_length=5000)


class Bring(Look):
    plan: str = Field(max_length=64)


@router.post("/source/look")
async def look_first(what: Look, me: Person = need("school_admin")) -> dict:
    return await aside(me, lambda: look(me, what.answers), far=True)


@router.post("/source/bring")
async def bring_in(what: Bring, me: Person = need("school_admin")) -> dict:
    return await aside(me, lambda: bring(me, what.plan, what.answers), far=True)


@router.post("/source/now")
async def now(me: Person = need("school_admin")) -> SourceOut:
    def work() -> SourceOut:
        said = by_itself(me.school_id, "hand", me.name)
        if said["code"] == "look_first":
            raise Refused(409, "Look at the whole list first.", code="look_first")
        with db.school(me) as c:
            return _shown(c)

    return await aside(me, work, far=True)


def night(at: datetime) -> dict:
    """The lists of all schools that want it, one after the other (nightly.py)."""
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school where state = 'active' order by id").fetchall()]
    n: dict[str, int] = {}
    for sid in schools:
        with db.school_by_id(sid) as c:
            if not c.execute("select 1 from links.source where nightly and accepted_at is not null").fetchone():
                continue
        said = by_itself(sid)["state"]
        n[said] = n.get(said, 0) + 1
    return n


__all__ = ["router", "night", "UUID"]
