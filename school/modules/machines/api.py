"""Servers, GPUs and alarms (module 15, task 15.1; PDF 11, 13 and 15): the page "Servers" of UAvatar's admin.

This module only LOOKS. It never starts, stops, changes or deletes a machine, a container, a volume, a tunnel or a paid service, never calls a model
of a cloud, and never runs a GPU step. "Check now" may run module 1's proof, which only reads Modal's lists (proof.py).

- GET  /machines/state                     every service with its state and since when, the places for GPUs, this PC, the money counter, the alarms in numbers
- POST /machines/check                     look now (and, if asked, the proof of Modal's lists)
- GET  /machines/alarms                    the alarms, newest first, ten on a page
- POST /machines/alarms/{id}/read          our admin has read it
- POST /machines/alarms/{id}/acknowledge   and acknowledged it, with a note; then it is closed

Every call: UAvatar's own admin (platform_admin), on a server only with the second factor. The money counter shows the owner's real numbers only to an
admin who signed in with the second factor; a stand-in on a PC sees practice numbers, marked as practice.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from school import events
from school.people import Person, signed_in
from school.problems import Refused
from school.settings import practice

from . import look, money, proof, watch

router = APIRouter(on_startup=[watch.WATCH.start], on_shutdown=[watch.WATCH.stop])
ON_A_PAGE = 10


def our_admin(me: Person = Depends(signed_in)) -> Person:
    """UAvatar's own admin, on a server only with his second factor (PDF 9.1); everybody else is refused, call by call."""
    if not me.is_a("platform_admin") or not (me.factors >= 2 or practice()):
        raise Refused(403, "You do not have the right for this.", "Only the admin of UAvatar, signed in with the second factor.", code="no_right")
    return me


ADMIN = Depends(our_admin)


def real_numbers(me: Person) -> bool:
    """The owner's money and a proof at Modal: only with the second factor. A stand-in gets practice."""
    return me.factors >= 2


# --- what goes out ---------------------------------------------------------------------------------------------------------------------------
class Thing(BaseModel):
    what: str
    group: str
    state: Literal["works", "slow", "down", "not_set_up"]
    why: str
    since: datetime
    checked_at: datetime
    numbers: dict


class Availability(BaseModel):
    what: str
    checks: int
    good: int
    days: int
    share: float | None


class Alarms(BaseModel):
    open: int
    unread: int
    urgent: int


class State(BaseModel):
    checked_at: datetime | None
    things: list[Thing]
    availability: list[Availability]
    money: dict
    proof: dict
    alarms: Alarms
    stand_in: bool  # practice numbers for the money and the proof
    looks_only: bool = True


class Alarm(BaseModel):
    id: UUID
    uid: str
    kind: str
    about: str
    level: str
    why: str
    practice: bool
    raised_at: datetime
    cleared_at: datetime | None
    read_at: datetime | None
    read_by: str | None
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    note: str


class AlarmPage(BaseModel):
    alarms: list[Alarm]
    page: int
    pages: int
    total: int


class Check(BaseModel):
    proof: bool = False


class Acknowledge(BaseModel):
    note: str = Field("", max_length=500)


# --- the calls -------------------------------------------------------------------------------------------------------------------------------
def _state(me: Person) -> State:
    real = real_numbers(me)
    with watch.connection(me) as c:
        rows = {r["what"]: r for r in c.execute("select what, state, why, since, checked_at, numbers from machines.state").fetchall()}
        days = c.execute("""select what, sum(checks)::int as checks, sum(good)::int as good, count(*)::int as days from machines.day
                            where day > current_date - 30 group by what""").fetchall()
        counts = c.execute("""select count(*) filter (where acknowledged_at is null)::int as open, count(*) filter (where read_at is null)::int as unread,
                                     count(*) filter (where acknowledged_at is null and level = 'urgent')::int as urgent from machines.alarm""").fetchone()
    things = [Thing(what=w, group=look.GROUP[w], **{k: rows[w][k] for k in ("state", "why", "since", "checked_at", "numbers")}) for w in look.GROUP if w in rows]
    shown = proof.state()
    if not real:  # a stand-in never sees what a real proof found: it would not be his
        shown = shown if shown.get("practice") or (shown.get("last") or {}).get("practice") else {"running": False, "last": None}
    return State(checked_at=max((t.checked_at for t in things), default=None), things=things,
                 availability=[Availability(**d, share=round(d["good"] / d["checks"], 4) if d["checks"] else None) for d in sorted(days, key=lambda d: d["what"])],
                 money=money.money(practice_numbers=not real), proof=shown, alarms=Alarms(**counts), stand_in=not real)


@router.get("/state")
def state(me: Person = ADMIN) -> State:
    if watch.stale():
        watch.look_now()
    return _state(me)


@router.post("/check")
def check(asked: Check, me: Person = ADMIN) -> State:
    """Looks at everything now. With `proof`: module 1's proof of Modal's lists, in the background; the page asks again until it has ended."""
    watch.look_now()
    if asked.proof:
        started = proof.start(real=real_numbers(me))
        if started.get("why") == "too_often":
            raise Refused(429, "Modal's lists were looked at less than a minute ago.", "Wait a minute, then check again.", code="too_often")
        if started.get("why") == "proof_not_there":
            raise Refused(409, "The proof of module 1 is not on this PC yet.", "It comes with module 1's rented GPU.", code="proof_not_there")
        if real_numbers(me):
            with watch.connection(me) as c:
                events.audit(c, me, "machines.proof_asked", "modal")
    return _state(me)


@router.get("/alarms")
def alarms(page: int = Query(1, ge=1, le=10000), only_open: bool = False, me: Person = ADMIN) -> AlarmPage:
    with watch.connection(me) as c:
        where = "where acknowledged_at is null" if only_open else ""
        total = c.execute(f"select count(*)::int as n from machines.alarm {where}").fetchone()["n"]
        rows = c.execute(f"""select a.*, coalesce(r.shown_name, '') as reader, coalesce(k.shown_name, '') as acknowledger from machines.alarm a
                             left join core.platform_person r on r.id = a.read_by left join core.platform_person k on k.id = a.acknowledged_by {where}
                             order by (a.acknowledged_at is null) desc, a.raised_at desc limit %s offset %s""", (ON_A_PAGE, (page - 1) * ON_A_PAGE)).fetchall()
    return AlarmPage(alarms=[_alarm(r) for r in rows], page=page, pages=max(1, -(-total // ON_A_PAGE)), total=total)


def _alarm(r: dict) -> Alarm:
    return Alarm(**{k: r[k] for k in ("id", "uid", "kind", "about", "level", "why", "practice", "raised_at", "cleared_at", "read_at", "acknowledged_at", "note")},
                 read_by=r.get("reader") or None, acknowledged_by=r.get("acknowledger") or None)


def _one(c, id: UUID) -> dict:
    row = c.execute("""select a.*, coalesce(r.shown_name, '') as reader, coalesce(k.shown_name, '') as acknowledger from machines.alarm a
                       left join core.platform_person r on r.id = a.read_by left join core.platform_person k on k.id = a.acknowledged_by where a.id = %s""", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such alarm.", code="no_alarm")
    return row


@router.post("/alarms/{id}/read")
def read(id: UUID, me: Person = ADMIN) -> Alarm:
    with watch.connection(me) as c:
        row = _one(c, id)
        if row["read_at"] is None:
            c.execute("update machines.alarm set read_at = now(), read_by = %s where id = %s", (me.id, str(id)))
            events.audit(c, me, "machines.alarm_read", row["uid"], kind=row["kind"], about=row["about"])
        return _alarm(_one(c, id))


@router.post("/alarms/{id}/acknowledge")
def acknowledge(id: UUID, said: Acknowledge, me: Person = ADMIN) -> Alarm:
    with watch.connection(me) as c:
        row = _one(c, id)
        if row["acknowledged_at"] is not None:
            raise Refused(409, "This alarm was acknowledged already.", code="already_acknowledged")
        c.execute("""update machines.alarm set read_at = coalesce(read_at, now()), read_by = coalesce(read_by, %(me)s), acknowledged_at = now(), acknowledged_by = %(me)s,
                     note = %(note)s where id = %(id)s""", {"me": me.id, "note": said.note.strip(), "id": str(id)})
        events.audit(c, me, "machines.alarm_acknowledged", row["uid"], kind=row["kind"], about=row["about"], still_there=row["cleared_at"] is None)
        return _alarm(_one(c, id))
