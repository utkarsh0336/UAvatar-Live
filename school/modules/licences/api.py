"""Module 12: plans, licences, seats, limits and invoices (task 12.1), and the page of UAvatar with all schools, their use, health and switches (task 12.2).

UAvatar's own admin does all of it, on a server only with the second factor. He works with the role school_platform: it sees the schools and these tables,
and counts of use through licences.usage(), never a name, a mark or an answer of a student. Each change goes into UAvatar's own log (core.platform_audit).
The administrator of a school reads the licence, the switches and the invoices of the own school, and changes nothing.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events
from school.offers import ask
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import practice

from . import rules

router = APIRouter()
Key = Literal["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars", "knowledge_office"]
PlanFunction = Literal["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"]
Money = Decimal
LOGGED = ("licence.%", "plan.%", "switch.%", "invoice.%")
TOP = Decimal("999999999999.99")  # the largest total of one invoice that the table keeps


def admin(me: Person = Depends(signed_in)) -> Person:
    """UAvatar's own admin, on a server only with the second factor (PDF 9.1). Everybody else is refused, call by call."""
    if not me.is_a("platform_admin") or not (me.factors >= 2 or practice()):
        raise Refused(403, "You do not have the right for this.", "Only the admin of UAvatar, signed in with the second factor.", code="no_right")
    return me


# ---- what goes in and out

class PlanIn(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,19}$")
    name: str = Field(min_length=1, max_length=80)
    price: Money = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="XTS", pattern=r"^[A-Z]{3}$")
    functions: list[PlanFunction] = Field(default_factory=list, max_length=len(rules.IN_PLAN))
    hours_month: int | None = Field(default=None, ge=1, le=744)
    active: bool = True


class Plan(PlanIn):
    id: UUID
    schools: int


class LicenceIn(BaseModel):
    school_id: UUID
    plan_id: UUID
    starts_on: date
    ends_on: date
    seats: int = Field(ge=1, le=1_000_000)
    note: str = Field(default="", max_length=300)


class LicenceChange(BaseModel):
    plan_id: UUID | None = None
    ends_on: date | None = None
    seats: int | None = Field(default=None, ge=1, le=1_000_000)
    end_today: bool = False


class Licence(BaseModel):
    id: UUID
    school_id: UUID
    plan_id: UUID
    plan_code: str
    plan_name: str
    functions: list[str]
    hours_month: int | None
    starts_on: date
    ends_on: date
    ended_on: date | None
    seats: int
    note: str
    state: str
    open_until: date


class Usage(BaseModel):
    students: int
    teachers: int
    classes: int
    sessions: int  # lessons with the avatar this month
    minutes: int
    last_session: datetime | None


class Switch(BaseModel):
    key: str
    module: int
    in_plan: bool  # the plan decides whether it may be on
    guarded: bool
    on: bool
    allowed_by_plan: bool
    waits_for_owner: bool
    changed_at: datetime | None


class Line(BaseModel):
    kind: Literal["plan", "extra"]
    text: str = ""
    plan: str = ""
    seats: int = 0
    months: int = 0
    unit: Money = Decimal("0")
    amount: Money


class Invoice(BaseModel):
    id: UUID
    number: str
    school_id: UUID
    school: str
    licence_id: UUID
    issued_on: date
    period_from: date
    period_to: date
    currency: str
    lines: list[Line]
    total: Money
    practice: bool
    paid_on: date | None
    paid_note: str
    state: Literal["open", "paid"]
    today: date  # the latest day a payment can have: today, by the clock of UAvatar or of the school, whichever is later


class School(BaseModel):
    id: UUID
    uid: str
    name: str
    country: str
    state: str
    licence: Licence | None
    usage: Usage
    health: str
    switches_on: int
    open_invoices: int


class Month(BaseModel):
    month: date
    sessions: int
    minutes: int


class OneSchool(BaseModel):
    school: School
    licences: list[Licence]
    months: list[Month]
    switches: list[Switch]
    invoices: list[Invoice]
    keep_days: int
    keep_days_decided: bool
    today: date  # the school's own day: the forms begin with it


class Extra(BaseModel):
    text: str = Field(min_length=1, max_length=120)
    amount: Money = Field(ge=0, max_digits=12, decimal_places=2)


class InvoiceIn(BaseModel):
    licence_id: UUID
    period_from: date
    period_to: date
    extra: list[Extra] = Field(default_factory=list, max_length=5)


class Paid(BaseModel):
    paid_on: date
    note: str = Field(default="", max_length=200)


class SwitchIn(BaseModel):
    on: bool


class Logged(BaseModel):
    n: int
    at: datetime
    who: str
    what: str
    target: str
    detail: dict[str, Any]
    time_zone: str | None  # of the school it is about: the page shows the time by its clock


class Overview(BaseModel):
    schools: list[School]
    practice: bool
    keep_days: int
    keep_days_decided: bool  # False: keep_days is the stand-in, until the owner decides
    switches: int  # how many switches a school has


class Mine(BaseModel):
    school: str
    licence: Licence | None
    students: int
    minutes: int
    switches: list[Switch]
    invoices: list[Invoice]
    practice: bool
    keep_days: int
    keep_days_decided: bool


# ---- reading

def _licence(row: dict | None) -> Licence | None:
    if row is None:
        return None
    return Licence(**row, state=rules.state_of(row["starts_on"], row["ends_on"], row["ended_on"], row["today"]), open_until=rules.open_until(row["ends_on"], row["ended_on"]))


def _school(c: psycopg.Connection, id: object) -> dict:
    row = c.execute("select id, uid, name, country, state from core.school where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such school.", code="no_school")
    return row


INVOICE = """select i.id, i.number, i.school_id, s.name as school, i.licence_id, i.issued_on, i.period_from, i.period_to, i.currency, i.lines, i.total, i.practice,
                    i.paid_on, i.paid_note, case when i.paid_on is null then 'open' else 'paid' end as state,
                    greatest(current_date, (now() at time zone s.time_zone)::date) as today
             from licences.invoice i join core.school s on s.id = i.school_id"""


def _switches(c: psycopg.Connection, school_id: object, found: dict | None) -> list[Switch]:
    rows = {r["key"]: r for r in c.execute("select key, is_on, changed_at from licences.switch where school_id = %s", (str(school_id),)).fetchall()}
    functions = found["functions"] if found else None
    return [Switch(key=k, module=f.module, in_plan=f.in_plan, guarded=f.guarded, on=bool(rows.get(k, {}).get("is_on")),
                   allowed_by_plan=not f.in_plan or functions is None or k in functions, waits_for_owner=k in rules.WAITS_FOR_OWNER, changed_at=rows.get(k, {}).get("changed_at")) for k, f in rules.SWITCHES.items()]


def _overview(c: psycopg.Connection, only: object = None) -> list[School]:
    use = {str(r["school_id"]): r for r in c.execute("select * from licences.usage()").fetchall()}  # this month of each school, in its own time zone
    on = {str(r["school_id"]): r["n"] for r in c.execute("select school_id, count(*) as n from licences.switch where is_on group by school_id").fetchall()}
    unpaid = {str(r["school_id"]): r["n"] for r in c.execute("select school_id, count(*) as n from licences.invoice where paid_on is null group by school_id").fetchall()}
    rows = c.execute("select id, uid, name, country, state from core.school where (%s::uuid is null and state <> 'closed') or id = %s order by name", (only, only)).fetchall()
    found = []
    for s in rows:
        id = str(s["id"])
        u = use.get(id) or {"students": 0, "teachers": 0, "classes": 0, "sessions": 0, "minutes": 0, "last_session": None}
        health = ask("machines.health", c, id, stand_in="unknown")  # module 15; until then "unknown"
        found.append(School(**s, licence=_licence(rules.licence(c, id)), usage=Usage(**{k: u[k] for k in Usage.model_fields}), health=health,
                            switches_on=on.get(id, 0), open_invoices=unpaid.get(id, 0)))
    return found


@router.get("/overview")
def overview(me: Person = Depends(admin)) -> Overview:
    """All schools with their licence, use this month, health and switches. Counts only: never a name of a student."""
    with db.platform() as c:
        return Overview(schools=_overview(c), practice=practice(), keep_days=rules.keep_days(), keep_days_decided=rules.keep_days_decided(), switches=len(rules.SWITCHES))


@router.get("/schools/{id}")
def one_school(id: UUID, me: Person = Depends(admin)) -> OneSchool:
    with db.platform() as c:
        _school(c, id)
        school = _overview(c, str(id))[0]
        licences = c.execute(f"{rules.LICENCE} where l.school_id = %s order by l.starts_on desc", (str(id),)).fetchall()
        months = c.execute("select * from licences.months(%s, 6)", (str(id),)).fetchall()
        invoices = c.execute(f"{INVOICE} where i.school_id = %s order by i.year desc, i.n desc", (str(id),)).fetchall()
        return OneSchool(school=school, licences=[_licence(r) for r in licences], months=months, switches=_switches(c, id, rules.licence(c, id)), invoices=invoices,
                         keep_days=rules.keep_days(), keep_days_decided=rules.keep_days_decided(), today=rules.today(c, id))


# ---- plans

PLANS = """select p.id, p.code, p.name, p.price, p.currency, p.functions, p.hours_month, p.active,
                  (select count(distinct l.school_id) from licences.licence l join core.school s on s.id = l.school_id and s.state <> 'closed'
                   where l.plan_id = p.id and (now() at time zone s.time_zone)::date <= coalesce(l.ended_on, l.ends_on))::int as schools
           from licences.plan p"""


@router.get("/plans")
def plans(me: Person = Depends(admin)) -> list[Plan]:
    with db.platform() as c:
        return c.execute(f"{PLANS} order by p.active desc, p.code").fetchall()


def _plan_saved(c: psycopg.Connection, sql: str, values: tuple) -> dict:
    try:
        with c.transaction():
            return c.execute(sql, values).fetchone()
    except psycopg.errors.UniqueViolation:
        raise Refused(409, "A plan with this code exists already.", "Choose another code.", code="plan_exists") from None


@router.post("/plans", status_code=201)
def new_plan(new: PlanIn, me: Person = Depends(admin)) -> Plan:
    with db.platform() as c:
        row = _plan_saved(c, "insert into licences.plan (code, name, price, currency, functions, hours_month, active) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                          (new.code, new.name, new.price, new.currency, sorted(set(new.functions)), new.hours_month, new.active))
        events.audit(c, me, "plan.made", new.code, name=new.name, functions=sorted(set(new.functions)), hours_month=new.hours_month)
        return c.execute(f"{PLANS} where p.id = %s", (row["id"],)).fetchone()


@router.put("/plans/{id}")
def change_plan(id: UUID, new: PlanIn, me: Person = Depends(admin)) -> Plan:
    with db.platform() as c:
        row = _plan_saved(c, """update licences.plan set code = %s, name = %s, price = %s, currency = %s, functions = %s, hours_month = %s, active = %s, changed_at = clock_timestamp()
                                where id = %s returning id""", (new.code, new.name, new.price, new.currency, sorted(set(new.functions)), new.hours_month, new.active, str(id)))
        if not row:
            raise Refused(404, "There is no such plan.", code="no_plan")
        events.audit(c, me, "plan.changed", new.code, name=new.name, functions=sorted(set(new.functions)), hours_month=new.hours_month, active=new.active)
        return c.execute(f"{PLANS} where p.id = %s", (str(id),)).fetchone()


# ---- licences

def _no_twin(c: psycopg.Connection, sql: str, values: tuple) -> dict | None:
    """The database decides in the end: two requests in the same moment (a double click) wait for each other there, and the second one is refused."""
    try:
        with c.transaction():
            return c.execute(sql, values).fetchone()
    except psycopg.errors.ExclusionViolation:
        raise Refused(409, "This school has another licence in this time.", "Change the dates, or change the other licence.", code="overlap") from None


def _active_plan(c: psycopg.Connection, plan_id: object) -> dict:
    plan = c.execute("select id, code from licences.plan where id = %s and active", (str(plan_id),)).fetchone()
    if not plan:
        raise Refused(404, "There is no such plan.", code="no_plan")
    return plan


@router.post("/licences", status_code=201)
def new_licence(new: LicenceIn, me: Person = Depends(admin)) -> Licence:
    if new.ends_on < new.starts_on:
        raise Refused(422, "The end comes before the beginning.", code="wrong_dates")
    with db.platform() as c:
        school = _school(c, new.school_id)
        plan = _active_plan(c, new.plan_id)
        row = _no_twin(c, "insert into licences.licence (school_id, plan_id, starts_on, ends_on, seats, note, made_by) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                       (str(new.school_id), str(new.plan_id), new.starts_on, new.ends_on, new.seats, new.note, me.id))
        events.audit(c, me, "licence.made", str(new.school_id), school=school["name"], plan=plan["code"], starts_on=str(new.starts_on), ends_on=str(new.ends_on), seats=new.seats)
        return _licence(c.execute(f"{rules.LICENCE} where l.id = %s", (row["id"],)).fetchone())


@router.patch("/licences/{id}")
def change_licence(id: UUID, change: LicenceChange, me: Person = Depends(admin)) -> Licence:
    """Only what is sent changes: other seats or another plan never touch the end. A new end date (other than the end it has now) sets the end,
    and opens again a licence that was ended by hand. The end today closes it from tomorrow, in the school's own time zone. Every change is in the log, with what it was."""
    if change.end_today and change.ends_on:
        raise Refused(422, "Either a new end or the end today, not both.", code="wrong_dates")
    with db.platform() as c:
        now = c.execute(f"{rules.LICENCE} where l.id = %s", (str(id),)).fetchone()
        if not now:
            raise Refused(404, "There is no such licence.", code="no_licence_found")
        school = _school(c, now["school_id"])
        end_was = now["ended_on"] or now["ends_on"]
        plan_id, plan_code, ends_on, ended_on, seats = now["plan_id"], now["plan_code"], now["ends_on"], now["ended_on"], now["seats"]
        was: dict[str, Any] = {}
        if change.plan_id and str(change.plan_id) != str(now["plan_id"]):
            plan = _active_plan(c, change.plan_id)
            plan_id, plan_code, was["plan_was"] = plan["id"], plan["code"], now["plan_code"]
        if change.seats and change.seats != now["seats"]:
            seats, was["seats_was"] = change.seats, now["seats"]
        if change.ends_on and change.ends_on != end_was:
            if change.ends_on < now["starts_on"]:
                raise Refused(422, "The end comes before the beginning.", code="wrong_dates")
            ends_on, ended_on, was["end_was"] = change.ends_on, None, str(end_was)
            if now["ended_on"]:
                was["reopened"] = True
        if change.end_today:
            if not now["now_"]:
                raise Refused(409, "Only a licence that runs today can end today.", code="not_running")
            ended_on = max(now["today"], now["starts_on"])
            if ended_on != end_was:
                was["end_was"] = str(end_was)
        if not was and not change.end_today:
            return _licence(now)  # nothing to change: nothing in the log
        _no_twin(c, "update licences.licence set plan_id = %s, ends_on = %s, ended_on = %s, seats = %s, changed_at = clock_timestamp() where id = %s returning id",
                 (str(plan_id), ends_on, ended_on, seats, str(id)))
        events.audit(c, me, "licence.ended" if change.end_today else "licence.changed", str(now["school_id"]), school=school["name"], plan=plan_code, seats=seats,
                     end=str(ended_on or ends_on), ended_by_hand=ended_on is not None, **was)
        return _licence(c.execute(f"{rules.LICENCE} where l.id = %s", (str(id),)).fetchone())


# ---- switches

@router.put("/schools/{id}/switches/{key}")
def switch(id: UUID, key: Key, change: SwitchIn, me: Person = Depends(admin)) -> list[Switch]:
    with db.platform() as c:
        school = _school(c, id)
        found = rules.licence(c, id)
        function = rules.SWITCHES[key]
        if change.on and key in rules.WAITS_FOR_OWNER:
            raise Refused(409, "The owner decides this later. Until then it stays off.", code="owner_decides")
        if change.on and function.in_plan and found and key not in found["functions"]:
            raise Refused(409, "The plan of this school does not include this.", "Choose a plan that includes it first.", code="not_in_plan")
        c.execute("""insert into licences.switch (school_id, key, is_on, changed_by) values (%s, %s, %s, %s)
                     on conflict (school_id, key) do update set is_on = excluded.is_on, changed_by = excluded.changed_by, changed_at = clock_timestamp()""",
                  (str(id), key, change.on, me.id))
        events.audit(c, me, "switch.on" if change.on else "switch.off", str(id), school=school["name"], key=key)
        return _switches(c, id, found)


# ---- invoices

def _months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month + 1


@router.get("/invoices")
def invoices(me: Person = Depends(admin)) -> list[Invoice]:
    with db.platform() as c:
        return c.execute(f"{INVOICE} order by i.year desc, i.n desc limit 500").fetchall()


@router.post("/invoices", status_code=201)
def new_invoice(new: InvoiceIn, me: Person = Depends(admin)) -> Invoice:
    """One line for the plan (seats times months times its price), and up to five lines written by hand. The number comes in the same transaction: no gap.
    One invoice per licence and time, also for a licence that has ended or not begun yet."""
    if new.period_to < new.period_from:
        raise Refused(422, "The end comes before the beginning.", code="wrong_dates")
    with db.platform() as c:
        found = c.execute("""select l.id, l.school_id, l.seats, p.code, p.name, p.price, p.currency from licences.licence l join licences.plan p on p.id = l.plan_id where l.id = %s""",
                          (str(new.licence_id),)).fetchone()
        if not found:
            raise Refused(404, "There is no such licence.", code="no_licence_found")
        months = _months(new.period_from, new.period_to)
        if months > 36:
            raise Refused(422, "One invoice covers at most three years.", code="wrong_dates")
        plan_amount = (found["price"] * found["seats"] * months).quantize(Decimal("0.01"))
        lines = [Line(kind="plan", plan=f"{found['code']} {found['name']}", seats=found["seats"], months=months, unit=found["price"], amount=plan_amount)]
        lines += [Line(kind="extra", text=e.text, amount=e.amount) for e in new.extra]
        total = sum((line.amount for line in lines), Decimal("0"))
        if total > TOP:
            raise Refused(422, "This amount is too large for one invoice.", "Fewer months or seats on one invoice, or a smaller price.", code="too_large")
        year = c.execute("select extract(year from current_date)::int as y").fetchone()["y"]
        n = c.execute("""insert into licences.counter (year, last) values (%s, 1) on conflict (year) do update set last = licences.counter.last + 1 returning last""",
                      (year,)).fetchone()["last"]
        try:
            with c.transaction():
                row = c.execute("""insert into licences.invoice (number, year, n, school_id, licence_id, period_from, period_to, currency, lines, total, practice, made_by)
                                   values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
                                (f"{year}-{n:04d}", year, n, found["school_id"], found["id"], new.period_from, new.period_to, found["currency"],
                                 Jsonb([line.model_dump(mode="json") for line in lines]), total, practice(), me.id)).fetchone()
        except psycopg.errors.UniqueViolation:
            # a second click on "Issue": the whole transaction goes back, with the number it took, so the numbers stay without a gap
            raise Refused(409, "This licence has an invoice for this time already.", "Open that invoice, or choose another time.", code="invoice_exists") from None
        events.audit(c, me, "invoice.issued", str(found["school_id"]), number=f"{year}-{n:04d}", total=str(total), currency=found["currency"])
        return c.execute(f"{INVOICE} where i.id = %s", (row["id"],)).fetchone()


def _paid_on(c: psycopg.Connection, id: UUID, paid_on: date) -> dict:
    """The day of payment lies between the day of the invoice and today, by the clock of UAvatar or of the school, whichever is later."""
    row = c.execute("""select i.number, i.school_id, i.issued_on, i.paid_on, greatest(current_date, (now() at time zone s.time_zone)::date) as today
                       from licences.invoice i join core.school s on s.id = i.school_id where i.id = %s""", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such invoice.", code="no_invoice")
    if not row["issued_on"] <= paid_on <= row["today"]:
        raise Refused(422, "The day of payment lies between the day of the invoice and today.", code="wrong_paid_on")
    return row


@router.post("/invoices/{id}/paid")
def paid(id: UUID, done: Paid, me: Person = Depends(admin)) -> Invoice:
    """Marked by hand: there is no payment company."""
    with db.platform() as c:
        found = _paid_on(c, id, done.paid_on)
        if found["paid_on"] or not c.execute("update licences.invoice set paid_on = %s, paid_note = %s, marked_by = %s where id = %s and paid_on is null returning id",
                                             (done.paid_on, done.note, me.id, str(id))).fetchone():
            raise Refused(409, "This invoice is marked as paid already.", "Correct the day of payment instead.", code="paid_already")
        events.audit(c, me, "invoice.paid", str(found["school_id"]), number=found["number"], paid_on=str(done.paid_on))
        return c.execute(f"{INVOICE} where i.id = %s", (str(id),)).fetchone()


@router.put("/invoices/{id}/paid")
def paid_corrected(id: UUID, done: Paid, me: Person = Depends(admin)) -> Invoice:
    """A wrong day of payment, corrected, with the day it was in the log. A paid invoice stays paid (the database refuses to take the mark away)."""
    with db.platform() as c:
        found = _paid_on(c, id, done.paid_on)
        if not found["paid_on"]:
            raise Refused(409, "This invoice is not marked as paid yet.", code="not_paid")
        c.execute("update licences.invoice set paid_on = %s, paid_note = %s, marked_by = %s where id = %s", (done.paid_on, done.note, me.id, str(id)))
        events.audit(c, me, "invoice.paid_corrected", str(found["school_id"]), number=found["number"], paid_on=str(done.paid_on), paid_was=str(found["paid_on"]))
        return c.execute(f"{INVOICE} where i.id = %s", (str(id),)).fetchone()


@router.get("/invoices/{id}")
def invoice(id: UUID, me: Person = Depends(signed_in)) -> Invoice:
    """For UAvatar's admin, and for the administrator of the school that it is for. Anybody else: as if it did not exist."""
    if me.is_a("platform_admin"):
        admin(me)
        with db.platform() as c:
            row = c.execute(f"{INVOICE} where i.id = %s", (str(id),)).fetchone()
    elif me.is_a("school_admin"):
        with db.school(me) as c:
            row = c.execute(f"{INVOICE} where i.id = %s", (str(id),)).fetchone()
    else:
        raise Refused(403, "You do not have the right for this.", "Ask the administrator of your school.", code="no_right")
    if not row:
        raise Refused(404, "There is no such invoice.", code="no_invoice")
    return row


# ---- the log of this page, and the page of a school

@router.get("/log")
def log(me: Person = Depends(admin)) -> list[Logged]:
    with db.platform() as c:
        return c.execute("""select a.n, a.at, coalesce(p.shown_name, '') as who, a.what, coalesce(s.name, a.target) as target, a.detail, s.time_zone
                            from core.platform_audit a left join core.platform_person p on p.id = a.person_id
                            left join core.school s on s.id::text = a.target where a.what like any(%s) order by a.n desc limit 300""", (list(LOGGED),)).fetchall()


@router.get("/mine")
def mine(me: Person = need("school_admin")) -> Mine:
    """The licence of the own school, to read: plan, time, seats, use, what is switched on, and the invoices."""
    with db.school(me) as c:
        found = rules.licence(c, me.school_id)
        school = c.execute("select name from core.school where id = %s", (me.school_id,)).fetchone()["name"]
        return Mine(school=school, licence=_licence(found), students=rules.students(c, me.school_id), minutes=rules.minutes_this_month(c, me.school_id),
                    switches=_switches(c, me.school_id, found), invoices=c.execute(f"{INVOICE} order by i.year desc, i.n desc").fetchall(),
                    practice=practice(), keep_days=rules.keep_days(), keep_days_decided=rules.keep_days_decided())
