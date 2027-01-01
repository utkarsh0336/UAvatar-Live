"""Whether somebody looks at the lesson (task 10.3): the AI teacher may then say a friendly "please look here again", at most twice to one student, and is quiet afterwards.

What it is: the browser of a student's own device looks at the own camera picture, or the browser of the class's computer at the room, and says one word: the head is turned to the
lesson, down (that may be writing and never counts), away, nobody is there, a phone is in the hand. Of the room only numbers. What it is not: no expression, no mood, nothing about
learning or behaviour, no mark, no list. No picture comes here. What the word was lives in memory for the lesson (NOW) and is never written down, counted or reported.

It needs more yeses than counting, and each of them is asked again at every sign of life:
- the school is not in the EU or the EEA: there it cannot be switched on at all;
- UAvatar's switch for the school, the same as for counting;
- the office's yes for this class, one of its own, with a reason (`PUT /camera/classes/{id}/attention`);
- the yes for the student (`people.agreed(..., "attention")`), one of its own; for the room that of every student of the class;
- on the own device the student's click, each time, and only in a class that may use the AI itself.

What then happens is small: after half a minute away while the AI teacher explains, a sentence to everybody; the second time with the name, if it may be said. After two, or after
four in the whole class, nobody is reminded any more, and the human teacher sees a quiet "seems to look away, please see for yourself", which goes when it is no longer so.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from school import db, events, rights
from school.offers import ask, there
from school.people import Person, need
from school.problems import Refused
from school.settings import practice

router = APIRouter()

# The EU and the three other countries of the EEA. Their law forbids AI that reads feelings in a school and is strict about AI that watches students, so this is not offered there.
NOT_IN = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE NO IS LI".split())

AWAY_S = 30  # so long somebody must be away without a break. Shorter, and a look at a neighbour or out of the window would count; longer, and a whole step of the lesson is gone
BACK_S = 3  # so long somebody must look at the lesson again until the time begins anew: one wrong picture does not end it
EACH = 2  # reminders for one student in a lesson
CLASS = 4  # and for the whole class, the room included
SPACE_S = 180  # between two reminders of a class: a class is not called to order all the time
SILENT_S = 20  # a device that says nothing for so long is not looking any more, and what it said is forgotten
LONGEST_S = 4 * 3600  # no lesson is longer; one that nobody ended is forgotten then
COUNTS = frozenset(("away", "gone", "phone"))  # "down" may be writing, "unknown" is unknown: neither is ever away

TO_ALL = {"en": "Let us all look at the lesson together again.", "he": "בואו נסתכל שוב כולנו יחד על השיעור.", "ar": "لننظر معًا إلى الدرس من جديد."}
TO_ONE = {"en": "Please look at the lesson with us again.", "he": "אשמח אם נסתכל שוב יחד על השיעור.", "ar": "لننظر إلى الدرس معًا من جديد."}  # classroom.remind puts the name before it


@dataclass
class Seen:
    """What one device says now about its own student. Nothing before it is kept."""
    word: str = "unknown"
    since: float = 0.0  # since when it is away, without a break
    back: float = 0.0  # since when it is not away any more
    at: float = 0.0
    reminded: int = 0
    note: bool = False  # the human teacher may see for himself


@dataclass
class Lesson:
    people: dict[str, Seen] = field(default_factory=dict)
    said: int = 0
    last: float = -1e9
    room_since: float = 0.0
    room_said: int = 0
    room_note: bool = False
    at: float = 0.0


NOW: dict[str, Lesson] = {}
_lock = threading.Lock()


def _forget(now: float) -> None:
    """What a device said is gone as soon as it is silent. How often was reminded stays until the lesson is over (`_over`), or a break would begin it anew; at the latest it goes after LONGEST_S."""
    for id, lesson in list(NOW.items()):
        for person, seen in lesson.people.items():
            if now - seen.at > SILENT_S:
                seen.word, seen.since, seen.note = "unknown", 0.0, False
        if now - lesson.at > LONGEST_S:
            del NOW[id]


def _over(session: str) -> None:
    with _lock:
        NOW.pop(session, None)


def _lesson(session: str, now: float) -> Lesson:
    _forget(now)
    lesson = NOW.setdefault(session, Lesson())
    lesson.at = now
    return lesson


# --- what goes in and out ------------------------------------------------------------------------------------------------------------------------------------

class Word(BaseModel):
    """The one word of a device about its own student. Any other field, a picture or a feeling for example, is refused."""
    model_config = ConfigDict(extra="forbid")
    word: Literal["lesson", "down", "away", "gone", "phone", "unknown", "stop"]


class Switch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool
    why: str = Field("", max_length=300)


class Note(BaseModel):
    name: str  # "" : many in the room


class How(BaseModel):
    """What is really on in this lesson now, for the sign of the second AI helper (camera.Helper), for the button of the own device (camera.Own) and for the console of the teacher."""
    live: bool  # the class runs right now
    camera: bool  # the camera of the room counts
    room: bool  # and how many heads are turned to the front
    own: bool  # a student: this student's device says whether he looks; everybody else: at least one device does
    student: bool  # whoever asks is a student of the class
    may: bool = False  # a student may switch it on for himself
    why: str = ""  # the first yes that is missing, for a student
    front: int | None = None  # only for a teacher of the class, like the other two numbers
    notes: list[Note] = []  # only for a teacher of the class, and only while it is so


# --- the yeses ------------------------------------------------------------------------------------------------------------------------------------------------

def country(c) -> str:
    return c.execute("select country from core.school where id = core.this_school()").fetchone()["country"]


def class_on(c, class_id: object) -> bool:
    return bool(c.execute("select 1 from camera.attention_yes where class_id = %s and is_on", (str(class_id),)).fetchone())


def said_yes(c, person: object) -> bool:
    """The yes for this student. On a server without the question nobody said yes."""
    return bool(ask("people.agreed", c, str(person), "attention", stand_in=True)) if there("people.agreed") or practice() else False


def not_for_class(c, me: Person, class_id: object) -> Refused | None:
    """The first yes that is missing for the class as a whole."""
    from .api import uavatar_on
    if country(c) in NOT_IN:
        return Refused(409, "Your school is in the EU or the EEA. The rules there for AI that watches students are strict, so this cannot be switched on.", code="camera_eu")
    if not uavatar_on(c, me.school_id):
        return Refused(409, "UAvatar has not switched the camera on for your school.", "Ask UAvatar, if your school wants it.", code="camera_uavatar_off")
    if not class_on(c, class_id):
        return Refused(409, "Your school has not allowed this for the class.", "The office of your school can allow it.", code="camera_attention_off")
    return None


def not_for_me(c, me: Person, class_id: object) -> Refused | None:
    """The same for a student with the own device."""
    if no := not_for_class(c, me, class_id):
        return no
    if not rights.students_may_use(c, class_id):
        return Refused(403, "In your class only the teacher works with the AI teacher.", code="not_for_class")
    if not said_yes(c, me.id):
        return Refused(409, "There is no yes for you yet.", "The office of your school knows more.", code="camera_attention_no_yes")
    return None


def room_allowed(c, me: Person, class_id: object) -> bool:
    """May the camera of the room also count the heads that are turned to the front? Only with the yes for every student."""
    if not_for_class(c, me, class_id):
        return False
    ids = c.execute("select x.person_id from core.class_student x join core.person p on p.id = x.person_id where x.class_id = %s and p.left_on is null", (str(class_id),)).fetchall()
    return bool(ids) and all(said_yes(c, r["person_id"]) for r in ids)


# --- what follows from it --------------------------------------------------------------------------------------------------------------------------------------

def _free(lesson: Lesson, now: float) -> bool:
    """May this class be reminded now? Then the place is taken at once, so that two devices never lead to two sentences. Called with the lock."""
    if lesson.said >= CLASS or now - lesson.last < SPACE_S or not there("classroom.remind"):
        return False
    lesson.last = now  # also when he cannot say it now: then it is not tried again every few seconds
    lesson.said += 1
    return True


def _say(c, session: str, lesson: Lesson, name: str) -> bool:
    """One sentence of the AI teacher, between two steps and never into his own sentence (classroom.remind). Called without the lock: he may have to wait for his lesson."""
    row = c.execute("select coalesce(l.language, 'en') as language from core.session s left join core.lesson l on l.id = s.lesson_id where s.id = %s", (session,)).fetchone()
    language = row["language"] if row["language"] in TO_ALL else "en"
    if ask("classroom.remind", c, session, TO_ONE[language] if name else TO_ALL[language], name, stand_in=False):
        return True
    with _lock:
        lesson.said -= 1
    return False


def explains(c, session: str) -> bool:
    """Does the AI teacher explain right now? Not in a pause, not while the human teacher has taken over, not while a question is answered or a quiz is open."""
    if there("classroom.explains"):
        return bool(ask("classroom.explains", c, session, stand_in=False))
    return bool(c.execute("select 1 from core.session where id = %s and state = 'running'", (session,)).fetchone())


def hear(c, me: Person, session: str, word: str, now: float | None = None) -> None:
    """A device said a word about its own student."""
    now = time.monotonic() if now is None else now
    teaches = explains(c, session)
    with _lock:
        lesson = _lesson(session, now)
        seen = lesson.people.setdefault(me.id, Seen())
        seen.word, seen.at = word, now
        if word not in COUNTS:
            seen.back = seen.back or now
            if now - seen.back >= BACK_S:
                seen.since, seen.note = 0.0, False
            return
        seen.back = 0.0
        seen.since = (seen.since or now) if teaches else now
        if now - seen.since < AWAY_S:
            return
        if seen.reminded >= EACH or lesson.said >= CLASS:
            seen.note = True
            return
        second = seen.reminded > 0
        if not _free(lesson, now):
            return
    name = me.name if second and there("classroom.may_name") and ask("classroom.may_name", c, session, me.id, stand_in=False) else ""
    if not _say(c, session, lesson, name):
        return
    with _lock:  # a sentence to everybody was the first one for each who is away now
        for other in [seen] if name else list(lesson.people.values()):
            if other is seen or not other.reminded and other.since and now - other.since >= AWAY_S:
                other.reminded += 1
                other.since = now


def hear_room(c, session: str, people: int, aside: int, now: float | None = None) -> None:
    """The camera of the room counted how many heads are clearly turned aside. Only when it is at least half of the class, and at least three, something follows."""
    now = time.monotonic() if now is None else now
    teaches = explains(c, session)
    with _lock:
        lesson = _lesson(session, now)
        if aside < 3 or aside * 2 < people or not teaches:
            lesson.room_since, lesson.room_note = 0.0, False
            return
        lesson.room_since = lesson.room_since or now
        if now - lesson.room_since < AWAY_S:
            return
        if lesson.room_said >= EACH or lesson.said >= CLASS:
            lesson.room_note = True
            return
        if not _free(lesson, now):
            return
    if _say(c, session, lesson, ""):
        with _lock:
            lesson.room_said += 1
            lesson.room_since = now


# --- the addresses ---------------------------------------------------------------------------------------------------------------------------------------------

def _session(c, me: Person, id: UUID) -> dict:
    """A lesson of a class that this person may see. What he may not see is answered like what does not exist."""
    row = c.execute("select id, class_id, state from core.session where id = %s", (str(id),)).fetchone()
    mine = row and (me.is_a("student") and c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (row["class_id"], me.id)).fetchone()
                    or me.is_a("teacher", "school_admin") and str(row["class_id"]) in rights.classes(c, me))
    if not mine:
        raise Refused(404, "There is no such lesson.", code="no_session")
    return row


@router.get("/attention/{id}")
def how(id: UUID, me: Person = need("teacher", "school_admin", "student")) -> How:
    from .api import NOW as COUNTED, on_now, teaches
    with db.school(me) as c:
        row, now = _session(c, me, id), time.monotonic()
        if row["state"] == "ended":
            _over(str(id))
        student = me.is_a("student")
        no = (not_for_me if student else not_for_class)(c, me, row["class_id"])
        run, leads = on_now(c, id), teaches(c, me, row["class_id"])
        counted = COUNTED.get(str(run)) if run else None
        with _lock:
            _forget(now)
            lesson = NOW.get(str(id)) or Lesson()
            devices = {p for p, s in lesson.people.items() if now - s.at <= SILENT_S and s.word != "stop"}
            away = [p for p, s in lesson.people.items() if s.note and p in devices]
            many = lesson.room_note
        names = {str(r["id"]): r["shown_name"] for r in c.execute("select id, shown_name from core.person where id = any(%s::uuid[])", (away,)).fetchall()} if leads and not no else {}
        front = counted.front if counted and not no else None
        return How(live=row["state"] == "running", camera=bool(run), room=front is not None, own=not no and (me.id in devices if student else bool(devices)), student=student, may=student and not no, why=no.problem.code if no else "",
                   front=front if leads else None, notes=[*(Note(name=names[p]) for p in away if p in names), *([Note(name="")] if many and leads and not no else [])])


@router.post("/attention/{id}", status_code=204)
def word(id: UUID, said: Word, me: Person = need("student")) -> None:
    """Every few seconds from the device of a student who switched it on: one word. A no ends it, and the page then closes the camera."""
    with db.school(me) as c:
        row = _session(c, me, id)
        if said.word == "stop":
            with _lock:
                if seen := (NOW.get(str(id)) or Lesson()).people.get(me.id):
                    seen.word, seen.at, seen.since, seen.note = "stop", -1e9, 0.0, False  # how often he was reminded stays until the lesson is over, or switching off and on would begin it anew
            return
        if no := not_for_me(c, me, row["class_id"]):
            with _lock:
                (NOW.get(str(id)) or Lesson()).people.pop(me.id, None)
            raise no
        if row["state"] not in ("running", "paused", "taken_over"):
            _over(str(id))
            raise Refused(409, "The lesson is over, so the camera is off.", code="camera_lesson_over")
        hear(c, me, str(id), said.word)


@router.put("/classes/{id}/attention", status_code=204)
def allow(id: UUID, to: Switch, me: Person = need("school_admin")) -> None:
    """The office allows it for one class, or takes that back. On needs a reason; off works always and at once: each device asks every few seconds."""
    from .api import uavatar_on
    why = to.why.strip()
    with db.school(me) as c:
        group = c.execute("select id, name from core.class where id = %s", (str(id),)).fetchone()
        if not group:
            raise Refused(404, "There is no such class.", code="no_class")
        if to.on:
            if country(c) in NOT_IN:
                raise not_for_class(c, me, id)
            if not uavatar_on(c, me.school_id):
                raise Refused(409, "UAvatar has not switched the camera on for your school.", "Ask UAvatar, if your school wants it.", code="camera_uavatar_off")
            if len(why) < 3:
                raise Refused(422, "Please write why this is allowed.", "One sentence is enough. It stands in the log.", code="camera_why")
        elif not class_on(c, id):
            return
        c.execute("""insert into camera.attention_yes (school_id, class_id, is_on, why, person_id) values (%s, %s, %s, %s, %s) on conflict (class_id) do update
                     set is_on = excluded.is_on, why = excluded.why, person_id = excluded.person_id, at = clock_timestamp()""", (me.school_id, group["id"], to.on, why, me.id))
        events.audit(c, me, "camera.attention", str(id), on=to.on, why=why, name=group["name"])
