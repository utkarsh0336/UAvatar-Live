"""Sign-in (module 3, task 3.2, PDF 2 and 9.1): staff and UAvatar's own admin with e-mail, password and a second factor; students with their U Avatar ID and a password
that they choose with the card of their school; parents with an invitation. Its way to find out who asks stands in people.WAYS, after the practice stand-in.

The steps of a sign-in, each a call:
    POST /people/sign-in   e-mail or ID and password. Students and parents are in; staff go on with a code of the phone app, or first set it up ("enrol").
    POST /people/factor    the code of the phone app, or one of the ten spare codes
    POST /people/enrol     the first code of a phone app that was just set up: then ten spare codes, shown once
    POST /people/start     the first time, or after a new card: the start code from the office and a new password
A session is 32 random bytes in a cookie (HttpOnly, SameSite=Strict, and on a server Secure with the name __Host-...); only its hash is kept.
Wrong tries are slowed down for the person and for the address, and a wrong name and a wrong password get the same answer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID

import psycopg
from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from school import db, events, ids, people
from school.offers import ask
from school.people import Person, need, signed_in
from school.problems import Refused
from school.settings import port, practice

from . import agreed, guard

router = APIRouter()
router.include_router(agreed.router)
EVERYONE = ("student", "teacher", "school_admin", "guardian", "platform_admin")
FACTOR_ROLES = frozenset({"teacher", "school_admin", "platform_admin"})  # PDF 9.1: whoever works for a school or for UAvatar signs in with a second factor
LIFE = {"in": timedelta(hours=12), "factor": timedelta(minutes=5), "enrol": timedelta(minutes=15)}
IDLE = timedelta(hours=2)  # a session that was not used for so long ends; what a page asks by the clock is no use (people.BY_CLOCK)
START_DAYS = 14  # how long a card or an invitation can be used
OPEN = {"x-open": True}  # these calls are how somebody gets in: they cannot ask who it is first


def cookie() -> str:
    """On a server the browser keeps it only for this address and only over https. On a PC sixteen sessions share 127.0.0.1, so each has its own name."""
    return f"uav-school-{port()}" if practice() else "__Host-uav-school"


# ---- who it is

@dataclass
class Account:
    id: str
    uid: str
    name: str
    school_id: str  # "" for the people of UAvatar
    kind: str  # student, staff, guardian or platform
    roles: frozenset[str]
    positions: frozenset[str]
    language: str
    email: str
    about: tuple[str, ...]  # what a password may not be made of
    secret: dict

    def person(self, factors: int) -> Person:
        return Person(self.id, self.uid, self.name, self.roles, self.school_id, self.positions, self.language, factors)

    @property
    def needs_factor(self) -> bool:
        return bool(self.roles & FACTOR_ROLES) or self.kind in ("staff", "platform") or bool(self.secret.get("factor_on"))

    @property
    def table(self) -> str:
        return "people.platform_secret" if self.kind == "platform" else "people.secret"

    @property
    def key(self) -> str:
        return "id" if self.kind == "platform" else "person_id"


SCHOOL_PEOPLE = """select p.id, p.uid, p.shown_name as name, p.school_id, p.kind, p.language, coalesce(p.email, '') as email, p.given_name, p.family_name,
                          array_agg(r.role) as roles, array_agg(r.position) as positions, to_jsonb(s) as secret
                   from core.person p join core.role r on r.person_id = p.id left join people.secret s on s.person_id = p.id
                   where p.left_on is null and {where} group by p.id, s.id order by p.id"""
PLATFORM_PEOPLE = """select p.id, p.uid, p.shown_name as name, p.email, to_jsonb(s) as secret
                     from core.platform_person p left join people.platform_secret s on s.id = p.id where {where} order by p.id"""


def _school(c: psycopg.Connection, where: str, value: str) -> list[Account]:
    return [Account(str(r["id"]), r["uid"], r["name"], str(r["school_id"]), r["kind"], frozenset(r["roles"]), frozenset(filter(None, r["positions"])), r["language"], r["email"],
                    (r["given_name"], r["family_name"], r["email"], r["uid"]), r["secret"] or {})
            for r in c.execute(SCHOOL_PEOPLE.format(where=where), (value,)).fetchall()]


def _platform(c: psycopg.Connection, where: str, value: str) -> list[Account]:
    return [Account(str(r["id"]), r["uid"], r["name"], "", "platform", frozenset({"platform_admin"}), frozenset(), "en", r["email"], (r["name"], r["email"], r["uid"]), r["secret"] or {})
            for r in c.execute(PLATFORM_PEOPLE.format(where=where), (value,)).fetchall()]


def accounts(c: psycopg.Connection, login: str) -> list[Account]:
    """Everybody whom this e-mail or U Avatar ID names. The same e-mail may stand in two schools: then the password decides."""
    uid = ids.tidy(login)
    where, value = ("p.uid = %s", uid) if uid else ("lower(p.email) = lower(%s)", login.strip())
    return _school(c, where, value) + _platform(c, where, value)


def account(c: psycopg.Connection, person_id: str, school_id: str) -> Account | None:
    found = (_school if school_id else _platform)(c, "p.id = %s", person_id)
    return found[0] if found else None


def by_cookie(request: Request) -> Person | None:
    """The way of module 3 in people.WAYS: the cookie of a finished sign-in."""
    token = request.cookies.get(cookie())
    if not token or len(token) > 100:
        return None
    with db.door() as c:
        # A school may let a session end sooner (um.sign_rule). In the same question, because every call of everybody asks it.
        s = c.execute("""select s.person_id, s.school_id, s.factors, s.started, s.seen < now() - interval '1 minute' as old
                         from people.session s left join um.sign_rule r on r.school_id = s.school_id
                         where s.token = %s and s.step = 'in' and s.ends > now() and s.seen > now() - least(%s, make_interval(mins => r.idle_minutes))
                           and (r.id is null or s.started > now() - make_interval(hours => r.longest_hours))""", (guard.token_hash(token), IDLE)).fetchone()
        if not s:
            return None
        a = account(c, str(s["person_id"]), str(s["school_id"] or ""))
        if not a or (a.secret.get("password_at") and datetime.fromisoformat(a.secret["password_at"]) > s["started"]) or (a.needs_factor and s["factors"] < 2):
            return None  # gone, left, a new password since, or a role that now needs a second factor
        if s["old"] and not people.by_clock(request):  # an open page that asks by itself is no use of it
            c.execute("update people.session set seen = now() where token = %s", (guard.token_hash(token),))
        return a.person(s["factors"])


people.WAYS.append(by_cookie)


# ---- slowing down and noting every try

def where_from(request: Request) -> str:
    return request.client.host if request.client else ""


def login_key(text: str) -> str:
    """One key for every spelling of a name: an ID in any form ("s ceng w8t1", "S--CENG-W8T1"), an e-mail in any case."""
    return guard.keyed("login", ids.tidy(text) or text.strip().lower())


def wait(c: psycopg.Connection, login: str, address: str, found: list[Account] = ()) -> int:
    """Seconds until the next try. After 5 wrong tries for one person: 30 seconds, then twice as long each time, at most 15 minutes. After 100 wrong tries from one address in
    15 minutes (a whole school can sit behind one address): 15 minutes. A right try starts the count again. The tries for a person count together, whether he was
    named by his ID in any spelling or by his e-mail (`found`: everybody whom the typed name names)."""
    keys = sorted({login} | {login_key(k) for a in found for k in (a.uid, a.email) if k})
    row = c.execute("""with mine as (select at, ok from people.attempt where login = any(%(keys)s) or (person_id = any(%(people)s::uuid[]) and step <> 'factor')),
                            since as (select coalesce(max(at), '-infinity') as at from mine where ok)
                       select count(*) as wrong, extract(epoch from max(a.at) + make_interval(secs => least(30 * 2 ^ greatest(count(*) - 5, 0), 900)) - now()) as left_over
                       from mine a, since where not a.ok and a.at > greatest(since.at, now() - interval '15 minutes')""",
                    {"keys": keys, "people": [a.id for a in found]}).fetchone()
    if row["wrong"] >= 5 and row["left_over"] > 0:
        return int(row["left_over"]) + 1
    row = c.execute("""select count(*) as wrong, extract(epoch from min(at) + interval '15 minutes' - now()) as left_over from people.attempt
                       where address = %s and not ok and at > now() - interval '15 minutes'""", (address,)).fetchone()
    return int(row["left_over"]) + 1 if row["wrong"] >= 100 else 0


def note(login: str, address: str, step: str, ok: bool, who: Account | None = None, *log: str) -> None:
    """In a transaction of its own, so that it stays also when the call says no. `log` goes into the audit log of the school, or of the platform (PDF 9.5):
    people.signed_in, people.sign_in_failed, people.start_used. Never a password or a code."""
    with db.door() as c:
        c.execute("insert into people.attempt (address, login, person_id, school_id, step, ok) values (%s, %s, %s, %s, %s, %s)",
                  (address, login, who.id if who else None, (who.school_id or None) if who else None, step, ok))
    if who and log:
        logged(who.person(1), log, who.uid, step=step, address=address)


def logged(me: Person, what: str | tuple[str, ...], whom: str, **detail) -> None:
    """Into the audit log of the school (PDF 9.5), or for UAvatar's own people into core.platform_audit."""
    with db.school(me) if me.school_id else db.platform() as c:
        for one in (what,) if isinstance(what, str) else what:
            events.audit(c, me, one, whom, **detail)


def _shortest(a: Account) -> int:
    """How long a new password has to be in this school: our rule, or more when its office asks for more (module 12, um/duties.py)."""
    rule = ask("um.sign_rule", a.school_id, stand_in=None) if a.school_id else None
    return max(guard.SHORTEST, (rule or {}).get("shortest") or 0)


def about(a: Account) -> tuple[str, ...]:
    """What a password may not be made of: the person's names, e-mail and ID, and the name of his school."""
    if not a.school_id:
        return a.about
    with db.school_by_id(a.school_id) as c:  # the id comes from our own database
        row = c.execute("select name from core.school where id = %s", (a.school_id,)).fetchone()
    return a.about + ((row["name"],) if row else ())


def slowed(seconds: int) -> Refused:
    minutes = max(1, -(-seconds // 60))
    return Refused(429, f"Too many wrong tries. Please wait {minutes} minutes.", code="slow_down")


# ---- sessions

class Step(BaseModel):
    next: str  # done, factor or enrol
    key: str = ""  # enrol: the key of the phone app, to type it in
    uri: str = ""  # enrol: the same as a link for a QR code
    spare: list[str] = []  # after enrol: ten spare codes, shown once


def session(c: psycopg.Connection, a: Account, step: str, factors: int, address: str, answer: Response) -> None:
    token = guard.new_token()
    c.execute("insert into people.session (token, person_id, school_id, factors, step, ends, address) values (%s, %s, %s, %s, %s, now() + %s, %s)",
              (guard.token_hash(token), a.id, a.school_id or None, factors, step, LIFE[step], address))
    answer.set_cookie(cookie(), token, max_age=int(LIFE[step].total_seconds()), path="/", httponly=True, samesite="strict", secure=not practice())


def pending(c: psycopg.Connection, request: Request, step: str) -> tuple[str, Account]:
    """The account of a sign-in that waits for its second factor."""
    token = request.cookies.get(cookie(), "")
    s = c.execute("select person_id, school_id from people.session where token = %s and step = %s and ends > now()", (guard.token_hash(token), step)).fetchone() if token else None
    a = s and account(c, str(s["person_id"]), str(s["school_id"] or ""))
    if not a:
        raise Refused(401, "This sign-in took too long. Please begin again.", code="sign_in_again")
    return guard.token_hash(token), a


def begin(c: psycopg.Connection, a: Account, address: str, answer: Response) -> Step:
    """The password was right. Staff go on with the second factor; who has none yet sets it up now."""
    if not a.needs_factor:
        session(c, a, "in", 1, address, answer)
        c.execute(f"update {a.table} set signed_in_at = now() where {a.key} = %s", (a.id,))
        return Step(next="done")
    if a.secret.get("factor_on"):
        session(c, a, "factor", 1, address, answer)
        return Step(next="factor")
    secret = guard.new_factor()
    c.execute(f"update {a.table} set factor = %s, factor_on = false where {a.key} = %s", (guard.seal(secret, a.id), a.id))
    session(c, a, "enrol", 1, address, answer)
    return Step(next="enrol", key=guard.factor_text(secret), uri=guard.factor_uri(secret, a.email or a.uid))


def spare_codes(c: psycopg.Connection, a: Account) -> list[str]:
    made = [guard.new_code(3) for _ in range(10)]
    c.execute(f"update {a.table} set spare = %s where {a.key} = %s", ([guard.keyed("spare", a.id, m) for m in made], a.id))
    return made


# ---- the calls of a sign-in

class SignIn(BaseModel):
    login: str = Field(min_length=1, max_length=200)  # e-mail or U Avatar ID
    password: str = Field(min_length=1, max_length=200)


class Code(BaseModel):
    code: str = Field(min_length=1, max_length=40)


class Start(BaseModel):
    login: str = Field(min_length=1, max_length=200)
    code: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class Practising(BaseModel):
    stand_in: str  # for the header X-Stand-In
    name: str
    school: str  # the school's name; "" for UAvatar itself
    role: str
    position: str


class Ways(BaseModel):
    practice: bool
    shortest: int
    factor_for: list[str]
    idle_hours: int  # not used for so long: signed out
    longest_hours: int  # signed out after so long in any case
    people: list[Practising]  # only on a PC


PRACTICE = ("admin", "principal", "teacher", "teacher2", "student1", "student2", "parent", "trustee")


def practising() -> list[Practising]:
    """The practice people of demo.py for the buttons of the sign-in page, with the name of their school and their role. Never on a server."""
    if not practice():
        return []
    from school.demo import SCHOOLS
    keys = [*SCHOOLS, *ask("home.practice_schools", stand_in=[])]  # module 17 builds Cedar Hill by itself
    emails = [f"{who}@{key}.example" for key in keys for who in PRACTICE] + ["platform@uavatar.example"]
    with db.platform() as c:
        schools = {str(r["id"]): r["name"] for r in c.execute("select id, name from core.school").fetchall()}
    with db.door() as c:
        found = {a.email.lower(): a for a in _school(c, "lower(p.email) = any(%s)", emails) + _platform(c, "lower(p.email) = any(%s)", emails)}
    return [Practising(stand_in=e.removesuffix(".example"), name=a.name, school=schools.get(a.school_id, ""), role=min(a.roles), position=min(a.positions, default=""))
            for e in emails if (a := found.get(e))]


@router.get("/ways", openapi_extra=OPEN)
def ways() -> Ways:
    """For the page of the sign-in: is this a PC with practice people, and what does a password need."""
    return Ways(practice=practice(), shortest=guard.SHORTEST, factor_for=sorted(FACTOR_ROLES), idle_hours=IDLE // timedelta(hours=1), longest_hours=LIFE["in"] // timedelta(hours=1), people=practising())


AT_ONCE = CapacityLimiter(min(4, max(2, (os.cpu_count() or 4) // 2)))  # one password costs 134 MB and a processor for about 0.4 s. A class that signs in together waits here, in no thread, and the lessons go on


@router.post("/sign-in", openapi_extra=OPEN)
async def sign_in(typed: SignIn, request: Request, answer: Response) -> Step:
    return await to_thread.run_sync(check_in, typed, request, answer, limiter=AT_ONCE)


def check_in(typed: SignIn, request: Request, answer: Response) -> Step:
    address, login = where_from(request), login_key(typed.login)
    with db.door() as c:
        named = accounts(c, typed.login)
        if seconds := wait(c, login, address, named):
            raise slowed(seconds)
        found = [a for a in named if a.secret.get("password")]
    right = None
    for a in found or [None]:  # the same work when nobody has this name
        if guard.check_password(typed.password, a.secret["password"] if a else "") and not right:
            right = a
    if not right:
        note(login, address, "password", False, found[0] if len(found) == 1 else None, "people.sign_in_failed")
        raise Refused(401, "The name or the password is not right.", "Check both and try again. Forgot it? The office of your school gives you a new card.", code="wrong_sign_in")
    with db.door() as c:
        if guard.weaker(right.secret["password"]):
            c.execute(f"update {right.table} set password = %s where {right.key} = %s", (guard.hash_password(typed.password), right.id))
        step = begin(c, right, address, answer)
    note(login, address, "password", True, right, *(["people.signed_in"] if step.next == "done" else []))
    return step


@router.post("/factor", openapi_extra=OPEN)
def factor(typed: Code, request: Request, answer: Response) -> Step:
    """The second step: the code of the phone app, or a spare code."""
    address = where_from(request)
    with db.door() as c:
        token, a = pending(c, request, "factor")
        login = guard.keyed("factor", a.id)
        if seconds := wait(c, login, address):
            raise slowed(seconds)
        ok = used_code(c, a, typed.code)
        if ok:
            c.execute("delete from people.session where token = %s", (token,))
            session(c, a, "in", 2, address, answer)
            c.execute(f"update {a.table} set signed_in_at = now() where {a.key} = %s", (a.id,))
    note(login, address, "factor", ok, a, "people.signed_in" if ok else "people.sign_in_failed")
    if not ok:
        raise Refused(401, "This code is not right.", "Type the six digits that your phone app shows now, or one of your spare codes.", code="wrong_code")
    return Step(next="done")


def used_code(c: psycopg.Connection, a: Account, typed: str) -> bool:
    """A code of the phone app counts once; a spare code is gone after it was used."""
    s = c.execute(f"select factor, factor_step, spare from {a.table} where {a.key} = %s for update", (a.id,)).fetchone()
    if not s or not s["factor"]:
        return False
    if step := guard.check_code(guard.unseal(s["factor"], a.id), typed, s["factor_step"]):
        c.execute(f"update {a.table} set factor_step = %s where {a.key} = %s", (step, a.id))
        return True
    spare = guard.keyed("spare", a.id, guard.tidy_code(typed))
    if spare in s["spare"]:
        c.execute(f"update {a.table} set spare = array_remove(spare, %s) where {a.key} = %s", (spare, a.id))
        return True
    return False


@router.post("/enrol", openapi_extra=OPEN)
def enrol(typed: Code, request: Request, answer: Response) -> Step:
    """The first code of a phone app that was just set up. Then the second factor is on, and ten spare codes are shown once."""
    address = where_from(request)
    with db.door() as c:
        token, a = pending(c, request, "enrol")
        login = guard.keyed("factor", a.id)
        if seconds := wait(c, login, address):
            raise slowed(seconds)
        s = c.execute(f"select factor, factor_on, factor_step from {a.table} where {a.key} = %s for update", (a.id,)).fetchone()
        if not s or not s["factor"] or s["factor_on"]:  # meanwhile set up in another window: this step is old
            raise Refused(401, "This sign-in took too long. Please begin again.", code="sign_in_again")
        step = guard.check_code(guard.unseal(s["factor"], a.id), typed.code, s["factor_step"] or 0)
        if step:
            c.execute(f"update {a.table} set factor_on = true, factor_step = %s, signed_in_at = now() where {a.key} = %s", (step, a.id))
            made = spare_codes(c, a)
            c.execute("delete from people.session where person_id = %s and step in ('enrol', 'factor')", (a.id,))  # every other unfinished sign-in begins again
            session(c, a, "in", 2, address, answer)
    note(login, address, "factor", bool(step), a, *(["people.factor_on", "people.signed_in"] if step else ["people.sign_in_failed"]))
    if not step:
        raise Refused(401, "This code is not right.", "Type the six digits that your phone app shows now for UAvatar.", code="wrong_first_code")
    return Step(next="done", spare=made)


@router.post("/start", openapi_extra=OPEN)
async def start(typed: Start, request: Request, answer: Response) -> Step:
    """The first time, or after a new card: the start code from the office and a password of one's own. It works once."""
    return await to_thread.run_sync(first_password, typed, request, answer, limiter=AT_ONCE)


def first_password(typed: Start, request: Request, answer: Response) -> Step:
    address, login = where_from(request), login_key(typed.login)
    code = guard.tidy_code(typed.code)
    with db.door() as c:
        named = accounts(c, typed.login)
        if seconds := wait(c, login, address, named):
            raise slowed(seconds)
        found = [a for a in named if a.secret.get("start_code") and datetime.fromisoformat(a.secret["start_until"]) > datetime.now().astimezone()]
        right = next((a for a in found if guard.keyed("start", a.id, code) == a.secret["start_code"]), None)
    problem = right and guard.password_problem(typed.password, *about(right), shortest=_shortest(right))
    if not right:
        note(login, address, "start", False, found[0] if len(found) == 1 else None, "people.sign_in_failed")
        raise Refused(401, "The name or the start code is not right.", "Check both. A start code works once and for 14 days; the office of your school gives you a new one.", code="wrong_start")
    if problem:
        raise Refused(422, "This password is not safe enough.", code=problem)
    with db.door() as c:
        if not c.execute(f"""update {right.table} set password = %s, password_at = now(), start_code = '', start_until = null, factor = '', factor_on = false, factor_step = 0, spare = '{{}}'
                             where {right.key} = %s and start_code = %s""", (guard.hash_password(typed.password), right.id, right.secret["start_code"])).rowcount:
            raise Refused(401, "The name or the start code is not right.", code="wrong_start")  # used a moment ago by another call
        if right.table == "people.secret":  # the office gave him a new card: what it had stopped is open again
            c.execute("update people.secret set stopped_at = null where person_id = %s", (right.id,))
        c.execute("delete from people.session where person_id = %s", (right.id,))  # every other device is signed out
        right.secret |= {"factor_on": False}
        step = begin(c, right, address, answer)
    note(login, address, "start", True, right, "people.start_used", *(["people.signed_in"] if step.next == "done" else []))
    return step


@router.post("/sign-out", status_code=204, openapi_extra=OPEN)
def sign_out(request: Request, answer: Response) -> None:
    """Also without a session: then there is nothing to end. The header of the pages calls it."""
    if token := request.cookies.get(cookie()):
        me = by_cookie(request)
        with db.door() as c:
            c.execute("delete from people.session where token = %s", (guard.token_hash(token),))
        if me:
            logged(me, "people.signed_out", me.uid)
    answer.delete_cookie(cookie(), path="/", httponly=True, samesite="strict", secure=not practice())


# ---- my own sign-in

class Mine(BaseModel):
    login: str
    uid: str
    factor_needed: bool
    factor_on: bool
    spare_left: int
    password_at: datetime | None
    signed_in_at: datetime | None
    stand_in: bool  # practice: no password of one's own


def me_account(me: Person) -> Account:
    with db.door() as c:
        a = account(c, me.id, me.school_id)
    if not a:
        raise Refused(404, "There is no such person.", code="no_person")
    return a


@router.get("/mine")
def mine(request: Request, me: Person = need(*EVERYONE)) -> Mine:
    a = me_account(me)
    s = a.secret
    return Mine(login=a.email or a.uid, uid=a.uid, factor_needed=a.needs_factor and not s.get("factor_on"), factor_on=bool(s.get("factor_on")), spare_left=len(s.get("spare") or []),
                password_at=s.get("password_at"), signed_in_at=s.get("signed_in_at"), stand_in=by_cookie(request) is None)


class NewPassword(BaseModel):
    old: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=1, max_length=200)


@router.post("/password", status_code=204)
def password(typed: NewPassword, request: Request, answer: Response, me: Person = need(*EVERYONE)) -> None:
    """A new password. Every other device is signed out; this one stays in."""
    a, address = me_account(me), where_from(request)
    login = guard.keyed("password", a.id)
    with db.door() as c:
        if seconds := wait(c, login, address):
            raise slowed(seconds)
    if not a.secret.get("password"):
        raise Refused(409, "You have no password of your own yet.", "The office of your school gives you a card with a start code.", code="no_password")
    if not guard.check_password(typed.old, a.secret["password"]):
        note(login, address, "password", False, a, "people.sign_in_failed")
        raise Refused(401, "The old password is not right.", code="wrong_password")
    if problem := guard.password_problem(typed.new, *about(a), shortest=_shortest(a)):
        raise Refused(422, "This password is not safe enough.", code=problem)
    with db.door() as c:
        c.execute(f"update {a.table} set password = %s, password_at = now() where {a.key} = %s", (guard.hash_password(typed.new), a.id))
        c.execute("delete from people.session where person_id = %s", (a.id,))
        if request.cookies.get(cookie()):  # signed in with a cookie, not a practice stand-in: this device stays in
            session(c, a, "in", me.factors, address, answer)
    logged(me, "people.password_changed", a.uid)


def slow(request: Request, what: str, wrong: bool) -> None:
    """Wrong tries at a door without a person, such as the code of a classroom box (offers.py). They count for the address, together with those of the sign-in."""
    address = where_from(request)
    if wrong:
        return note(guard.keyed(what, address), address, what, False)
    with db.door() as c:
        if seconds := wait(c, "", address):  # only the rule for an address: nobody has a name here
            raise slowed(seconds)


def sure(me: Person, typed: str, request: Request) -> None:
    """The own password once more before something that cannot be taken back (offers.py)."""
    a, address, login = me_account(me), where_from(request), guard.keyed("password", me.id)
    with db.door() as c:
        if seconds := wait(c, login, address):
            raise slowed(seconds)
    if not a.secret.get("password"):
        if practice():
            return  # a person of the practice list, who never signed in
        raise Refused(409, "You have no password of your own yet.", "The office of your school gives you a card with a start code.", code="no_password")
    if not guard.check_password(typed, a.secret["password"]):
        note(login, address, "password", False, a, "people.sign_in_failed")
        raise Refused(401, "The password is not right.", code="wrong_password")


@router.post("/sign-out-everywhere", status_code=204)
def everywhere(answer: Response, me: Person = need(*EVERYONE)) -> None:
    with db.door() as c:
        c.execute("delete from people.session where person_id = %s", (me.id,))
    answer.delete_cookie(cookie(), path="/", httponly=True, samesite="strict", secure=not practice())
    logged(me, "people.signed_out_everywhere", me.uid)


class Spare(BaseModel):
    spare: list[str]


@router.post("/spare-codes")
def new_spare_codes(typed: Code, request: Request, me: Person = need(*EVERYONE)) -> Spare:
    """Ten new spare codes; the old ones stop working. It needs a code of the phone app now."""
    a, address = me_account(me), where_from(request)
    login = guard.keyed("factor", a.id)
    with db.door() as c:
        if seconds := wait(c, login, address):
            raise slowed(seconds)
        ok = bool(a.secret.get("factor_on")) and used_code(c, a, typed.code)
        made = spare_codes(c, a) if ok else []
    note(login, address, "factor", ok, a, *([] if ok else ["people.sign_in_failed"]))
    if not ok:
        raise Refused(401, "This code is not right.", "Type the six digits that your phone app shows now.", code="wrong_code")
    logged(me, "people.spare_codes_made", a.uid)
    return Spare(spare=made)


# ---- the office: who can sign in, and cards and invitations

class Row(BaseModel):
    id: UUID
    uid: str
    name: str
    kind: str
    roles: list[str]
    login: str
    password: bool
    factor_on: bool
    factor_needed: bool
    start_until: datetime | None
    signed_in_at: datetime | None


@router.get("/accounts")
def office(me: Person = need("school_admin")) -> list[Row]:
    with db.school(me) as c:
        rows = c.execute("""select p.id, p.uid, coalesce(nullif(trim(p.given_name || ' ' || p.family_name), ''), p.shown_name) as name, p.kind, array_agg(r.role order by r.role) as roles, coalesce(p.email, p.uid) as login,
                                   s.password_at is not null as password, coalesce(s.factor_on, false) as factor_on, case when s.start_until > now() then s.start_until end as start_until, s.signed_in_at
                            from core.person p join core.role r on r.person_id = p.id left join people.secret s on s.person_id = p.id
                            where p.left_on is null group by p.id, s.id order by p.kind desc, p.given_name, p.family_name""").fetchall()
    return [Row(**r, factor_needed=bool(set(r["roles"]) & FACTOR_ROLES) or r["kind"] == "staff") for r in rows]


class Locked(BaseModel):
    id: UUID
    name: str
    kind: str
    wait: int  # seconds until the next try


def _keys(a: Account) -> list[str]:
    """Every name under which the tries of this person are counted: his ID, his e-mail, and the second step."""
    return [login_key(k) for k in (a.uid, a.email) if k] + [guard.keyed("factor", a.id)]


def locked(me: Person) -> list[Locked]:
    """Who of the school has to wait now after too many wrong tries. Nearly always nobody, and then no list of people is read."""
    with db.door() as c:
        tried = {r["login"] for r in c.execute("""select login from people.attempt where not ok and at > now() - interval '15 minutes' group by login""").fetchall()}
        mine = [a for a in _school(c, "p.school_id = %s", me.school_id) if tried & set(_keys(a))] if tried else []
        found = [(a, max(wait(c, login_key(a.uid), "", [a]), wait(c, guard.keyed("factor", a.id), ""))) for a in mine]
    return [Locked(id=a.id, name=a.name, kind=a.kind, wait=seconds) for a, seconds in found if seconds]


@router.get("/locked")
def locked_out(me: Person = need("school_admin")) -> list[Locked]:
    return locked(me)


@router.post("/accounts/{id}/unlock", status_code=204)
def unlock(id: UUID, me: Person = need("school_admin")) -> None:
    """The office knows who stands before it: the wrong tries are forgotten and he can try again at once. The password stays as it is."""
    with db.door() as c:
        a = account(c, str(id), me.school_id)
        if not a or a.school_id != me.school_id:
            raise Refused(404, "There is no such person.", code="no_person")
        c.execute("delete from people.attempt where not ok and at > now() - interval '15 minutes' and (person_id = %s or login = any(%s))", (a.id, _keys(a)))
    logged(me, "people.unlocked", a.uid)


@router.post("/accounts/{id}/stop", status_code=204)
def stop(id: UUID, me: Person = need("school_admin")) -> None:
    """A telephone was stolen, a password was seen, or somebody else sits in the account: it ends everywhere at once and the old password opens nothing any more.
    The person comes back with a new card or invitation, and staff then set up the second factor anew."""
    if str(id) == me.id:
        raise Refused(409, "This is your own account.", "Use \"Sign out everywhere\" in your account, or ask another administrator.", code="own_account")
    with db.door() as c:
        a = account(c, str(id), me.school_id)
        if not a or a.school_id != me.school_id:
            raise Refused(404, "There is no such person.", code="no_person")
        c.execute("update people.secret set password = '', password_at = null, start_code = '', start_until = null, stopped_at = now() where person_id = %s", (a.id,))
        n = c.execute("delete from people.session where person_id = %s", (a.id,)).rowcount
    logged(me, "people.stopped", a.uid, number=n)


def stop_all() -> int:
    """After a leaked SCHOOL_KEY or a stolen database: nobody is signed in any more, in no school. The passwords stay. `python -m school.modules.people stop-all`."""
    with db.door() as c:
        return c.execute("delete from people.session").rowcount


class Card(BaseModel):
    uid: str
    name: str
    kind: str
    login: str
    code: str
    until: datetime


def start_code(c: psycopg.Connection, me: Person, person_id: object, school_id: str = "") -> dict:
    """A card for a student, an invitation for a parent or a member of staff: a start code that works once, for 14 days. The old password works until it is used.
    Also offered to other modules (offers.py), for example when the office adds a person. UAvatar's admin (no school of his own) gives it with `school_id`:
    then it goes into the log of that school too, and start_by stays empty, because he is no person of the school."""
    who = c.execute("select id, uid, shown_name, kind, coalesce(email, uid) as login from core.person where id = %s and left_on is null", (str(person_id),)).fetchone()
    if not who:
        raise Refused(404, "There is no such person.", code="no_person")
    code = guard.new_code(3)
    school = me.school_id or school_id
    values = {"school": school, "who": who["id"], "code": guard.keyed("start", str(who["id"]), code), "days": timedelta(days=START_DAYS), "me": me.id if me.school_id else None}
    # Two steps instead of "on conflict": the school may not read the columns that an upsert would have to read.
    row = c.execute("update people.secret set start_code = %(code)s, start_until = now() + %(days)s, start_by = %(me)s where person_id = %(who)s returning start_until", values).fetchone()
    row = row or c.execute("""insert into people.secret (school_id, person_id, start_code, start_until, start_by) values (%(school)s, %(who)s, %(code)s, now() + %(days)s, %(me)s)
                              returning start_until""", values).fetchone()
    events.audit(c, me if me.school_id else replace(me, school_id=school), "people.start_code_made", who["uid"], kind=who["kind"], **({} if me.school_id else {"by": "uavatar"}))
    return {"uid": who["uid"], "name": who["shown_name"], "kind": who["kind"], "login": who["login"], "code": code, "until": row["start_until"]}


@router.post("/accounts/{id}/start")
def card(id: UUID, me: Person = need("school_admin")) -> Card:
    with db.school(me) as c:
        return Card(**start_code(c, me, id))


# ---- UAvatar's admin: the first administrator of a school gets his invitation from us

def uavatar_admin(me: Person = Depends(signed_in)) -> Person:
    """UAvatar's own admin, on a server only with his second factor (PDF 9.1)."""
    if not me.is_a("platform_admin") or not (me.factors >= 2 or practice()):
        raise Refused(403, "You do not have the right for this.", "Only the admin of UAvatar, signed in with the second factor.", code="no_right")
    return me


class School(BaseModel):
    id: UUID
    uid: str
    name: str
    state: str


class Admin(BaseModel):
    id: UUID
    uid: str
    name: str
    login: str
    password: bool


def our_school(id: UUID) -> str:
    """The id of a school that exists, read from our own database: only then may db.school_by_id use it."""
    with db.platform() as c:
        row = c.execute("select id from core.school where id = %s", (str(id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such school.", code="no_school")
    return str(row["id"])


@router.get("/schools")
def schools(me: Person = Depends(uavatar_admin)) -> list[School]:
    with db.platform() as c:
        return [School(**r) for r in c.execute("select id, uid, name, state from core.school order by name").fetchall()]


ADMINS = """select p.id, p.uid, p.shown_name as name, coalesce(p.email, p.uid) as login, coalesce(s.password_at is not null, false) as password
            from core.person p join core.role r on r.person_id = p.id and r.role = 'school_admin' left join people.secret s on s.person_id = p.id
            where p.left_on is null {more} order by p.shown_name"""


@router.get("/schools/{id}/admins")
def school_admins(id: UUID, me: Person = Depends(uavatar_admin)) -> list[Admin]:
    with db.school_by_id(our_school(id)) as c:
        return [Admin(**r) for r in c.execute(ADMINS.format(more="")).fetchall()]


@router.post("/schools/{id}/admins/{person}/start")
def school_admin_card(id: UUID, person: UUID, me: Person = Depends(uavatar_admin)) -> Card:
    """An invitation for an administrator of a school: in the school's log and in UAvatar's own."""
    school = our_school(id)
    with db.school_by_id(school) as c:
        if not c.execute(ADMINS.format(more="and p.id = %s"), (str(person),)).fetchone():
            raise Refused(404, "This school has no such administrator.", code="no_person")
        made = start_code(c, me, person, school)
    logged(me, "people.start_code_made", made["uid"], school=school)
    return Card(**made)
