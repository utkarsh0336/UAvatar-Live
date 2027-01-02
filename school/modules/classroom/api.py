"""The live classroom (module 2, tasks 2.1 to 2.4; PDF 2.1, 2.2, 5.3, 6.2, 7 and A1.5).

The human teacher starts a lesson for a class, the avatar teaches on the big screen, students join by code, QR, login or the teacher's yes and ask by voice,
text or picture, and the human teacher stops, mutes or takes over at any moment. The human teacher always has priority over the AI.
"""
from __future__ import annotations

import secrets
import threading
import time
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

import httpx
import psycopg
from fastapi import APIRouter, Query, Request, WebSocket
from fastapi.responses import FileResponse, Response, StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from school import db, events, rights
from school.languages import FIRST, Language, direction
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import answers, assistant, bridge, ear, helps, judge, live, manner, teacher, tongue, voice
from .says import AGAIN, GREETING, HELLO, NOT_SURE, asked_by, wants_again
from .teacher import Asked, Media, Reply

router = APIRouter()
for part in (manner, answers, helps, ear, assistant):
    router.include_router(part.router)

State = Literal["planned", "running", "paused", "taken_over", "ended"]
# Which change of state is possible. The human teacher may make all of them; the avatar and the line only stop a running lesson.
ALLOWED: dict[str, set[str]] = {"planned": {"running", "ended"}, "running": {"paused", "taken_over", "ended"}, "paused": {"running", "taken_over", "ended"},
                                "taken_over": {"paused", "ended"}, "ended": set()}
CODE_SIGNS = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # no 0, 1, I, L, O, U: a code is read from far away
PICTURES = {"again": "Please say that again.", "example": "Can you show me an example?", "not_understood": "I did not understand that.",
            "slower": "Please speak more slowly.", "help": "I need help."}


# --- what goes out ---------------------------------------------------------------------------------------------------------------------------------------------

class Clock(BaseModel):
    t: float
    """The second of the lesson now."""
    playing: bool
    wait: float = 0
    """It runs again after so many seconds: he answers a question meanwhile."""
    rate: float = 1
    """So many seconds of the lesson go by in one second. 0.85: the teacher has asked him to go slower."""


class Session(BaseModel):
    id: UUID
    state: State
    code: str
    class_id: UUID
    class_name: str
    grade: int
    lesson_id: UUID | None
    lesson_title: str
    avatar_name: str
    teacher: Literal["practice", "module1"]
    mine: bool
    """I am a teacher of this class and may lead the lesson."""
    joined: bool
    """I take part (students)."""
    muted: bool
    approval: bool
    """His answers wait for the teacher's yes."""
    mode: str
    language: str = FIRST
    """In which he gives this lesson: the board, his words and his answers."""
    clock: Clock
    present: int
    students: int
    students_may_use: bool
    answers: bool = True
    """The AI teacher answers questions in this school. False: UAvatar has switched that off, and every question goes to the human teacher."""
    planned_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None


class Choice(BaseModel):
    id: UUID
    name: str


class ClassChoice(Choice):
    grade: int
    students: int
    students_may_use: bool
    avatar_id: UUID | None = None  # who teaches this class: what the School Master chose for its grade (manner.py); the teacher may take another one of the school


class LessonChoice(Choice):
    grade: int
    subject: str
    language: str


class Slot(BaseModel):
    """One lesson of my timetable in the next days. With a session: what is planned for it."""
    day: date
    at: str
    until: str
    class_id: UUID
    class_name: str
    subject: str
    session_id: UUID | None = None
    lesson_title: str = ""


class Taught(BaseModel):
    lesson_id: UUID
    class_id: UUID
    day: date


class Faces(BaseModel):
    class_id: UUID
    names: list[str]


class LessonOut(BaseModel):
    id: UUID
    title: str
    language: str
    subject: str
    minutes: float
    steps: int
    lines: list[str]
    """What he writes on the board, line by line."""
    questions: int
    """How many questions of students he has an answer ready for."""
    languages: list[dict] = []
    """In which he can give it, its own first: {"language", "title", "own", "read_by", "changed"}. read_by "": nobody who speaks it as a mother tongue has read it yet."""


class Ahead(BaseModel):
    slots: list[Slot]
    faces: list[Faces]
    """The first students of each of my classes, for their initials on the page."""
    taught: list[Taught]
    """When each lesson was held last in each of my classes."""


class Today(BaseModel):
    classes: list[ClassChoice]
    lessons: list[LessonChoice]
    avatars: list[Choice]
    sessions: list[Session]


class Member(BaseModel):
    person_id: UUID
    name: str
    family: str = ""
    seat: str
    here: bool
    way: str
    named: bool
    hand_up: bool
    hand_at: datetime | None = None
    asked: int
    answers: int


class QuestionOut(BaseModel):
    id: UUID
    who: str
    """The name, or "" when it came from the room."""
    way: str
    text: str
    picture: str
    state: str
    proposal: list[str]
    note: str
    practice: str = ""
    own: list[str] = []
    """The answer for the page of this student in the own language, when that is not the language of the lesson."""
    own_language: str = ""
    at: datetime


class RoomOut(BaseModel):
    without: int
    """So many students of this class may not be heard: their parents have not said yes to the voice. A number and never a name, because this page is on the big screen."""


class TicketOut(BaseModel):
    ticket: str
    seconds: int


# --- what comes in ---------------------------------------------------------------------------------------------------------------------------------------------

class New(BaseModel):
    class_id: UUID
    lesson_id: UUID
    avatar_id: UUID | None = None
    day: date | None = None
    """For later: the day and the hour at the school. Without them: now."""
    at: str = Field("", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")
    language: Language | None = None
    """In which he gives it: one that the lesson has. Without it: the lesson's own."""


class InLanguage(BaseModel):
    language: Language


class HandOf(BaseModel):
    person_id: UUID


class Do(BaseModel):
    what: Literal["start", "stop", "go_on", "take_over", "give_back", "end", "back", "mute", "unmute", "approval_on", "approval_off", "skip", "slower", "usual"]
    step: str = Field("", max_length=40)


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class Join(BaseModel):
    code: str = Field(min_length=4, max_length=12)
    way: Literal["code", "qr"] = "code"


class Here(BaseModel):
    person_id: UUID
    way: Literal["teacher", "seat"] = "teacher"


class Question(BaseModel):
    person_id: UUID | None = None
    """Only from the teacher's device: the student whom the teacher lets speak. He answers this student by the name."""
    way: Literal["text", "picture"]
    text: str = Field("", max_length=500)
    picture: Literal["", "again", "example", "not_understood", "slower", "help"] = ""


class Decide(BaseModel):
    what: Literal["yes", "skip", "done"]


class Hand(BaseModel):
    up: bool


class Listening(BaseModel):
    on: bool


class TicketIn(BaseModel):
    session_id: UUID
    screen: Literal["board", "console", "student"]


# --- the session and its clock ---------------------------------------------------------------------------------------------------------------------------------

READ = """select s.id, s.school_id, s.state, s.class_id, s.lesson_id, s.avatar_id, s.teacher_id, s.mode, s.planned_at, s.started_at, s.ended_at,
                 k.name as class_name, k.grade, coalesce(o.title, l.title, '') as lesson_title, coalesce(o.body, l.body) as body, coalesce(w.language, '') as chosen, coalesce(a.name, '') as avatar_name, coalesce(a.trainer_id, '') as trainer_id,
                 r.code, r.teacher, r.position, r.since, r.muted, r.approval, r.skipped,
                 coalesce(w.spoken, '') as spoken, coalesce(w.rate, 1) as rate, coalesce(w.held, '') as held, coalesce(w.praised, '') as praised,
                 (select count(*) from classroom.participant p where p.session_id = s.id) as present,
                 (select count(*) from core.class_student x where x.class_id = s.class_id) as students
          from core.session s join classroom.run r on r.session_id = s.id left join classroom.talk w on w.session_id = s.id join core.class k on k.id = s.class_id
          left join core.lesson l on l.id = s.lesson_id left join core.avatar a on a.id = s.avatar_id
          left join languages.lesson o on o.lesson_id = s.lesson_id and o.language = nullif(w.language, '')"""  # the words in the language of this class (module 7)

_scripts: dict[tuple, tuple[float, dict]] = {}


def the_script(row: dict) -> dict:
    """The lesson as the screens play it, kept for a minute: reading his folder for every call would be slow. One that he has spoken and whose sounds could not be read is kept for
    two seconds: else the class would be silent for that minute."""
    key = (str(row["id"]), tuple(row["skipped"] or ()), row["spoken"], row["chosen"])
    now = datetime.now(UTC).timestamp()
    if key in _scripts and now - _scripts[key][0] < 60:
        return _scripts[key][1]
    media = Media(row["trainer_id"]) if row["trainer_id"] else None
    look = media.look() if media else {"clips": {}, "poses": {}, "lesson": "", "name": "", "ai": True, "own_voice": False, "found": False}
    made = teacher.script(row["body"] or {}, look, media, list(row["skipped"] or ()), row["spoken"])
    made["look"] = look | {"sayings": made["sayings"]}
    for i, step in enumerate(made["steps"]):  # a question that a student can answer: with choices where the answer is a number. Which one is right is never sent
        if step["event"] == "ask.class" and (want := judge.expected(made["steps"], i)):
            step["answer"] = {"choices": want.choices}
    for old in [k for k, (at, _) in list(_scripts.items()) if now - at >= 60]:  # else every lesson of the year stays in the memory
        _scripts.pop(old, None)
    _scripts[key] = (now if made["voice"] or not row["spoken"] else now - 58, made)
    return made


TWO_CLOCKS = 0.1  # seconds: the database notes when he goes on, and this service reads it with its own clock, which can be a little behind. So short a wait is none


def clock(row: dict, at: datetime | None = None) -> Clock:
    at = at or datetime.now(UTC)
    length = the_script(row)["length"] if row["body"] else 0
    t, wait, playing = float(row["position"]), 0.0, False
    if row["state"] == "running" and row["since"] is not None:
        gone = (at - row["since"]).total_seconds()
        playing = True
        if gone >= 0:
            t += gone * row["rate"]
        elif gone < -TWO_CLOCKS:
            wait = -gone
    t = min(t, length)
    return Clock(t=round(t, 3), playing=playing and t < length, wait=round(wait, 3), rate=row["rate"])


def taken_up(row: dict, t: float) -> float:
    """Where he takes the lesson up again after a break at this second: at the beginning of the sentence in which he was interrupted, as a person does. So half a line never
    stays on the board meanwhile ("x = 1" of "x = 15 / 3" would be a wrong result). A sentence that is all but over counts as said."""
    step = next((s for s in reversed(the_script(row)["steps"]) if s["start"] <= t), None)
    if not step or t >= step["start"] + step["seconds"]:
        return t
    return step["start"] if t < step["start"] + step["seconds"] - 0.3 else step["start"] + step["seconds"]


def find(c, me: Person, session_id: object, lead: bool = False) -> dict:
    """The session, if this person may see it. lead: only a teacher of its class. What may not be seen is answered like what does not exist."""
    row = c.execute(f"{READ} where s.id = %s", (str(session_id),)).fetchone()
    if not row:
        raise Refused(404, "There is no such lesson.", code="no_session")
    teaches = me.is_a("teacher", "school_admin") and str(row["class_id"]) in rights.classes(c, me)
    sits = me.is_a("student") and bool(c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (row["class_id"], me.id)).fetchone())
    if not (teaches or sits) or (lead and not (teaches and me.is_a("teacher"))):
        raise Refused(404, "There is no such lesson.", code="no_session")
    if sits and not teaches and not rights.students_may_use(c, row["class_id"]):
        # Too young for the AI: such a student does not join, ask, watch or get a ticket. Only the teacher works with the avatar there.
        raise Refused(403, "In your class only the teacher works with the AI teacher.", code="not_for_class")
    return row


def he_answers(c, school: object) -> bool:
    """May the AI teacher answer the questions of a class in this school (UAvatar's switch "assistant")? Asked at each question and again before he speaks, so that an off in the
    middle of a lesson counts at once. What is no answer to a question stays: the lesson, his praise, and what the human teacher asks of him (helps.py)."""
    return bool(ask("licences.allows", c, str(school), "assistant", stand_in=True))


def no_answers() -> Refused:
    return Refused(409, "The AI teacher does not answer questions in your school now.", "Please answer this question yourself. UAvatar can switch his answers on.", code="no_answers")


def view(c, me: Person, row: dict) -> Session:
    teaches = me.is_a("teacher") and str(row["class_id"]) in rights.classes(c, me)
    joined = bool(c.execute("select 1 from classroom.participant where session_id = %s and person_id = %s", (row["id"], me.id)).fetchone())
    return Session(id=row["id"], state=row["state"], code=row["code"], class_id=row["class_id"], class_name=row["class_name"], grade=row["grade"], lesson_id=row["lesson_id"],
                   lesson_title=row["lesson_title"], avatar_name=row["avatar_name"], teacher=row["teacher"], mine=teaches, joined=joined, muted=row["muted"], approval=row["approval"],
                   mode=row["mode"], language=(row["body"] or {}).get("language", FIRST), clock=clock(row), present=row["present"], students=row["students"], students_may_use=rights.students_may_use(c, row["class_id"]),
                   answers=he_answers(c, me.school_id), planned_at=row["planned_at"], started_at=row["started_at"], ended_at=row["ended_at"])


def change(c, me: Person, row: dict, to: str, by: Literal["teacher", "avatar", "line"] = "teacher") -> dict:
    """The one place where the state of a session changes. It refuses what is not possible. The human teacher always wins: the avatar and the line
    may only stop a running lesson, never start it again, end it, or take it back from the teacher."""
    was = row["state"]
    if to not in ALLOWED[was] or (by != "teacher" and not (was == "running" and to == "paused")):
        raise Refused(409, f"A lesson that is {was.replace('_', ' ')} cannot become {to.replace('_', ' ')}.", code="not_now")
    now = datetime.now(UTC)
    t = clock(row, now).t
    if was == "running" and to in ("paused", "taken_over"):
        t = taken_up(row, t)
    since = now if to == "running" else None
    try:
        c.execute("""update core.session set state = %s, started_at = coalesce(started_at, case when %s = 'running' then %s end), ended_at = case when %s = 'ended' then %s end
                     where id = %s""", (to, to, now, to, now, row["id"]))
    except psycopg.errors.CheckViolation:  # module 21's wall (lessons.only_approved): the lesson was withdrawn or is not approved
        raise Refused(409, "This lesson is not approved (any more).", "Choose an approved lesson, or approve this one on the page Lessons.", code="lesson_not_approved") from None
    c.execute("update classroom.run set position = %s, since = %s where session_id = %s", (t, since, row["id"]))
    if was == "planned" and to == "running":
        events.record(c, me, "session.started", session=str(row["id"]), data={"mode": row["mode"]})
    events.record(c, me, "session.state", session=str(row["id"]), data={"from": was, "to": to, "by": by})
    if to == "ended":
        ask("learning.lesson_over", c, str(row["id"]), stand_in=0)
    fresh = c.execute(f"{READ} where s.id = %s", (row["id"],)).fetchone()
    live.send(c, row["id"], "state", {"state": to, "by": by, "muted": fresh["muted"], "approval": fresh["approval"], "clock": clock(fresh, now).model_dump()})
    return fresh


def afterwards(work, *args) -> None:
    """The avatar's service hears of it after the screens: when that service hangs, the class does not wait for it."""
    def run() -> None:
        try:
            work(*args)
        except Exception:  # noqa: BLE001 - the class goes on without it
            teacher.log.exception("the avatar's service did not take it")
    threading.Thread(target=run, daemon=True).start()


def new_code(c) -> str:
    for _ in range(20):
        code = "".join(secrets.choice(CODE_SIGNS) for _ in range(6))
        if not c.execute("select 1 from classroom.run where code = %s", (code,)).fetchone():
            return code
    raise Refused(503, "No free code was found. Try it again.", code="mistake")


# --- the teacher: plan, start and lead -----------------------------------------------------------------------------------------------------------------------

@router.get("/today")
def today(me: Person = need("teacher")) -> Today:
    """What the teacher can start: the own classes, the approved lessons, the avatars of the school, and the lessons of today."""
    with db.school(me) as c:
        mine = list(rights.classes(c, me))
        classes = c.execute("""select k.id, k.name, k.grade, (select count(*) from core.class_student s where s.class_id = k.id) as students
                               from core.class k where k.id = any(%s::uuid[]) and (k.in_charge = %s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %s))
                                 and (k.year_id = masters.this_year() or masters.this_year() is null)
                               order by k.name""", (mine, me.id, me.id)).fetchall()
        lessons = c.execute("""select l.id, l.title as name, l.grade, s.name as subject, l.language from core.lesson l join core.subject s on s.id = l.subject_id
                               where l.state = 'approved' order by l.title""").fetchall()
        avatars = c.execute("select id, name from core.avatar where active order by name").fetchall()
        rows = c.execute(f"""{READ} where s.class_id = any(%s::uuid[]) and (s.state <> 'ended' or s.ended_at > now() - interval '1 day') order by s.planned_at desc nulls last limit 20""",
                         ([str(k["id"]) for k in classes],)).fetchall()
        return Today(classes=[ClassChoice(**k, students_may_use=rights.students_may_use(c, k["id"]), avatar_id=manner.of(c, k["id"])["avatar_id"]) for k in classes], lessons=lessons, avatars=avatars,
                     sessions=[view(c, me, r) for r in rows])


SLOW = 0.85  # "slower": his voice stays as high as it is, the page plays it so (preservesPitch)
AHEAD = 60  # days: a lesson is not planned for later than that


@router.get("/ahead")
def ahead(days: int = Query(7, ge=1, le=14), me: Person = need("teacher")) -> Ahead:
    """My lessons of the next days from the timetable, first the next one, each with the lesson that is planned for it; and what is planned for an hour that is not in the timetable."""
    with db.school(me) as c:
        zone = c.execute("select time_zone from core.school").fetchone()["time_zone"]
        # as they really take place: moved and cancelled lessons, who stands in, holidays (masters.planned of module 18)
        slots = c.execute("""select t.day, to_char(t.starts, 'HH24:MI') as at, to_char(t.starts + t.minutes * interval '1 minute', 'HH24:MI') as until,
                                    k.id as class_id, k.name as class_name, j.name as subject
                             from masters.planned((now() at time zone %(zone)s)::date, (now() at time zone %(zone)s)::date + %(days)s) t
                             join core.class k on k.id = t.class_id join core.subject j on j.id = t.subject_id
                             where t.happens and t.person_id = %(me)s and t.day + t.starts > now() at time zone %(zone)s order by 1, 2, k.name""", {"zone": zone, "days": days, "me": me.id}).fetchall()
        planned = c.execute("""select s.id as session_id, (s.planned_at at time zone %(zone)s)::date as day, to_char(s.planned_at at time zone %(zone)s, 'HH24:MI') as at,
                                      s.class_id, k.name as class_name, j.name as subject, coalesce(l.title, '') as lesson_title
                               from core.session s join core.class k on k.id = s.class_id join core.subject j on j.id = s.subject_id left join core.lesson l on l.id = s.lesson_id
                               where s.teacher_id = %(me)s and s.state = 'planned' and s.planned_at > now()
                                 and (s.planned_at at time zone %(zone)s)::date <= (now() at time zone %(zone)s)::date + %(days)s""", {"zone": zone, "days": days, "me": me.id}).fetchall()
        by = {(s["day"], s["at"], s["class_id"]): s for s in slots}
        for p in planned:
            by[p["day"], p["at"], p["class_id"]] = {"until": ""} | by.get((p["day"], p["at"], p["class_id"]), {}) | p
        taught = c.execute("""select lesson_id, class_id, max((started_at at time zone %s)::date) as day from core.session
                              where teacher_id = %s and state = 'ended' and started_at is not null and lesson_id is not null group by 1, 2""", (zone, me.id)).fetchall()
        faces = c.execute("""select k.id as class_id, array(select p.shown_name || ' ' || p.family_name from core.class_student x join core.person p on p.id = x.person_id
                                                            where x.class_id = k.id and p.left_on is null order by nullif(x.seat, ''), p.shown_name limit 5) as names
                             from core.class k where k.in_charge = %(me)s or exists (select from core.teaches t where t.class_id = k.id and t.person_id = %(me)s)""", {"me": me.id}).fetchall()
        return Ahead(slots=[Slot(**by[k]) for k in sorted(by, key=lambda k: (k[0], k[1], by[k]["class_name"]))], faces=faces, taught=taught)


@router.get("/lessons/{id}")
def approved_lesson(id: UUID, language: Language | None = None, me: Person = need("teacher")) -> LessonOut:
    """An approved lesson before it is given: how long it is, what he writes, and in which languages he can give it. Its text, facts and book are on the pages of module 21."""
    with db.school(me) as c:
        row = c.execute("""select l.id, l.title, l.language, s.name as subject, l.body from core.lesson l join core.subject s on s.id = l.subject_id
                           where l.id = %s and l.state = 'approved'""", (id,)).fetchone()
        has = ask("languages.of_lesson", c, str(id), stand_in=[]) if row else []
        other = in_language(c, id, language, has) if row and language else ""
        words = ask("languages.words_of", c, str(id), other or row["language"], stand_in=None) if row else None
    if not row:
        raise Refused(404, "There is no such approved lesson.", "Choose a lesson that is approved.", code="no_lesson")
    body = row.pop("body") or {}
    if other:
        body, row = words, row | {"title": words["title"], "language": other}
    made = teacher.script(body, {"clips": {}, "poses": {}, "lesson": ""}, None, [])
    lines = ["".join(p["write"] for p in s["parts"]).strip() for s in made["steps"]]
    return LessonOut(**row, minutes=round(made["length"] / 60, 1), steps=len(made["steps"]), lines=[x for x in lines if x], languages=has,
                     questions=len(body.get("questions") or (words or {}).get("questions", [])))


def in_language(c, lesson_id: object, language: str, has: list[dict] | None = None) -> str:
    """What classroom.talk.language holds for this choice: "" for the lesson's own. Only a language in which this lesson has its words as they are now."""
    has = ask("languages.of_lesson", c, str(lesson_id), stand_in=[]) if has is None else has
    found = next((x for x in has if x["language"] == language), None)
    if not found or found["changed"]:
        own = c.execute("select language from core.lesson where id = %s", (lesson_id,)).fetchone()
        if not found and own and own["language"] == language:
            return ""
        raise Refused(409, "This lesson has no words in this language.", "Choose another language.", code="no_words", field="language")
    return "" if found["own"] else language


def _when(c, new: New) -> datetime:
    """The moment for which a lesson is planned: now, or a day and an hour at the school."""
    if not new.day or not new.at:
        return datetime.now(UTC)
    row = c.execute("""select at, at < now() as past, at > now() + %s * interval '1 day' as far,
                              exists (select from core.session s where s.class_id = %s and s.state = 'planned' and s.planned_at = at) as taken
                       from (select (%s::date + %s::time) at time zone time_zone as at from core.school) x""", (AHEAD, new.class_id, new.day, new.at)).fetchone()
    if row["past"] or row["far"]:
        raise Refused(422, "A lesson can be planned for a time from now to 60 days ahead.", "Choose another day or hour.", code="wrong_time", field="day")
    if row["taken"]:
        raise Refused(409, "The class already has a lesson planned for this time.", "Take it back first, or choose another time.", code="time_taken")
    return row["at"]


@router.post("/sessions", status_code=201)
def plan(new: New, me: Person = need("teacher")) -> Session:
    with db.school(me) as c:
        rights.sees_class(c, me, new.class_id)
        lesson = c.execute("select id, subject_id from core.lesson where id = %s and state = 'approved'", (new.lesson_id,)).fetchone()
        if not lesson:
            raise Refused(404, "There is no such approved lesson.", "Choose a lesson that is approved.", code="no_lesson")
        avatar = c.execute("select id, trainer_id from core.avatar where active and (%s::uuid is null or id = %s) order by id = %s desc nulls last, id limit 1",
                           (new.avatar_id, new.avatar_id, manner.of(c, new.class_id)["avatar_id"])).fetchone()
        if not avatar:
            raise Refused(404, "This school has no such avatar.", code="no_avatar")
        grade = (c.execute("select grade from core.class where id = %s", (new.class_id,)).fetchone() or {}).get("grade")
        if not ask("masters.teaches", c, avatar["id"], lesson["subject_id"], grade, stand_in=True):
            raise Refused(409, "This AI teacher may not teach this subject or this grade in your school.", "Choose another one, or ask the office of your school.", code="not_his_subject")
        if not ask("safety.may", c, "teach", stand_in=True):
            raise Refused(403, "Your school has switched the AI teacher off in lessons.", "The office of your school can switch it on.", code="school_off")
        if not ask("licences.allows", c, me.school_id, "session", stand_in=True):
            raise Refused(403, "The licence of the school does not allow a lesson with the avatar now.", "Ask the administrator of your school.", code="no_licence")
        session = c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, avatar_id, lesson_id, mode, state, planned_at)
                               values (%s, %s, %s, %s, %s, %s, 'online', 'planned', %s) returning id""",
                            (me.school_id, new.class_id, lesson["subject_id"], me.id, avatar["id"], lesson["id"], _when(c, new))).fetchone()["id"]
        mode = ask("box.mode", c, str(session), stand_in="online")
        if mode != "online":
            c.execute("update core.session set mode = %s where id = %s", (mode, session))
        kind = teacher.chosen(avatar["trainer_id"]).kind
        # approval on: an answer to a student's question reaches the class only after the teacher's yes (PDF 2.2). The teacher may switch it off.
        c.execute("insert into classroom.run (school_id, session_id, code, teacher, approval) values (%s, %s, %s, %s, true)", (me.school_id, session, new_code(c), kind))
        events.audit(c, me, "session.planned", str(session))
        if new.language and (other := in_language(c, lesson["id"], new.language)):
            talk(c, {"id": session}, language=other)
        row = find(c, me, session, lead=True)
        out = view(c, me, row)
        pace = voice.pace_of(c, row["trainer_id"])
    speaks(me, row, pace)
    return out


@router.put("/sessions/{id}/language")
def in_which_language(id: UUID, what: InLanguage, me: Person = need("teacher")) -> Session:
    """Before the lesson begins: he gives it in this language. The board and his words follow; the sums on the board are the same in every language."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        if row["state"] != "planned":
            raise Refused(409, "The language can be chosen before the lesson begins.", code="not_now")
        other = in_language(c, row["lesson_id"], what.language)
        if other != row["chosen"]:
            talk(c, row, language=other, spoken="")
            events.audit(c, me, "session.language", str(id), language=what.language)
            live.send(c, row["id"], "script", {"voice": False})
            row = find(c, me, id, lead=True)
        out, pace = view(c, me, row), voice.pace_of(c, row["trainer_id"])
    live.ring(str(id))
    speaks(me, row, pace)
    return out


def talk(c, row: dict, **what) -> None:
    """One or more words of classroom.talk for this class: spoken, rate, held, praised, language."""
    names = list(what)
    # the running class first, here as everywhere (live.send writes it too): in another order "start" and the moment in which his voice is ready waited for each other, and the click was an error
    c.execute("select 1 from classroom.run where session_id = %s for update", (row["id"],))
    c.execute(f"""insert into classroom.talk (school_id, session_id, {', '.join(names)}) select school_id, session_id, {', '.join(['%s'] * len(names))} from classroom.run where session_id = %s
                  on conflict (session_id) do update set {', '.join(f'{n} = excluded.{n}' for n in names)}""", (*what.values(), row["id"]))


def speaks(me: Person, row: dict, pace: float) -> None:
    """His service speaks this lesson beforehand, in the background. The class plays it from the moment it is ready; until then, and without that service, it has the words."""
    if row["trainer_id"] and row["body"]:
        def run() -> None:
            if not voice.by_himself(row["trainer_id"], row["body"]):
                voice.follow(row["trainer_id"], str(row["lesson_id"]), row["body"], pace, lambda told: spoken_now(me, str(row["id"]), told["folder"]))
        afterwards(run)


def spoken_now(me: Person, session: str, folder: str) -> None:
    """The lesson is ready in his voice: all screens play it. In a class that runs he begins the sentence again, because the times of the lesson are now those of his voice."""
    with db.school(me) as c:
        c.execute("select 1 from classroom.run where session_id = %s for update", (session,))
        row = c.execute(f"{READ} where s.id = %s", (session,)).fetchone()
        if not row or row["state"] == "ended" or row["spoken"] == folder:
            return
        t = clock(row).t
        step = next((s for s in reversed(the_script(row)["steps"]) if s["start"] <= t), None)
        talk(c, row, spoken=folder)
        row = c.execute(f"{READ} where s.id = %s", (session,)).fetchone()
        again = next((s["start"] for s in the_script(row)["steps"] if step and s["id"] == step["id"]), 0.0)
        # while he answers (the lesson goes on later by itself) the moment at which it goes on stays
        c.execute("update classroom.run set position = %s, since = greatest(since, clock_timestamp()) where session_id = %s", (again if t > 0 else 0.0, session))
        live.send(c, session, "script", {"voice": True})
        live.send(c, session, "clock", clock(c.execute(f"{READ} where s.id = %s", (session,)).fetchone()).model_dump())
    live.ring(session)


@router.get("/sessions/{id}")
def one(id: UUID, me: Person = need("teacher", "school_admin", "student")) -> Session:
    with db.school(me) as c:
        return view(c, me, find(c, me, id))


@router.post("/sessions/{id}/do")
def do(id: UUID, what: Do, me: Person = need("teacher")) -> Session:
    """One button of the console. Stop, take over and end reach the screens first; the avatar's service hears of it afterwards."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        avatar = teacher.by_kind(row["teacher"], row["trainer_id"] or "eitan")
        sid, act = str(row["id"]), what.what
        if act == "start":
            # module 12: asked again before each start, not only when planning: the licence may have ended, or the hours of the month be used up, since then
            if not ask("licences.allows", c, me.school_id, "session", stand_in=True):
                raise Refused(403, "The licence of the school does not allow a lesson with the avatar now.", "Ask the administrator of your school.", code="no_licence")
            pace = voice.pace_of(c, row["trainer_id"])
            # the words may have been changed since the lesson was planned: only what he says now counts
            told = voice.ready(row["trainer_id"], str(row["lesson_id"]), row["body"], pace) if row["trainer_id"] and row["body"] else None
            if (told["folder"] if told else "") != row["spoken"]:
                talk(c, row, spoken=told["folder"] if told else "")
                live.send(c, sid, "script", {"voice": bool(told)})
                row = find(c, me, id, lead=True)
            if not told:
                speaks(me, row, pace)
            row = change(c, me, row, "running")
            later = (avatar.start, sid, row["body"] or {}, 0.0)
        elif act == "stop":
            t = clock(row).t
            row = change(c, me, row, "paused")
            later = (avatar.pause, sid, t)
        elif act == "go_on":
            row = change(c, me, row, "running")
            later = (avatar.go_on, sid)
        elif act == "take_over":
            t = clock(row).t
            row = change(c, me, row, "taken_over")
            helps.over(sid)
            later = (avatar.pause, sid, t)
        elif act == "give_back":
            row = change(c, me, row, "paused")
            later = None
        elif act == "end":
            row = change(c, me, row, "ended")
            later = (avatar.stop, sid)
        elif act in ("mute", "unmute"):
            c.execute("update classroom.run set muted = %s where session_id = %s", (act == "mute", sid))
            events.audit(c, me, "session.muted" if act == "mute" else "session.unmuted", sid)
            live.send(c, sid, "muted", {"on": act == "mute"})
            later = (avatar.mute, sid, act == "mute")
        elif act in ("approval_on", "approval_off"):
            c.execute("update classroom.run set approval = %s where session_id = %s", (act == "approval_on", sid))
            events.audit(c, me, "session.approval", sid, on=act == "approval_on")
            live.send(c, sid, "approval", {"on": act == "approval_on"}, to="teacher")
            later = None
        elif act == "back":
            if row["state"] == "ended":
                raise Refused(409, "The lesson has ended.", code="not_now")
            t, steps = clock(row).t, the_script(row)["steps"]
            here = max((i for i, s in enumerate(steps) if s["start"] <= t), default=0)
            to = steps[here]["start"] if steps and (t - steps[here]["start"] > 1.5 or here == 0) else steps[here - 1]["start"] if steps else 0
            c.execute("update classroom.run set position = %s, since = case when since is null then null else clock_timestamp() end where session_id = %s", (to, sid))
            live.send(c, sid, "clock", clock(find(c, me, id)).model_dump())
            later = (avatar.back, sid, to)
        elif act in ("slower", "usual"):
            if row["state"] == "ended":
                raise Refused(409, "The lesson has ended.", code="not_now")
            t, rate = clock(row).t, SLOW if act == "slower" else 1.0
            c.execute("update classroom.run set position = %s, since = greatest(since, clock_timestamp()) where session_id = %s", (t, sid))
            talk(c, row, rate=rate)
            live.send(c, sid, "clock", clock(find(c, me, id)).model_dump())
            later = None
        else:  # skip: the next step, or the one named. Skipping the step that plays now goes on with the following one.
            steps = the_script(row)["steps"]
            t = clock(row).t
            here = max((i for i, s in enumerate(steps) if s["start"] <= t), default=-1)
            step = what.step or (steps[here + 1]["id"] if here + 1 < len(steps) else "")
            if step not in [s["id"] for s in steps[max(here, 0):]]:
                raise Refused(409, "This part of the lesson is over or does not exist.", code="not_now")
            gone = next(s for s in steps if s["id"] == step)
            now_t = gone["start"] if gone["start"] <= t else t
            c.execute("update classroom.run set skipped = array_append(skipped, %s), position = %s, since = case when since is null then null else clock_timestamp() end where session_id = %s",
                      (step, now_t, sid))
            events.audit(c, me, "session.skipped", sid, step=step)
            live.send(c, sid, "script", {"skipped": step})
            live.send(c, sid, "clock", clock(find(c, me, id)).model_dump())
            later = None
        out = view(c, me, find(c, me, id))
    live.ring(sid)
    if later:
        afterwards(*later)
    if act == "end":
        bridge.over(sid)
        helps.over(sid)
    elif act in ("start", "go_on") and row["teacher"] == "module1":
        afterwards(bridge.join, me, sid, row["trainer_id"])
    return out


@router.post("/sessions/{id}/say")
def say(id: UUID, said: Say, me: Person = need("teacher")) -> Session:
    """A sentence that the teacher gives the avatar: he says it to the class, now. The lesson waits meanwhile. Without a voice it is shown as his caption."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        if row["state"] == "ended":
            raise Refused(409, "The lesson has ended.", code="not_now")
        pace = voice.pace_of(c, row["trainer_id"])
    parts = spoken_live(row, [{"text": said.text, "audio": ""}], pace)
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        if row["state"] == "ended":
            raise Refused(409, "The lesson has ended.", code="not_now")
        speak(c, row, parts, "teacher")
        out = view(c, me, find(c, me, id))
    live.ring(str(id))
    return out


def spoken_live(row: dict, parts: list[dict], pace: float, patience: float = 6.0, manner: str = "") -> list[dict]:
    """These sentences with his voice, in the voice in which he gives this lesson. It waits for the first two, so that the class hears him at once; the others follow while he speaks.
    `manner`: what this moment adds to the tone: "warm". Without it every word is "clear" in a class for which the teacher has asked him to go slower."""
    made = the_script(row)
    avatar = teacher.by_kind(row["teacher"], row["trainer_id"] or "eitan")
    parts = bridge.voiced(avatar, str(row["id"]), parts, made["language"], own=made["voice"] != "practice", pace=pace, manner=manner or ("clear" if row["rate"] < 1 else ""))
    first, _ = bridge.seconds(str(row["id"]), parts[:2], patience)
    return first + parts[2:]


def speak(c, row: dict, parts: list[dict], by: str, asked: str = "", question: str = "", **more) -> None:
    """He says these sentences to the class now, and the lesson goes on afterwards where he was. `by`: who wants it, "teacher" or "reminder". In a lesson that
    stands still he says them too: the teacher has asked for it."""
    deliver(c, row, question or f"{by}-{teacher.new_id()}", {"parts": parts, "sure": True, "by": by} | more, asked)


@router.post("/ticket")
def ticket(wanted: TicketIn, me: Person = need("teacher", "student")) -> TicketOut:
    """For the WebSocket /classroom/live/<session>: valid once and for 30 seconds. The big screen and the console only for a teacher of the class."""
    with db.school(me) as c:
        find(c, me, wanted.session_id, lead=wanted.screen != "student")
        if wanted.screen == "student" and not me.is_a("student"):
            raise Refused(403, "This screen is for students.", code="no_right")
    return TicketOut(ticket=live.ticket(me, str(wanted.session_id), wanted.screen), seconds=live.TICKET_SECONDS)


@router.websocket("/live/{session}")
async def channel(socket: WebSocket, session: UUID, ticket: str = Query(""), after: int = Query(0)) -> None:
    await live.serve(socket, str(session), ticket, after)


@router.get("/sessions/{id}/script")
def lesson_script(id: UUID, me: Person = need("teacher", "school_admin", "student")) -> dict:
    """The lesson as the screens play it, with what is seen and heard of the avatar. Paths of his files go to /teacher/<path> of this session."""
    with db.school(me) as c:
        row = find(c, me, id)
        made = the_script(row)
        # a student whose pages are in another language reads in it what he says, where the lesson has the words (module 7)
        reads = ask("languages.of", c, me.id, stand_in=made["language"]) if me.is_a("student") else made["language"]
        said = ask("languages.subtitles", c, row["lesson_id"], reads, stand_in={}) if reads != made["language"] else {}
    look = made["look"]
    filmed = {s["text"] for f in made["films"] for s in f["sentences"]}
    practice = [w for w, on in (("clock", row["teacher"] == "practice"), ("voice", made["voice"] == "practice"), ("silent", not made["voice"]), ("lips", not made["films"]), ("films", bool(made["films"])),
                                ("answers", bool(made["films"]) and not all(a in filmed for q in made["questions"] for a in q["answer"])), ("pictures", not look["found"])) if on]
    can = teacher.by_kind(row["teacher"], row["trainer_id"] or "eitan").can()
    return {k: v for k, v in made.items() if k not in ("look", "questions", "sayings")} | {
        "own": {"language": reads, "direction": direction(reads), "said": said} if said else None,
        "teacher": {"name": row["avatar_name"] or look["name"], "ai": True, "kind": row["teacher"], "clips": look["clips"], "poses": look["poses"], "tips": look.get("tips", {}),
                    "heads": look.get("heads", {}), "practice": practice, "hears": made["language"] in can.get("hears", [])} | ({"this_pc": here} if (here := teacher.of_this_pc(can, made["language"])) else {})}


@router.get("/sessions/{id}/teacher/{path:path}")
def teacher_file(id: UUID, path: str, request: Request, me: Person = need("teacher", "school_admin", "student")):
    """A picture, clip or sound of the avatar of this session, from module 1: its service, or its private folder on this PC. Nothing of it is in git."""
    with db.school(me) as c:
        row = find(c, me, id)
    if not row["trainer_id"]:
        raise Refused(404, "This file does not exist.", code="no_file")
    if path.startswith(bridge.LIVE):  # a sentence that was spoken just now: it lives only in the memory of this service
        if (wav := bridge.sound(str(row["id"]), path)) is None:
            raise Refused(404, "This file does not exist.", code="no_file")
        return Response(wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})
    media = Media(row["trainer_id"])
    if path.startswith("school/") and not (row["spoken"] and path.startswith(row["spoken"]) and path.endswith(".wav")):
        raise Refused(404, "This file does not exist.", code="no_file")  # only the sounds of this class: in lesson.json stand the answers to his questions
    if (file := media.path(path)) is not None:
        return FileResponse(file, headers={"Cache-Control": "private, max-age=3600"})
    if address := media.remote(path):
        def stream():
            with httpx.stream("GET", address, headers={"range": request.headers.get("range", "")} if request.headers.get("range") else None, timeout=10) as answer:
                yield from answer.iter_bytes()
        return StreamingResponse(stream(), media_type="application/octet-stream")
    raise Refused(404, "This file does not exist.", code="no_file")


@router.get("/sessions/{id}/qr")
def qr(id: UUID, address: str = Query(max_length=300, pattern=r"^https?://[\w.:\[\]-]+(/[\w./-]*)?$"), me: Person = need("teacher")) -> Response:
    """The QR to join: the address of the pages with the code of the session. Scanned with a phone, it opens the page to join."""
    import io

    import segno
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
    made = segno.make(f"{address}#/classroom/join/{row['code']}", error="m")
    out = io.BytesIO()  # as a file of its own, with its namespace: an <img> shows only such an SVG
    made.save(out, kind="svg", scale=8, border=2, dark="#1d1530", light="#ffffff", omitsize=True, xmldecl=False)
    return Response(out.getvalue(), media_type="image/svg+xml")


# --- who is there -----------------------------------------------------------------------------------------------------------------------------------------------

@router.get("/sessions/{id}/people")
def people(id: UUID, me: Person = need("teacher")) -> list[Member]:
    """The class with the seat plan: who is here, how, whether the avatar may say the name, and what each one did. Taking part is counted from what a student did,
    never as attention or mood (whether a head is turned to the lesson is module 10, task 10.3)."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        return c.execute("""select x.person_id, p.shown_name as name, p.family_name as family, x.seat, q.id is not null as here, coalesce(q.way, '') as way, coalesce(q.named, false) as named,
                                   coalesce(q.hand_up, false) as hand_up, case when q.hand_up then q.hand_at end as hand_at,
                                   (select count(*) from classroom.question a where a.session_id = %(s)s and a.person_id = x.person_id) as asked,
                                   (select count(*) from core.event e where e.session_id = %(s)s and e.person_id = x.person_id and e.kind = 'answer.given')
                                     + (select count(*) from classroom.answer w where w.session_id = %(s)s and w.person_id = x.person_id) as answers
                            from core.class_student x join core.person p on p.id = x.person_id
                            left join classroom.participant q on q.session_id = %(s)s and q.person_id = x.person_id
                            where x.class_id = %(k)s order by nullif(x.seat, ''), p.shown_name""", {"s": row["id"], "k": row["class_id"]}).fetchall()


def enter(c, me: Person, row: dict, student: str, way: str, by: Person) -> None:
    """One student is in the class. named: signed in (code, QR, login), or the teacher said yes (teacher, seat)."""
    if row["state"] == "ended":
        raise Refused(409, "This lesson has ended.", code="not_now")
    done = c.execute("""insert into classroom.participant (school_id, session_id, person_id, way, named) values (%s, %s, %s, %s, true)
                        on conflict (session_id, person_id) do update set named = true returning (xmax = 0) as new""", (me.school_id, row["id"], student, way)).fetchone()
    if done["new"]:
        events.record(c, by, "student.joined", session=str(row["id"]), person=student, data={"way": way})
    name = c.execute("select shown_name from core.person where id = %s", (student,)).fetchone()["shown_name"]
    live.send(c, row["id"], "joined", {"person": student, "name": name, "way": way}, to="teacher")


@router.post("/join")
def join(wanted: Join, me: Person = need("student")) -> Session:
    """By the code on the big screen, or by its QR. The student is signed in, so the avatar may say the name."""
    code = wanted.code.strip().upper().replace(" ", "").replace("-", "")
    ask("online.code", me, stand_in=None)  # who guessed too often waits
    with db.school(me) as c:
        found = c.execute("select s.id from classroom.run r join core.session s on s.id = r.session_id where r.code = %s and s.state <> 'ended'", (code,)).fetchone()
        if not found:
            ask("online.code", me, wrong=True, stand_in=None)
            raise Refused(404, "There is no lesson with this code now.", "Look at the code on the big screen again.", code="no_code")
        try:
            row = find(c, me, found["id"])
        except Refused as no:
            if no.problem.code == "not_for_class":
                raise
            ask("online.code", me, wrong=True, stand_in=None)
            raise Refused(404, "There is no lesson with this code now.", "Look at the code on the big screen again.", code="no_code") from None
        if not rights.students_may_use(c, row["class_id"]):
            raise Refused(403, "In your class only the teacher works with the AI teacher.", code="not_for_class")
        enter(c, me, row, me.id, wanted.way, me)
        out = view(c, me, find(c, me, row["id"]))
    live.ring(str(row["id"]))
    return out


@router.get("/mine")
def mine(me: Person = need("student")) -> list[Session]:
    """The lessons of my classes that run now or are about to begin: one click to join, by login."""
    with db.school(me) as c:
        rows = c.execute(f"""{READ} where s.state <> 'ended' and (s.state <> 'planned' or s.planned_at < now() + interval '15 minutes')
                                    and exists (select from core.class_student x where x.class_id = s.class_id and x.person_id = %s)
                             order by s.planned_at desc limit 5""", (me.id,)).fetchall()
        return [view(c, me, r) for r in rows if rights.students_may_use(c, r["class_id"])]


@router.post("/sessions/{id}/enter")
def enter_by_login(id: UUID, me: Person = need("student")) -> Session:
    with db.school(me) as c:
        row = find(c, me, id)
        if not rights.students_may_use(c, row["class_id"]):
            raise Refused(403, "In your class only the teacher works with the AI teacher.", code="not_for_class")
        enter(c, me, row, me.id, "login", me)
        out = view(c, me, find(c, me, id))
    live.ring(str(id))
    return out


@router.post("/sessions/{id}/here")
def here(id: UUID, who: Here, me: Person = need("teacher")) -> list[Member]:
    """The teacher's yes: this student is here (from the list, or from the seat plan). Then the avatar may say the name."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        if not c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (row["class_id"], who.person_id)).fetchone():
            raise Refused(404, "There is no such student.", code="no_student")
        enter(c, me, row, str(who.person_id), who.way, me)
    live.ring(str(id))
    return people(id, me)


@router.post("/sessions/{id}/hand")
def hand(id: UUID, raised: Hand, me: Person = need("student")) -> Session:
    with db.school(me) as c:
        row = find(c, me, id)
        if not c.execute("update classroom.participant set hand_up = %s, hand_at = now() where session_id = %s and person_id = %s returning id", (raised.up, row["id"], me.id)).fetchone():
            raise Refused(409, "Join the lesson first.", code="join_first")
        if raised.up:
            events.record(c, me, "hand.raised", session=str(row["id"]), person=me.id, data={"seen_by": "student", "sure": 1})
        live.send(c, row["id"], "hand", {"person": me.id, "name": me.name, "up": raised.up}, to="teacher")
        live.send(c, row["id"], "hand", {"person": me.id, "up": raised.up}, to=me.id)
        out = view(c, me, row)
    live.ring(str(id))
    return out


@router.post("/sessions/{id}/hands-down")
def hands_down(id: UUID, whose: HandOf | None = None, me: Person = need("teacher")) -> list[Member]:
    """All hands, or only the hand of one student whom the teacher has seen."""
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        for r in c.execute("update classroom.participant set hand_up = false where session_id = %s and hand_up and person_id = coalesce(%s, person_id) returning person_id", (row["id"], whose and whose.person_id)).fetchall():
            live.send(c, row["id"], "hand", {"person": str(r["person_id"]), "up": False}, to=str(r["person_id"]))
        live.send(c, row["id"], "hands", {}, to="teacher")
    live.ring(str(id))
    return people(id, me)




# --- questions ------------------------------------------------------------------------------------------------------------------------------------------------

def questions_of(c, session_id: object, person: str | None = None) -> list[QuestionOut]:
    """An answer that waits for the teacher's yes is a proposal; when he may not answer any more, there is none."""
    rows = c.execute("""select q.id, q.school_id, coalesce(p.shown_name, '') as who, q.way, q.text, q.picture, q.state, q.answer, q.at from classroom.question q
                        left join core.person p on p.id = q.person_id where q.session_id = %s and (%s::uuid is null or q.person_id = %s::uuid)
                          and q.answer->>'note' is distinct from 'too_many' order by q.at desc limit 100""",
                     (session_id, person, person)).fetchall()
    if any(r["state"] == "waiting" and r["answer"].get("parts") for r in rows) and not he_answers(c, rows[0]["school_id"]):
        rows = [r | {"answer": {"note": r["answer"].get("note", "")}} if r["state"] == "waiting" else r for r in rows]
    return [QuestionOut(id=r["id"], who=r["who"], way=r["way"], text=r["text"], picture=r["picture"], state=r["state"],
                        proposal=[p["text"] for p in r["answer"].get("parts", [])], note=r["answer"].get("note", ""),
                        practice=r["answer"].get("practice", ""), own=r["answer"].get("own", []), own_language=r["answer"].get("own_language", ""), at=r["at"]) for r in rows]


def given(all_: list[QuestionOut]) -> list[QuestionOut]:
    """The questions of a student as the student sees them: an answer that waits for the teacher's yes, or that the teacher took back, is not shown."""
    return [q if q.state in ("answered", "not_sure", "done") and not (q.state == "done" and q.note) or q.note in GUARDED and not q.proposal else q.model_copy(update={"proposal": [], "practice": "", "own": [], "own_language": ""}) for q in all_]


@router.get("/sessions/{id}/questions")
def questions(id: UUID, me: Person = need("teacher")) -> list[QuestionOut]:
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        return questions_of(c, row["id"])


@router.get("/sessions/{id}/my-questions")
def my_questions(id: UUID, me: Person = need("student")) -> list[QuestionOut]:
    with db.school(me) as c:
        row = find(c, me, id)
        return given(questions_of(c, row["id"], me.id))


def asker(c, me: Person, row: dict, student: UUID | None = None) -> tuple[str | None, str]:
    """Who asks: a student who has joined, or the room at the big screen (a teacher's device). The name only when the avatar may say it.
    `student`: the one whom the teacher lets speak there."""
    if me.is_a("student"):
        joined = c.execute("select named from classroom.participant where session_id = %s and person_id = %s", (row["id"], me.id)).fetchone()
        if not joined:
            raise Refused(409, "Join the lesson first.", code="join_first")
        return me.id, me.name if joined["named"] else ""
    find(c, me, row["id"], lead=True)
    if student:
        there = c.execute("""select q.named, p.shown_name as name from classroom.participant q join core.person p on p.id = q.person_id
                             where q.session_id = %s and q.person_id = %s""", (row["id"], student)).fetchone()
        if not there:
            raise Refused(404, "This student is not in the lesson.", "Say in the list that the student is here.", code="no_student")
        return str(student), there["name"] if there["named"] else ""
    return None, ""


def spoken(reply: Reply, language: str, name: str, not_sure: dict, sayings: dict[str, str] | None = None) -> list[dict]:
    """What he says, sentence by sentence: with his own sound where module 1 has made one, otherwise the sentence is shown. Sure: a greeting first, with the name
    only when he may say it. Not sure: the sentence that he passes the question on to the teacher. `sayings`: what module 1 has spoken for this lesson already."""
    sayings = sayings or {}
    if not reply.sure:
        return [{"text": not_sure.get("say") or NOT_SURE.get(language, NOT_SURE["en"]), "audio": not_sure.get("audio", "")}]
    hello = GREETING.get(language, GREETING["en"])
    text = hello[0].format(name=name) if name else hello[1]
    first = {"text": text, "audio": sayings.get(text, "")}
    if reply.audio and not first["audio"] and not name:  # an answer with his voice does not begin with a silent sentence
        fits = [s for s in HELLO.get(language, ()) if s in sayings]
        if reply.ready_audio and not (reply.student and reply.student in reply.ready):
            first = {"text": reply.ready, "audio": reply.ready_audio}
        elif fits:
            first = {"text": fits[-1], "audio": sayings[fits[-1]]}
    return ([first] if reply.greet else []) + [{"text": s, "audio": (reply.audio[i] if i < len(reply.audio) else "") or sayings.get(s, "")} for i, s in enumerate(reply.sentences)]


def lasts(parts: list[dict], media: Media | None) -> float:
    """How long the class waits while he says these sentences: their sounds, the moment that a screen needs before each of them, and a short pause at the end.
    Without that moment the lesson went on before he had finished the last word of a long answer."""
    return round(sum((p.get("seconds") or (media.seconds(p["audio"]) if media and p.get("audio") else 0) or max(1.6, len(p["text"].split()) / 2.4)) + 0.25 for p in parts) + 0.8, 2)


def deliver(c, row: dict, qid: str, answer: dict, shown: str, at: float | None = None) -> None:
    """He answers on the big screen. The lesson stands still meanwhile and goes on by itself afterwards: at the sentence in which he was, or at the second `at`."""
    media = Media(row["trainer_id"]) if row["trainer_id"] else None
    parts, whole = bridge.seconds(str(row["id"]), answer["parts"])
    parts = [p | {"id": f"{qid}:{i}"} for i, p in enumerate(parts)]
    seconds, until = round(lasts(parts, media) / row["rate"], 2), None
    if row["state"] == "running":
        t = taken_up(row, clock(row).t) if at is None else at
        until = c.execute("update classroom.run set position = %s, since = clock_timestamp() + make_interval(secs => %s) where session_id = %s returning since", (t, seconds, row["id"])).fetchone()["since"]
    live.send(c, row["id"], "answer", {"question": qid, "asked": shown, "parts": parts, "sure": answer["sure"], "side_note": answer.get("side_note", ""), "by": answer.get("by", ""), "name": answer.get("name", ""),
                                       "sources": answer.get("sources", []), "practice": answer.get("practice", ""), "seconds": seconds})
    live.send(c, row["id"], "clock", clock(c.execute(f"{READ} where s.id = %s", (row["id"],)).fetchone()).model_dump())
    if not whole:
        afterwards(measured, str(row["school_id"]), str(row["id"]), qid, parts, seconds, until, row["rate"], media)


def measured(school: str, session: str, qid: str, parts: list[dict], seconds: float, until: datetime | None, rate: float, media: Media | None) -> None:
    """He began to answer before his last sentence was spoken. When it is, the class waits for him exactly as long as he speaks."""
    parts, _ = bridge.seconds(session, parts, 25.0)
    real = round(lasts(parts, media) / rate, 2)
    if abs(real - seconds) < 0.2:
        return
    with db.school_by_id(school) as c:
        if until is not None and not c.execute("update classroom.run set since = since + make_interval(secs => %s) where session_id = %s and since = %s returning id", (real - seconds, session, until)).fetchone():
            return  # he was stopped, or something else came
        live.send(c, session, "longer", {"question": qid, "seconds": real})
        live.send(c, session, "clock", clock(c.execute(f"{READ} where s.id = %s", (session,)).fetchone()).model_dump())
    live.ring(session)


# Turn-taking (PDF 5.3): one student cannot hold the lesson up. The avatar answers one question of a student in FAIR seconds; more go to the teacher.
# More than TOO_MANY in five minutes are refused. While one answer plays, the next one waits for the teacher's yes.
# A spoken one is heard up to twice as often, because nobody knows before whether it is a call for help; what is none goes no further (handle).
FAIR, TOO_MANY = 30, 6
MANY = lambda: Refused(429, "You have asked many questions in a short time. Your teacher has them.", "Wait a little, or raise your hand.", code="too_many")


UNSURE = 0.2  # below this the ear only guesses (trainer/live/call.py): the student says it again or types it


GUARDED = ("guard", "danger")  # the notes of a question that he may not answer: its fixed sentence is for the page of the student, and the question for the teacher


def cries(text: str, language: str) -> dict:
    """What he says to a child in trouble, where its words would otherwise be turned away or judged: {"say", "why", "language"}; {}: they are not that."""
    said = ask("masters.allowed", None, None, text, language, limits={}, stand_in={"ok": True}) if text else {"ok": True}
    return {"say": said["say"], "why": said["why"], "language": language} if not said["ok"] and said["why"] == "danger" else {}


def stopped(me: Person, row: dict, text: str, language: str) -> dict:
    """{"say", "why", "language"}: what he says instead of an answer (masters.allowed, the one place for it). {}: he may answer."""
    with db.school(me) as c:
        said = ask("masters.allowed", c, row["avatar_id"], text, language, class_id=row["class_id"], stand_in={"ok": True})
    return {} if said["ok"] else {"say": said["say"], "why": said["why"], "language": language}


def handle(me: Person, session_id: UUID, way: str, text: str, picture: str, sound: bytes = b"", student: UUID | None = None) -> QuestionOut:
    """A question: kept as text, never as sound. He answers only while the lesson runs; otherwise, or when the teacher wants to see his answers first, it waits
    for the teacher. "Slower" and "help" go to the human teacher, never to the AI; so does every question of a school whose answers UAvatar has switched off (he_answers).
    Three steps, so that no lock on the lesson is held while the avatar thinks: a stop of the teacher never waits for him.
    `student`: the teacher lets this one speak at the big screen: no second yes is needed, and no limit counts."""
    began = time.monotonic()
    with db.school(me) as c:
        row = find(c, me, session_id)
        person, name = asker(c, me, row, student)
        own = bool(person) and not student  # from the student's own device
        trouble = lambda: own and bool(cries(text, FIRST))  # no limit and no bell keeps such words from the teacher
        if row["state"] == "ended" and not trouble():
            raise Refused(409, "This lesson has ended.", code="not_now")
        later, over, may = False, False, he_answers(c, me.school_id)
        if person:
            seen = c.execute("""select count(*) filter (where at > clock_timestamp() - interval '5 minutes') as recent,
                                       count(*) filter (where at > clock_timestamp() - make_interval(secs => %s) and state in ('answered', 'not_sure')) as answered
                                from classroom.question where session_id = %s and person_id = %s""", (FAIR, row["id"], person)).fetchone()
            over = own and seen["recent"] >= TOO_MANY
            unheard = way == "voice" and row["state"] == "running" and seen["recent"] < 2 * TOO_MANY
            if over and not unheard and (seen["recent"] >= 5 * TOO_MANY or not trouble()):
                raise MANY()
            if way == "voice" and not ask("people.agreed", c, person, "voice", stand_in=True):
                raise Refused(403, "Your parents have not said yes to your voice.", "Type your question.", code="no_voice_yes")
            # the school, or the parents of this student, want no answers of the AI: the question goes to the teacher
            later = (own and seen["answered"] > 0) or not ask("safety.may", c, "listen", stand_in=True) or not ask("people.agreed", c, person, "history", stand_in=True)
        made, language = the_script(row), (row["body"] or {}).get("language", FIRST)
        page = ask("languages.of", c, person, stand_in=language) if person else ""  # the language of the page of who asks
        t = clock(row).t
        step = next((s for s in reversed(made["steps"]) if s["start"] <= t), None)
        qid = str(c.execute("insert into classroom.question (school_id, session_id, person_id, way, text, picture, step) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                            (me.school_id, row["id"], person, way, text, picture, step["id"] if step else "")).fetchone()["id"])
        live.send(c, row["id"], "listening", {"on": False})
    live.ring(str(session_id))

    # The avatar thinks: no transaction, no lock. A teacher who stops meanwhile is never held up.
    answer, sid, avatar = {}, str(row["id"]), teacher.by_kind(row["teacher"], row["trainer_id"] or "eitan")
    room = ""
    if way == "voice" and row["state"] == "running":
        heard, sure, room = avatar.hear(sound, language, room=not person) or ("", 0.0, "")  # without a person it comes from the one microphone at the big screen
        text = heard if sure >= UNSURE else ""
    if over and not trouble():  # `text` is now what he heard. The empty row counts for the limit, no list shows it (questions_of), and nothing of what was said is kept
        with db.school(me) as c:
            c.execute("update classroom.question set state = 'skipped', answer = %s where id = %s", (Jsonb({"note": "too_many"}), qid))
        raise MANY()
    theirs = tongue.of(text, language)
    no = stopped(me, row, text, (page or theirs) if person and theirs == language else theirs if person else language) if text and not picture and not room else {}
    if not picture and not later and not no and wants_again(text, theirs):  # after the look above: "he hit me again" is not "say it again"
        picture = "again"  # said or written: the same as the picture
    if no and (may or no["why"] == "danger"):  # what he may not answer: the student is sent to the teacher, on the own page. Only to the room he says it
        answer = {"own": [no["say"]], "own_language": no["language"], "why": no["why"]} if person else {"parts": [{"text": no["say"], "audio": ""}], "sure": False, "why": no["why"]}
    elif not may:
        pass  # nothing is thought out: the question is for the human teacher
    elif picture == "again" and step and not later:  # "again" counts like every question: one a minute, and the teacher's yes
        answer = {"parts": [{"text": AGAIN.get(language, AGAIN["en"]), "audio": ""}, {"text": step["say"], "audio": step["audio"]}], "sure": True}
        if page:
            with db.school(me) as reading:
                answer |= tongue.again(reading, row["lesson_id"], step, language, theirs if theirs != language else page).plain()
    elif picture not in ("slower", "help") and not (later and picture == "again") and not room and row["state"] == "running":
        asked = Asked(id=qid, session=sid, text=text or asked_by(picture, language), way=way, language=language, name=name, step=step["id"] if step else "",
                      lesson_id=str(row["lesson_id"] or ""), avatar_id=str(row["avatar_id"] or ""), picture=picture, person=person or "")
        with db.school(me) as reading:  # it only reads: no row of the lesson is locked
            asked.level = manner.LEVEL[manner.of(reading, row["class_id"])["explains"]]
            reply, own_words = tongue.answer(reading, asked, made, avatar, page)
        if reply is not None:
            answer = {"parts": spoken(reply, language, name, made["not_sure"], made["look"].get("sayings")), "sure": reply.sure, "side_note": reply.side_note, "sources": reply.sources,
                      "practice": reply.practice} | own_words.plain()
    if answer.get("parts"):
        with db.school(me) as reading:
            pace = voice.pace_of(reading, row["trainer_id"])
        answer["parts"] = spoken_live(row, answer["parts"], pace)
        if answer.get("practice") == "written" and all(p["audio"] for p in answer["parts"]):
            answer["practice"] = ""  # he says it: what is practice of his voice stands under the lesson already
        answer["ms"] = round((time.monotonic() - began) * 1000)  # from the question to his first word; what the teacher thinks before the yes does not count

    with db.school(me) as c:
        c.execute("select 1 from classroom.run where session_id = %s for update", (str(session_id),))  # one token for him and his assistant (assistant.py): who comes second waits and then sees the other one speak
        now = find(c, me, session_id)  # as it is now, after he thought
        may = may and he_answers(c, me.school_id)
        answer = answer if may or answer.get("why") == "danger" and person else {}
        if text:
            c.execute("update classroom.question set text = %s where id = %s", (text, qid))
        if room:
            note, state = f"room_{room}", "done"  # two at once, or too loud: they say it again, and nothing waits for the teacher
        elif no and answer and person:  # a child in trouble: quietly, never on the big screen (M03, 3.8)
            note, state = "danger" if no["why"] == "danger" else "guard", "waiting"
        elif not answer:
            note = {"slower": "slower", "help": "help"}.get(picture) or ("not_heard" if way == "voice" and not text and now["state"] == "running" else "no_answers" if not may else "later" if later else
                                                                        "taken_over" if now["state"] == "taken_over" else "not_running")
            state = "waiting"
        elif now["state"] != "running":
            note, state = ("taken_over" if now["state"] == "taken_over" else "not_running"), "waiting"
        elif later:
            note, state = "later", "waiting"  # one a minute stops the lesson; the next one goes to the teacher, with his answer ready
        elif own and now["approval"]:
            note, state = "approval", "waiting"
        elif clock(now).wait > 0:
            note, state = "busy", "waiting"
        else:
            note, state = "", "answered" if answer["sure"] else "not_sure"
            deliver(c, now, qid, answer, "" if no else text or asked_by(picture, language))
            events.record(c, me, "question.asked", session=str(row["id"]), person=person,
                          data={"way": way, "text": "" if answer.get("why") == "danger" else text or PICTURES.get(picture, ""), "answered": "yes" if answer["sure"] else "passed_on"})
        c.execute("update classroom.question set state = %s, answer = %s where id = %s", (state, Jsonb(answer | {"note": note}), qid))
        live.send(c, row["id"], "question", {"id": qid, "state": state, "note": note}, to="teacher")
        if person:
            live.send(c, row["id"], "asked", {"id": qid, "state": state, "note": note, "text": text} | ({"say": no["say"]} if note in GUARDED else {}), to=person)
        out = questions_of(c, row["id"])
    live.ring(str(session_id))
    return next(q for q in out if str(q.id) == qid)


@router.post("/sessions/{id}/ask", status_code=201)
def ask_question(id: UUID, question: Question, me: Person = need("teacher", "student")) -> QuestionOut:
    """Ask by text or by choosing a picture: everything works without speaking (PDF A1.5)."""
    text = question.text.strip()
    if question.way == "text" and not text:
        raise Refused(422, "Write your question first.", code="empty_question")
    if question.way == "picture" and not question.picture:
        raise Refused(422, "Choose a picture first.", code="empty_question")
    return handle(me, id, question.way, text if question.way == "text" else "", question.picture if question.way == "picture" else "", student=question.person_id)


@router.post("/sessions/{id}/ask-voice", status_code=201)
async def ask_by_voice(id: UUID, request: Request, person: UUID | None = None, me: Person = need("teacher", "student")) -> QuestionOut:
    """A spoken question: 16 bit, 16,000 values a second, one channel, at most 30 seconds. The sound goes to the avatar's ear and is never kept."""
    import anyio
    sound = await request.body()
    if not sound or len(sound) > 30 * 32000:
        raise Refused(422, "The recording is empty or longer than 30 seconds.", code="empty_question")
    return await anyio.to_thread.run_sync(handle, me, id, "voice", "", "", sound, person)


@router.get("/sessions/{id}/room")
def the_room(id: UUID, me: Person = need("teacher")) -> RoomOut:
    """What the teacher has to know before one microphone hears the whole class."""
    with db.school(me) as c:
        row = find(c, me, id)
        all_ = c.execute("select x.person_id from core.class_student x join core.person p on p.id = x.person_id where x.class_id = %s and p.left_on is null", (row["class_id"],)).fetchall()
        return RoomOut(without=sum(not ask("people.agreed", c, x["person_id"], "voice", stand_in=True) for x in all_))


@router.post("/sessions/{id}/listening")
def listening(id: UUID, on: Listening, me: Person = need("teacher", "student")) -> Session:
    """Somebody holds "Ask" (PDF 5.3: a sign that the system listens). The teacher at the big screen: every screen shows it, and he listens.
    A student: his own phone shows it and the teacher sees it in the console. It never stops the lesson or his voice: a student does not steer the class.
    It counts like a question: more than TOO_MANY in five minutes are refused."""
    with db.school(me) as c:
        row = find(c, me, id)
        person, name = asker(c, me, row)
        if person is None:
            live.send(c, row["id"], "listening", {"on": on.on})
        else:
            if on.on:
                now, times = time.monotonic(), _speaking.setdefault((str(row["id"]), person), [])
                times[:] = [x for x in times if now - x < 300]
                if len(times) >= TOO_MANY:
                    raise MANY()
                times.append(now)
            live.send(c, row["id"], "speaking", {"person": person, "name": name or me.name, "on": on.on}, to="teacher")
        out = view(c, me, row)
    live.ring(str(id))
    return out


_speaking: dict[tuple[str, str], list[float]] = {}  # when a student held "Ask", per lesson: kept in memory only, for the limit


@router.post("/sessions/{id}/questions/{qid}")
def decide(id: UUID, qid: UUID, what: Decide, me: Person = need("teacher")) -> list[QuestionOut]:
    """The teacher's word on a question: yes (he gives the answer that waits for it), skip (no answer of the AI: the teacher answers), done (the teacher has answered)."""
    parts: list[dict] = []
    if what.what == "yes":  # his sounds were made while it waited. After a new start of this service they are made again, before anything is locked
        with db.school(me) as c:
            row = find(c, me, id, lead=True)
            if not he_answers(c, me.school_id):
                raise no_answers()
            waits = c.execute("select answer from classroom.question where id = %s and session_id = %s", (qid, row["id"])).fetchone()
            pace = voice.pace_of(c, row["trainer_id"])
        parts = spoken_live(row, bridge.seconds(str(row["id"]), (waits or {"answer": {}})["answer"].get("parts", []))[0], pace)
    with db.school(me) as c:
        row = find(c, me, id, lead=True)
        q = c.execute("select * from classroom.question where id = %s and session_id = %s", (qid, row["id"])).fetchone()
        if not q:
            raise Refused(404, "There is no such question.", code="no_question")
        if q["state"] in ("answered", "not_sure", "skipped", "done") and what.what != "done":
            raise Refused(409, "This question has been taken care of.", code="not_now")
        shown = q["text"] or asked_by(q["picture"], (row["body"] or {}).get("language", FIRST))
        if what.what == "yes":
            if not q["answer"].get("parts"):
                raise Refused(409, "There is no answer of the AI that waits for this question.", code="not_now")
            if not he_answers(c, me.school_id):
                raise no_answers()
            if row["state"] != "running":
                raise Refused(409, "Let the lesson go on first; then he answers.", code="not_now")
            deliver(c, row, str(qid), q["answer"] | {"parts": parts}, shown)
            state = "answered" if q["answer"]["sure"] else "not_sure"
        else:
            state = "skipped" if what.what == "skip" else "done"
        c.execute("update classroom.question set state = %s where id = %s", (state, qid))
        if q["state"] == "waiting":
            events.record(c, me, "question.asked", session=str(row["id"]), person=str(q["person_id"]) if q["person_id"] else None,
                          data={"way": q["way"], "text": "" if q["answer"].get("note") == "danger" else shown, "answered": "yes" if state == "answered" else "passed_on"})  # he reads his last questions there
        if q["person_id"]:
            live.send(c, row["id"], "asked", {"id": str(qid), "state": state, "note": "teacher" if state in ("skipped", "done") else ""}, to=str(q["person_id"]))
        live.send(c, row["id"], "question", {"id": str(qid), "state": state}, to="teacher")
        out = questions_of(c, row["id"])
    live.ring(str(id))
    return out
