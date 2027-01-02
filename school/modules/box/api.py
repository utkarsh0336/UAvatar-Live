"""Offline mode and sync (module 9), first version: the browser is the box.

A page keeps what a person did at once on the device (IndexedDB, frontend/src/school/modules/box/outbox.ts), each piece with an id made on the spot, and sends
it here in rounds whenever the line is there. This service stores each id exactly once and names the ids it has: only those may be deleted on the device.
So an answer sent twice (a retry, two tabs, the line coming back after the save but before the answer) is one row, and nothing is deleted before it is here.
Who sent it and to which school it belongs is decided when it arrives, by the sign-in of that moment, never by what the device says.

    POST /box/answers   a round: {"device", "mode", "waiting", "now", "items": [...]} -> {"saved", "had", "later", "refused"}
    POST /box/here      the word of an open page, every few seconds: I am here, so much still waits on my device; and goodbye when it is closed
    GET  /box/seal      the person's own key, with which a browser seals what waits in it (frontend seal.ts)
    GET  /box/ping      open, tiny: the pages measure the line with it (there and back, losses, speed)

What a device holds while it has no line, nobody knows but the device. So the teacher's page says who is away since when, and "all saved" only when every device
that was open has said so (devices()).
"""
from __future__ import annotations

import base64
import hmac
import json
import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Query, Response
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, Field, field_validator

from school import db, events, keys, people, rights
from school.offers import ask
from school.people import Person, need

from . import centre, offers

router = APIRouter()
router.include_router(centre.router)  # the classroom boxes: a PC of the school that holds a class without internet
people.BY_CLOCK |= {("POST", "/box/here"), ("GET", "/box/overview"), ("GET", "/box/questions")}  # every 5 to 7 seconds, as long as a page is open

Mode = Literal["online", "weak", "offline"]
Practice = Literal["", "cut", "slow"]  # the page acts as if: nothing is really cut
DEVICE = r"^[A-Za-z0-9-]{4,40}$"
MOST = 500  # no device holds more than this: what it says beyond is not believed
# Practice questions for trying the line: how many choices each has. Their words stand in the texts of the pages, in three languages. They count for no mark.
PRACTICE = {"box-1": 3, "box-2": 3, "box-3": 3, "box-4": 3, "box-5": 3, "box-6": 3}
# A device clock further off than OFF is wrong, and the row says so (clock_ok). The device says what its clock shows when it sends, so its times are put right by the
# difference (JITTER: the way of the round itself). A time that cannot be at all (in the future, older than OLD) is replaced by the time of arrival.
OFF, JITTER, OLD = timedelta(minutes=5), timedelta(seconds=2), timedelta(days=60)
END = timedelta(seconds=2)  # an answer given in the very moment in which the lesson ends still belongs to it
LATELY = timedelta(hours=3)  # a lesson that ended in the last hours still stands on the teacher's page
LONG = timedelta(hours=12)  # no lesson is longer: one that was never ended does not count for days
HERE = timedelta(seconds=20)  # an open page speaks every seven seconds or less; one that is silent for longer has no line, or is gone without a goodbye


class Item(BaseModel):
    """One thing a page kept. `to`: box (a practice answer), line (a change of the line), or the module whose offer take_answer stores it.
    `by`: the U Avatar ID of the person who was signed in on the device when it was made."""
    id: UUID
    to: str = Field(pattern=r"^[a-z]{2,20}$")
    by: str = Field(max_length=20)
    session_id: UUID | None = None
    question: str = Field(default="", max_length=80)
    answer: dict = Field(default_factory=dict)
    made_at: AwareDatetime
    waited: bool | None = Field(default=None, description="it lay on the device because there was no line")

    @field_validator("answer")
    @classmethod
    def small(cls, value: dict) -> dict:
        if len(json.dumps(value)) > 2000:
            raise ValueError("at most 2000 signs")
        return value


class Round(BaseModel):
    device: str = Field(pattern=DEVICE)
    mode: Mode = "online"
    practice: Practice = ""
    waiting: int = Field(default=0, ge=0, description="what the device still holds besides these items")
    now: AwareDatetime | None = Field(default=None, description="what the clock of the device shows in this moment")
    items: list[Item] = Field(min_length=1, max_length=50)


class No(BaseModel):
    id: str
    code: str


class Taken(BaseModel):
    saved: list[str]
    had: list[str]
    later: list[str]
    refused: list[No]
    at: datetime


@router.get("/ping", openapi_extra={"x-open": True})  # open: it says nothing but the time, and the pages measure the line with it before anybody signed in
async def ping(size: int = Query(0, ge=0, le=65536)) -> dict:
    return {"at": datetime.now(UTC).isoformat(), "fill": "x" * size}


class Seal(BaseModel):
    uid: str
    keys: list[str]  # base64 of 32 bytes: the first seals, the others open what was sealed before the service changed its own key. Empty: this service has none


@router.get("/seal")
def seal(response: Response, me: Person = need("student", "teacher", "school_admin", "guardian", "platform_admin")) -> Seal:
    """Made from the key of the files and the person, so it is the same after every sign-in and nothing of it is stored. From it nobody comes back to the key of the files."""
    response.headers["Cache-Control"] = "no-store"
    try:
        ring = keys.ring("files")
    except keys.NoKey:
        ring = []
    return Seal(uid=me.uid, keys=[base64.b64encode(hmac.digest(k, f"browser\0{me.school_id}\0{me.id}".encode(), "sha256")).decode() for k in ring])


@router.post("/answers")
def answers(round: Round, me: Person = need("student", "teacher", "school_admin", "guardian")) -> Taken:
    now = datetime.now(UTC)
    got: dict[str, list] = {"saved": [], "had": [], "later": [], "refused": []}
    with db.school(me) as c:
        for item in round.items:
            with c.transaction():  # one piece that is refused takes nothing else with it
                state, code = take(c, me, item, round, now)
            got[state].append(No(id=str(item.id), code=code) if state == "refused" else str(item.id))
        if len(got["later"]) < len(round.items) or not c.execute("""select 1 as here from box.round where person_id = %s and device = %s and later = sent
                                                                    and at > clock_timestamp() - interval '10 minutes' limit 1""", (me.id, round.device)).fetchone():
            # a round of which nothing could be taken yet is written down once in ten minutes, however often it comes
            c.execute("""insert into box.round (school_id, person_id, device, mode, practice, sent, saved, had, later, refused, waiting)
                         values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                      (me.school_id, me.id, round.device, round.mode, bool(round.practice), len(round.items), *(len(got[k]) for k in ("saved", "had", "later", "refused")),
                       min(round.waiting, MOST) + len(got["later"])))
    return Taken(**got, at=now)


def when(made: datetime, sent: datetime | None, now: datetime) -> tuple[datetime, bool, bool]:
    """When it was made by our clock, whether the clock of the device was right, and whether that time can be believed."""
    off = now - sent if sent else timedelta()
    if abs(off) <= JITTER:
        off = timedelta()
    at = made + off
    if not now - OLD <= at <= now + JITTER:  # the clock was moved between the answer and the sending
        return now, False, False
    return min(at, now), abs(off) <= OFF, True


def take(c: psycopg.Connection, me: Person, item: Item, round: Round, now: datetime) -> tuple[str, str]:
    """saved, had (it was here already: the device may delete it), later (keep it: another person's, or its module is not there yet), refused."""
    if item.by != me.uid:
        return "later", "other_person"  # made while somebody else was signed in on this device: it waits for that person, and is never stored as this one's
    device, (made, clock_ok, known) = round.device, when(item.made_at, round.now, now)
    if item.to == "box":
        return practice(c, me, item, device, made, clock_ok, known)
    if item.to == "line":
        return line(c, me, item, device, made, clock_ok, known)
    try:
        with c.transaction():
            said = ask(f"{item.to}.take_answer", c, me, item.model_dump(mode="json") | {"made_at": made.isoformat(), "known": known, "device": device}, stand_in=None)
    except RuntimeError:  # a server without that module: it waits on the device
        said = None
    except Exception:  # noqa: BLE001 - a mistake in the offer of another module: the piece stays on the device and comes again
        logging.getLogger("school").exception("box: %s.take_answer failed", item.to)
        return "later", "mistake"
    if said is None:
        return "later", "not_ready"
    state, code = said
    return (state, str(code)) if state in ("saved", "had", "later", "refused") else ("later", "mistake")


def lesson_of(c: psycopg.Connection, me: Person, item: Item, made: datetime, known: bool) -> tuple[str | None, bool]:
    """The lesson in which an answer was given, by the lesson that the device named and the time on its clock; and False when that lesson is not (any more) his.
    An answer after the end of the lesson does not go into it. An answer of a page that did not know yet that the lesson had begun does."""
    if item.session_id:
        s = c.execute("""select s.started_at, s.ended_at from core.session s join core.class_student k on k.class_id = s.class_id and k.person_id = %s
                         where s.id = %s and s.started_at is not null""", (me.id, item.session_id)).fetchone()
        if not s:
            return None, False  # the lesson is gone, or the student is no longer in its class: checked now, not when it was made
        # a time before the lesson began cannot be: then the device knew the lesson, and its clock was wrong
        if not known or s["ended_at"] is None or made <= s["ended_at"] + END:
            return str(item.session_id), True
    if not known:
        return None, True
    found = c.execute("""select s.id from core.session s join core.class_student k on k.class_id = s.class_id and k.person_id = %(me)s
                         where s.started_at <= %(at)s and (s.ended_at is null or s.ended_at + %(end)s >= %(at)s) and s.state <> 'planned' and s.id is distinct from %(not)s
                         order by s.started_at desc limit 1""", {"me": me.id, "at": made, "end": END, "not": item.session_id}).fetchone()
    return (str(found["id"]) if found else None), True


def practice(c: psycopg.Connection, me: Person, item: Item, device: str, made: datetime, clock_ok: bool, known: bool) -> tuple[str, str]:
    if had := c.execute("select person_id from box.answer where id = %s", (item.id,)).fetchone():
        return ("had", "") if str(had["person_id"]) == me.id else ("refused", "not_yours")
    if not me.is_a("student"):
        return "refused", "no_right"
    if item.question not in PRACTICE:
        return "refused", "no_question"
    choice = item.answer.get("choice")
    if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < PRACTICE[item.question]:
        return "refused", "wrong_input"
    session, his = lesson_of(c, me, item, made, known)
    if not his:
        return "refused", "no_session"
    named = str(item.session_id) if item.session_id and str(item.session_id) != session else None  # given after the end of the lesson that the device named
    row = c.execute("""insert into box.answer (id, school_id, person_id, session_id, named, question, answer, device, made_at, clock_ok, waited)
                       values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                    (item.id, me.school_id, me.id, session, named, item.question, Jsonb({"choice": choice}), device, made, clock_ok, item.waited)).fetchone()
    if row:
        return "saved", ""
    if had := c.execute("select person_id from box.answer where id = %s", (item.id,)).fetchone():  # the same id from another tab, a moment earlier
        return ("had", "") if str(had["person_id"]) == me.id else ("refused", "not_yours")
    if c.execute("select 1 as here from box.answer where person_id = %s and question = %s and session_id is not distinct from %s", (me.id, item.question, session)).fetchone():
        return "refused", "answered"  # another answer to the same question came first: the first one counts
    return "refused", "id_taken"  # the id belongs to a row that this school cannot see


def line(c: psycopg.Connection, me: Person, item: Item, device: str, made: datetime, clock_ok: bool, known: bool) -> tuple[str, str]:
    """A change of the line. From a teacher during his lesson it becomes the mode of that lesson, with the event session.mode. One cut is one row for one person
    and device, however many pages saw it. A change that was only practised is listed as practice and touches no lesson."""
    c.execute("select pg_advisory_xact_lock(hashtextextended('box.line' || %s || %s, 0))", (me.id, device))  # two pages of one device at the same moment
    if c.execute("select 1 as here from box.line where id = %s", (item.id,)).fetchone():
        return "had", ""
    a = item.answer
    mode, was = a.get("mode"), a.get("was")
    number = lambda key, top: a[key] if isinstance(a.get(key), (int, float)) and not isinstance(a.get(key), bool) and 0 <= a[key] <= top else None
    if mode not in offers.MODES or was not in (*offers.MODES, None):
        return "refused", "wrong_input"
    practised = a.get("practice") is True
    same = c.execute("""(select mode from box.line where person_id = %(me)s and device = %(device)s and practice = %(practice)s and made_at <= %(at)s order by made_at desc, came_at desc limit 1)
                        union all (select mode from (select mode, made_at from box.line where person_id = %(me)s and device = %(device)s and practice = %(practice)s and made_at > %(at)s
                                                     order by made_at limit 1) x where made_at < %(at)s + interval '30 seconds')""", {"me": me.id, "device": device, "practice": practised, "at": made}).fetchall()
    if any(r["mode"] == mode for r in same):
        return "had", ""  # another page of this device saw the same change, a moment before or after
    session = None
    if me.is_a("teacher") and not practised:  # the lesson he was giving at that moment, by the clock of the device, as long as that clock was right
        found = c.execute("""select id from core.session where teacher_id = %(me)s and started_at <= %(at)s and (ended_at is null or ended_at >= %(at)s)
                             and state <> 'planned' order by started_at desc limit 1""", {"me": me.id, "at": made}).fetchone() if known else None
        session = found["id"] if found else None
    loss = number("loss", 1)
    row = c.execute("""insert into box.line (id, school_id, person_id, session_id, device, mode, was, rtt_ms, loss, kbps, made_at, clock_ok, practice, waited)
                       values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                    (item.id, me.school_id, me.id, session, device, mode, was, _whole(number("rtt_ms", 600_000)), loss, _whole(number("kbps", 10_000_000)),
                     made, clock_ok, practised, item.waited)).fetchone()
    if not row:
        return ("had", "") if c.execute("select 1 as here from box.line where id = %s", (item.id,)).fetchone() else ("refused", "id_taken")
    if session and was != mode:
        events.record(c, me, "session.mode", session=str(session), data={"from": was or "online", "to": mode, "device": device}, at=made.isoformat(), id=str(item.id))
    return "saved", ""


def _whole(value: float | None) -> int | None:
    return None if value is None else round(value)


# ---- the word of an open page


class Word(BaseModel):
    device: str = Field(pattern=DEVICE)
    page: UUID  # made by the page when it opens
    mode: Mode = "online"
    practice: Practice = ""
    waiting: int = Field(default=0, ge=0)
    refused: int = Field(default=0, ge=0)
    open: bool = True  # False: goodbye, the page is being closed


class Heard(BaseModel):
    at: datetime


@router.post("/here")
def here(word: Word, me: Person = need("student", "teacher", "school_admin", "guardian")) -> Heard:
    """I am here, and so much still waits on my device. A new page takes the row of one that has been silent for a minute, so there are never more rows than open pages."""
    with db.school(me) as c:
        values = {"school": me.school_id, "me": me.id, "device": word.device, "page": word.page, "mode": word.mode, "practice": word.practice, "waiting": min(word.waiting, MOST),
                  "refused": min(word.refused, MOST), "open": word.open}
        says = "mode = %(mode)s, practice = %(practice)s, waiting = %(waiting)s, refused = %(refused)s, open = %(open)s, seen_at = clock_timestamp()"
        if not c.execute(f"update box.word set {says} where person_id = %(me)s and device = %(device)s and page = %(page)s returning id", values).fetchone() and not c.execute(
                f"""update box.word set page = %(page)s, {says} where id = (select id from box.word where person_id = %(me)s and device = %(device)s
                    and seen_at < clock_timestamp() - interval '1 minute' order by seen_at limit 1 for update skip locked) returning id""", values).fetchone():
            c.execute(f"""insert into box.word (school_id, person_id, device, page, mode, practice, waiting, refused, open)
                          values (%(school)s, %(me)s, %(device)s, %(page)s, %(mode)s, %(practice)s, %(waiting)s, %(refused)s, %(open)s)
                          on conflict (person_id, device, page) do update set {says}""", values)
    return Heard(at=datetime.now(UTC))


class Device(BaseModel):
    who: str
    state: Literal["here", "away", "closed"]
    since: datetime  # its last word
    waiting: int  # what it said then. away: it may hold more now, and nobody knows
    refused: int
    practice: bool  # away only because this person tries on the page how it is without line


def devices(rows: list[dict], now: datetime) -> list[Device]:
    """One entry for each device of each person, from the last words of its pages. All pages of a device share one store, so the newest word speaks for all of them.
    here: a page speaks now. away: a page was open and went silent without a goodbye. closed: the last page said goodbye."""
    by, out = defaultdict(list), []
    for r in rows:
        by[r["person_id"], r["device"]].append(r)
    for pages in by.values():
        pages.sort(key=lambda r: r["seen_at"], reverse=True)
        opened, gone = [p for p in pages if p["open"]], [p for p in pages if not p["open"]]
        speaking = [p for p in opened if p["seen_at"] > now - HERE and p["practice"] != "cut"]
        if speaking:
            state, word = "here", speaking[0]
        elif opened and not (gone and gone[0]["seen_at"] > opened[0]["seen_at"] + HERE):  # a goodbye later than that came from a page opened afterwards
            state, word = "away", opened[0]
        else:
            state, word = "closed", gone[0]
        out.append(Device(who=word["who"], state=state, since=word["seen_at"], waiting=word["waiting"], refused=word["refused"], practice=state == "away" and word["practice"] == "cut"))
    return sorted(out, key=lambda d: d.since, reverse=True)


# ---- what the pages show


class Asked(BaseModel):
    code: str
    choices: int


class Lesson(BaseModel):
    id: UUID
    class_name: str
    ended_at: datetime | None = None


class Mine(BaseModel):
    id: UUID
    session_id: UUID | None
    question: str
    choice: int
    made_at: datetime
    came_at: datetime
    clock_ok: bool
    after: UUID | None  # given after the end of this lesson: kept, but not counted in it


class Questions(BaseModel):
    lesson: Lesson | None  # the lesson that runs now in his class
    ended: Lesson | None  # the lesson that the page shows (`shown`), when it has ended
    questions: list[Asked]
    mine: list[Mine]


@router.get("/questions")
def questions(shown: UUID | None = None, me: Person = need("student")) -> Questions:
    """The practice questions, the lesson that runs now in the student's class (answers belong to it), and what has arrived of the student's answers. An open page asks
    every few seconds, so it notices by itself that a lesson begins or ends. `shown`: the lesson that the page shows; when it has ended, `ended` says since when."""
    with db.school(me) as c:
        lesson = c.execute("""select s.id, k.name as class_name from core.session s join core.class k on k.id = s.class_id
                              join core.class_student m on m.class_id = s.class_id and m.person_id = %s
                              where s.state in ('running', 'paused', 'taken_over') order by s.started_at desc nulls last limit 1""", (me.id,)).fetchone()
        ended = c.execute("""select s.id, k.name as class_name, s.ended_at from core.session s join core.class k on k.id = s.class_id
                             join core.class_student m on m.class_id = s.class_id and m.person_id = %s where s.id = %s and s.state = 'ended'""", (me.id, shown)).fetchone() if shown else None
        mine = c.execute("""select id, session_id, question, (answer->>'choice')::int as choice, made_at, came_at, clock_ok, named as after
                            from box.answer where person_id = %s order by came_at desc limit 200""", (me.id,)).fetchall()
    return Questions(lesson=lesson, ended=ended, questions=[Asked(code=k, choices=n) for k, n in PRACTICE.items()], mine=mine)


class Running(BaseModel):
    id: UUID
    class_name: str
    state: str
    ended_at: datetime | None
    mode: Mode
    answers: int
    late: int


class Sync(BaseModel):
    who: str
    device: str
    mode: Mode
    sent: int
    saved: int
    had: int
    later: int
    refused: int
    waiting: int
    practice: bool
    at: datetime


class Change(BaseModel):
    who: str
    class_name: str | None
    mode: Mode
    was: Mode | None
    rtt_ms: int | None
    loss: float | None
    kbps: int | None
    made_at: datetime
    came_at: datetime
    clock_ok: bool
    late: bool
    practice: bool


class Overview(BaseModel):
    since: datetime  # what is counted: the devices of the students of the lesson that spoke since it began; without a lesson in the last hours, the last three hours
    lesson: str | None  # the class of that lesson
    known: bool  # False: a device went silent, so nobody knows whether everything has arrived
    waiting: int  # what the devices that are not silent say they still hold
    here: int
    closed: int  # devices whose last page said goodbye. A page that comes back without a line may hold something again: so nobody says "all" of them
    closed_at: datetime | None  # the last goodbye of them
    away: int
    away_practice: int  # of them only practising
    devices: list[Device]  # those that are away, hold something, or have something that was not taken
    earlier: list[Device]  # the same, but last here before `since`: named, not counted
    last: datetime | None
    lessons: list[Running]
    rounds: list[Sync]
    changes: list[Change]


@router.get("/overview")
def overview(me: Person = need("teacher", "school_admin")) -> Overview:
    """For the teacher: has everything arrived? What the devices of the students of his lesson last said, and which of them went silent since it began, so that it is not known
    what they hold (what his own device holds stands on his own page; a device that went silent before the lesson is named and not counted); the lessons that run now in his classes or ended in the last hours, with their mode; the rounds, and the changes of the line. An administrator sees the whole school."""
    with db.school(me) as c:
        people = [*rights.students(c, me), me.id]
        groups = list(rights.classes(c, me)) if me.is_a("school_admin") else [r["id"] for r in c.execute(
            "select class_id as id from core.teaches where person_id = %(me)s union select id from core.class where in_charge = %(me)s", {"me": me.id}).fetchall()]
        rounds = c.execute("""select p.shown_name as who, r.device, r.mode, r.practice, r.sent, r.saved, r.had, r.later, r.refused, r.waiting, r.at from box.round r
                              join core.person p on p.id = r.person_id where r.person_id = any(%s::uuid[]) and r.at > clock_timestamp() - interval '7 days'
                              order by r.at desc limit 50""", (people,)).fetchall()
        now = datetime.now(UTC)
        given = c.execute("""select s.class_id, k.name as class_name, s.started_at, s.ended_at from core.session s join core.class k on k.id = s.class_id
                             where s.class_id = any(%s::uuid[]) and s.started_at <= %s and s.started_at > %s and (s.state in ('running', 'paused', 'taken_over') or s.state = 'ended' and s.ended_at > %s)
                             order by s.started_at desc""", (groups, now, now - LONG, now - LATELY)).fetchall()
        if me.is_a("school_admin") and any(r["ended_at"] is None for r in given):  # the office: every lesson that runs now
            given = [r for r in given if r["ended_at"] is None]
        else:  # a teacher gives one lesson at a time: the newest, also when an older one was never ended
            given = given[:1]
        since = min((r["started_at"] for r in given), default=now - LATELY)
        his = [r["id"] for r in c.execute("select distinct person_id as id from core.class_student where class_id = any(%s)", ([r["class_id"] for r in given],)).fetchall()] if given else [*rights.students(c, me)]
        told = devices(c.execute("""select w.person_id, p.shown_name as who, w.device, w.open, w.practice, w.waiting, w.refused, w.seen_at from box.word w
                                    join core.person p on p.id = w.person_id where w.person_id = any(%s::uuid[]) and w.seen_at > clock_timestamp() - interval '7 days'""", (his,)).fetchall(), now)
        said = [d for d in told if d.since >= since]
        lessons = c.execute("""select s.id, k.name as class_name, s.state, s.ended_at,
                                      (select count(*) from box.answer a where a.session_id = s.id) as answers,
                                      (select count(*) from box.answer a where a.session_id = s.id and coalesce(a.waited, a.came_at - a.made_at > interval '1 minute')) as late
                               from core.session s join core.class k on k.id = s.class_id
                               where s.class_id = any(%s::uuid[]) and (s.state in ('running', 'paused', 'taken_over') or s.state = 'ended' and s.started_at is not null and s.ended_at > now() - interval '3 hours')
                               order by s.ended_at desc nulls first, s.started_at desc limit 12""", (groups,)).fetchall()
        changes = c.execute("""select p.shown_name as who, k.name as class_name, l.mode, l.was, l.rtt_ms, l.loss, l.kbps, l.made_at, l.came_at, l.clock_ok, l.practice,
                                      coalesce(l.waited, l.came_at - l.made_at > interval '1 minute') as late
                               from box.line l join core.person p on p.id = l.person_id left join core.session s on s.id = l.session_id left join core.class k on k.id = s.class_id
                               where l.person_id = %s or l.session_id in (select id from core.session where class_id = any(%s::uuid[]))
                               order by l.made_at desc, l.came_at desc limit 30""", (me.id, groups)).fetchall()
        lessons = [r | {"mode": offers.mode(c, r["id"])} for r in lessons]
    away, matters = [d for d in said if d.state == "away"], lambda d: d.state == "away" or d.waiting or d.refused
    return Overview(since=since, lesson=", ".join(sorted({r["class_name"] for r in given})) or None, known=not away, waiting=sum(d.waiting for d in said if d.state != "away"), here=sum(d.state == "here" for d in said), closed=sum(d.state == "closed" for d in said),
                    closed_at=max((d.since for d in said if d.state == "closed"), default=None),
                    away=len(away), away_practice=sum(d.practice for d in away), devices=[d for d in said if matters(d)][:30], earlier=[d for d in told if d.since < since and matters(d)][:30],
                    last=max((d.since for d in said), default=None), lessons=lessons, rounds=rounds, changes=changes)
