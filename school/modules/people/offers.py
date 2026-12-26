"""What module 3 (sign-in) does for the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg

from school.people import Person

from .api import start_code as _start_code


def start_code(c: psycopg.Connection, me: Person, person_id: object) -> dict:
    """A start code for a person of the own school, when the office adds him: {"uid", "name", "kind", "login", "code", "until"}. Show it once; it is kept only as a hash.
    Only for a school_admin: `me` is checked here too."""
    if not me.is_a("school_admin"):
        raise PermissionError("Only the office of a school gives start codes.")
    return _start_code(c, me, person_id)


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """What module 3 keeps about the sign-in of a person: whether there is a password and a second factor, and when he last signed in. Never a hash or a key."""
    row = c.execute("select password_at, factor_on, signed_in_at from people.secret where person_id = %s", (str(person_id),)).fetchone()
    return {"sign_in": {"password_since": row["password_at"], "second_factor": row["factor_on"], "last_signed_in": row["signed_in_at"]}} if row else {}
