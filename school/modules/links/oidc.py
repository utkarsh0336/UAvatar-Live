"""Sign in with Google or Microsoft, for the people of a school who are in its list already (point 271). One client, two settings: OpenID Connect, authorization code with PKCE.

- It is off until the office of a school switches it on and there is an entry at Google or Microsoft: UAvatar's own, once for all schools (links.client), or one of the school.
- What comes back is believed only after the whole check of a signed answer (jose.read), and only from the school's own domain: Google says it in `hd`, Microsoft by the tenant.
- Nobody is ever made by it. Who is not in the list, has left, or stands in no school of this domain, does not get in. The second step and the rules of the office stay: module people signs in.
- The same way is used once more when a teacher lets UAvatar work in his Google Classroom or his Teams (rooms.py): then a refresh token comes with it, and it is sealed.
"""
from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal
from urllib.parse import urlencode

import psycopg
from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from school import db, events
from school.people import Person
from school.problems import Refused
from school.settings import port, practice

from . import arrive, jose, lti, out, sealed
from .accounts import GUID, PROVIDERS, Name, redirect

router = APIRouter()
log = logging.getLogger("school.links")


def practice_at(provider: str) -> str:
    return f"http://127.0.0.1:{port()}/links/practice/{provider}"


@dataclass(frozen=True)
class Provider:
    name: str
    issuer: str
    auth: str
    token: str
    keys: str
    api: str


def provider(name: str, tenant: str, is_practice: bool) -> Provider:
    if is_practice:
        at = practice_at(name)
        return Provider(name, at, f"{at}/auth", f"{at}/token", f"{at}/keys", f"{at}/api")
    if name == "google":
        return Provider(name, "https://accounts.google.com", "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token", "https://www.googleapis.com/oauth2/v3/certs", "https://classroom.googleapis.com/v1")
    at = f"https://login.microsoftonline.com/{tenant}"
    return Provider(name, f"{at}/v2.0", f"{at}/oauth2/v2.0/authorize", f"{at}/oauth2/v2.0/token", f"{at}/discovery/v2.0/keys", "https://graph.microsoft.com/v1.0")


@dataclass(frozen=True)
class Setting:
    """What a school needs to ask Google or Microsoft: its own settings, with UAvatar's entry where it has none of its own."""
    school_id: str
    at: Provider
    domain: str
    tenant: str
    client_id: str
    secret: str  # sealed
    about: str  # for what the secret was sealed
    practice: bool

    def opened(self) -> str:
        return sealed.open_(self.secret, self.about)


def settings(c: psycopg.Connection, name: str, what: Literal["sign_in", "classes"], school_id: str = "", domain: str = "") -> list[Setting]:
    """Of the door: every school that has switched this on and has all that is needed, or only this one, or only those of this domain."""
    ours = c.execute("select client_id, secret from links.client where provider = %s", (name,)).fetchone() or {"client_id": "", "secret": ""}
    rows = c.execute(f"""select a.school_id::text, a.domain, a.tenant, a.client_id, a.secret, a.state from links.account a
                         where a.provider = %s and a.{'sign_in' if what == 'sign_in' else 'classes'} and a.domain <> '' and (%s = '' or a.school_id::text = %s) and (%s = '' or a.domain = %s) order by a.school_id""",
                     (name, school_id, school_id, domain, domain)).fetchall()
    running, found = arrive.active({r["school_id"] for r in rows}), []
    for r in rows:
        own, is_practice = bool(r["client_id"] and r["secret"]), r["state"] == "practice"
        if r["school_id"] not in running or is_practice and not practice() or name == "microsoft" and not r["tenant"] or not own and not (ours["client_id"] and ours["secret"]):
            continue
        found.append(Setting(r["school_id"], provider(name, r["tenant"], is_practice), r["domain"], r["tenant"], r["client_id"] if own else ours["client_id"], r["secret"] if own else ours["secret"],
                             f"account/{r['school_id']}/{name}" if own else f"client/{name}", is_practice))
    return found


# ---- the button on the sign-in page

class Way(BaseModel):
    provider: Name
    ask: bool  # more than one school: the page asks for the e-mail first, to find the right one
    practice: bool


@router.get("/signin/ways", openapi_extra=arrive.OPEN)
def signin_ways() -> list[Way]:
    """Open: which buttons the sign-in page shows. None, until a school has switched one on; it does not say which school."""
    with db.door() as c:
        found = {p: settings(c, p, "sign_in") for p in PROVIDERS}
    return [Way(provider=p, ask=len(s) > 1, practice=all(x.practice for x in s)) for p, s in found.items() if s]


class Begin(BaseModel):
    provider: Name
    email: str = Field(default="", max_length=254)


class Go(BaseModel):
    go: str


def go(request: Request, answer: Response, s: Setting, kind: str, data: dict, scope: str, hint: str = "", **more: str) -> Go:
    verifier = secrets.token_urlsafe(48)
    token = arrive.begin(request, answer, kind, s.school_id, None, data, verifier)
    fields = {"client_id": s.client_id, "redirect_uri": redirect(request, s.at.name), "response_type": "code", "scope": scope, "state": token, "nonce": arrive.nonce_of(token),
              "code_challenge": jose.packed(sha256(verifier.encode()).digest()), "code_challenge_method": "S256"} | ({"hd": s.domain} if s.at.name == "google" else {}) | ({"login_hint": hint} if hint else {}) | more
    return Go(go=f"{s.at.auth}?{urlencode(fields)}")


@router.post("/signin/start", openapi_extra=arrive.OPEN)
def signin_start(typed: Begin, request: Request, answer: Response) -> Go:
    """Open: nobody is here yet. It says the same whether the e-mail is known or not."""
    email = typed.email.strip().lower()
    domain = email.rpartition("@")[2]
    with db.door() as c:
        found = settings(c, typed.provider, "sign_in", domain=domain)
        if len(found) > 1 and not domain:
            raise Refused(422, "Type your school e-mail first.", code="email_first", field="email")
        here = {str(r["school_id"]) for r in c.execute("select school_id from core.person where lower(email) = %s and left_on is null", (email,)).fetchall()} if len(found) > 1 else set()
    if not found:
        raise Refused(404, "No school signs in this way with this e-mail.", "Use your name and password.", code="no_such_way")
    first = next((s for s in found if s.school_id in here), found[0])
    schools = [s.school_id for s in found if (s.client_id, s.at, s.domain) == (first.client_id, first.at, first.domain)]  # several schools of one town can share a domain
    return go(request, answer, first, "signin", {"schools": schools}, "openid email profile", email if domain else "", prompt="select_account")


def exchange(s: Setting, request: Request, code: str, verifier: str) -> dict:
    """The code for the tokens, over our own line: with the secret of the entry and the other half of PKCE."""
    said = out.ask("POST", s.at.token, form={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect(request, s.at.name), "client_id": s.client_id, "client_secret": s.opened(), "code_verifier": verifier}, most=200_000).json()
    if not isinstance(said, dict) or not isinstance(said.get("id_token"), str):
        raise out.NoAnswer("strange")
    return said


def checked(s: Setting, token: str, nonce: str) -> tuple[str, str]:
    """-> (the number of this person there, his e-mail). Only somebody of the school's own domain."""
    kid = jose.head(token).get("kid", "")
    claims = jose.read(token, lti.keys_of(f"{s.at.name}/{s.tenant}", s.at.keys, kid), issuer=s.at.issuer, audience=s.client_id, nonce=nonce)
    if s.at.name == "google":
        email = claims.get("email")
        if claims.get("hd") != s.domain or claims.get("email_verified") is not True:
            raise jose.Wrong("domain")
    else:
        if claims.get("tid") != s.tenant:
            raise jose.Wrong("domain")
        if not isinstance(claims.get("oid"), str) or not GUID.match(claims["oid"]):  # his number in the whole school, the one that Teams uses too; `sub` is another one for each program
            raise jose.Wrong("person")
        email = next((e for k in ("preferred_username", "email") if isinstance(e := claims.get(k), str) and e.lower().endswith(f"@{s.domain}")), None)
    if not isinstance(email, str) or not email.lower().endswith(f"@{s.domain}") or not email.isprintable() or len(email) > 254:
        raise jose.Wrong("domain")
    return claims["sub"] if s.at.name == "google" else claims["oid"], email.lower()


@router.get("/accounts/{name}/back", openapi_extra=arrive.OPEN)
def came_back(name: Name, request: Request, state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    """Open: the browser comes back from Google or Microsoft. It counts only with a step that began in this very browser."""
    begun = arrive.take(request, state, "signin") or arrive.take(request, state, "grant")
    if not begun:
        return arrive.no(request, "signin_again")
    granting = "person" in begun.data
    with db.door() as c:
        found = settings(c, name, "classes" if granting else "sign_in", school_id=begun.school_id)
    if not found:
        return arrive.no(request, "signin_again")
    s = found[0]
    if error or not 0 < len(code) <= 4000:
        return arrive.to_page(request, "/links/rooms?no=said_no") if granting else arrive.no(request, "signin_said_no")
    try:
        said = exchange(s, request, code, begun.verifier)
        subject, email = checked(s, said["id_token"], arrive.nonce_of(state))
    except jose.Wrong as no:
        _noted(s, no.code)
        return arrive.no(request, "signin_domain" if no.code == "domain" else "signin_wrong")
    except (out.NoAnswer, jose.NoOpenSSL, sealed.Locked) as no:
        log.warning("%s: the sign-in could not be finished: %s", name, type(no).__name__)
        return arrive.no(request, "signin_no_line")
    if granting:
        from . import rooms

        return arrive.to_page(request, "/links/rooms" if rooms.keep(s, begun.data["person"], said, email) else "/links/rooms?no=no_permit")
    who = [(sid, *_who(sid, name, subject, email)) for sid in begun.data["schools"]]
    here = [(sid, person, how) for sid, person, how in who if person]
    if len(here) != 1 or here[0][2] == "other":
        _noted(s, "not_in_list" if not here else "two_schools" if len(here) > 1 else "other_account")
        return arrive.no(request, "signin_not_in_list" if not here else "signin_two_schools" if len(here) > 1 else "signin_other_account")
    sid, person, how = here[0]
    if how:
        with db.school_by_id(sid) as c:
            arrive.remember(c, sid, name, "", subject, person, how)
            events.audit(c, _program(name, sid), "known.added", person, by=how, program=name)
    return arrive.found(request, sid, name, person, "/", subject=subject)


def _program(name: str, school_id: str) -> Person:
    return Person("00000000-0000-0000-0000-000000000000", "", name.capitalize(), frozenset({"program"}), school_id)


def _noted(s: Setting, why: str) -> None:
    with db.school_by_id(s.school_id) as c:
        events.audit(c, _program(s.at.name, s.school_id), "account.refused", s.at.name, why=why)


def _who(school_id: str, name: str, subject: str, email: str) -> tuple[str, str]:
    """-> (the person of this school, how we know it now). By the number there, once we have seen it; the first time by the e-mail, which the provider vouches for and the school gave.
    An e-mail that the school has given to a new account since is not the same person without a word of the office: "other"."""
    with db.school_by_id(school_id) as c:
        if person := arrive.known(c, name, "", subject):
            return person, ""
        row = arrive.by_mail(c, email)
        if not row:
            return "", ""
        other = c.execute("select 1 from links.known where program = %s and person_id = %s", (name, row["id"])).fetchone()
        return row["id"], "other" if other else "email"
