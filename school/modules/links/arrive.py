"""Somebody comes from another program: from a course in Moodle (lti.py), or after "Sign in with Google" (oidc.py). What both have in common:

- A step that was begun there and ends here counts once, for some minutes, and only in the browser in which it began (links.step, and a cookie that no script can read).
- Who was found is not signed in by this module. The sign-in belongs to module people: people.come_in does it, with the second step and the rules of the office as after a password.
  Our page /links/arrive asks for it from our own address, so that the cookie of the sign-in is never set by an answer to another website.
- Whoever is not in the list of the school does not get in, and nobody is ever made by it. If Moodle sends somebody whom we cannot tell for certain, he signs in here once himself
  and says "this is me"; from then on he is known.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from school import db, events
from school.offers import ask
from school.people import Person, need
from school.problems import Refused
from school.settings import port, practice

from . import where

router = APIRouter()
OPEN = {"x-open": True}  # these calls are how somebody gets in: they cannot ask who it is first
LASTS = {"lti": timedelta(minutes=10), "signin": timedelta(minutes=10), "grant": timedelta(minutes=10), "arrive": timedelta(minutes=10), "choose": timedelta(minutes=30), "back": timedelta(minutes=5)}
MOST = 3000  # steps that wait at once for one school: nobody fills the table by calling again and again
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def active(school_ids: set[str]) -> set[str]:
    """Those of them whose school is running. The door may not read the schools, so this is asked with the connection that sees schools and no person."""
    with db.platform() as c:
        return {str(r["id"]) for r in c.execute("select id from core.school where state = 'active' and id = any(%s::uuid[])", (sorted(school_ids),)).fetchall()} if school_ids else set()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def nonce_of(token: str) -> str:
    """What comes back inside the signed answer. It follows from the token of the step, so it is as good once as the step."""
    return digest(f"nonce|{token}")


@dataclass(frozen=True)
class Begun:
    school_id: str
    about: str
    data: dict
    verifier: str


def _cookie(what: str) -> str:
    return f"uav-{what}-{port()}" if practice() else f"__Host-uav-{what}"


def _browser(request: Request, answer: Response, cross: bool) -> str:
    """A number of this browser for half an hour. cross: it has to come back with a form that another website sends (LTI), which a browser allows only to SameSite=None."""
    name = _cookie("x" if cross else "l")
    own = request.cookies.get(name, "")
    own = own if _TOKEN.fullmatch(own) else secrets.token_urlsafe(32)
    answer.set_cookie(name, own, max_age=1800, path="/", httponly=True, secure=not practice(), samesite="none" if cross and not practice() else "lax")
    return own


def begin(request: Request | None, answer: Response | None, kind: str, school_id: str, about: str | None = None, data: dict | None = None, verifier: str = "", cross: bool = False) -> str:
    """-> the token of the step. Without an answer it is not bound to a browser: then the token itself stays in the browser (arrive, choose, back)."""
    token = secrets.token_urlsafe(32)
    browser = digest(_browser(request, answer, cross)) if answer is not None and request is not None else ""
    with db.door() as c:
        c.execute("delete from links.step where ends < now()")
        if c.execute("select count(*) as n from links.step where school_id = %s", (school_id,)).fetchone()["n"] >= MOST:
            raise Refused(429, "Too many people are coming in at once.", "Try again in a few minutes.", code="links_busy", wait=60)
        c.execute("insert into links.step (school_id, token, kind, about, browser, nonce, verifier, data, ends) values (%s, %s, %s, %s, %s, %s, %s, %s, now() + %s)",
                  (school_id, digest(token), kind, about, browser, digest(nonce_of(token)), verifier, Jsonb(data or {}), LASTS[kind]))
    return token


def take(request: Request, token: str, kind: str, cross: bool = False, bound: bool = True, keep: bool = False) -> Begun | None:
    """The step, and then it is gone. None: never begun, over, used already, of another kind, or begun in another browser."""
    if not _TOKEN.fullmatch(token or ""):
        return None
    own = request.cookies.get(_cookie("x" if cross else "l"), "")
    what = "school_id, about, data, verifier, browser"
    with db.door() as c:
        row = c.execute(f"select {what} from links.step where token = %(t)s and kind = %(k)s and ends > now()" if keep else
                        f"delete from links.step where token = %(t)s and kind = %(k)s and ends > now() returning {what}", {"t": digest(token), "k": kind}).fetchone()
    if row and bound and not (own and secrets.compare_digest(row["browser"], digest(own))):
        return None  # gone all the same: a token that somebody else has seen is worth nothing any more
    return Begun(str(row["school_id"]), str(row["about"] or ""), row["data"], row["verifier"]) if row else None


def to_page(request: Request, path: str) -> RedirectResponse:
    answer = RedirectResponse(where.pages(request, path), 303)
    answer.headers["Referrer-Policy"] = "no-referrer"  # the address that somebody comes from has a code in it
    return answer


def no(request: Request, code: str) -> RedirectResponse:
    return to_page(request, f"/links/arrive?no={code}")


def found(request: Request, school_id: str, program: str, person_id: str, to: str, *, subject: str, name: str = "", lti_id: str = "") -> RedirectResponse:
    """Who it is, or "" when the other program says somebody whom we do not know for certain. Goes on with our own page."""
    token = begin(None, None, "arrive", school_id, lti_id or None, {"program": program, "person": person_id, "to": to, "subject": subject, "name": name[:120]})
    answer = to_page(request, "/links/arrive")
    answer.set_cookie(_cookie("a"), token, max_age=600, path="/", httponly=True, secure=not practice(), samesite="lax")
    return answer


# ---- our page /links/arrive

class Arrived(BaseModel):
    state: str  # in: signed in, or the second step is next; who: known there, not here
    to: str = ""
    step: dict | None = None  # what module people says: {"next": "done" | "factor" | "enrol", ...}
    stand_in: str = ""  # practice only
    name: str = ""
    program: str = ""


def _stand_in(c, person_id: str) -> str:
    """On a PC without the sign-in of module people: the practice person, as on the sign-in page."""
    row = c.execute("select email from core.person where id = %s and left_on is null", (person_id,)).fetchone()
    return row["email"].removesuffix(".example") if practice() and row and (row["email"] or "").endswith(".example") else ""


def _waiting() -> Refused:
    return Refused(401, "This took too long, or it was opened twice.", "Open it once more from your course, or sign in here.", code="arrive_again")


@router.post("/arrive", openapi_extra=OPEN)
def arrive(request: Request, answer: Response) -> Arrived:
    token = request.cookies.get(_cookie("a"), "")
    seen = take(request, token, "arrive", bound=False, keep=True)
    if not seen:
        raise _waiting()
    d = seen.data
    if not d["person"]:
        return Arrived(state="who", name=d["name"], program=d["program"], to=d["to"])
    if not take(request, token, "arrive", bound=False):
        raise _waiting()
    answer.delete_cookie(_cookie("a"), path="/", httponly=True, secure=not practice(), samesite="lax")
    # LTI: somebody of the staff who has no second step yet sets it up in his own sign-in, not in one that another program began
    step = ask("people.come_in", d["person"], seen.school_id, request, answer, by=d["program"], enrol=d["program"] != "lti", stand_in=None)
    if step is not None:
        return Arrived(state="in", to=d["to"], step=step)
    with db.school_by_id(seen.school_id) as c:
        if name := _stand_in(c, d["person"]):
            return Arrived(state="in", to=d["to"], step={"next": "done"}, stand_in=name)
    raise Refused(503, "Coming in from another program is not ready on this server.", "Sign in here as always.", code="not_ready")


@router.post("/arrive/me")
def this_is_me(request: Request, answer: Response, me: Person = need("student", "teacher")) -> Arrived:
    """Signed in here by himself, and says that the person of the other program is him."""
    seen = take(request, request.cookies.get(_cookie("a"), ""), "arrive", bound=False)
    answer.delete_cookie(_cookie("a"), path="/", httponly=True, secure=not practice(), samesite="lax")
    if not seen or seen.data["person"]:
        raise _waiting()
    if seen.school_id != me.school_id:
        raise Refused(403, "This course belongs to another school.", code="other_school")
    d = seen.data
    with db.school(me) as c:
        remember(c, me.school_id, d["program"], seen.about, d["subject"], me.id, "self")
        events.audit(c, me, "known.added", me.id, by="self", program=d["program"])
    return Arrived(state="in", to=d["to"])


# ---- who is who

def remember(c, school_id: str, program: str, lti_id: str, subject: str, person_id: str, how: str) -> None:
    c.execute("""insert into links.known (school_id, program, lti_id, subject, person_id, how) values (%s, %s, %s, %s, %s, %s)
                 on conflict (school_id, program, lti_id, subject) do nothing""", (school_id, program, lti_id or None, subject, person_id, how))


def known(c, program: str, lti_id: str, subject: str) -> str:
    row = c.execute("""select k.person_id::text as id from links.known k join core.person p on p.id = k.person_id
                       where k.program = %s and k.lti_id is not distinct from %s::uuid and k.subject = %s and p.left_on is null""", (program, lti_id or None, subject)).fetchone()
    return row["id"] if row else ""


def by_mail(c, email: str) -> dict | None:
    return c.execute("""select p.id::text as id, array_agg(r.role) as roles from core.person p join core.role r on r.person_id = p.id
                        where lower(p.email) = lower(%s) and p.left_on is null group by p.id""", (email,)).fetchone() if email else None


class KnownPerson(BaseModel):
    id: UUID
    name: str
    program: str
    how: str


@router.get("/known")
def known_people(me: Person = need("school_admin")) -> list[KnownPerson]:
    """Who is known from another program, so that the office can take it back."""
    with db.school(me) as c:
        return c.execute("""select k.id, btrim(p.given_name || ' ' || p.family_name) as name, k.program, k.how from links.known k join core.person p on p.id = k.person_id
                            where p.left_on is null order by k.at desc limit 500""").fetchall()


@router.delete("/known/{id}", status_code=204)
def forget_known(id: UUID, me: Person = need("school_admin")) -> None:
    with db.school(me) as c:
        if row := c.execute("delete from links.known where id = %s returning person_id::text, program", (id,)).fetchone():
            events.audit(c, me, "known.removed", row["person_id"], program=row["program"])
