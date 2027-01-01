"""Roles of the school's own, and its stricter rules for the sign-in. Only for people who have all the rights of the office.

    GET    /um/duties                the roles with their people
    POST   /um/duties                a new one: {"name": "Secretary", "sees": ["plan"], "changes": ["students"]}
    PATCH  /um/duties/{id}           another name or other rights; for the role of data protection its rights stay
    DELETE /um/duties/{id}           only when nobody has it
    PUT    /um/duties/people/{id}    gives somebody of the staff a role ({"duty": "<id>"}, {"duty": "guard"}) or takes it back ({"duty": null})
    GET    /um/sign-rules, PUT       how long a password is, and when a session ends

Who has such a role belongs to the office and reaches only the calls of the pages that it names (gate.py); the same walls stand in the database (um.wall).
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from pydantic import Field

from school import db, events, offers
from school.people import Person, need
from school.problems import Refused

from . import gate
from .forms import In, Short

router = APIRouter()
OFFICE = need("school_admin")
Right = Literal["teachers", "students", "rooms", "know", "plan", "ai", "reports", "privacy", "audit"]
Rights = Annotated[list[Right], Field(max_length=9)]
GUARD = {"sees": ["rooms", "ai", "audit"], "changes": ["privacy"]}  # who watches over data protection: changes there, looks at the cameras, the AI teacher and the log, and sees no mark
LEAST, MOST = {"shortest": 12, "idle_minutes": 5, "longest_hours": 1}, {"shortest": 40, "idle_minutes": 120, "longest_hours": 12}


class Who(In):
    id: UUID
    name: str


class Duty(In):
    id: UUID | None  # None: the role of data protection, which nobody has yet
    kind: Literal["own", "guard"]
    name: str
    sees: list[Right]
    changes: list[Right]
    people: list[Who]


class DutyIn(In):
    name: Short
    sees: Rights = []
    changes: Rights = []


class Give(In):
    duty: UUID | Literal["guard"] | None


class SignRules(In):
    shortest: int = Field(ge=12, le=40)
    idle_minutes: int = Field(ge=5, le=120)
    longest_hours: int = Field(ge=1, le=12)


def _whole(me: Person) -> None:
    """The gate lets nobody with a role of his own come here; asked once more, because these calls give rights."""
    if gate.duty_of(me) is not None:
        raise Refused(403, "You do not have the right for this.", "Ask the administrator of your school.", code="no_right")


def _all(c: psycopg.Connection) -> list[Duty]:
    people: dict[str, list[dict]] = {}
    for r in c.execute("""select o.duty_id, p.id, p.shown_name as name from um.duty_of o join core.person p on p.id = o.person_id join core.role r on r.person_id = p.id and r.role = 'school_admin'
                          where p.left_on is null order by p.shown_name""").fetchall():
        people.setdefault(str(r.pop("duty_id")), []).append(r)
    rows = c.execute("select id, kind, name, sees, changes from um.duty order by kind, lower(name)").fetchall()
    if not any(r["kind"] == "guard" for r in rows):
        rows.insert(0, {"id": None, "kind": "guard", "name": "", **GUARD})
    return [Duty(**r, people=people.get(str(r["id"]), [])) for r in rows]


def _tidy(d: DutyIn) -> dict:
    """Who may change something sees it: each right stands in one of the two lists only."""
    if not (d.sees or d.changes):
        raise Refused(422, "Choose at least one page for this role.", code="no_rights_chosen", field="sees")
    return {"name": d.name, "sees": sorted(set(d.sees) - set(d.changes)), "changes": sorted(set(d.changes))}


def _taken(name: str) -> Refused:
    return Refused(409, f"There is a role {name} already.", code="twice", field="name")


@router.get("/duties")
def duties(me: Person = OFFICE) -> list[Duty]:
    with db.school(me) as c:
        return _all(c)


@router.post("/duties", status_code=201)
def make(new: DutyIn, me: Person = OFFICE) -> Duty:
    _whole(me)
    values = _tidy(new)
    with db.school(me) as c:
        try:
            with c.transaction():
                id = c.execute("insert into um.duty (school_id, name, sees, changes) values (core.this_school(), %(name)s, %(sees)s, %(changes)s) returning id", values).fetchone()["id"]
        except psycopg.errors.UniqueViolation:
            raise _taken(new.name) from None
        events.audit(c, me, "um.duty_made", str(id), **values)
        return next(d for d in _all(c) if d.id == id)


def _own(c: psycopg.Connection, id: object) -> dict:
    row = c.execute("select id, kind, name, sees, changes from um.duty where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such role.", code="no_role")
    if row["kind"] == "guard":
        raise Refused(409, "The role for data protection is the same in every school.", "Make a role of your own beside it.", code="role_fixed")
    return row


@router.patch("/duties/{id}")
def change(id: UUID, new: DutyIn, me: Person = OFFICE) -> Duty:
    _whole(me)
    values = _tidy(new)
    with db.school(me) as c:
        was = _own(c, id)
        try:
            with c.transaction():
                c.execute("update um.duty set name = %(name)s, sees = %(sees)s, changes = %(changes)s where id = %(id)s", values | {"id": str(id)})
        except psycopg.errors.UniqueViolation:
            raise _taken(new.name) from None
        events.audit(c, me, "um.duty_changed", str(id), name=new.name, before={k: was[k] for k in ("sees", "changes")}, after={k: values[k] for k in ("sees", "changes")})
        found = next(d for d in _all(c) if d.id == id)
    gate.forget_duties(me.school_id)
    return found


@router.delete("/duties/{id}", status_code=204)
def remove(id: UUID, me: Person = OFFICE) -> None:
    _whole(me)
    with db.school(me) as c:
        was = _own(c, id)
        # who left the school, or is a teacher only by now, does not hold it
        c.execute("""delete from um.duty_of o where o.duty_id = %s and (exists (select from core.person p where p.id = o.person_id and p.left_on is not null)
                     or not exists (select from core.role r where r.person_id = o.person_id and r.role = 'school_admin'))""", (str(id),))
        try:
            with c.transaction():
                c.execute("delete from um.duty where id = %s", (str(id),))
        except psycopg.errors.ForeignKeyViolation:
            raise Refused(409, "Somebody has this role.", "Give these people another role first.", code="role_in_use") from None
        events.audit(c, me, "um.duty_gone", str(id), name=was["name"])


@router.put("/duties/people/{id}")
def give(id: UUID, new: Give, me: Person = OFFICE) -> list[Duty]:
    _whole(me)
    if str(id) == me.id:
        raise Refused(409, "You cannot change your own rights.", "Another administrator can do that.", code="own_rights")
    with db.school(me) as c:
        who = c.execute("select shown_name, (select coalesce(array_agg(role), '{}') from core.role r where r.person_id = p.id) as roles from core.person p where id = %s and kind = 'staff' and left_on is null", (str(id),)).fetchone()
        if not who:
            raise Refused(404, "This person does not exist.", code="no_person")
        teaches = {"teacher": ""} if "teacher" in who["roles"] else {}
        if new.duty is None:
            # the rights go first, the role after them: between the two nobody has more than before
            offers.ask("masters.set_roles", c, me, str(id), {"teacher": ""}, stand_in=None)
            c.execute("delete from um.duty_of where person_id = %s", (str(id),))
            events.audit(c, me, "um.duty_taken", str(id))
        else:
            if new.duty == "guard":
                c.execute("insert into um.duty (school_id, kind, name, sees, changes) values (core.this_school(), 'guard', '', %(sees)s, %(changes)s) on conflict do nothing", GUARD)
                duty = c.execute("select id from um.duty where kind = 'guard'").fetchone()
            else:
                duty = c.execute("select id from um.duty where id = %s", (str(new.duty),)).fetchone()
            if not duty:
                raise Refused(404, "There is no such role.", code="no_role")
            c.execute("insert into um.duty_of (school_id, person_id, duty_id) values (core.this_school(), %s, %s) on conflict (person_id) do update set duty_id = excluded.duty_id", (str(id), duty["id"]))
            offers.ask("masters.set_roles", c, me, str(id), {"school_admin": "office", **teaches}, stand_in=None)
            events.audit(c, me, "um.duty_given", str(id))
        found = _all(c)
    gate.forget_duties(me.school_id)
    return found


@router.get("/sign-rules")
def sign_rules(me: Person = OFFICE) -> SignRules:
    with db.school(me) as c:
        return SignRules(**(c.execute("select shortest, idle_minutes, longest_hours from um.sign_rule").fetchone() or {"shortest": 12, "idle_minutes": 120, "longest_hours": 12}))


@router.put("/sign-rules")
def set_sign_rules(new: SignRules, me: Person = OFFICE) -> SignRules:
    _whole(me)
    with db.school(me) as c:
        c.execute("""insert into um.sign_rule (school_id, shortest, idle_minutes, longest_hours) values (core.this_school(), %(shortest)s, %(idle_minutes)s, %(longest_hours)s)
                     on conflict (school_id) do update set shortest = excluded.shortest, idle_minutes = excluded.idle_minutes, longest_hours = excluded.longest_hours""", new.model_dump())
        events.audit(c, me, "um.sign_rules_changed", "", **new.model_dump())
    gate.forget(f"sign {me.school_id}")
    return new
