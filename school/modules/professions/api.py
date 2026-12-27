"""Module 13, task 13.6: the pages for visitors (Education, Sales, Professional) and a demo class with the sample lesson, inside this app.

A demo class has no school data and no sign-in. So the calls under /professions/demo and /professions/numbers are open: they read only module 1's
sample lesson (trainer/data/sample_lesson.json), its sounds in the practice voice and three still pictures of its example teacher, and they write one row
for each demo class into professions.visit: when, which language, how far, how many questions. Never a name, an address or the words that were asked.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field

from school import db
from school.problems import Refused

from . import demo

router = APIRouter()

MOST_QUESTIONS = 30  # in one demo class
MOST_VISITS_AN_HOUR = 600  # for this whole app: open calls must not fill the database
OPEN_HOURS = 3  # a demo class can be asked and ended this long after it began
# Open calls (school/tests/test_core.py): a demo class has no sign-in and no school data; they read only the sample lesson and write only totals.
OPEN = {"x-open": True}


class Part(BaseModel):
    say: str
    write: str
    at: float
    write_seconds: float


class Step(BaseModel):
    id: str
    event: str
    say: str
    sound: str  # the name for /professions/demo/sound/{name}, empty without a sound on this PC
    seconds: float
    line: int | None
    parts: list[Part]
    target: str
    wait: float


class Lesson(BaseModel):
    id: str
    title: str
    teacher: str
    language: str
    minutes: float
    steps: list[Step]
    tries: list[str]  # questions a visitor can try, from the lesson itself
    voice: str  # "practice": the sounds are in the practice voice of module 1, not yet the teacher's own; "none": captions only
    pictures: list[str]  # names for /professions/demo/picture/{name}; empty: this PC has no pictures of the teacher


class Visit(BaseModel):
    id: UUID
    language: str


class Started(BaseModel):
    language: str = Field(default="en", pattern="^(en|he|ar)$")


class Asked(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class Answer(BaseModel):
    kind: str  # lesson, sum, hello, ai, unsure, other
    sentences: list[str]
    side_note: str
    sounds: list[str]
    left: int  # questions left in this demo class


class Ended(BaseModel):
    steps: int = Field(ge=0, le=1000)


class Numbers(BaseModel):
    week: int  # demo classes begun in the last 7 days
    finished: int  # of them, played to the end
    questions: int  # asked in them
    steps: int  # of the sample lesson
    minutes: float


def _sound(name: str) -> str:
    return name if demo.sound_file(name) else ""


@router.get("/demo", openapi_extra=OPEN)
def lesson() -> Lesson:
    body = demo.lesson()
    steps = [Step(id=s["id"], event=s["event"], say=s.get("say") or "", sound=_sound(s["id"]) if s.get("audio") else "", seconds=s.get("seconds") or 0, line=s.get("line"),
                  parts=[Part(say=p.get("say") or "", write=p["write"], at=p.get("at") or 0, write_seconds=p.get("write_seconds") or 0) for p in s.get("parts") or []],
                  target=s.get("target") or "", wait=s.get("wait") or 0) for s in body["steps"]]
    tries = [q.get("shown") or q["question"] for q in body["questions"] if q["about"] == "the lesson"] + ["Solve 2x + 3 = 11", "Are you a real person?"]
    return Lesson(id=body["id"], title=body["title"], teacher=body["teacher"], language=body["language"], minutes=body.get("sound_minutes") or 0, steps=steps, tries=tries,
                  voice="practice" if any(s.sound for s in steps) else "none", pictures=[p for p in demo.PICTURES if demo.picture_file(p)])


def _file(path, kind: str) -> Response:
    if not path:
        raise Refused(404, "There is no such file.", code="no_file")
    return Response(path.read_bytes(), 200, {"Cache-Control": "public, max-age=3600"}, kind)


@router.get("/demo/sound/{name}", openapi_extra=OPEN)
def sound(name: str) -> Response:
    return _file(demo.sound_file(name), "audio/mpeg")


@router.get("/demo/picture/{name}", openapi_extra=OPEN)
def picture(name: str) -> Response:
    return _file(demo.picture_file(name), "image/png")


@router.post("/demo/visits", status_code=201, openapi_extra=OPEN)
def begin(started: Started) -> Visit:
    with db.platform() as c:
        if c.execute("select count(*) as n from professions.visit where started_at > now() - interval '1 hour'").fetchone()["n"] >= MOST_VISITS_AN_HOUR:
            raise Refused(429, "Too many demo classes at the moment.", "Try again in a few minutes.", code="too_many_visits")
        return c.execute("insert into professions.visit (language) values (%s) returning id, language", (started.language,)).fetchone()


def _open(c, id: UUID) -> dict:
    row = c.execute(f"select id, questions from professions.visit where id = %s and started_at > now() - interval '{OPEN_HOURS} hours' for update", (id,)).fetchone()
    if not row:
        raise Refused(404, "This demo class has ended. Start a new one.", code="no_visit")
    return row


@router.post("/demo/visits/{id}/ask", openapi_extra=OPEN)
def ask(id: UUID, asked: Asked) -> Answer:
    with db.platform() as c:
        row = _open(c, id)
        if row["questions"] >= MOST_QUESTIONS:
            raise Refused(429, "That was the last question of this demo class.", "Start a new demo class to ask more.", code="too_many_questions")
        c.execute("update professions.visit set questions = questions + 1 where id = %s", (id,))
    said = demo.answer(asked.text)
    return Answer(**said | {"sounds": [s for s in said["sounds"] if demo.sound_file(s)]}, left=MOST_QUESTIONS - row["questions"] - 1)


@router.post("/demo/visits/{id}/end", status_code=204, openapi_extra=OPEN)
def end(id: UUID, ended: Ended) -> None:
    with db.platform() as c:
        _open(c, id)
        c.execute("update professions.visit set ended_at = coalesce(ended_at, now()), steps = greatest(steps, %s) where id = %s", (min(ended.steps, len(demo.lesson()["steps"])), id))


@router.get("/numbers", openapi_extra=OPEN)
def numbers() -> Numbers:
    """Only totals, for the pages: how often the demo class was tried this week."""
    with db.platform() as c:
        row = c.execute("""select count(*) as week, count(*) filter (where steps >= %s) as finished, coalesce(sum(questions), 0) as questions
                           from professions.visit where started_at > now() - interval '7 days'""", (len(demo.lesson()["steps"]),)).fetchone()
    body = demo.lesson()
    return Numbers(**row, steps=len(body["steps"]), minutes=body.get("sound_minutes") or 0)

