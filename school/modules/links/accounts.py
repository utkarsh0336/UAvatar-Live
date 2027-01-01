"""The settings for Google Workspace and Microsoft 365: of a school (its domain, what it switched on, an entry of its own if it has one) and of UAvatar (one entry for all schools).

Nothing is sent from here. The state is honest: "account_needed" until there is an entry at the provider with its secret, "practice" with the stand-in of a PC, "ready" when all values are there.
Ready does not mean tried: that shows only when the first person signs in.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal

import psycopg
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, field_validator

from school import db, events
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import sealed, where
from .files import bad

router = APIRouter()
Name = Literal["google", "microsoft"]
PROVIDERS: tuple[Name, ...] = ("google", "microsoft")
DOMAIN = re.compile(r"^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
GOOGLE_CLIENT = re.compile(r"^[0-9]{6,30}-[0-9a-z]{10,64}\.apps\.googleusercontent\.com$")
PRACTICE_CLIENT, PRACTICE_SECRET, PRACTICE_TENANT = "practice-client", "practice-secret", "00000000-0000-4000-8000-000000000001"


def redirect(request: Request | None, name: str) -> str:
    """Where Google or Microsoft sends somebody back: the same address for every school, entered there once. On a server always https."""
    return where.service(request, f"/links/accounts/{name}/back")


class Account(BaseModel):
    provider: Name
    state: Literal["account_needed", "practice", "ready"]
    domain: str
    tenant: str
    client_id: str
    has_secret: bool
    uavatar: bool  # UAvatar has an entry of its own there: the school needs none
    sign_in: bool
    rosters: bool
    classes: bool
    saved_by_name: str
    saved_at: datetime | None
    zone: str
    redirect: str


class AccountSettings(BaseModel):
    domain: str = Field(default="", max_length=253)
    tenant: str = Field(default="", max_length=36)
    client_id: str = Field(default="", max_length=200)
    secret: str = Field(default="", max_length=2000)  # empty: the one that is kept stays
    sign_in: bool = False
    rosters: bool = False
    classes: bool = False

    @field_validator("domain", "tenant", "client_id", "secret")
    @classmethod
    def trimmed(cls, v: str) -> str:
        v = v.strip()
        if bad(v) or " " in v:
            raise ValueError("no spaces or control signs")
        return v


class WayBack(BaseModel):
    provider: Name
    redirect: str


@router.get("/ways-back")
def ways_back(request: Request, me: Person = need("platform_admin")) -> list[WayBack]:
    """The two addresses that UAvatar enters once at Google and at Microsoft: the same for every school."""
    return [WayBack(provider=p, redirect=redirect(request, p)) for p in PROVIDERS]


def ours() -> set[str]:
    with db.door() as c:
        return {r["provider"] for r in c.execute("select provider from links.client").fetchall()}


def shown(c: psycopg.Connection, request: Request, entries: set[str]) -> list[Account]:
    rows = {r["provider"]: r for r in c.execute("""select provider, state, domain, tenant, client_id, secret <> '' as has_secret, sign_in, rosters, classes, saved_by_name, saved_at from links.account""").fetchall()}
    empty = {"state": "account_needed", "domain": "", "tenant": "", "client_id": "", "has_secret": False, "sign_in": False, "rosters": False, "classes": False, "saved_by_name": "", "saved_at": None}
    zone = c.execute("select time_zone from core.school").fetchone()["time_zone"]
    found = []
    for p in PROVIDERS:
        row = empty | (rows.get(p) or {}) | {"provider": p}
        if row["state"] != "practice":
            row["state"] = "ready" if row["domain"] and (p == "google" or row["tenant"]) and (row["client_id"] and row["has_secret"] or not row["client_id"] and p in entries) else "account_needed"
        found.append(Account(**row, uavatar=p in entries, redirect=redirect(request, p), zone=zone))
    return found


@router.get("/accounts")
def accounts(request: Request, me: Person = need("school_admin")) -> list[Account]:
    entries = ours()
    with db.school(me) as c:
        return shown(c, request, entries)


@router.put("/accounts/{provider}")
def save_account(provider: Name, settings: AccountSettings, request: Request, me: Person = need("school_admin")) -> Account:
    """Only kept: nothing is sent to Google or Microsoft."""
    domain, tenant, client = settings.domain.lower(), settings.tenant.lower(), settings.client_id if provider == "google" else settings.client_id.lower()
    if domain and not DOMAIN.match(domain):
        raise Refused(422, "This is not a domain like school.example.org.", code="bad_domain", field="domain")
    if tenant and (provider != "microsoft" or not GUID.match(tenant)):
        raise Refused(422, "The tenant of Microsoft is a GUID like 00000000-0000-0000-0000-000000000000.", code="bad_tenant", field="tenant")
    if client and not (GOOGLE_CLIENT if provider == "google" else GUID).match(client):
        raise Refused(422, "This is not a client ID of this provider.", code="bad_client", field="client_id")
    entries = ours()
    with db.school(me) as c:
        old = c.execute("select client_id, secret, domain, tenant, state from links.account where provider = %s for update", (provider,)).fetchone()
        if old and old["state"] == "practice" and not (domain or tenant or client or settings.secret):  # only the switches: the practice goes on, until real values come or it is taken away
            c.execute("update links.account set sign_in = %s, rosters = %s, classes = %s, saved_by_name = %s, saved_at = now() where provider = %s", (settings.sign_in, settings.rosters, settings.classes, me.name, provider))
            events.audit(c, me, "account.saved", provider, practice=True, sign_in=settings.sign_in, classes=settings.classes)
            return next(a for a in shown(c, request, entries) if a.provider == provider)
        secret = sealed.close(settings.secret, f"account/{me.school_id}/{provider}") if settings.secret and client else ""
        if not secret and client and old and old["client_id"] == client:  # the secret belongs to this client ID and to no other one
            secret = old["secret"]
        c.execute("""insert into links.account (school_id, provider, domain, tenant, client_id, secret, sign_in, rosters, classes, state, saved_by_name, saved_at)
                     values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'account_needed', %s, now())
                     on conflict (school_id, provider) do update set domain = excluded.domain, tenant = excluded.tenant, client_id = excluded.client_id, secret = excluded.secret, state = excluded.state,
                       sign_in = excluded.sign_in, rosters = excluded.rosters, classes = excluded.classes, saved_by_name = excluded.saved_by_name, saved_at = now()""",
                  (me.school_id, provider, domain, tenant, client, secret, settings.sign_in, settings.rosters, settings.classes, me.name))
        if old and (old["client_id"], old["domain"], old["tenant"], old["state"] == "practice") != (client, domain, tenant, False):
            _forget(c, provider)
        events.audit(c, me, "account.saved", provider, domain=domain, tenant=tenant, client_id=bool(client), new_secret=bool(settings.secret), sign_in=settings.sign_in, rosters=settings.rosters, classes=settings.classes)
        return next(a for a in shown(c, request, entries) if a.provider == provider)


@router.delete("/accounts/{provider}", status_code=204)
def take_away(provider: Name, me: Person = need("school_admin")) -> None:
    """Nobody signs in this way any more, and no teacher's permission is left. People, classes and marks stay."""
    with db.school(me) as c:
        if c.execute("delete from links.account where provider = %s", (provider,)).rowcount:
            _forget(c, provider)
            events.audit(c, me, "account.saved", provider, taken_away=True)


def _forget(c: psycopg.Connection, provider: str) -> None:
    """Another entry, another domain, or no practice any more: what was known and allowed there says nothing about the new one."""
    for table, column in (("known", "program"), ("permit", "provider"), ("course", "provider")):
        c.execute(f"delete from links.{table} where {column} = %s", (provider,))


@router.post("/accounts/{provider}/practice")
def practise(provider: Name, request: Request, me: Person = need("school_admin")) -> Account:
    """On a PC: connects the stand-in (stand_rooms.py), which knows the invented people of this school. It takes nothing away that the office typed for the real provider: with real values it says no."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    with db.school(me) as c:
        old = c.execute("select client_id, tenant, state from links.account where provider = %s", (provider,)).fetchone()
        if old and old["state"] != "practice" and (old["client_id"] or old["tenant"]):
            raise Refused(409, "Real values stand here already.", "Empty them first if you want to practise.", code="real_values")
        domain = c.execute("""select split_part(lower(email), '@', 2) as d from core.person where email like '%%_@_%%.example' group by 1 order by count(*) desc limit 1""").fetchone()
        if not domain or not DOMAIN.match(domain["d"]):
            raise Refused(409, "Practice needs the invented people of a practice school.", code="no_practice_people")
        secret = sealed.close(PRACTICE_SECRET, f"account/{me.school_id}/{provider}")
        c.execute("""insert into links.account (school_id, provider, domain, tenant, client_id, secret, sign_in, classes, state, saved_by_name, saved_at) values (%s, %s, %s, %s, %s, %s, true, true, 'practice', %s, now())
                     on conflict (school_id, provider) do update set domain = excluded.domain, tenant = excluded.tenant, client_id = excluded.client_id, secret = excluded.secret, sign_in = true, classes = true,
                       state = 'practice', saved_by_name = excluded.saved_by_name, saved_at = now()""",
                  (me.school_id, provider, domain["d"], PRACTICE_TENANT if provider == "microsoft" else "", PRACTICE_CLIENT, secret, me.name))
        if not old or old["state"] != "practice":
            _forget(c, provider)
        events.audit(c, me, "account.saved", provider, practice=True)
        return next(a for a in shown(c, request, set()) if a.provider == provider)


# ---- UAvatar's own entry, once for all schools

class Client(BaseModel):
    provider: Name
    client_id: str
    has_secret: bool
    saved_by_name: str
    redirect: str


class ClientIn(BaseModel):
    client_id: str = Field(default="", max_length=200)
    secret: str = Field(default="", max_length=2000)  # empty: the one that is kept stays


def _factor(me: Person) -> None:
    if me.factors < 2 and not practice():
        raise Refused(403, "Sign in with your second factor first.", code="second_factor")


def _clients(c: psycopg.Connection, request: Request) -> list[Client]:
    rows = {r["provider"]: r for r in c.execute("select provider, client_id, secret <> '' as has_secret, saved_by_name from links.client").fetchall()}
    return [Client(**({"provider": p, "client_id": "", "has_secret": False, "saved_by_name": ""} | rows.get(p, {})), redirect=redirect(request, p)) for p in PROVIDERS]


@router.get("/clients")
def clients(request: Request, me: Person = need("platform_admin")) -> list[Client]:
    with db.platform() as c:
        return _clients(c, request)


@router.put("/clients/{name}")
def save_client(name: Name, new: ClientIn, request: Request, me: Person = need("platform_admin")) -> list[Client]:
    """The client ID and the secret that UAvatar got at Google or Microsoft. The secret is sealed and never comes out again. An empty client ID takes the entry away."""
    _factor(me)
    client, secret = new.client_id.strip(), new.secret.strip()
    client = client if name == "google" else client.lower()
    if client and not (GOOGLE_CLIENT if name == "google" else GUID).match(client):
        raise Refused(422, "This is not a client ID of this provider.", code="bad_client", field="client_id")
    with db.platform() as c:
        old = c.execute("select client_id, secret from links.client where provider = %s", (name,)).fetchone()
        if not client:
            c.execute("delete from links.client where provider = %s", (name,))
        else:
            if not secret and (not old or old["client_id"] != client):
                raise Refused(422, "Type the secret that belongs to this client ID.", code="secret_again", field="secret")
            kept = sealed.close(secret, f"client/{name}") if secret else old["secret"]
            c.execute("""insert into links.client (provider, client_id, secret, saved_by_name) values (%s, %s, %s, %s)
                         on conflict (provider) do update set client_id = excluded.client_id, secret = excluded.secret, saved_by_name = excluded.saved_by_name, saved_at = now()""", (name, client, kept, me.name))
        events.audit(c, me, "client.saved", name, on=bool(client), new_secret=bool(secret))
        return _clients(c, request)
