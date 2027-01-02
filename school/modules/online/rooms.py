"""The room of a lesson on the line of the picture: made when the first screen wants a seat, ended with the lesson, and who may come in.

One room for one lesson. Its name and the names in it are numbers that only this service can make; they say nothing about a school, a class or a person. A pass is valid
for 90 seconds, and the rooms are made only from here (LiveKit: room.auto_create: false): a pass that somebody kept opens nothing after the lesson.

One thread in one copy of the service looks after the rooms every few seconds: it ends those of lessons that are over, makes those again that LiveKit lost when it was
started again, ends rooms that nobody here knows, and closes the microphone of a student whose parents take their yes back or who leaves the class while he speaks.
"""
from __future__ import annotations

import logging
import os
import sys
import threading

from school import db
from school.offers import ask

from . import line as lines

log = logging.getLogger("school.online")
LOCK = 4719  # advisory lock in the database
EVERY, QUIET = 5.0, 30.0  # seconds between two rounds: while a room is open, and else
RUNS = ("running", "paused", "taken_over")


def _number(*parts: str) -> str:
    return ask("people.keyed", *parts, stand_in="0" * 64)[:32]


def name_of(session: object) -> str:
    return "c-" + _number("online room", str(session))


def who(session: object, person: object, screen: str) -> str:
    """One screen of one person in one lesson: another number in every lesson, so nobody can follow somebody from lesson to lesson. The big screen and the console of a teacher are two."""
    return f"{screen[0]}-{_number('online seat', str(session), str(person), screen)}"


def opened(school: object, session: object, way: lines.Line) -> str | None:
    """The room of this running lesson. None: this way is away. The row is saved before the room is made: the round below ends every room without a row."""
    name = name_of(session)
    with db.school_by_id(str(school)) as c:
        there = c.execute("select closed_at from online.room where session_id = %s", (str(session),)).fetchone()
        if there and there["closed_at"] is None and way.sure():
            return name
        c.execute("""insert into online.room (school_id, session_id, name) values (%s, %s, %s)
                     on conflict (session_id) do update set closed_at = null, opened_at = case when online.room.closed_at is null then online.room.opened_at else clock_timestamp() end""",
                  (str(school), str(session), name))
    WORK.hurry()
    return name if way.open(name) else None


def may_speak(c, person: object) -> bool:  # noqa: ANN001
    """Only with the yes of the parents to the voice, read each time: what they take back stops with the next round, also when he speaks at that moment."""
    return bool(ask("people.agreed", c, person, "voice", stand_in=False))


def _still_speaks(c, way: lines.Line, room: dict, class_id: object) -> None:  # noqa: ANN001
    """LiveKit keeps the right of who is inside until somebody takes it away. Only the school itself reads who speaks: the list of all rooms does not say it."""
    student = c.execute("select speaker_id from online.room where session_id = %s", (room["session_id"],)).fetchone()["speaker_id"]
    if not student or may_speak(c, student) and c.execute("select 1 from core.class_student where class_id = %s and person_id = %s", (class_id, student)).fetchone():
        return
    if way.let(room["name"], who(room["session_id"], student, "student"), False):  # else the next round tries it again
        c.execute("update online.room set speaker_id = null where session_id = %s and speaker_id = %s", (room["session_id"], student))
        ask("classroom.send", c, str(room["session_id"]), "may_speak", {"on": False}, to=student, stand_in=None)


def round_() -> bool:
    """One round, if no other copy of the service does it. True while a room is open."""
    with db.platform() as lock:
        if not lock.execute("select pg_try_advisory_xact_lock(%s) as mine", (LOCK,)).fetchone()["mine"]:
            return True
        open_ = lock.execute("select school_id, session_id, name from online.room where closed_at is null order by opened_at").fetchall()
        way = lines.line()
        if not open_ and way is lines.OWN:
            return False
        there = way.rooms()
        known = set()
        for r in open_:
            with db.school_by_id(str(r["school_id"])) as c:
                row = c.execute("select state, class_id from core.session where id = %s", (r["session_id"],)).fetchone()
                if row and row["state"] in RUNS:
                    known.add(r["name"])
                    if there is not None and way is not lines.OWN and r["name"] not in there:
                        way.open(r["name"])  # LiveKit was started again: the screens come back into the same room
                    _still_speaks(c, way, r, row["class_id"])
                elif way.close(r["name"]):
                    c.execute("update online.room set closed_at = clock_timestamp(), speaker_id = null where session_id = %s", (r["session_id"],))
        for stranger in (there or set()) - {r["name"] for r in open_}:
            if not _just_made(lock, stranger):  # asked again: it may be younger than the first look
                log.warning("a room that belongs to no running lesson is ended")
                way.close(stranger)
        return bool(known) or bool(open_)


def _just_made(c, name: str) -> bool:  # noqa: ANN001
    return bool(c.execute("select 1 from online.room where name = %s and closed_at is null", (name,)).fetchone())


class Work:
    """The thread. It ends with the service; what stays open then ends by itself, because nobody is in it (livekit.EMPTY)."""

    def __init__(self) -> None:
        self.stopping, self.bell, self.thread = threading.Event(), threading.Event(), None

    def start(self) -> None:
        if self.thread or "pytest" in sys.modules or os.environ.get("ONLINE_ROOMS") == "0":
            return
        self.stopping.clear()
        self.thread = threading.Thread(target=self._run, name="online-rooms", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.bell.set()

    def hurry(self) -> None:
        self.bell.set()

    def _run(self) -> None:
        while not self.stopping.is_set():
            self.bell.clear()
            try:
                busy = round_()
            except Exception:  # noqa: BLE001 - the next round comes
                log.exception("a round over the rooms of the lessons failed")
                busy = True
            self.stopping.wait(EVERY) if busy else self.bell.wait(QUIET)


WORK = Work()
