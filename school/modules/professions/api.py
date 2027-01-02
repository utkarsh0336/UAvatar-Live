"""Module 13, task 13.6: the pages for visitors (Education, Sales, Professional) and a demo class with the sample lesson, inside this app.

A demo class has no school data and no sign-in. So the calls under /professions/demo and /professions/numbers are open: they read only module 1's
sample lesson (trainer/data/sample_lesson.json), its sounds in the practice voice and three still pictures of its example teacher, and they write one row
for each demo class into professions.visit (visits.py): when, which language, how far, how many questions. Never a name, an address or the words that were asked.
They have a database role of their own, school_visitor, that reaches this one table.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from school.problems import Refused

from . import demo, own, visits
from .words import SAY

router = APIRouter(lifespan=visits.keeping)
router.include_router(own.router)  # 13.7: a profession by settings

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
    tries: dict[str, list[str]]  # questions a visitor can try, for each language of the pages
    most_letters: int  # of one question
    most_questions: int  # in one demo class
    keep_days: int  # then the row of a demo class is deleted
    voice: str  # "practice": the sounds are in the practice voice of module 1, not yet the teacher's own; "none": captions only
    pictures: list[str]  # names for /professions/demo/picture/{name}; empty: this PC has no pictures of the teacher


class Visit(BaseModel):
    id: UUID
    language: str


class Started(BaseModel):
    language: str = Field(default="en", pattern="^(en|he|ar)$")


class Asked(BaseModel):
    text: str = Field(min_length=1, max_length=demo.MOST_LETTERS)
    language: str = Field(default="en", pattern="^(en|he|ar)$")  # of the page: for a question without words, such as 2x + 3 = 11
    at: int = Field(default=0, ge=0, le=1000)  # the step of the lesson that he is at: for "I don't understand"


class Answer(BaseModel):
    kind: str  # lesson, sum, hello, ai, about, care, unsure, other
    language: str  # of the sentences: that of the question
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
    return Lesson(id=body["id"], title=body["title"], teacher=body["teacher"], language=body["language"], minutes=body.get("sound_minutes") or 0, steps=steps,
                  tries={language: say["tries"] for language, say in SAY.items()}, most_letters=demo.MOST_LETTERS, most_questions=visits.MOST_QUESTIONS, keep_days=visits.KEEP_DAYS,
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


def _from(request: Request) -> str:
    """The address of the visitor (behind a proxy the one that the proxy says, school/settings.py). It is only counted, never written: visits.py."""
    return request.client.host if request.client else ""


@router.post("/demo/visits", status_code=201, openapi_extra=OPEN)
def begin(started: Started, request: Request) -> Visit:
    return visits.begin(_from(request), started.language)


@router.post("/demo/visits/{id}/ask", openapi_extra=OPEN)
def ask(id: UUID, asked: Asked) -> Answer:
    left = visits.question(id)
    said = demo.answer_in_time(asked.text, asked.language, asked.at)
    return Answer(**said | {"sounds": [s for s in said["sounds"] if demo.sound_file(s)]}, left=left)


@router.post("/demo/visits/{id}/end", status_code=204, openapi_extra=OPEN)
def end(id: UUID, ended: Ended) -> None:
    visits.end(id, ended.steps)


@router.get("/numbers", openapi_extra=OPEN)
def numbers() -> Numbers:
    """Only totals, for the pages: how often the demo class was tried in the last 7 days."""
    body = demo.lesson()
    return Numbers(**visits.numbers(), steps=len(body["steps"]), minutes=body.get("sound_minutes") or 0)
