"""What module 3 (sign-in) does for the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg

from school.people import Person

from .api import locked as _locked
from .agreed import agreed as _agreed
from .api import start_code as _start_code


def agreed(c: psycopg.Connection, person_id: object, function: str) -> bool:
    """May the school use this of the student: `voice`, `camera`, `history`, `photo` or `outside` (another program)? Read at each use: what a parent takes back stops at once."""
    return _agreed(c, person_id, function)


def start_code(c: psycopg.Connection, me: Person, person_id: object) -> dict:
    """A start code for a person of the own school, when the office adds him: {"uid", "name", "kind", "login", "code", "until"}. Show it once; it is kept only as a hash.
    Only for a school_admin: `me` is checked here too."""
    if not me.is_a("school_admin"):
        raise PermissionError("Only the office of a school gives start codes.")
    return _start_code(c, me, person_id)


def locked(me: Person) -> int:
    """How many people of the school have to wait now after too many wrong tries. For the office: its start page says it, and it can unlock them."""
    return len(_locked(me)) if me.is_a("school_admin") else 0


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """What module 3 keeps about the sign-in of a person: whether there is a password and a second factor, when he last signed in, and
    what the parents said yes to. Never a hash or a key."""
    row = c.execute("select password_at, factor_on, signed_in_at from people.secret where person_id = %s", (str(person_id),)).fetchone()
    said = c.execute("select yes, said_at, back_at from people.agreed where person_id = %s", (str(person_id),)).fetchone()
    return ({"sign_in": {"password_since": row["password_at"], "second_factor": row["factor_on"], "last_signed_in": row["signed_in_at"]}} if row else {}) | ({"agreed": said} if said else {})
