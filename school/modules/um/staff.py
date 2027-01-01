"""The people of UAvatar, and which pages everybody sees: UMaster gives each one the access, for a role, for a school or for one person."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints

from school import db, events
from school.modules.people import guard
from school.people import Person, need
from school.problems import Refused

from . import gate
from .forms import Email, In, Short, admin, our_school

router = APIRouter()
Role = Literal["admin", "licences", "support", "lessons", "security", "reader"]
Module = Literal["sm", "te", "st"]
Tab = Annotated[str, StringConstraints(pattern=r"^[a-z]{1,20}$")]
DAYS = 14  # how long an invitation can be used, as in module 3


class Staff(BaseModel):
    id: UUID
    name: str
    email: str
    role: Role
    tabs: list[str]
    own_choice: bool  # the tabs differ from those of the role
    state: Literal["in", "invited", "none"]  # has a password; has an open invitation; neither
    second_step: bool
    signed_in_at: datetime | None
    until: datetime | None
    locked: bool
    me: bool


class NewStaff(In):
    name: Short
    email: Email
    role: Role


class ChangeStaff(In):
    role: Role
    tabs: list[Tab] | None = Field(default=None, max_length=20)  # None: those of the role
    locked: bool = False


class Invitation(BaseModel):
    id: UUID
    name: str
    email: str
    code: str  # shown once: no message is sent from here
    until: datetime


ROWS = """select p.id, p.shown_name as name, p.email, coalesce(s.role, 'admin') as role, s.tabs, s.locked_at, x.password_at, coalesce(x.factor_on, false) as second_step, x.signed_in_at, x.start_until
          from core.platform_person p left join um.staff s on s.person_id = p.id left join people.platform_secret x on x.id = p.id where %s::uuid is null or p.id = %s order by p.shown_name"""


def _staff(r: dict, me: Person) -> Staff:
    open_ = r["start_until"] if not r["password_at"] and r["start_until"] and r["start_until"] > datetime.now(r["start_until"].tzinfo) else None
    return Staff(**{k: r[k] for k in ("id", "name", "email", "role", "second_step", "signed_in_at")}, tabs=gate.tabs_of(r), own_choice=r["tabs"] is not None, until=open_,
                 state="in" if r["password_at"] else "invited" if open_ else "none", locked=bool(r["locked_at"]), me=str(r["id"]) == me.id)


def _find(c: psycopg.Connection, id: object) -> dict:
    row = c.execute(ROWS, (str(id), str(id))).fetchone()
    if not row:
        raise Refused(404, "There is no such person.", code="no_person")
    return row


@router.get("/staff")
def staff(me: Person = Depends(admin)) -> list[Staff]:
    with db.platform() as c:
        return [_staff(r, me) for r in c.execute(ROWS, (None, None)).fetchall()]


def _invite(c: psycopg.Connection, me: Person, who: dict) -> Invitation:
    """A start code, valid once. Two steps instead of "on conflict": UMaster may not read the columns that an upsert would have to read."""
    code = guard.new_code(3)
    values = {"id": who["id"], "code": guard.keyed("start", str(who["id"]), code), "days": timedelta(days=DAYS)}
    row = c.execute("update people.platform_secret set start_code = %(code)s, start_until = now() + %(days)s where id = %(id)s returning start_until", values).fetchone()
    row = row or c.execute("insert into people.platform_secret (id, start_code, start_until) values (%(id)s, %(code)s, now() + %(days)s) returning start_until", values).fetchone()
    events.audit(c, me, "um.staff_invited", str(who["id"]), name=who["name"])
    return Invitation(id=who["id"], name=who["name"], email=who["email"], code=code, until=row["start_until"])


@router.post("/staff", status_code=201)
def invite(new: NewStaff, me: Person = Depends(admin)) -> Invitation:
    with db.platform() as c:
        try:
            with c.transaction():
                id = c.execute("insert into core.platform_person (shown_name, email) values (%s, %s) returning id", (new.name, new.email)).fetchone()["id"]
        except psycopg.errors.UniqueViolation:
            raise Refused(409, "Somebody has this e-mail address already.", code="email_taken") from None
        c.execute("insert into um.staff (person_id, role) values (%s, %s)", (id, new.role))
        return _invite(c, me, {"id": id, "name": new.name, "email": new.email})


@router.post("/staff/{id}/start")
def again(id: UUID, me: Person = Depends(admin)) -> Invitation:
    """A new start code: for an invitation that was not used, or for somebody who forgot the password."""
    with db.platform() as c:
        return _invite(c, me, _find(c, id))


@router.patch("/staff/{id}")
def change_staff(id: UUID, new: ChangeStaff, me: Person = Depends(admin)) -> Staff:
    tabs = None if new.tabs is None else [t for t in gate.TABS["um"] if t in new.tabs]
    if tabs is not None and tabs == list(gate.ROLES[new.role]):
        tabs = None
    with db.platform() as c:
        _find(c, id)
        if str(id) == me.id and (new.locked or "users" not in gate.tabs_of({"role": new.role, "tabs": tabs})):
            raise Refused(409, "You cannot take this from yourself.", "Another administrator can do it.", code="not_yourself")
        c.execute("""insert into um.staff (person_id, role, tabs, locked_at) values (%(id)s, %(role)s, %(tabs)s, case when %(locked)s then clock_timestamp() end)
                     on conflict (person_id) do update set role = excluded.role, tabs = excluded.tabs, locked_at = case when %(locked)s then coalesce(um.staff.locked_at, clock_timestamp()) end""",
                  {"id": str(id), "role": new.role, "tabs": tabs, "locked": new.locked})
        events.audit(c, me, "um.staff_changed", str(id), role=new.role, tabs=len(gate.tabs_of({"role": new.role, "tabs": tabs})), locked=new.locked)
        gate.forget(id)
        return _staff(_find(c, id), me)


@router.delete("/staff/{id}", status_code=204)
def take_back(id: UUID, me: Person = Depends(admin)) -> None:
    """Takes an invitation back that nobody has used. Whoever has signed in once is locked, not deleted: their name stands in the log."""
    with db.platform() as c:
        row = _find(c, id)
        if str(id) == me.id or row["password_at"] or row["signed_in_at"] or c.execute("select 1 from core.platform_audit where person_id = %s limit 1", (str(id),)).fetchone():
            raise Refused(409, "This person has worked here already.", "Lock the account.", code="staff_used")
        c.execute("delete from core.platform_person where id = %s", (str(id),))
        events.audit(c, me, "um.staff_taken_back", str(id), name=row["name"])


# ---- which pages the people of the schools see

class Rule(BaseModel):
    module: Module
    school_id: UUID | None
    people: int
    sees: list[str]


class One(BaseModel):
    id: UUID | None  # of the rule; None: like everybody of the role
    person_id: UUID
    name: str
    school_id: UUID
    school: str
    module: Module
    sees: list[str]
    usual: list[str]  # what everybody of this role sees in this school
    until: date | None


class Access(BaseModel):
    rules: list[Rule]  # for each role: all schools together, and every school
    people: list[One]


class SetRule(In):
    module: Module
    school_id: UUID | None = None
    person_id: UUID | None = None
    sees: list[Tab] = Field(max_length=20)
    until: date | None = None


def _schools(c: psycopg.Connection) -> list[dict]:
    return [r | {"id": str(r["id"])} for r in c.execute("select id, name from core.school where state <> 'closed' order by name").fetchall()]


def _person(school: dict, where: str, values: tuple) -> dict | None:
    """A grown-up who works at this school, never a student and never a parent: UMaster sees no student by name."""
    with db.school_by_id(school["id"]) as c:
        row = c.execute(f"""select p.id, p.shown_name as name, array_agg(r.role) as roles from core.person p join core.role r on r.person_id = p.id
                            where p.kind = 'staff' and p.left_on is null and {where} group by p.id""", values).fetchone()
    return row and row | {"school": school, "module": "sm" if "school_admin" in row["roles"] else "te"}


def _as_one(c: psycopg.Connection, p: dict, id: object = None, until: date | None = None) -> One:
    return One(id=id, person_id=p["id"], name=p["name"], school_id=p["school"]["id"], school=p["school"]["name"], module=p["module"],
               sees=gate.rule(c, p["module"], p["school"]["id"], p["id"]), usual=gate.rule(c, p["module"], p["school"]["id"]), until=until)


@router.get("/access")
def access(me: Person = Depends(admin)) -> Access:
    count = dict.fromkeys(gate.OF.values(), 0)
    rules, people = [], []
    with db.platform() as c:
        schools = _schools(c)
        for s in schools:
            with db.school_by_id(s["id"]) as inside:
                n = {gate.OF[r["role"]]: r["n"] for r in inside.execute("""select r.role, count(*) as n from core.role r join core.person p on p.id = r.person_id and p.left_on is null
                                                                           where r.role = any(%s) group by 1""", (list(gate.OF),)).fetchall()}
            for module in count:
                count[module] += n.get(module, 0)
                rules.append(Rule(module=module, school_id=s["id"], people=n.get(module, 0), sees=gate.rule(c, module, s["id"])))
        rules = [Rule(module=m, school_id=None, people=n, sees=gate.rule(c, m)) for m, n in count.items()] + rules
        for r in c.execute("select id, school_id, person_id, module, until from um.access where person_id is not null order by made_at").fetchall():
            if p := _person(next(s for s in schools if s["id"] == str(r["school_id"])), "p.id = %s", (str(r["person_id"]),)):
                people.append(_as_one(c, p | {"module": r["module"]}, r["id"], r["until"]))
    return Access(rules=rules, people=people)


@router.get("/access/find")
def find(who: str = Query(min_length=3, max_length=120), me: Person = Depends(admin)) -> One:
    """Somebody who works at a school, by the whole U Avatar ID or the whole e-mail address: there is no list of names to look through."""
    typed = who.replace("\x00", "").strip()
    with db.platform() as c:
        for s in _schools(c):
            if p := _person(s, "(lower(p.email) = lower(%s) or p.uid = upper(%s))", (typed, typed)):
                own = c.execute("select id, until from um.access where person_id = %s and module = %s", (str(p["id"]), p["module"])).fetchone() or {}
                return _as_one(c, p, own.get("id"), own.get("until"))
    raise Refused(404, "Nobody at a school has this address or ID.", "Students are not found here.", code="no_person")


@router.put("/access", status_code=204)
def set_access(new: SetRule, me: Person = Depends(admin)) -> None:
    """The pages that shall be seen. Kept is only the difference to the wider rule, so that a later change for everybody reaches this one too."""
    tabs = set(gate.TABS[new.module])
    if strange := set(new.sees) - tabs:
        raise Refused(422, "There is no such page in this menu.", ", ".join(sorted(strange))[:60], code="no_tab")
    with db.platform() as c:
        school = our_school(c, new.school_id) if new.school_id else None
        if new.person_id and not (school and (p := _person(school, "p.id = %s", (str(new.person_id),))) and new.module in {gate.OF[r] for r in p["roles"] if r in gate.OF}):
            raise Refused(404, "There is no such person.", code="no_person")
        key = {"module": new.module, "school": school and school["id"], "person": new.person_id and str(new.person_id)}
        c.execute("delete from um.access where module = %(module)s and school_id is not distinct from %(school)s::uuid and person_id is not distinct from %(person)s::uuid", key)
        usual, sees = set(gate.rule(c, new.module, key["school"], key["person"])), set(new.sees) | {gate.TABS[new.module][0]}
        if usual != sees:
            c.execute("insert into um.access (module, school_id, person_id, more, less, until) values (%(module)s, %(school)s, %(person)s, %(more)s, %(less)s, %(until)s)",
                      key | {"more": sorted(sees - usual), "less": sorted(usual - sees), "until": new.until})
        events.audit(c, me, "um.access_set", key["person"] or key["school"] or "", module=new.module, less=sorted(tabs - sees))


@router.delete("/access/{id}", status_code=204)
def like_all(id: UUID, me: Person = Depends(admin)) -> None:
    with db.platform() as c:
        row = c.execute("delete from um.access where id = %s returning module, school_id, person_id", (str(id),)).fetchone()
        if not row:
            raise Refused(404, "This rule is gone already.", code="no_rule")
        events.audit(c, me, "um.access_set", str(row["person_id"] or row["school_id"] or ""), module=row["module"], less=[])


@router.get("/tabs")
def tabs(me: Person = need("student", "teacher", "school_admin", "guardian", "platform_admin")) -> dict[str, list[str]]:
    """The pages that stand in the menu of the one who asks: {"te": ["classes", "setup", ...]}. A module that is not named here has its whole menu."""
    return gate.mine(me)
