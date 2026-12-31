"""Who gets in, and which pages somebody sees.

- A school that UAvatar has stopped: nobody of it gets in, whatever page or key he comes with. Nothing of the school is lost.
- The people of UAvatar: a locked account gets in nowhere, and each one reaches only the calls of the pages that UMaster gave them.
- The menu of the people of the schools (`um.access`): which pages stand in it. It is a menu: what a role may do is decided by `need` and `rights`, as everywhere.
"""
from __future__ import annotations

import time

import psycopg
from fastapi import Request

from school import db, people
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
    ("/licences", ("plans",), ("dash", "schools")), ("/people/schools", ("schools",), ("dash", "plans")), ("/um/schools", ("schools",), ("dash", "plans", "langs", "users")), ("/um/asks", ("schools",), ()),
    ("/um/staff", ("users",), ()), ("/um/access", ("users",), ()), ("/um/languages", ("langs",), ()), ("/um/ai", ("ai",), ()), ("/studio", ("avatar",), ("ai",)),
    ("/knowledge/admin/try", ("know", "ai"), ()), ("/knowledge/admin", ("know",), ("ai",)), ("/links", ("links",), ()), ("/machines", ("health",), ("dash", "ai")), ("/acceptance", ("health",), ()),
    ("/safety/map", TABS["um"], ()), ("/safety", ("audit",), ("health",)),
]
KEPT = 5.0  # seconds: a change of UMaster counts everywhere after this time, and a page with many calls does not ask the database each time
_kept: dict[str, tuple[float, dict]] = {}


def forget(key: object) -> None:
    _kept.pop(str(key), None)


def _once(key: str, look) -> dict:
    if not (kept := _kept.get(key)) or time.monotonic() - kept[0] > KEPT:
        kept = _kept[key] = (time.monotonic(), look())
    return kept[1]


def _stopped(school_id: str) -> dict:
    with db.school_by_id(school_id) as c:
        return c.execute("select coalesce(bool_or(stops_at <= now()), false) as stopped from um.school").fetchone()


def _staff(person_id: str) -> dict:
    with db.platform() as c:
        return c.execute("select role, tabs, locked_at from um.staff where person_id = %s", (person_id,)).fetchone() or {"role": "admin", "tabs": None, "locked_at": None}


def tabs_of(staff: dict) -> list[str]:
    chosen = ROLES[staff["role"]] if staff["tabs"] is None else staff["tabs"]
    return [t for t in TABS["um"] if t in chosen or t == "dash"]


def may(staff: dict, method: str, address: str) -> bool:
    fits = [x for x in CALLS if address == x[0] or address.startswith(x[0] + "/")]
    if not fits:
        return True
    _, change, read = max(fits, key=lambda x: len(x[0]))
    return bool({*change, *(read if method in ("GET", "HEAD") else ())} & set(tabs_of(staff))) and (method in ("GET", "HEAD") or staff["role"] != "reader")


def gate(request: Request) -> Person | None:
    """The first of people.WAYS: it asks the others who it is, and then whether this person may come in today."""
    me = next((found for way in people.WAYS if way is not gate and (found := way(request))), None)
    if me is None:
        return None
    if me.school_id:
        if _once(me.school_id, lambda: _stopped(me.school_id))["stopped"]:
            raise Refused(403, "UAvatar has stopped this school for now. Nothing is lost.", "Ask the administrator of your school.", code="school_stopped")
        return me
    staff = _once(me.id, lambda: _staff(me.id))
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
        return {"um": tabs_of(_once(me.id, lambda: _staff(me.id)))} if me.is_a("platform_admin") else {}
    with db.school(me) as c:
        return {module: rule(c, module, me.school_id, me.id) for role, module in OF.items() if me.is_a(role)}
