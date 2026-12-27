"""Keys for other programs (module 11, task 11.1, PDF section 14: "documented and secure APIs").

A key belongs to one school. The school office makes it (or UAvatar's own admin, for one school), with a name, a list of rights (scopes), an end date
and a limit of calls per minute. It is shown once; only its SHA-256 is kept (32 random bytes: a plain hash is enough, nobody can guess them).
A program sends it in the header `Authorization: Bearer uak_...`, never in an address: an address lands in logs and in the history of browsers.
A key that comes in an address anyway is refused and revoked at once, because from then on it is no longer secret.

The way of this module in people.WAYS opens only the calls under /links/v1/: with a key nobody reaches any other call of the school.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime

from fastapi import Request

from school import db, events, people
from school.offers import ask
from school.people import Person
from school.problems import Refused

SCOPES = ("classes.read", "students.read", "teachers.read", "oneroster.read")
ROLE = "program"  # not a role of a person: need() never lets a key in, only program() below
OPEN = "/links/v1/"
SHAPE = re.compile(r"^uak_[0-9A-Za-z_-]{43}$")
IN_ADDRESS = ("key", "api_key", "apikey", "token", "access_token", "authorization")


def make() -> tuple[str, str, str]:
    """A new key: (the key, shown once; its prefix, kept and shown; its hash, kept)."""
    key = "uak_" + secrets.token_urlsafe(32)  # 43 signs
    return key, key[:10], digest(key)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class Found:
    id: str
    school_id: str
    name: str
    prefix: str
    scopes: frozenset[str]
    per_minute: int


def _given(request: Request) -> str:
    said = request.headers.get("authorization", "")
    kind, _, key = said.partition(" ")
    return key.strip() if kind.lower() == "bearer" else ""


def find(key: str) -> Found | None:
    """The key, if it is known, not revoked and not over its end date."""
    if not SHAPE.match(key):
        return None
    with db.door() as c:
        row = c.execute("""select id, school_id, name, prefix, scopes, per_minute from links.key
                           where hash = %s and revoked_at is null and expires_at > now()""", (digest(key),)).fetchone()
    return Found(str(row["id"]), str(row["school_id"]), row["name"], row["prefix"], frozenset(row["scopes"]), row["per_minute"]) if row else None


def person(found: Found) -> Person:
    """Who a key is: a program of one school, with its scopes. Its id is the id of the key, so the audit log says which key it was."""
    return Person(found.id, found.prefix, f"Key: {found.name}", frozenset({ROLE}), found.school_id, found.scopes)


def by_key(request: Request) -> Person | None:
    """The way of module 11 in people.WAYS. Only for the calls under /links/v1/, and only from the header."""
    if not request.url.path.startswith(OPEN):
        return None
    found = find(_given(request))
    return person(found) if found else None


people.WAYS.append(by_key)


def _in_address(request: Request) -> None:
    """A key in the address is refused, and if it is a real key, it is revoked: it may stand in logs now."""
    for name, value in request.query_params.multi_items():
        if name.lower() in IN_ADDRESS or value.startswith("uak_"):
            if (found := find(value)) is not None:
                with db.school_by_id(found.school_id) as c:  # the school comes from our own row, never from outside
                    c.execute("update links.key set revoked_at = now(), revoked_by_name = 'UAvatar', revoked_why = 'in_address' where id = %s and revoked_at is null", (found.id,))
                    events.audit(c, person(found), "key.revoked", found.id, why="in_address", name=found.name)
            raise Refused(400, "A key never goes into an address. If it was a real key, it has just been revoked.",
                          "Ask the school office for a new key and send it in the header Authorization: Bearer ...", code="key_in_address")


def program(scope: str):
    """For every call under /links/v1/: `me: Person = Depends(program("students.read"))`. Only a key with this scope; each use is counted, limited and logged."""
    if scope not in SCOPES:
        raise ValueError(f"There is no such scope: {scope}")

    def allowed(request: Request) -> Person:
        _in_address(request)
        given = _given(request)
        if not given:
            raise Refused(401, "This call needs a key.", "Send it in the header Authorization: Bearer uak_...", code="key_missing")
        found = find(given)
        if found is None:
            raise Refused(401, "This key is not known, has ended or was revoked.", "Ask the school office for a new key.", code="key_wrong")
        me = person(found)
        with db.school_by_id(found.school_id) as c:
            row = c.execute("""update links.key set in_minute = case when minute = date_trunc('minute', now()) then in_minute + 1 else 1 end,
                                   minute = date_trunc('minute', now()), uses = uses + 1, last_used_at = now()
                               where id = %s returning in_minute""", (found.id,)).fetchone()
            over = row["in_minute"] > found.per_minute
            allowed_scope = scope in found.scopes
            licensed = ask("licences.allows", c, found.school_id, "api", stand_in=True)
            if not over or row["in_minute"] == found.per_minute + 1:  # a key that is over its limit is logged once a minute, not with every call
                events.audit(c, me, "key.used", found.id, call=request.url.path[:200], scope=scope,
                             answer="limit" if over else "no_scope" if not allowed_scope else "no_licence" if not licensed else "ok")
        if over:
            raise Refused(429, f"This key may make {found.per_minute} calls in a minute.", "Wait until the next minute begins.", code="key_limit")
        if not allowed_scope:
            raise Refused(403, f"This key may not use {scope}.", "Ask the school office for a key with this right.", code="key_scope")
        if not licensed:
            raise Refused(403, "The licence of this school has no interface for other programs.", code="no_licence")
        return me

    return allowed


def state(row: dict, now: datetime) -> str:
    if row["revoked_at"]:
        return "revoked"
    return "ended" if row["expires_at"] <= now else "active"
