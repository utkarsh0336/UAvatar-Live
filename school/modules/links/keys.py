"""Keys for other programs (module 11, task 11.1, PDF section 14: "documented and secure APIs").

A key belongs to one school. The school office makes it (or UAvatar's own admin, for one school), with a name, a list of rights (scopes), an end date
and a limit of calls per minute. It is shown once; only its SHA-256 is kept (32 random bytes: a plain hash is enough, nobody can guess them).
A program sends it in the header `Authorization: Bearer uak_...` and nowhere else: an address lands in logs and in the history of browsers.
A key that is seen anywhere else, in any call of the service and however it is written, is revoked before anything is answered (elsewhere, below):
from then on it is no longer secret. The log says which call a key made by its route (/links/v1/classes/{uid}), never by its address.

The way of this module in people.WAYS opens only the calls under /links/v1/: with a key nobody reaches any other call of the school.
"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import unquote

import psycopg
from fastapi import Request
from starlette.concurrency import run_in_threadpool

from school import db, events, people
from school.limits import LOOKS
from school.offers import ask
from school.people import Person
from school.problems import Refused

SCOPES = ("classes.read", "students.read", "teachers.read", "oneroster.read", "students.write", "seats.write")
ROLE = "program"  # not a role of a person: need() never lets a key in, only program() below
OPEN = "/links/v1/"
SHAPE = re.compile(r"^uak_[0-9A-Za-z_-]{43}$")
ANY = re.compile(r"(?=(uak_[0-9A-Za-z_-]{43}))")  # anywhere in a text, also right behind or before other signs
PACKED = re.compile(r"[0-9A-Za-z+/_-]{60,}={0,2}")  # what may be base64 around a key
CLASS_ID = re.compile(r"^C-[0-9A-Z]{4}-[0-9A-Z]{4}$")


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
    if not request.scope.get("path", "").startswith(OPEN):  # not request.url: it needs a whole request
        return None
    found = find(_given(request))
    return person(found) if found else None


people.WAYS.append(by_key)


def _unpacked(piece: str) -> str:
    """What a piece of base64 holds; the base64 may begin at any of its first four signs."""
    out = []
    for start in range(4):
        cut = piece[start:].rstrip("=").replace("-", "+").replace("_", "/")
        cut = cut[:-1] if len(cut) % 4 == 1 else cut
        out.append(base64.b64decode(cut + "=" * (-len(cut) % 4)).decode("latin-1"))
    return "\n".join(out)


def written(text: str) -> set[str]:
    """Every key in a text, however it is written: with percent signs (also twice), with spaces or invisible signs in it, in wide letters, or as base64."""
    found: set[str] = set()
    for _ in range(6):
        plain = unicodedata.normalize("NFKC", text)
        for t in (plain, *map(_unpacked, PACKED.findall(plain)[:50])):
            if "uak" in t:
                found.update(ANY.findall(t), ANY.findall(re.sub(r"[^!-~]|[+\"'\\]", "", t)))
        if (once := unquote(text, errors="replace")) == text:
            break
        text = once
    return found


def revoke_seen(keys: set[str]) -> None:
    """Revokes those of these keys that are known and still work."""
    with db.door() as c:
        rows = c.execute("select id, school_id, name, prefix, scopes, per_minute from links.key where hash = any(%s) and revoked_at is null", ([digest(k) for k in keys],)).fetchall()
    for r in rows:
        found = Found(str(r["id"]), str(r["school_id"]), r["name"], r["prefix"], frozenset(r["scopes"]), r["per_minute"])
        with db.school_by_id(found.school_id) as c:  # the school comes from our own row, never from outside
            if c.execute("update links.key set revoked_at = now(), revoked_by_name = 'UAvatar', revoked_why = 'in_address' where id = %s and revoked_at is null", (found.id,)).rowcount:
                events.audit(c, person(found), "key.revoked", found.id, why="in_address", name=found.name)


def _outside(request: Request) -> str:
    """Everything of a request into which somebody could have written a key, but for the one right place: the address, and every header other than Authorization.
    `Authorization: Basic` counts as the address: a browser and curl make it of https://KEY@..."""
    scope = request.scope
    parts = [scope.get("raw_path") or b"", scope["path"].encode("utf-8", "replace"), scope["query_string"]]
    parts += [value for name, value in scope["headers"] if name != b"authorization" or value[:5].lower() == b"basic"]
    return "\n".join(p.decode("utf-8", "replace") for p in parts)


async def elsewhere(request: Request) -> Refused | None:
    """The look of module 11 at every call of the service, also at an address that does not exist (school.limits.LOOKS)."""
    if not (keys := written(_outside(request))):
        return None
    await run_in_threadpool(revoke_seen, keys)
    return Refused(400, "A key goes only into the header Authorization. If it was a real key, it has just been revoked.",
                   "Ask the school office for a new key and send it in the header Authorization: Bearer ...", code="key_in_address")


LOOKS.append(elsewhere)


def program(scope: str):
    """For every call under /links/v1/: `me: Person = Depends(program("students.read"))`. Only a key with this scope; each use is counted, limited and logged."""
    if scope not in SCOPES:
        raise ValueError(f"There is no such scope: {scope}")

    def allowed(request: Request) -> Person:
        given = _given(request)
        if not given:
            raise Refused(401, "This call needs a key.", "Send it in the header Authorization: Bearer uak_...", code="key_missing")
        found = find(given)
        if found is None:
            raise Refused(401, "This key is not known, has ended or was revoked.", "Ask the school office for a new key.", code="key_wrong")
        me = person(found)
        route = getattr(request.scope.get("route"), "path", "")  # /links/v1/classes/{uid}, whatever stood in the address; FastAPI says it without the prefix of the module
        of = {"of": uid.upper()} if CLASS_ID.match((uid := str(request.path_params.get("uid", ""))).upper()) else {}
        with db.school_by_id(found.school_id) as c:
            if c.execute("select state from core.school").fetchone()["state"] != "active":
                raise Refused(403, "This school is closed. Its keys read nothing any more.", code="school_closed")
            row = c.execute("""update links.key set in_minute = case when minute = date_trunc('minute', now()) then in_minute + 1 else 1 end,
                                   minute = date_trunc('minute', now()), uses = uses + 1, last_used_at = now()
                               where id = %s returning in_minute""", (found.id,)).fetchone()
            over = row["in_minute"] > found.per_minute
            allowed_scope = scope in found.scopes
            licensed = ask("licences.allows", c, found.school_id, "api", stand_in=True)
            if not over or row["in_minute"] == found.per_minute + 1:  # a key that is over its limit is logged once a minute, not with every call
                events.audit(c, me, "key.used", found.id, call=OPEN + route.rpartition("/v1/")[2], scope=scope, **of,
                             answer="limit" if over else "no_scope" if not allowed_scope else "no_licence" if not licensed else "ok")
        if over:
            raise Refused(429, f"This key may make {found.per_minute} calls in a minute.", "Wait until the next minute begins.", code="key_limit")
        if not allowed_scope:
            raise Refused(403, f"This key may not use {scope}.", "Ask the school office for a key with this right.", code="key_scope")
        if not licensed:
            raise Refused(403, "The licence of this school does not have the interface for other programs.", "The school office asks UAvatar for it.", code="no_interface")
        return me

    return allowed


def interface(c: psycopg.Connection, school_id: str) -> str:
    """May other programs read this school? "on"; or why not: "ended" (the licence has ended or has not begun), "plan" (it is not in the plan), "off" (UAvatar has not switched it on)."""
    if ask("licences.allows", c, school_id, "api", stand_in=True):
        return "on"
    if ask("licences.state", c, school_id, stand_in={"state": "none"})["state"] in ("ended", "future"):
        return "ended"
    return "plan" if ask("licences.switched", c, school_id, "api", stand_in=False) else "off"


def state(row: dict, now: datetime) -> str:
    if row["revoked_at"]:
        return "revoked"
    return "ended" if row["expires_at"] <= now else "active"
