"""The second avatar as the teacher's assistant in a running class (2.6): it notes what the human teacher could overlook, and speaks only when the teacher hands over.

    GET  /classroom/sessions/{id}/assistant        its notes: the same mistake of three students or more, and the questions that are still open. Counts, never a name
    POST /classroom/sessions/{id}/assistant/say    the teacher hands over: it says one of these notes to the class. Before that the teacher has read what it will say

Everything comes out of the lesson and of what the class wrote; nothing is made up. One may speak at a time: while one of the two speaks, the other one gets no word (`speaking`, under the
lock of classroom.run that api.handle takes too).
It is another avatar of this school where there is one, with its own voice if module 1 has made one; otherwise its words stand on the screen without a sound.
"""
from __future__ import annotations

import hashlib
import re
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel, Field

from school import db
from school.people import Person, need
from school.problems import Refused

from . import bridge, live, says, teacher, voice

router = APIRouter()
SAME = 3  # so many students with the same answer make a note
MOST = 5


class Note(BaseModel):
    key: str
    kind: Literal["mistake", "question"]
    n: int
    """How many students."""
    text: str
    """What they wrote."""
    about: str = ""
    """The question of the AI teacher that they answered."""
    says: str
    """What it says to the class when the teacher hands over, word for word."""


class Notes(BaseModel):
    name: str
    """The name of the second avatar; "": the school has only one."""
    voice: bool
    """False: its words stand on the screen without a sound."""
    speaking: bool
    """One of the two speaks at this moment: nobody can be handed the word."""
    notes: list[Note]


def _key(step: str, will_say: str) -> str:
    """Of the whole sentence: what the teacher has read is what it says, or the note is not there any more. Two long answers may begin the same."""
    return f"m:{hashlib.sha256(f'{step} {will_say}'.encode()).hexdigest()[:24]}"


class HandOver(BaseModel):
    key: str = Field(min_length=3, max_length=80)


def _second(c: psycopg.Connection, row: dict) -> dict | None:
    return c.execute("select name, trainer_id from core.avatar where active and id is distinct from %s order by id limit 1", (row["avatar_id"],)).fetchone()


def speaking(c: psycopg.Connection, session: object, only: str = "") -> bool:
    """Does one of the two avatars say a sentence to this class at the moment? A wait for a student who writes does not count. only="assistant": does the assistant?"""
    last = c.execute("""select m.at + make_interval(secs => coalesce((select max((l.data->>'seconds')::float) from classroom.message l where l.session_id = m.session_id and l.kind = 'longer'
                                 and l.data->>'question' = m.data->>'question'), (m.data->>'seconds')::float, 0)) > clock_timestamp() as now, m.data->>'by' as by from classroom.message m
                        where m.session_id = %s and m.kind = 'answer' order by m.n desc limit 1""", (session,)).fetchone()
    return bool(last and last["now"] and only in ("", last["by"]))


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+|[-+=*/÷×−]", text.lower()))


def notes(c: psycopg.Connection, row: dict, made: dict) -> list[Note]:
    language, out = made["language"], []
    steps = {s["id"]: i for i, s in enumerate(made["steps"])}
    same: dict[tuple[str, str], list[dict]] = {}
    for a in c.execute("select step, text, person_id from classroom.answer where session_id = %s and right_ is false order by at", (row["id"],)).fetchall():
        same.setdefault((a["step"], _plain(a["text"])), []).append(a)
    for (step, plain), answers in same.items():
        if len(answers) < SAME or step not in steps or not plain:
            continue
        again = next((s["say"] for s in made["steps"][steps[step] + 1:] if s["say"]), "")  # what the lesson itself says right after the question
        if again:
            text = answers[0]["text"].strip()
            will_say = says.MANY_THINK.get(language, says.MANY_THINK["en"]).format(text=text, again=again)
            out.append(Note(key=_key(step, will_say), kind="mistake", n=len(answers), text=text, about=made["steps"][steps[step]]["say"], says=will_say))
    open_: dict[str, list[dict]] = {}
    for q in c.execute("""select id, text, person_id from classroom.question where session_id = %s and state = 'waiting' and text <> '' and coalesce(answer->>'note', '') <> all(%s)
                          order by at""", (row["id"], ["guard", "danger", "slower", "help"])).fetchall():
        open_.setdefault(_plain(q["text"]), []).append(q)
    for asked in open_.values():
        text = asked[0]["text"].strip()
        out.append(Note(key=f"q:{asked[0]['id']}", kind="question", n=len({a["person_id"] for a in asked}), text=text, says=says.STILL_OPEN.get(language, says.STILL_OPEN["en"]).format(text=text)))
    return sorted(out, key=lambda x: (x.kind == "question", -x.n))[:MOST]


@router.get("/sessions/{id}/assistant")
def read(id: UUID, me: Person = need("teacher")) -> Notes:
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        second, made = _second(c, row), api.the_script(row)
        found = notes(c, row, made)
        now = speaking(c, row["id"])
    can = bool(second) and row["teacher"] == "module1" and made["language"] in teacher.by_kind("module1", second["trainer_id"]).can().get("speaks", [])
    return Notes(name=second["name"] if second else "", voice=can, speaking=now, notes=found)


@router.post("/sessions/{id}/assistant/say")
def say(id: UUID, what: HandOver, me: Person = need("teacher")) -> Notes:
    """The word goes from the one to the other, for this one sentence. The lesson stands still meanwhile and goes on by itself afterwards."""
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        made, second = api.the_script(row), _second(c, row)
        note = next((n for n in notes(c, row, made) if n.key == what.key), None)
        if not note:
            raise Refused(404, "This note is not there any more.", "Look at the list again.", code="no_note")
        pace = voice.pace_of(c, second["trainer_id"]) if second else 1.0
    parts = [{"text": note.says, "audio": ""}]
    if second:
        parts, _ = bridge.seconds(str(id), bridge.voiced(teacher.by_kind(row["teacher"], second["trainer_id"]), str(id), parts, made["language"], pace=pace), 6.0)
    with db.school(me) as c:
        c.execute("select 1 from classroom.run where session_id = %s for update", (str(id),))  # one token for both: whoever comes second finds the other one speaking
        row = api.find(c, me, id, lead=True)
        if row["state"] not in ("running", "paused"):
            raise Refused(409, "Let the lesson go on first; then the assistant speaks.", code="not_now")
        if speaking(c, row["id"]):
            raise Refused(409, "Somebody speaks at the moment.", "Wait for the end of the sentence.", code="speaks_now")
        api.speak(c, row, parts, "assistant", name=second["name"] if second else "")
        if note.kind == "question":  # it was put to the class: the human teacher answers it
            live.send(c, row["id"], "question", {"id": note.key[2:], "state": "waiting"}, to="teacher")
    live.ring(str(id))
    return read(id, me)
