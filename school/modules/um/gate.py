"""Who gets in, and which pages somebody sees.

- A school that UAvatar has stopped: nobody of it gets in, whatever page or key he comes with. Nothing of the school is lost.
- The people of UAvatar: a locked account gets in nowhere, and each one reaches only the calls of the pages that UMaster gave them.
- Somebody of a school's office with a role of the school's own (duties.py): only the calls of the pages that it names. For every other call he is no one of the office.
- The menu of the people of the schools (`um.access`): which pages stand in it. It is a menu: what a role may do is decided by `need` and `rights`, as everywhere.
"""
from __future__ import annotations

import time
from dataclasses import replace

import psycopg
from fastapi import Request

from school import db, offers, people
from school.people import Person
from school.problems import Refused

# The menus of frontend/src/school/kit/menu.ts, the first page of each always stays. tests/test_um.py compares them.
TABS: dict[str, tuple[str, ...]] = {
    "um": ("dash", "schools", "plans", "avatar", "langs", "know", "ai", "links", "health", "audit", "users"),
    "sm": ("dash", "teachers", "students", "rooms", "know", "plan", "ai", "reports", "privacy", "roles", "audit"),
    "te": ("classes", "setup", "live", "know", "quiz", "students", "reports", "tips", "avatar"),
    "st": ("class", "quiz", "progress", "things", "settings"),
}
ROLES = {"admin": TABS["um"], "licences": ("dash", "schools", "plans"), "support": ("dash", "schools", "links", "health"), "lessons": ("dash", "avatar", "langs", "know", "ai"),
         "security": ("dash", "health", "audit", "users"), "reader": ("dash", "health")}
OF = {"school_admin": "sm", "teacher": "te", "student": "st"}
# The calls behind the pages of UMaster: (beginning of the address, the pages that may change something there, the pages that may only read it besides).
# What is not named here (the start page, texts, the own account) is for everybody. The longest beginning counts.
CALLS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("/licences", ("plans",), ("dash", "schools")), ("/people/schools", ("schools",), ("dash", "plans")), ("/um/schools", ("schools",), ("dash", "plans", "langs", "users")), ("/um/asks", ("schools",), ()), ("/um/helps", ("schools",), ("dash",)),
    ("/um/staff", ("users",), ()), ("/um/access", ("users",), ()), ("/um/languages", ("langs",), ()), ("/um/ai", ("ai",), ()), ("/studio", ("avatar",), ("ai",)), ("/professions/own", ("avatar",), ("ai",)),
    ("/knowledge/admin/try", ("know", "ai"), ()), ("/knowledge/admin", ("know",), ("ai",)), ("/links", ("links",), ()), ("/machines", ("health",), ("dash", "ai")), ("/acceptance", ("health",), ()), ("/online", ("health",), ("dash",)),
    ("/safety/copies", ("health",), ("dash", "audit")), ("/safety/map", TABS["um"], ()), ("/safety", ("audit",), ("health",)),
]
# The same for the office of a school: the pages are the rights of a role of its own ("changes" and "sees"). What is not named here is closed for such a role, so that a new call is never open by mistake.
# What only the whole office may do stands with no page at all.
DUTIES = ("teachers", "students", "rooms", "know", "plan", "ai", "reports", "privacy", "audit")
OFFICE_CALLS: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("/masters/people", ("teachers", "students"), ()), ("/masters/people/staff", ("teachers",), ("students", "plan")), ("/masters/people/students", ("students",), ("privacy",)), ("/masters/people/parents", ("students",), ("privacy",)),
    ("/masters/classes", ("students",), DUTIES), ("/masters/alike", ("students",), ()), ("/masters/excel", ("students",), ()), ("/masters/up", ("students",), ()), ("/masters/topics", ("students",), DUTIES), ("/masters/subjects", ("students",), DUTIES),
    ("/masters/years", ("plan", "students"), DUTIES), ("/masters/teaching", ("teachers", "plan"), DUTIES), ("/masters/away", ("plan",), ("teachers",)), ("/masters/slots", ("plan",), DUTIES), ("/masters/days", ("plan",), DUTIES), ("/masters/free", ("plan",), DUTIES),
    ("/masters/calendar", (), DUTIES), ("/masters/changes", (), DUTIES), ("/masters/summary", (), DUTIES), ("/masters/zones", (), DUTIES), ("/masters/school", (), DUTIES), ("/masters/avatars", ("ai",), DUTIES), ("/masters/devices", ("rooms",), ()),
    ("/masters/rooms", ("rooms",), DUTIES), ("/box", ("rooms",), ("audit",)), ("/camera", ("rooms", "privacy"), ()), ("/camera/log", ("rooms", "privacy"), ("audit",)), ("/classroom/manner", ("ai",), ()), ("/classroom/today", (), ("plan", "ai")), ("/classroom/ahead", (), ("plan", "ai")),
    ("/knowledge", ("know",), ()), ("/library", ("know",), ()), ("/lessons", ("know",), ("ai",)), ("/studio", ("ai",), ()), ("/learning", ("reports",), ()), ("/learning/homework/rules", ("ai",), ("reports",)), ("/reports", ("reports",), ()),
    ("/people/accounts", ("teachers", "students"), ()), ("/people/locked", ("teachers", "students"), ()), ("/people/agreed", ("privacy",), ("students",)), ("/safety", ("privacy",), ()), ("/safety/log", ("audit",), ("privacy",)), ("/safety/map", (), DUTIES), ("/safety/leaving", (), ()),
    ("/links", ("audit",), ()), ("/links/lists", ("students",), ("audit",)), ("/licences/mine", (), DUTIES), ("/um/questions", ("privacy",), ()),
]
SM_PAGES = {"/sm/teachers": "teachers", "/sm/students": "students", "/sm/rooms": "rooms", "/sm/books": "know", "/sm/plan": "plan", "/sm/teacher": "ai", "/sm/reports": "reports", "/sm/privacy": "privacy", "/sm/roles": "roles", "/sm/audit": "audit"}
# Everybody's own account, the start page, the texts.
OPEN = ("/me", "/um/help", "/health", "/home", "/languages", "/acceptance", "/access/mine", "/um/tabs", "/people/mine", "/people/ways", "/people/password", "/people/sign-in", "/people/sign-out", "/people/sign-out-everywhere", "/people/spare-codes", "/people/factor", "/people/enrol",
        "/people/start", "/people/schools", "/docs", "/openapi.json")
KEPT = 5.0  # seconds: a change of UMaster counts everywhere after this time, and a page with many calls does not ask the database each time
MOST = 5_000
_kept: dict[str, tuple[float, dict]] = {}


def forget(key: object) -> None:
    _kept.pop(str(key), None)


def forget_duties(school_id: object) -> None:
    for key in [k for k in _kept if k.startswith(f"duty {school_id} ")]:
        _kept.pop(key, None)


def once(key: str, look) -> dict:
    if not (kept := _kept.get(key)) or time.monotonic() - kept[0] > KEPT:
        if len(_kept) >= MOST:  # part of a key comes from the address that somebody typed: it never fills the memory
            for old in [k for k, v in list(_kept.items()) if time.monotonic() - v[0] > KEPT] or list(_kept):
                _kept.pop(old, None)
        kept = _kept[key] = (time.monotonic(), look())
    return kept[1]


def _stopped(school_id: str) -> dict:
    with db.school_by_id(school_id) as c:
        return c.execute("select coalesce(bool_or(stops_at <= now()), false) as stopped from um.school").fetchone()


def _staff(person_id: str) -> dict:
    with db.platform() as c:
        return c.execute("select role, tabs, locked_at from um.staff where person_id = %s", (person_id,)).fetchone() or {"role": "admin", "tabs": None, "locked_at": None}


def duty_of(me: Person) -> dict | None:
    """The role of the school's own that this person of the office has: {"sees", "changes"}. None: no such role, and so all rights of the office."""
    if not me.school_id or not me.is_a("school_admin"):
        return None

    def look() -> dict:
        with db.school(me) as c:
            return c.execute("select d.sees, d.changes from um.duty_of o join um.duty d on d.id = o.duty_id where o.person_id = core.this_person()").fetchone() or {}
    return once(f"duty {me.school_id} {me.id}", look) or None


def _first(calls: list, address: str) -> tuple | None:
    return max((x for x in calls if address == x[0] or address.startswith(x[0] + "/")), key=lambda x: len(x[0]), default=None)


def duty_may(duty: dict, method: str, address: str) -> bool:
    if any(address == x or address.startswith(x + "/") for x in OPEN):
        return True
    if not (call := _first(OFFICE_CALLS, address)):
        return False
    reads = method in ("GET", "HEAD")
    return bool(set(call[1]) & set(duty["changes"]) or (reads and {*call[1], *call[2]} & {*duty["sees"], *duty["changes"]}))


def _of_the_office(me: Person, id: str) -> bool:
    with db.school(me) as c:
        try:
            with c.transaction():
                return bool(c.execute("select 1 from core.role where person_id = %s and role = 'school_admin'", (id,)).fetchone())
        except psycopg.DataError:  # no number of a person: the call itself says so
            return False


def narrow(me: Person, method: str, address: str) -> Person:
    """Somebody with a role of the school's own: the same person for what it names, and for every other call without the rights of the office. A teacher stays a teacher there."""
    duty = duty_of(me)
    if duty is None:
        return me
    ok = duty_may(duty, method, address)
    if ok and method not in ("GET", "HEAD") and address.startswith("/people/accounts/"):  # a new card opens an account: never that of somebody with more rights
        ok = not _of_the_office(me, address.split("/")[3])
    return me if ok else replace(me, roles=me.roles - {"school_admin"}, positions=me.positions - {"office", "principal"})


def tabs_of(staff: dict) -> list[str]:
    chosen = ROLES[staff["role"]] if staff["tabs"] is None else staff["tabs"]
    return [t for t in TABS["um"] if t in chosen or t == "dash"]


def may(staff: dict, method: str, address: str) -> bool:
    fits = [x for x in CALLS if address == x[0] or address.startswith(x[0] + "/")]
    if not fits:
        return True
    _, change, read = max(fits, key=lambda x: len(x[0]))
    return bool({*change, *(read if method in ("GET", "HEAD") else ())} & set(tabs_of(staff))) and (method in ("GET", "HEAD") or staff["role"] != "reader")


NO_PLAN = {"not_in_plan": ("The plan of your school does not include this.", "UAvatar can add it. Ask the office of your school."),
           "licence_over": ("The licence of your school has ended. What is there stays open, nothing new can be added.", "Ask the office of your school.")}


def in_plan(me: Person, method: str, address: str) -> None:
    """The functions of a plan (module 12), asked in one place for every call of a school."""
    if address.split("/")[1:2] not in (["reports"], ["box"], ["studio"]):  # most calls cost nothing here; test_licences.py compares the list
        return
    call = offers.ask("licences.call_of", method, address, stand_in=None)
    if call is None:
        return

    def look() -> dict:
        with db.school_by_id(me.school_id) as c:
            no = offers.ask("licences.closed_call", c, me.school_id, method, address, stand_in=None)
            return {"no": no[0] if no else ""}
    if no := once(f"plan {me.school_id} {call[0]} {call[1]}", look)["no"]:  # not by the address: two calls of a box stand beside each other there, and only one of them is closed
        raise Refused(403, *NO_PLAN[no], code=no)


def gate(request: Request) -> Person | None:
    """The first of people.WAYS: it asks the others who it is, and then whether this person may come in today."""
    me = next((found for way in people.WAYS if way is not gate and (found := way(request))), None)
    if me is None:
        return None
    if me.school_id:
        if once(me.school_id, lambda: _stopped(me.school_id))["stopped"]:
            raise Refused(403, "UAvatar has stopped this school for now. Nothing is lost.", "Ask the administrator of your school.", code="school_stopped")
        method, address = request.scope.get("method", "GET"), request.scope.get("path", "").removeprefix(request.scope.get("root_path") or "")
        in_plan(me, method, address)
        return narrow(me, method, address)
    staff = once(me.id, lambda: _staff(me.id))
    if staff["locked_at"]:
        raise Refused(403, "This account is locked.", "Ask an administrator of UAvatar.", code="account_locked")
    method, path = request.scope.get("method", "GET"), request.scope.get("path", "")
    if not may(staff, method, path.removeprefix(request.scope.get("root_path") or "")):
        raise Refused(403, "You do not have the right for this.", "Ask an administrator of UAvatar.", code="no_right")
    return me


people.WAYS.insert(0, gate)


def rule(c: psycopg.Connection, module: str, school_id: object = None, person_id: object = None) -> list[str]:
    """The pages of a module's menu for a role, in one school, for one person: each step changes the one before. In their order; the first one always stays."""
    seen = set(TABS[module])
    for r in c.execute("""select more, less from um.access where module = %s and (school_id is null or school_id = %s) and (person_id is null or person_id = %s)
                          and (until is null or until >= current_date) order by person_id is not null, school_id is not null""",
                       (module, str(school_id) if school_id else None, str(person_id) if person_id else None)).fetchall():
        seen = (seen | set(r["more"])) - set(r["less"])
    return [t for t in TABS[module] if t in seen or t == TABS[module][0]]


def mine(me: Person) -> dict[str, list[str]]:
    """The pages in the menu of this person, module by module."""
    if not me.school_id:
        return {"um": tabs_of(once(me.id, lambda: _staff(me.id)))} if me.is_a("platform_admin") else {}
    duty = duty_of(me)
    with db.school(me) as c:
        away = offers.ask("licences.hidden_pages", c, me.school_id, stand_in={})
        pages = {module: [t for t in rule(c, module, me.school_id, me.id) if t not in away.get(module, ())] for role, module in OF.items() if me.is_a(role)}
    if duty is not None:
        pages["sm"] = [t for t in pages["sm"] if t == "dash" or t in {*duty["sees"], *duty["changes"]}]
    return pages
