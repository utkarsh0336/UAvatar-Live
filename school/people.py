"""Who asks, and what this person may do.

    @router.get("/quizzes")
    def quizzes(me: Person = need("teacher", "school_admin")): ...

WAYS holds the ways to find out who it is. On a PC there is a stand-in: the header `X-Stand-In: teacher@haifa` (the names stand in demo.py).
Module 3 adds the real sign-in, module 9 the key of a classroom box: each appends its own function and changes nothing here.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from fastapi import Depends, Request

from . import db
from .problems import Refused
from .settings import practice

ROLES = ("student", "teacher", "school_admin", "guardian", "platform_admin")


@dataclass(frozen=True)
class Person:
    id: str
    uid: str
    name: str
    roles: frozenset[str]
    school_id: str = ""  # empty for the people of UAvatar itself
    positions: frozenset[str] = field(default_factory=frozenset)
    language: str = "en"
    factors: int = 1  # 2: signed in with a second factor

    def is_a(self, *roles: str) -> bool:
        return bool(self.roles & set(roles))


def by_email(email: str) -> Person | None:
    """Only for ways to sign in: it looks through all schools."""
    with db.door() as c:
        row = c.execute("""select p.id, p.uid, p.shown_name, p.school_id, p.language, array_agg(r.role) as roles, array_agg(r.position) as positions
                           from core.person p join core.role r on r.person_id = p.id where lower(p.email) = lower(%s) and p.left_on is null group by p.id""", (email,)).fetchone()
        if row:
            return Person(str(row["id"]), row["uid"], row["shown_name"], frozenset(row["roles"]), str(row["school_id"]), frozenset(filter(None, row["positions"])), row["language"])
        row = c.execute("select id, uid, shown_name from core.platform_person where lower(email) = lower(%s)", (email,)).fetchone()
        return Person(str(row["id"]), row["uid"], row["shown_name"], frozenset({"platform_admin"})) if row else None


# Calls that an open page makes by itself, by the clock: (method, address), only addresses without a changing part. They ask who it is like every other call, but nobody
# is using the page because of them: a session that only they come for ends after its idle time (module 3). A module adds its own in its api.py.
BY_CLOCK: set[tuple[str, str]] = set()


def by_clock(request: Request) -> bool:
    return (request.method, request.url.path.removeprefix(request.scope.get("root_path") or "")) in BY_CLOCK


def stand_in(request: Request) -> Person | None:
    name = request.headers.get("x-stand-in", "")
    return by_email(f"{name}.example") if name and practice() else None


WAYS: list[Callable[[Request], Person | None]] = [stand_in]
# Who wants to know that somebody asked for what he has no right to (403, no_right): (person, method, the address as the service writes it, "/lessons/{id}").
# Module 14 counts them, so that many of them stand out (PDF 9.5: security incidents). A mistake there never changes the answer.
NO_RIGHT: list[Callable[[Person, str, str], None]] = []
# Who wants to know that somebody has read something (GET, answered): (person, the address as the service writes it, the values in it). It looks quickly and gives back the work
# that is to be done, or None; the work gets a thread of its own. Module 14 notes who looked at a student's data (PDF 9.5).
LOOKED: list[Callable[[Person, str, dict], Callable[[], None] | None]] = []


def signed_in(request: Request) -> Person:
    for way in WAYS:
        if person := way(request):
            request.state.person = person
            return person
    raise Refused(401, "Please sign in.", code="sign_in")


def need(*roles: str):
    """Only for people with one of these roles."""
    if unknown := set(roles) - set(ROLES):
        raise ValueError(f"There is no such role: {', '.join(unknown)}")

    def allowed(me: Person = Depends(signed_in)) -> Person:
        if not me.is_a(*roles):
            raise Refused(403, "You do not have the right for this.", "Ask the administrator of your school.", code="no_right")
        return me

    allowed.roles = frozenset(roles)  # the attack test of module 14 reads it: everybody else has to be refused here
    return Depends(allowed)
