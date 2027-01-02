"""Students answer the questions that the AI teacher puts to the class: by voice, in writing, or by a choice (PDF A1.5: everything works without speaking).

    POST /classroom/sessions/{id}/answering       a student begins: he waits for them, once for each question and never longer than HOLD seconds
    POST /classroom/sessions/{id}/answers         an answer in writing or a choice
    POST /classroom/sessions/{id}/answers-voice   a spoken one; the sound is never kept
    GET  /classroom/sessions/{id}/answers         for the teacher: what the class answered to his last question

Whether an answer is right comes from the lesson (judge.py). The first right answer he praises before the class, with the name only where he may say it, and goes on. Every
other student sees on the own device how it was. An answer that was not right is never spoken about before the class: he helps on the device, and the lesson explains it next.
"""
from __future__ import annotations

from typing import Literal
from uuid import UUID

import anyio
import psycopg
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from school import db, rights
from school.languages import FIRST
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import assistant, judge, live, says, teacher, voice

router = APIRouter()
HOLD = 15  # seconds: so long he waits for a student who is writing an answer
LATE = 1.5  # seconds after the next sentence began: then he does not come back to the question before the class


class Step(BaseModel):
    step: str = Field(min_length=1, max_length=40)


class New(Step):
    way: Literal["text", "choice"] = "text"
    text: str = Field(min_length=1, max_length=300)


class Answer(BaseModel):
    step: str
    text: str
    """What was understood: a spoken answer comes back as words."""
    right: bool | None
    """null: nobody can say it for certain."""
    said: str
    """What he says to this student about it, in the language of the lesson."""
    aloud: bool
    """He says it before the class."""
    tries: int = 1


class OfClass(BaseModel):
    step: str
    question: str
    here: int
    right: int
    not_yet: int
    other: int
    answers: list[dict]
    """{"name", "text", "right"}: the newest first."""


def _at(made: dict, t: float, step: str = "") -> tuple[int, dict] | None:
    """His last question, or the one that is named, if it is still the last one."""
    i = next((i for i in range(len(made["steps"]) - 1, -1, -1) if made["steps"][i]["event"] == "ask.class" and made["steps"][i]["start"] <= t), None)
    return None if i is None or (step and made["steps"][i]["id"] != step) else (i, made["steps"][i])


def _question(c, me: Person, id: UUID, step: str) -> tuple[dict, dict, int, judge.Expected, float]:
    """The class, its lesson, and the question that this student may answer now."""
    from . import api
    row = api.find(c, me, id)
    joined = c.execute("select named from classroom.participant where session_id = %s and person_id = %s", (row["id"], me.id)).fetchone()
    if not joined or not rights.students_may_use(c, row["class_id"]):
        raise Refused(409, "Join the lesson first.", code="join_first")
    made, t = api.the_script(row), api.clock(row).t
    found = _at(made, t, step)
    want = judge.expected(made["steps"], found[0]) if found else None
    if not want or row["state"] not in ("running", "paused"):
        raise Refused(409, "This question is over.", code="not_now")
    return row | {"named": joined["named"]}, made, found[0], want, t


def _still(made: dict, i: int, t: float) -> bool:
    """He is still at this question: he waits, or has only just begun the next sentence."""
    return i + 1 >= len(made["steps"]) or t < made["steps"][i + 1]["start"] + LATE


@router.post("/sessions/{id}/answering")
def answering(id: UUID, what: Step, me: Person = need("student")) -> dict:
    """{"waits": seconds}: he stands still for a student who answers. Once for each question, so nobody can hold the lesson up."""
    from . import api
    with db.school(me) as c:
        row, made, i, _, t = _question(c, me, id, what.step)
        step = made["steps"][i]
        if row["state"] != "running" or row["held"] == step["id"] or row["praised"] == step["id"] or t < step["start"] + step["seconds"] - 0.5 or not _still(made, i, t) or api.clock(row).wait > 0:
            return {"waits": 0}
        api.talk(c, row, held=step["id"])
        c.execute("update classroom.run set position = %s, since = clock_timestamp() + make_interval(secs => %s) where session_id = %s", (min(t, step["start"] + step["seconds"] + 0.1), HOLD, row["id"]))
        live.send(c, row["id"], "clock", api.clock(api.find(c, me, id)).model_dump())
    live.ring(str(id))
    return {"waits": HOLD}


@router.post("/sessions/{id}/answers", status_code=201)
def answer(id: UUID, new: New, me: Person = need("student")) -> Answer:
    return take(me, id, new.step, new.way, new.text.strip())


@router.post("/sessions/{id}/answers-voice", status_code=201)
async def spoken_answer(id: UUID, step: str, request: Request, me: Person = need("student")) -> Answer:
    sound = await request.body()
    if not sound or len(sound) > 30 * 32000:
        raise Refused(422, "The recording is empty or longer than 30 seconds.", code="empty_question")
    return await anyio.to_thread.run_sync(_heard, me, id, step, sound)


def _heard(me: Person, id: UUID, step: str, sound: bytes) -> Answer:
    from . import api
    with db.school(me) as c:
        row, made, *_ = _question(c, me, id, step)
        if not ask("people.agreed", c, me.id, "voice", stand_in=True):
            raise Refused(403, "Your parents have not said yes to your voice.", "Type your answer.", code="no_voice_yes")
    heard, sure, _ = teacher.by_kind(row["teacher"], row["trainer_id"] or "eitan").hear(sound, made["language"]) or ("", 0.0, "")
    if not heard.strip() or sure < api.UNSURE:
        raise Refused(422, "He did not understand you.", "Say it once more, or type it.", code="not_heard")
    return take(me, id, step, "voice", heard.strip()[:300])


def take(me: Person, id: UUID, step: str, way: str, text: str) -> Answer:
    from . import api
    if not text:
        raise Refused(422, "Write your answer first.", code="empty_question")
    if api.cries(text, FIRST):  # a child in trouble writes into the field that is open: nobody judges that, and the teacher is told quietly. Unless it is what the lesson wants to hear
        with db.school(me) as c:
            want = _question(c, me, id, step)[3]
        if judge.judge(want, text) is not True:
            return Answer(step=step, text=text, right=None, said=" ".join(api.handle(me, id, "text", text, "").own), aloud=False)
    with db.school(me) as c:
        row, made, i, want, t = _question(c, me, id, step)
        right, language, name, tries = judge.judge(want, text), made["language"], me.name if row["named"] else "", 1
        if ask("people.agreed", c, me.id, "history", stand_in=True):  # without this yes of the family he still hears how it was, and nothing is kept
            tries = c.execute("""insert into classroom.answer (school_id, session_id, person_id, step, way, text, right_) values (%s, %s, %s, %s, %s, %s, %s)
                                 on conflict (session_id, person_id, step) do update set way = excluded.way, text = excluded.text, right_ = excluded.right_, tries = classroom.answer.tries + 1,
                                 at = clock_timestamp() returning tries""", (me.school_id, row["id"], me.id, step, way, text, right)).fetchone()["tries"]
            live.send(c, row["id"], "answered", {"step": step}, to="teacher")
        said = says.one(says.RIGHT if right else says.THANKS if right is None else says.NOT_YET, language, name)
        loud = right is not False and row["state"] == "running" and row["praised"] != step and _still(made, i, t) and not assistant.speaking(c, row["id"], "assistant") and ask("safety.may", c, "listen", stand_in=True)
        if loud:
            api.talk(c, row, praised=step)  # before he is asked for the sound: two right answers in the same second, and he praises once
        pace = voice.pace_of(c, row["trainer_id"])
    if loud:
        parts = api.spoken_live(row, [{"text": said, "audio": "" if name else made["sayings"].get(said, ""), "expression": "big_smile" if right else ""}], pace, manner="warm" if right else "")
        with db.school(me) as c:
            now = api.find(c, me, id)
            loud = now["state"] == "running" and _still(made, i, api.clock(now).t)
            if loud:  # and then he goes on with what comes after the question
                follows = made["steps"][i + 1]["start"] if i + 1 < len(made["steps"]) else None
                api.deliver(c, now, f"answer-{teacher.new_id()}", {"parts": parts, "sure": True, "by": "praise"}, "", at=follows)
    live.ring(str(id))
    return Answer(step=step, text=text, right=right, said=said, aloud=loud, tries=tries)


@router.get("/sessions/{id}/answers")
def of_class(id: UUID, me: Person = need("teacher")) -> OfClass | None:
    """What the class has answered to his last question. null: he has not asked anything yet."""
    from . import api
    with db.school(me) as c:
        row = api.find(c, me, id, lead=True)
        made = api.the_script(row)
        found = _at(made, api.clock(row).t)
        if not found or not judge.expected(made["steps"], found[0]):
            return None
        rows = c.execute("""select p.shown_name as name, a.text, a.right_ as "right" from classroom.answer a join core.person p on p.id = a.person_id
                            where a.session_id = %s and a.step = %s order by a.at desc limit 60""", (row["id"], found[1]["id"])).fetchall()
        return OfClass(step=found[1]["id"], question=found[1]["say"], here=row["present"], right=sum(r["right"] is True for r in rows), not_yet=sum(r["right"] is False for r in rows),
                       other=sum(r["right"] is None for r in rows), answers=rows)


# --- for offers.py ----------------------------------------------------------------------------------------------------------------------------------------------------

def first_words(c: psycopg.Connection, hours: int = 24) -> dict:
    """For the page of health: how long a class waited from a question to his first word, in the last hours. {"n", "middle", "slow", "most"}, in milliseconds; "slow": nine of
    ten were quicker. What a human teacher thought before the yes does not count."""
    return c.execute("""select count(*)::int as n, coalesce(percentile_cont(0.5) within group (order by ms), 0)::int as middle,
                               coalesce(percentile_cont(0.9) within group (order by ms), 0)::int as slow, coalesce(max(ms), 0)::int as most
                        from (select (answer->>'ms')::int as ms from classroom.question where answer ? 'ms' and at > now() - make_interval(hours => %s)) x""", (hours,)).fetchone()


def of_person(c: psycopg.Connection, person_id: str) -> list[dict]:
    """For the export of a person: the answers that were kept, as text. No sound is ever kept."""
    return [{k: str(v) for k, v in r.items()} for r in c.execute("select session_id, step, way, text, right_, tries, at from classroom.answer where person_id = %s order by at", (person_id,)).fetchall()]
