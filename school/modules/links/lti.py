"""A lesson or a quiz of ours opens from a course in Moodle, or in any other program that speaks LTI 1.3 (points 266 and 311).

The office writes our addresses into its Moodle, and the values that Moodle then shows into our page. From then on:

    Moodle -> /links/lti/<id>/login      "somebody wants to come": we send the browser back to Moodle with a question that counts once (OpenID Connect, third-party login)
    Moodle -> /links/lti/<id>/launch     a signed answer: who it is, from which course, and what he clicked. Everything in it is checked before anything else is done with it:
                                         state and browser, signature with the keys of this Moodle, sender, receiver, time, nonce, deployment, version
    us -> our page /links/arrive         module people signs the person in (arrive.py)
    us -> Moodle                         the mark of a quiz, after the teacher gave the marks out (Assignment and Grade Services), signed with a key of this school (marks.py)

A teacher who adds an activity in Moodle chooses the quiz or lesson in our page /links/choose (Deep Linking).

Who it is: the number that Moodle gives him, if it is the one of the school's lists; else his e-mail, only if the office says that its Moodle can be trusted with that; else he signs in here once
himself. Somebody of the office never comes in this way.
"""
from __future__ import annotations

import html
import logging
import re
import threading
import time
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from school import db, events, limits
from school.offers import ask
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

from . import arrive, jose, out, sealed, stand_moodle, where  # noqa: F401 - stand_moodle puts itself among the practice programs
from .files import bad
from .runs import SAYS

router = APIRouter()
log = logging.getLogger("school.links")
CLAIM = "https://purl.imsglobal.org/spec/lti/claim/"
DEEP = "https://purl.imsglobal.org/spec/lti-dl/claim/"
GRADES = "https://purl.imsglobal.org/spec/lti-ags/claim/endpoint"
SCORE = "https://purl.imsglobal.org/spec/lti-ags/scope/score"
TEACHER = re.compile(r"membership#(Instructor|ContentDeveloper)$")
LEARNER = re.compile(r"membership#Learner$")
THING = re.compile(r"(quiz|lesson):([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
MOST_FORM = 64_000
# Another website may send its form here, and nowhere else in the service: both calls check it themselves (school/app.py, _door).
if hasattr(limits, "FROM_OUTSIDE"):
    limits.FROM_OUTSIDE.append(re.compile(r"/links/lti/[0-9a-f-]{36}/(login|launch)"))


# ---- the programs of the school, for the office

class LtiIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    issuer: str = Field(default="", max_length=500)
    client_id: str = Field(default="", max_length=255)
    deployments: list[str] = Field(default_factory=list, max_length=20)
    auth_url: str = Field(default="", max_length=2000)
    token_url: str = Field(default="", max_length=2000)
    keys_url: str = Field(default="", max_length=2000)
    trust_email: bool = False
    is_on: bool = True

    @field_validator("name", "issuer", "client_id", "auth_url", "token_url", "keys_url")
    @classmethod
    def plain(cls, v: str) -> str:
        v = v.strip()
        if bad(v):
            raise ValueError("no control signs")
        return v

    @field_validator("deployments")
    @classmethod
    def each(cls, v: list[str]) -> list[str]:
        v = list(dict.fromkeys(x.strip() for x in v if x.strip()))
        if any(len(x) > 255 or bad(x) for x in v):
            raise ValueError("plain numbers")
        return v


class Ours(BaseModel):
    """What the office writes into its Moodle."""
    tool: str
    login: str
    launch: str
    keys: str


class LtiOut(BaseModel):
    id: UUID
    name: str
    issuer: str
    client_id: str
    deployments: list[str]
    auth_url: str
    token_url: str
    keys_url: str
    trust_email: bool
    is_on: bool
    practice: bool
    ready: bool  # all values are there
    asked: str  # a deployment that came with a right signature and is not in the list: the office only has to say yes to it
    used_at: datetime | None
    places: int  # so many quizzes and lessons stand in its courses
    ours: Ours


ROW = """select id, name, issuer, client_id, deployments, auth_url, token_url, keys_url, trust_email, is_on, practice, asked, used_at,
                (select count(*) from links.place p where p.lti_id = l.id) as places from links.lti l"""


def _ours(request: Request, id: object) -> Ours:
    at = where.service(request, f"/links/lti/{id}")
    return Ours(tool=f"{at}/launch", login=f"{at}/login", launch=f"{at}/launch", keys=f"{at}/keys")


def _shown(request: Request, row: dict) -> LtiOut:
    return LtiOut(**row, ready=all(row[k] for k in ("issuer", "client_id", "auth_url", "token_url", "keys_url")) and bool(row["deployments"]), ours=_ours(request, row["id"]))


def _one(c: psycopg.Connection, id: object) -> dict:
    row = c.execute(f"{ROW} where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "This program is not connected.", code="no_lti")
    return row


@router.get("/lti")
def all_lti(request: Request, me: Person = need("school_admin")) -> list[LtiOut]:
    with db.school(me) as c:
        return [_shown(request, r) for r in c.execute(f"{ROW} order by name, id").fetchall()]


def _own_key(c: psycopg.Connection, school_id: str) -> None:
    """The key with which this school signs. Made once; the private half is sealed before it is kept."""
    if c.execute("select 1 from links.own_key where ended_at is null").fetchone():
        return
    if not jose.possible():
        raise Refused(503, "This server cannot sign anything.", "Tell UAvatar.", code="not_ready")
    key = jose.make()
    c.execute("insert into links.own_key (school_id, kid, public, private) values (%s, %s, %s, %s)", (school_id, key.kid, Jsonb(key.public), sealed.close(key.private, f"own_key/{school_id}/{key.kid}")))


@router.post("/lti", status_code=201)
def new_lti(new: LtiIn, request: Request, me: Person = need("school_admin")) -> LtiOut:
    """First only its name: then our addresses are there to copy, and the values of the other program come after that."""
    with db.school(me) as c:
        if c.execute("select count(*) as n from links.lti").fetchone()["n"] >= 10:
            raise Refused(409, "Ten programs are connected already.", "Take one away first.", code="too_many_lti")
        _own_key(c, me.school_id)
        id = c.execute("insert into links.lti (school_id, name, saved_by_name) values (%s, %s, %s) returning id", (me.school_id, new.name, me.name)).fetchone()["id"]
        events.audit(c, me, "lti.added", str(id), name=new.name)
        return _save(c, me, id, new, request)


@router.post("/lti/practice", status_code=201)
def practise(request: Request, me: Person = need("school_admin")) -> LtiOut:
    """On a PC: connects the practice Moodle (stand_moodle.py), which has a page of its own."""
    if not practice():
        raise Refused(404, "There is no such call.", code="no_call")
    with db.school(me) as c:
        if row := c.execute("select id from links.lti where practice").fetchone():
            return _shown(request, _one(c, row["id"]))
        _own_key(c, me.school_id)
        id = c.execute("insert into links.lti (school_id, name, saved_by_name) values (%s, 'Practice Moodle', %s) returning id", (me.school_id, me.name)).fetchone()["id"]
        at = where.service(request, f"/links/practice/moodle/{id}")
        events.audit(c, me, "lti.added", str(id), practice=True)
        return _save(c, me, id, LtiIn(name="Practice Moodle", issuer=at, client_id="practice-client", deployments=["1"], auth_url=f"{at}/auth", token_url=f"{at}/token", keys_url=f"{at}/keys", trust_email=True), request)


@router.put("/lti/{id}")
def save_lti(id: UUID, new: LtiIn, request: Request, me: Person = need("school_admin")) -> LtiOut:
    with db.school(me) as c:
        _one(c, id)
        return _save(c, me, id, new, request)


def _save(c: psycopg.Connection, me: Person, id: object, new: LtiIn, request: Request) -> LtiOut:
    for field in ("auth_url", "token_url", "keys_url"):
        if value := getattr(new, field):
            try:
                out.tidy(value)
            except out.NoAnswer as no:
                raise Refused(422, SAYS[no.code], code=f"far_{no.code}", field=field) from None
    if new.issuer and not re.fullmatch(r"https?://[!-~]{3,}", new.issuer):
        raise Refused(422, "The platform ID is an address like https://moodle.example.org.", code="far_bad_address", field="issuer")
    own = any(out.here(urlsplit(x).hostname or "") for x in (new.auth_url, new.token_url, new.keys_url) if x)
    c.execute("""update links.lti set name = %s, issuer = %s, client_id = %s, deployments = %s, auth_url = %s, token_url = %s, keys_url = %s, trust_email = %s, is_on = %s, practice = %s,
                   asked = case when asked = any(%s) then '' else asked end, saved_by_name = %s, saved_at = now() where id = %s""",
              (new.name, new.issuer, new.client_id, new.deployments, new.auth_url, new.token_url, new.keys_url, new.trust_email, new.is_on, own, new.deployments, me.name, str(id)))
    events.audit(c, me, "lti.saved", str(id), name=new.name, trust_email=new.trust_email, is_on=new.is_on, practice=own)
    _keys.pop(str(id), None)
    return _shown(request, _one(c, id))


@router.delete("/lti/{id}", status_code=204)
def no_lti(id: UUID, me: Person = need("school_admin")) -> None:
    """Nobody comes in from there any more; who was known from there, its places and the marks that still wait go with it."""
    with db.school(me) as c:
        row = _one(c, id)
        c.execute("delete from links.lti where id = %s", (str(id),))
        events.audit(c, me, "lti.removed", str(id), name=row["name"])


@router.get("/lti/{id}/keys", openapi_extra=arrive.OPEN)
def public_keys(id: UUID) -> JSONResponse:
    """Open: the public half of our key, which is made for everybody. The other program checks with it that a mark really comes from us."""
    with db.door() as c:
        rows = c.execute("""select k.public from links.own_key k join links.lti l on l.school_id = k.school_id where l.id = %s and (k.ended_at is null or k.ended_at > now() - interval '30 days')""", (str(id),)).fetchall()
    return JSONResponse({"keys": [r["public"] for r in rows]}, headers={"Cache-Control": "max-age=600"})


# ---- somebody comes

def _platform(id: UUID) -> dict | None:
    with db.door() as c:
        row = c.execute("""select l.id::text, l.school_id::text, l.issuer, l.client_id, l.deployments, l.auth_url, l.token_url, l.keys_url, l.trust_email, l.practice from links.lti l
                           where l.id = %s and l.is_on""", (str(id),)).fetchone()
    return row if row and row["issuer"] and row["client_id"] and row["auth_url"] and row["keys_url"] and (practice() or not row["practice"]) and arrive.active({row["school_id"]}) else None


async def _fields(request: Request) -> dict[str, str]:
    """The fields of the question, from the address or from a form, each only once."""
    if request.method == "GET":
        return dict(request.query_params)
    if int(request.headers.get("content-length") or 0) > MOST_FORM:
        raise Refused(413, "This is more than we take here.", code="body_too_large")
    form = await request.form(max_files=0, max_fields=30)
    return {k: v for k, v in form.items() if isinstance(v, str)}


@router.get("/lti/{id}/login", openapi_extra=arrive.OPEN)
@router.post("/lti/{id}/login", openapi_extra=arrive.OPEN)
async def login(id: UUID, request: Request) -> Response:
    """Open: nobody is here yet. We only send the browser back to the address that the office wrote down, never to one that the question names."""
    said = await _fields(request)
    return await run_in_threadpool(_login, id, said, request)


def _login(id: UUID, said: dict[str, str], request: Request) -> Response:
    p = _platform(id)
    if not p or said.get("iss") != p["issuer"] or said.get("client_id", p["client_id"]) != p["client_id"] or not 0 < len(said.get("login_hint", "")) <= 2000 or len(said.get("lti_message_hint", "")) > 8000:
        return arrive.no(request, "lti_unknown")
    answer = RedirectResponse("about:blank", 302)
    token = arrive.begin(request, answer, "lti", p["school_id"], p["id"], cross=True)
    ask_for = {"scope": "openid", "response_type": "id_token", "response_mode": "form_post", "prompt": "none", "client_id": p["client_id"], "redirect_uri": _ours(request, p["id"]).launch, "state": token,
               "nonce": arrive.nonce_of(token), "login_hint": said["login_hint"]} | ({"lti_message_hint": said["lti_message_hint"]} if said.get("lti_message_hint") else {})
    answer.headers["location"] = p["auth_url"] + ("&" if "?" in p["auth_url"] else "?") + urlencode(ask_for)
    answer.headers["Referrer-Policy"] = "no-referrer"
    return answer


_keys: dict[str, tuple[str, float, list[dict]]] = {}
_lock = threading.Lock()


def keys_of(id: str, address: str, kid: str) -> list[dict]:
    """The public keys of the other program, kept for ten minutes. A key that we do not know is looked up at once, but not more than once in half a minute: nobody can make us ask again and again."""
    with _lock:
        kept = _keys.get(id)
    now = time.monotonic()
    if kept and kept[0] == address and now - kept[1] < 600 and (any(isinstance(k, dict) and k.get("kid") == kid for k in kept[2]) or now - kept[1] < 30):
        return kept[2]
    said = out.ask("GET", address, most=200_000, seconds=8).json()
    found = said.get("keys") if isinstance(said, dict) else None
    if not isinstance(found, list) or len(found) > 50:
        raise out.NoAnswer("strange")
    with _lock:
        _keys[id] = (address, now, found)
    return found


@router.get("/lti/{id}/launch", openapi_extra=arrive.OPEN)
@router.post("/lti/{id}/launch", openapi_extra=arrive.OPEN)
async def launch(id: UUID, request: Request) -> Response:
    """Open: who it is stands in the signed answer. Nothing in it is believed before everything was checked."""
    if request.method == "GET":  # somebody typed the address, or Moodle looks whether it is there
        return arrive.no(request, "lti_from_course")
    said = await _fields(request)
    return await run_in_threadpool(_launch, id, said, request)


def _launch(id: UUID, said: dict[str, str], request: Request) -> Response:
    begun = arrive.take(request, said.get("state", ""), "lti", cross=True)
    p = _platform(id)
    if not begun or not p or begun.about != p["id"]:
        return arrive.no(request, "lti_again")
    if "id_token" not in said:  # the other program says no: he is not signed in there, or may not see this course
        return arrive.no(request, "lti_said_no")
    try:
        kid = jose.head(said["id_token"]).get("kid", "")
        claims = jose.read(said["id_token"], keys_of(p["id"], p["keys_url"], kid), issuer=p["issuer"], audience=p["client_id"], nonce=arrive.nonce_of(said["state"]))
    except jose.Wrong as no:
        return _not_taken(request, p, no.code)
    except (out.NoAnswer, jose.NoOpenSSL) as no:
        log.warning("the keys of a program could not be read: %s", no)
        return arrive.no(request, "lti_no_keys")
    what, deployment = claims.get(CLAIM + "message_type"), claims.get(CLAIM + "deployment_id")
    if claims.get(CLAIM + "version") != "1.3.0" or what not in ("LtiResourceLinkRequest", "LtiDeepLinkingRequest"):
        return _not_taken(request, p, "message")
    if not isinstance(deployment, str) or deployment not in p["deployments"]:
        if isinstance(deployment, str) and 0 < len(deployment) <= 255 and not bad(deployment):
            with db.school_by_id(p["school_id"]) as c:
                c.execute("update links.lti set asked = %s where id = %s", (deployment, p["id"]))
        return _not_taken(request, p, "deployment")
    with db.school_by_id(p["school_id"]) as c:
        c.execute("update links.lti set used_at = now() where id = %s", (p["id"],))
        person = _who(c, p, claims)
        to = _where_to(c, p, claims) if what == "LtiResourceLinkRequest" and person != "office" else ""
    if person == "office":
        return arrive.no(request, "lti_office")
    if what == "LtiDeepLinkingRequest":
        return _choosing(request, p, claims, deployment, person)
    name = claims.get("name") if isinstance(claims.get("name"), str) and not bad(claims["name"]) else ""
    return arrive.found(request, p["school_id"], "lti", person, to, subject=claims["sub"], name=name, lti_id=p["id"])


def _not_taken(request: Request, p: dict, why: str) -> Response:
    """The person reads only that it did not work; the office finds the reason in its log, without a word out of the token."""
    with db.school_by_id(p["school_id"]) as c:
        events.audit(c, Person(p["id"], "", "LTI", frozenset({"program"}), p["school_id"]), "lti.refused", p["id"], why=why)
    return arrive.no(request, "lti_deployment" if why == "deployment" else "lti_wrong")


def _who(c: psycopg.Connection, p: dict, claims: dict) -> str:
    """The id of the person here; "" nobody whom we know for certain; "office": he has the rights of the office, which no other program may open."""
    subject = claims["sub"]
    roles = claims.get(CLAIM + "roles")
    roles = [r for r in roles if isinstance(r, str)] if isinstance(roles, list) else []
    found, how = arrive.known(c, "lti", p["id"], subject), ""
    if not found:
        lis = claims.get(CLAIM + "lis")
        sid = lis.get("person_sourcedid") if isinstance(lis, dict) else None
        if isinstance(sid, str) and sid:
            row = c.execute("select p.id::text as id from links.outside o join core.person p on p.id = o.person_id where o.sourced_id = %s and p.left_on is null", (sid,)).fetchone()
            found, how = (row["id"], "list") if row else ("", "")
    if not found and p["trust_email"] and isinstance(claims.get("email"), str):
        row = arrive.by_mail(c, claims["email"])
        found, how = (row["id"], "email") if row else ("", "")
    if not found:
        return ""
    has = {r["role"] for r in c.execute("select role from core.role where person_id = %s", (found,)).fetchall()}
    if "school_admin" in has:
        return "office"
    # a student here stays a student, whatever he is called there; and a teacher here whom Moodle calls a student is asked to sign in himself
    if "student" not in has and "teacher" not in has or "teacher" in has and how and not any(TEACHER.search(r) for r in roles):
        return ""
    if how:
        arrive.remember(c, p["school_id"], "lti", p["id"], subject, found, how)
        events.audit(c, Person(p["id"], "", "LTI", frozenset({"program"}), p["school_id"]), "known.added", found, by=how, program="lti")
    return found


def thing(c: psycopg.Connection, said: object) -> dict | None:
    """"quiz:<id>" or "lesson:<id>" of this very school -> {"what", "id", "title", "class", "out_of"}"""
    m = THING.fullmatch(said) if isinstance(said, str) else None
    if not m:
        return None
    if m[1] == "lesson":
        row = c.execute("select title from core.lesson where id = %s and state = 'approved'", (m[2],)).fetchone()
    else:
        row = ask("learning.quiz_named", c, m[2], stand_in=None)
    return {"what": m[1], "id": m[2], "title": row["title"], "class": row.get("class", ""), "out_of": row.get("out_of", 0)} if row else None


def same_program(p: dict, address: object) -> bool:
    """Marks and answers go only to the server of this Moodle, whatever the signed answer names."""
    try:
        return isinstance(address, str) and out.origin(out.tidy(address)) in {out.origin(p[k]) for k in ("auth_url", "token_url") if p[k]}
    except out.NoAnswer:
        return False


def _where_to(c: psycopg.Connection, p: dict, claims: dict) -> str:
    """The page for what he clicked; the place in the course is kept, so that the marks find their way back."""
    link, custom, grades = claims.get(CLAIM + "resource_link"), claims.get(CLAIM + "custom"), claims.get(GRADES)
    rid = link.get("id") if isinstance(link, dict) else None
    found = None
    if isinstance(rid, str) and 0 < len(rid) <= 255 and not bad(rid):
        found = c.execute("select id::text, what, thing_id::text as thing, marks_to from links.place where lti_id = %s and outside_id = %s", (p["id"], rid)).fetchone()
        t = thing(c, custom.get("uavatar") if isinstance(custom, dict) else None)
        to = grades.get("lineitem") if isinstance(grades, dict) and isinstance(grades.get("scope"), list) and SCORE in grades["scope"] else None
        to = to if same_program(p, to) else ""
        if t and (not found or (found["what"], found["thing"]) != (t["what"], t["id"])):
            c.execute("""insert into links.place (school_id, lti_id, outside_id, what, thing_id, title, marks_to) values (%s, %s, %s, %s, %s, %s, %s)
                         on conflict (school_id, lti_id, course_id, outside_id) do update set what = excluded.what, thing_id = excluded.thing_id, title = excluded.title, marks_to = excluded.marks_to""",
                      (p["school_id"], p["id"], rid, t["what"], t["id"], t["title"], to))
            found = {"what": t["what"], "thing": t["id"]}
        elif found and to and to != found["marks_to"]:
            c.execute("update links.place set marks_to = %s where id = %s", (to, found["id"]))
    return f"/links/open/{found['what']}/{found['thing']}" if found else "/"


# ---- the teacher chooses what the activity opens (Deep Linking)

def _choosing(request: Request, p: dict, claims: dict, deployment: str, person: str) -> Response:
    asked = claims.get(DEEP + "deep_linking_settings")
    back, data = (asked.get("deep_link_return_url"), asked.get("data")) if isinstance(asked, dict) else (None, None)
    takes = asked.get("accept_types") if isinstance(asked, dict) else None
    if not same_program(p, back) or not isinstance(takes, list) or "ltiResourceLink" not in takes or data is not None and (not isinstance(data, str) or len(data) > 8000):
        return arrive.no(request, "lti_wrong")
    token = arrive.begin(None, None, "choose", p["school_id"], p["id"], {"back": back, "data": data, "deployment": deployment})
    return arrive.found(request, p["school_id"], "lti", person, f"/links/choose/{token}", subject=claims["sub"], name=claims.get("name") if isinstance(claims.get("name"), str) else "", lti_id=p["id"])


class Chosen(BaseModel):
    token: str = Field(max_length=100)
    what: Literal["quiz", "lesson"]
    id: UUID


class Back(BaseModel):
    go: str  # the address where the browser goes on


@router.post("/lti/choose")
def choose(chosen: Chosen, request: Request, me: Person = need("teacher")) -> Back:
    begun = arrive.take(request, chosen.token, "choose", bound=False)
    if not begun or begun.school_id != me.school_id:
        raise Refused(409, "This took too long, or it was chosen already.", "Add the activity in your course once more.", code="choose_again")
    with db.school(me) as c:
        p = c.execute("select id::text, school_id::text, issuer, client_id, name from links.lti where id = %s and is_on", (begun.about,)).fetchone()
        t = thing(c, f"{chosen.what}:{chosen.id}")
        if not p or not t:
            raise Refused(404, "This is not there any more.", "Choose another one.", code="no_thing")
        item = {"type": "ltiResourceLink", "title": t["title"], "url": _ours(request, p["id"]).launch, "custom": {"uavatar": f"{t['what']}:{t['id']}"}, "window": {"targetName": "_blank"}}
        if chosen.what == "quiz":
            item["lineItem"] = {"scoreMaximum": t["out_of"] or 1, "label": t["title"], "resourceId": t["id"]}
        now = int(time.time())
        claims = {"iss": p["client_id"], "aud": [p["issuer"]], "iat": now, "exp": now + 300, "nonce": uuid4().hex, CLAIM + "deployment_id": begun.data["deployment"], CLAIM + "message_type": "LtiDeepLinkingResponse",
                  CLAIM + "version": "1.3.0", DEEP + "content_items": [item]} | ({DEEP + "data": begun.data["data"]} if begun.data["data"] is not None else {})
        token = signed(c, me.school_id, claims)
        events.audit(c, me, "lti.chosen", p["id"], title=t["title"])
    return Back(go=where.service(request, f"/links/lti/back/{arrive.begin(None, None, 'back', me.school_id, p['id'], {'to': begun.data['back'], 'jwt': token})}"))


SEND = "document.forms[0].submit()"
SEND_HASH = "'sha256-" + __import__("base64").b64encode(__import__("hashlib").sha256(SEND.encode()).digest()).decode() + "'"


@router.get("/lti/back/{token}", openapi_extra=arrive.OPEN)
def back(token: str, request: Request) -> HTMLResponse:
    """Open: a page with one form that carries the choice back to Moodle, as the standard wants it. The token in the address counts once."""
    begun = arrive.take(request, token, "back", bound=False)
    if not begun:
        raise Refused(404, "This was sent already.", code="choose_again")
    to, jwt = html.escape(begun.data["to"], quote=True), html.escape(begun.data["jwt"], quote=True)
    page = f'<!doctype html><meta charset="utf-8"><title>UAvatar</title><form method="post" action="{to}"><input type="hidden" name="JWT" value="{jwt}"><button>OK</button></form><script>{SEND}</script>'
    return HTMLResponse(page, headers={"Content-Security-Policy": f"default-src 'none'; script-src {SEND_HASH}; form-action {out.origin(begun.data['to'])}; base-uri 'none'; frame-ancestors 'none'", "Referrer-Policy": "no-referrer"})


# ---- our signature, and marks (marks.py calls these)

def signed(c: psycopg.Connection, school_id: str, claims: dict) -> str:
    key = c.execute("select kid, private from links.own_key where ended_at is null order by made_at desc limit 1").fetchone()
    if not key:
        raise Refused(409, "This school has no key of its own yet.", "Save the program once more.", code="no_own_key")
    return jose.sign(claims, sealed.open_(key["private"], f"own_key/{school_id}/{key['kid']}"), key["kid"])


def pass_for(c: psycopg.Connection, p: dict, scope: str = SCORE) -> str:
    """A token for the mark book of this Moodle: we prove who we are with our signature, no secret goes over the line."""
    now = int(time.time())
    proof = signed(c, p["school_id"], {"iss": p["client_id"], "sub": p["client_id"], "aud": p["token_url"], "iat": now, "exp": now + 300, "jti": uuid4().hex})
    said = out.ask("POST", p["token_url"], form={"grant_type": "client_credentials", "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": proof, "scope": scope}, most=100_000).json()
    token = said.get("access_token") if isinstance(said, dict) else None
    if not isinstance(token, str) or not token:
        raise out.NoAnswer("not_let_in")
    return token


def send_mark(p: dict, token: str, place: str, subject: str, points: float, out_of: float) -> None:
    if not same_program(p, place):
        raise out.NoAnswer("bad_address")
    head, mark, query = place.partition("?")
    out.ask("POST", f"{head}/scores{mark}{query}", token=token, kind="application/vnd.ims.lis.v1.score+json",
            body={"userId": subject, "scoreGiven": points, "scoreMaximum": out_of, "activityProgress": "Completed", "gradingProgress": "FullyGraded", "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds")})


__all__ = ["router"]
