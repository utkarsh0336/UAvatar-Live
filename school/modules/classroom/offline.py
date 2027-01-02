"""What a student did in a class while the line was gone (modules 2 and 9): "I am here", a raised hand, a question. The page kept it on the device with an id made on
the spot, and it comes here when the line is back, through POST /box/answers. Each id is stored once. The answer to a question of a quiz goes to module 5 itself.

    {"to": "classroom", "question": "here" | "hand" | "question", "session_id": ..., "made_at": ..., "answer": ...}
    here: {"way": "login" | "code" | "qr"}     hand: {"up": true}     question: {"way": "text", "text": "..."} or {"way": "picture", "picture": "example"}

The time of the device counts: who raised the hand at 10:04 did so at 10:04, also when the word of it comes at 10:20. A question that comes late never makes the AI
teacher speak by himself: it goes to the human teacher, in a class that still runs with the prepared answer of the lesson beside it.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

import psycopg
from psycopg.types.json import Jsonb

from school import events, rights
from school.languages import FIRST
from school.offers import ask
from school.people import Person

from . import live

KINDS = ("here", "hand", "question")
WAYS = ("login", "code", "qr")
END = timedelta(seconds=2)  # what was done in the very moment in which the class ended still belongs to it
# The page tries the call of the class first and keeps the piece when no answer came. The service may have taken that call all the same: the same thing of the same
# student within this time after it is that one. Before it only as much as two clocks differ (CLOCKS): a hand that goes up, down and up again is two hands.
SAME, CLOCKS = {"hand": 10, "question": 30}, 2


def take_answer(c: psycopg.Connection, me: Person, item: dict) -> tuple[str, str]:
    """(saved | had | later | refused, code), as module 9 asks for it (docs/school/CONTRACTS.md, section 2)."""
    kind, said = item.get("question"), item.get("answer") or {}
    if not me.is_a("student"):
        return "refused", "no_right"
    if kind not in KINDS or not item.get("session_id"):
        return "refused", "wrong_input"
    s = c.execute("""select s.id, s.class_id, s.state, s.started_at, s.ended_at from core.session s join classroom.run r on r.session_id = s.id
                     join core.class_student k on k.class_id = s.class_id and k.person_id = %s where s.id = %s""", (me.id, item["session_id"])).fetchone()
    if not s or not rights.students_may_use(c, s["class_id"]):
        return "refused", "no_session"  # not his class (any more), or a class in which only the teacher works with the AI teacher
    at = datetime.fromisoformat(item["made_at"]) if isinstance(item["made_at"], str) else item["made_at"]
    if s["ended_at"] is not None and at > s["ended_at"] + END:
        if item.get("known", True):
            return "refused", "not_now"  # the class was over, and the page did not know it yet
        at = s["ended_at"]  # the clock of the device was moved: when it was, nobody knows, but the page was in this class
    return {"here": _here, "hand": _hand, "question": _question}[kind](c, me, s, str(item["id"]), at, said)


def _mine(c: psycopg.Connection, me: Person, table: str, id: str) -> tuple[str, str] | None:
    """Was this id stored before? A strange row under it is never shown and never changed."""
    row = c.execute(f"select person_id from {table} where id = %s", (id,)).fetchone()
    return None if not row else ("had", "") if str(row["person_id"]) == me.id else ("refused", "id_taken")


def _join(c: psycopg.Connection, me: Person, s: dict, at: datetime, way: str, id: str | None = None) -> bool:
    """He is in the class since this moment. False: he was there already."""
    if not c.execute("""insert into classroom.participant (school_id, session_id, person_id, way, named, joined_at) values (%s, %s, %s, %s, true, %s)
                        on conflict (session_id, person_id) do nothing returning id""", (me.school_id, s["id"], me.id, way, at)).fetchone():
        return False
    events.record(c, me, "student.joined", session=str(s["id"]), person=me.id, data={"way": way}, at=at.isoformat(), id=id)
    live.send(c, s["id"], "joined", {"person": me.id, "name": me.name, "way": way}, to="teacher")
    return True


def _here(c: psycopg.Connection, me: Person, s: dict, id: str, at: datetime, said: dict) -> tuple[str, str]:
    if had := _mine(c, me, "core.event", id):
        return had
    way = said.get("way", "login")
    if way not in WAYS:
        return "refused", "wrong_input"
    if _join(c, me, s, at, way, id):
        return "saved", ""
    # he came in by another way meanwhile (his second page, the teacher's yes): the earlier moment is the true one
    c.execute("update classroom.participant set joined_at = %(at)s where session_id = %(s)s and person_id = %(me)s and joined_at > %(at)s", {"at": at, "s": s["id"], "me": me.id})
    return "had", ""


def _hand(c: psycopg.Connection, me: Person, s: dict, id: str, at: datetime, said: dict) -> tuple[str, str]:
    up = said.get("up")
    if not isinstance(up, bool):
        return "refused", "wrong_input"
    if had := _mine(c, me, "core.event", id):
        return had
    _join(c, me, s, at, "login")  # only a page of somebody who is in the class has this button: the word that he came in was lost
    if up:
        if c.execute("""select 1 as here from core.event e where session_id = %(s)s and person_id = %(me)s and kind = 'hand.raised' and data->>'seen_by' = 'student'
                        and at between %(at)s - make_interval(secs => %(clocks)s) and %(at)s + make_interval(secs => %(same)s)
                        and not exists (select from classroom.participant p where p.session_id = %(s)s and p.person_id = %(me)s and not p.hand_up and p.hand_at > e.at and p.hand_at <= %(at)s)""",
                     {"s": s["id"], "me": me.id, "at": at, "clocks": CLOCKS, "same": SAME["hand"]}).fetchone():
            return "had", ""
        events.record(c, me, "hand.raised", session=str(s["id"]), person=me.id, data={"seen_by": "student", "sure": 1}, at=at.isoformat(), id=id)
    if s["state"] == "ended":
        return "saved", ""  # it is in the log of the class; there is no hand to see any more
    # only the newest word counts for what the teacher sees now: he may have taken the hand down since, or the teacher has seen it
    if c.execute("""update classroom.participant set hand_up = %s, hand_at = %s where session_id = %s and person_id = %s and (hand_at is null or hand_at <= %s) returning id""",
                 (up, at, s["id"], me.id, at)).fetchone():
        live.send(c, s["id"], "hand", {"person": me.id, "name": me.name, "up": up}, to="teacher")
        live.send(c, s["id"], "hand", {"person": me.id, "up": up}, to=me.id)
    return "saved", ""


def _question(c: psycopg.Connection, me: Person, s: dict, id: str, at: datetime, said: dict) -> tuple[str, str]:
    from .api import PICTURES, cries

    way, text, picture = said.get("way"), str(said.get("text") or "").strip()[:500], str(said.get("picture") or "")
    if not ((way == "text" and text) or (way == "picture" and picture in PICTURES)):
        return "refused", "wrong_input"
    text, picture = (text, "") if way == "text" else ("", picture)
    if had := _mine(c, me, "classroom.question", id):
        return had
    _join(c, me, s, at, "login")
    if c.execute("""select 1 as here from classroom.question where session_id = %s and person_id = %s and way = %s and text = %s and picture = %s
                    and at between %s - make_interval(secs => %s) and %s + make_interval(secs => %s)""",
                 (s["id"], me.id, way, text, picture, at, CLOCKS, at, SAME["question"])).fetchone():
        return "had", ""
    over = s["state"] == "ended"
    # After the class it is passed on to the teacher, and written into the log at once. In a class that runs it waits for the teacher, who decides as for every question.
    state, answer, note = *(("not_sure", {}) if over else ("waiting", _ready(c, me, s, text, picture))), "line"
    if no := cries(text, ask("languages.of", c, me.id, stand_in=FIRST)):  # a child in trouble: as in the class (api.handle)
        state, answer, note = "waiting", {"own": [no["say"]], "own_language": no["language"], "why": no["why"]}, "danger"
    c.execute("""insert into classroom.question (id, school_id, session_id, person_id, way, text, picture, state, answer, at) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
              (id, me.school_id, s["id"], me.id, way, text, picture, state, Jsonb(answer | {"note": note}), at))
    if over:
        events.record(c, me, "question.asked", session=str(s["id"]), person=me.id, data={"way": way, "text": "" if no else text or PICTURES[picture], "answered": "passed_on"}, at=at.isoformat())
    live.send(c, s["id"], "question", {"id": id, "state": state, "note": note}, to="teacher")
    live.send(c, s["id"], "asked", {"id": id, "state": state, "note": note, "text": text} | ({"say": no["say"]} if no else {}), to=me.id)
    return "saved", ""


def _ready(c: psycopg.Connection, me: Person, s: dict, text: str, picture: str) -> dict:
    """The answer that the lesson has prepared for this question, for the teacher's yes. {}: none, the teacher answers it. Never more than a look into the lesson: whoever
    sends what he kept does not wait for an AI that thinks."""
    from . import api, teacher

    if picture in ("again", "slower", "help") or not api.he_answers(c, me.school_id):
        return {}
    try:
        row = api.find(c, me, s["id"])
        made = api.the_script(row)
        reply = teacher.from_the_lesson(made, text or api.PICTURES[picture])
        if not reply:
            return {}
        return {"parts": api.spoken(reply, made["language"], me.name, made["not_sure"], made["look"].get("sayings")), "sure": reply.sure, "side_note": reply.side_note,
                "sources": reply.sources, "practice": reply.practice}
    except Exception:  # noqa: BLE001 - without the prepared answer the question is kept all the same
        logging.getLogger("school.classroom").exception("no prepared answer for a question that came later")
        return {}
