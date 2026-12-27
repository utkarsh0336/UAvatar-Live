"""Servers, GPUs and alarms (module 15, task 15.1; PDF 11, 13 and 15): the page "Servers" of UAvatar's admin.

This module only LOOKS. It never starts, stops, changes or deletes a machine, a container, a volume, a tunnel or a paid service, never calls a model
of a cloud, and never runs a GPU step. "Check now" may run module 1's proof, which only reads Modal's lists (proof.py).

- GET  /machines/state                     every service with its state and since when, the places for GPUs, this PC, the money counter, the alarms in numbers
- POST /machines/check                     look now (and, if asked, the proof of Modal's lists)
- GET  /machines/alarms                    the alarms, newest first, ten on a page
- POST /machines/alarms/{id}/read          our admin has read it
- POST /machines/alarms/{id}/acknowledge   and acknowledged it, with a note; then it is closed

Every call: UAvatar's own admin (platform_admin), on a server only with the second factor. The rented GPUs, the looks at Modal's lists, the ledger and the
money are the owner's: only an admin who signed in with the second factor gets them, and the alarms about them. A stand-in on a PC gets practice instead, marked
as practice; the two are kept apart from the proof on (proof.py), so neither ever changes what the other sees.

While the database is away every call says so at once (503, code no_database), and the page shows what is still true (fresh.ts).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from school import events
from school.people import Person, signed_in
from school.problems import Refused
from school.settings import practice

from . import look, money, proof, watch



def database_there() -> None:
    """Asked before the sign-in, which needs the database too: otherwise every call would wait half a minute and then say "a mistake"."""
    if not look.database_there():
        raise Refused(503, "The database of the school does not answer.", "The service itself runs. Start the database again.", code="no_database")


router = APIRouter(on_startup=[watch.WATCH.start], on_shutdown=[watch.WATCH.stop], dependencies=[Depends(database_there)])
ON_A_PAGE = 10
OLD = timedelta(seconds=120)  # what was seen longer ago says nothing about now
MINE = "(%(real)s or practice or about not in ('modal', 'ledger'))"  # the alarms that this admin may see: those about rented GPUs and money only the real one


def our_admin(me: Person = Depends(signed_in)) -> Person:
    """UAvatar's own admin, on a server only with his second factor (PDF 9.1); everybody else is refused, call by call."""
    if not me.is_a("platform_admin") or not (me.factors >= 2 or practice()):
        raise Refused(403, "You do not have the right for this.", "Only the admin of UAvatar, signed in with the second factor.", code="no_right")
    return me


ADMIN = Depends(our_admin)


def real_numbers(me: Person) -> bool:
    """The owner's rented GPUs, his money and a look at Modal's lists: only with the second factor. A stand-in gets practice."""
    return me.factors >= 2


# --- what goes out ---------------------------------------------------------------------------------------------------------------------------
class Thing(BaseModel):
    what: str
    group: str
    state: Literal["works", "slow", "down", "off", "not_checked", "not_set_up"]
    why: str
    since: datetime
    checked_at: datetime
    answered_at: datetime | None  # when it really answered the last time: "works" and "slow" always have it
    practice: bool = False  # invented, for a stand-in
    numbers: dict


class Availability(BaseModel):
    what: str
    checks: int
    good: int
    days: int
    share: float | None


class Alarms(BaseModel):
    open: int  # not acknowledged yet
    over: int  # of these: over already
    urgent: int  # not acknowledged, urgent and still there


class State(BaseModel):
    checked_at: datetime | None
    things: list[Thing]
    availability: list[Availability]
    money: dict
    proof: dict
    alarms: Alarms
    stand_in: bool  # practice for the rented GPUs, the look at Modal's lists and the money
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

    @field_validator("note")
    @classmethod
    def writable(cls, said: str) -> str:
        if "\x00" in said:
            raise PydanticCustomError("wrong_input", "The note has a sign that cannot be kept")
        return said


# --- the calls -------------------------------------------------------------------------------------------------------------------------------
def _things(rows: dict[str, dict], real: bool) -> list[Thing]:
    now, out = datetime.now(UTC), []
    invented = {} if real else {s.what: s for s in look.practice_rented(proof.PRACTICE.last)}
    for what, group in look.GROUP.items():
        if s := invented.get(what):
            began = s.answered or look.STARTED
            out.append(Thing(what=what, group=group, state=s.state, why=s.why, since=began, checked_at=now, answered_at=s.answered, practice=True, numbers=s.numbers))
            continue
        if not (row := rows.get(what)):
            continue
        thing = Thing(what=what, group=group, **{k: row[k] for k in ("state", "why", "since", "checked_at", "answered_at", "numbers")})
        if now - thing.checked_at > OLD:
            thing.state, thing.why = "not_checked", "old_look"
        if what == "trainer" and not real:  # which rented machines are at work now is the owner's
            thing.numbers = thing.numbers | {"places": [p for p in thing.numbers.get("places", []) if p.get("id") not in look.RENTED]}
        out.append(thing)
    return out


def _state(me: Person) -> State:
    real = real_numbers(me)
    with watch.connection(me) as c:
        rows = {r["what"]: r for r in c.execute("select what, state, why, since, checked_at, answered_at, numbers from machines.state").fetchall()}
        days = c.execute("""select what, sum(checks)::int as checks, sum(good)::int as good, count(*)::int as days from machines.day
                            where day > current_date - 30 group by what""").fetchall()
        counts = c.execute(f"""select count(*)::int as open, count(*) filter (where cleared_at is not null)::int as over,
                                      count(*) filter (where cleared_at is null and level = 'urgent')::int as urgent from machines.alarm
                               where acknowledged_at is null and {MINE}""", {"real": real}).fetchone()
    return State(checked_at=max((r["checked_at"] for r in rows.values()), default=None), things=_things(rows, real),
                 availability=[Availability(**d, share=round(d["good"] / d["checks"], 4) if d["checks"] else None) for d in sorted(days, key=lambda d: d["what"])],
                 money=money.money(practice_numbers=not real, bill=proof.REAL.bill if real else None), proof=proof.of(real).state(), alarms=Alarms(**counts), stand_in=not real)


@router.get("/state")
def state(me: Person = ADMIN) -> State:
    if watch.stale():
        watch.look_now()
    return _state(me)


@router.post("/check")
def check(asked: Check, me: Person = ADMIN) -> State:
    """Looks at everything now. With `proof`: module 1's proof of Modal's lists, in the background; the page asks again until it has ended."""
    real = real_numbers(me)
    if asked.proof:
        why = proof.of(real).start(after=watch.look_now if real else lambda: None)
        if why == "too_often":
            raise Refused(429, "Modal's lists were looked at less than a minute ago.", "Wait a minute, then check again.", code="too_often")
        if why == "proof_not_there":
            raise Refused(409, "The proof of module 1 is not on this PC yet.", "It comes with module 1's rented GPU.", code="proof_not_there")
        if real:
            with watch.connection(me) as c:
                events.audit(c, me, "machines.proof_asked", "modal")
    else:
        watch.look_now()
    return _state(me)


SELECT = """select a.*, coalesce(r.shown_name, '') as reader, coalesce(k.shown_name, '') as acknowledger from machines.alarm a
            left join core.platform_person r on r.id = a.read_by left join core.platform_person k on k.id = a.acknowledged_by"""


@router.get("/alarms")
def alarms(page: int = Query(1, ge=1, le=10000), only_open: bool = False, me: Person = ADMIN) -> AlarmPage:
    where = f"where {MINE}" + (" and acknowledged_at is null" if only_open else "")
    values = {"real": real_numbers(me), "most": ON_A_PAGE, "from": (page - 1) * ON_A_PAGE}
    with watch.connection(me) as c:
        total = c.execute(f"select count(*)::int as n from machines.alarm {where}", values).fetchone()["n"]
        rows = c.execute(f"{SELECT} {where} order by (acknowledged_at is null) desc, (cleared_at is null) desc, raised_at desc limit %(most)s offset %(from)s", values).fetchall()
    return AlarmPage(alarms=[_alarm(r) for r in rows], page=page, pages=max(1, -(-total // ON_A_PAGE)), total=total)


def _alarm(r: dict) -> Alarm:
    return Alarm(**{k: r[k] for k in ("id", "uid", "kind", "about", "level", "why", "practice", "raised_at", "cleared_at", "read_at", "acknowledged_at", "note")},
                 read_by=r.get("reader") or None, acknowledged_by=r.get("acknowledger") or None)


def _one(c, id: UUID, me: Person) -> dict:
    row = c.execute(f"{SELECT} where a.id = %(id)s and {MINE}", {"id": str(id), "real": real_numbers(me)}).fetchone()
    if not row:
        raise Refused(404, "There is no such alarm.", code="no_alarm")
    return row


class Seen(BaseModel):
    n: int


@router.post("/alarms/over/seen")
def over_seen(me: Person = ADMIN) -> Seen:
    """One click for all alarms that are over; what still burns is answered one by one."""
    with watch.connection(me) as c:
        rows = c.execute(f"""update machines.alarm set read_at = coalesce(read_at, now()), read_by = coalesce(read_by, %(me)s), acknowledged_at = now(), acknowledged_by = %(me)s
                             where cleared_at is not null and acknowledged_at is null and {MINE} returning uid""", {"me": me.id, "real": real_numbers(me)}).fetchall()
        if rows:
            events.audit(c, me, "machines.alarms_over_seen", rows[0]["uid"], alarms=sorted(r["uid"] for r in rows))
    return Seen(n=len(rows))


@router.post("/alarms/{id}/acknowledge")
def acknowledge(id: UUID, said: Acknowledge, me: Person = ADMIN) -> Alarm:
    with watch.alone(), watch.connection(me) as c:  # no look of the watch in between
        row = _one(c, id, me)
        # one statement decides: of two clicks at the same moment the second one waits here, finds it acknowledged and is told so
        if not c.execute("""update machines.alarm set read_at = coalesce(read_at, now()), read_by = coalesce(read_by, %(me)s), acknowledged_at = now(), acknowledged_by = %(me)s,
                            note = %(note)s where id = %(id)s and acknowledged_at is null returning id""", {"me": me.id, "note": said.note.strip(), "id": str(id)}).fetchone():
            raise Refused(409, "This alarm was acknowledged already.", code="already_acknowledged")
        events.audit(c, me, "machines.alarm_acknowledged", row["uid"], kind=row["kind"], about=row["about"], still_there=row["cleared_at"] is None)
        if row["kind"] == "down" and row["about"] == "trainer" and not row["cleared_at"]:
            watch.ended_on_purpose(c, row)
        return _alarm(_one(c, id, me))
