"""What module 3 (sign-in) does for the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg
from fastapi import Request, Response

from school import db
from school.people import Person
from school.problems import Refused

from . import guard
from .api import locked as _locked
from .agreed import agreed as _agreed
from .api import start_code as _start_code
from .api import slow as _slow
from .api import sure as _sure


def agreed(c: psycopg.Connection, person_id: object, function: str) -> bool:
    """May the school use this of the student: `voice`, `camera`, `history` or `outside` (another program)? Read at each use: what a parent takes back stops at once."""
    return _agreed(c, person_id, function)


def start_code(c: psycopg.Connection, me: Person, person_id: object) -> dict:
    """A start code for a person of the own school, when the office adds him: {"uid", "name", "kind", "login", "code", "until"}. Show it once; it is kept only as a hash.
    Only for a school_admin: `me` is checked here too."""
    if not me.is_a("school_admin"):
        raise PermissionError("Only the office of a school gives start codes.")
    return _start_code(c, me, person_id)


def sure(me: Person, password: str, request: Request) -> None:
    """Is it really this person who sits here? For what nobody can take back: the own password once more, slowed down like a sign-in. Refused, or nothing."""
    _sure(me, password, request)


def slow(request: Request, what: str, wrong: bool = False) -> None:
    """For a call that opens with a code and without a person. Before it looks at the code: Refused with 429 when too many wrong tries came from this address. wrong=True: note one more.
    `what` is a word of people.attempt.step."""
    _slow(request, what, wrong)


def keyed(*parts: str) -> str:
    """A hash that nobody can search who has only the database: the key lies outside it. For short codes, which a plain hash would give away."""
    return guard.keyed(*parts)


def locked(me: Person) -> int:
    """How many people of the school have to wait now after too many wrong tries. For the office: its start page says it, and it can unlock them."""
    return len(_locked(me)) if me.is_a("school_admin") else 0


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """What module 3 keeps about the sign-in of a person: whether there is a password and a second factor, when he last signed in, and
    what the parents said yes to. Never a hash or a key."""
    row = c.execute("select password_at, factor_on, signed_in_at from people.secret where person_id = %s", (str(person_id),)).fetchone()
    said = c.execute("select yes, said_at, back_at from people.agreed where person_id = %s", (str(person_id),)).fetchone()
    return ({"sign_in": {"password_since": row["password_at"], "second_factor": row["factor_on"], "last_signed_in": row["signed_in_at"]}} if row else {}) | ({"agreed": said} if said else {})


def come_in(person_id: str, school_id: str, request: Request, answer: Response, *, by: str, enrol: bool = True) -> dict:
    """Another program has said who this is, and links has checked it (by: google, microsoft or lti). The same as after a right password: the second step stays, and nobody gets in who is
    not in the list of the school, has left, has to wait after wrong tries, or whose account the office has stopped. enrol=False: who has no second step yet sets it up in a sign-in
    of his own first. -> what the sign-in page needs: {"next": "done" | "factor" | "enrol", "key", "uri", "spare"}"""
    from . import api

    address = api.where_from(request)
    with db.door() as c:
        a = api.account(c, person_id, school_id)
        if not a or not school_id or a.school_id != school_id:
            raise Refused(403, "You are not in the list of this school.", "Ask the school office.", code="not_in_list")
        login = api.login_key(a.uid)
        if seconds := api.wait(c, login, address, [a]):
            raise api.slowed(seconds)
        if a.secret.get("stopped_at"):
            raise Refused(403, "The school office has stopped this account.", "The office gives you a new card.", code="account_stopped")
        if not enrol and a.needs_factor and not a.secret.get("factor_on"):
            raise Refused(403, "Sign in here once yourself first.", "After that you come in from your course as well.", code="sign_in_once")
        if not a.secret:  # he has never had a password here: a row without one, in which his second step and his last sign-in stand
            with db.school_by_id(school_id) as s:
                s.execute("insert into people.secret (school_id, person_id) values (%s, %s) on conflict do nothing", (school_id, a.id))
            a = api.account(c, person_id, school_id)
        step = api.begin(c, a, address, answer)
    api.note(login, address, "outside", True, a, *(["people.signed_in"] if step.next == "done" else []))
    return step.model_dump()
