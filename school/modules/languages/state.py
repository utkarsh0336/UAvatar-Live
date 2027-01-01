"""What is there for each language, and what is missing: the texts of the pages, the lessons, the ear, the voice. Looked up at every call, nothing of it is claimed.

    "ready"       it is there
    "unread"      it is there, but nobody who speaks the language as a mother tongue has read it
    "practice"    a stand-in does it
    "missing"     it is not there; `needs` says what
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from school import db
from school.languages import ALL, FIRST
from school.people import Person
from trainer import languages as his

from . import texts

State = Literal["ready", "unread", "practice", "missing"]


class Model(BaseModel):
    """What the owner has to say yes to before it is loaded."""
    name: str
    gb: float
    licence: str
    yes: bool


class Part(BaseModel):
    state: State
    there: int = 0
    of: int = 0
    read: int = Field(0, description="So many of them were read by a speaker of the language.")
    needs: Model | None = None
    off: bool = Field(False, description="The service of the avatars does not run on this computer now, so nothing can be said about it.")


class OfLanguage(BaseModel):
    code: str
    name: str
    dir: Literal["ltr", "rtl"]
    pages: Part
    lessons: Part
    ear: Part = Field(description="Whether the AI teacher understands a spoken question.")
    voice: Part = Field(description="Whether the AI teacher speaks it. ready: with the own voice, and somebody has listened to it.")


def _read(me: Person) -> dict[str, set[str]]:
    """Which of the ready lessons were read by a speaker, in the own school, or for UAvatar in any school: never by whom."""
    which = """select distinct w.language, l.body->>'id' as id from languages.lesson w join core.lesson l on l.id = w.lesson_id
               where w.read_at is not null and w.written_by <> ''"""
    out: dict[str, set[str]] = {}
    if me.school_id:
        with db.school(me) as c:
            for r in c.execute(which).fetchall():
                out.setdefault(r["language"], set()).add(r["id"])
        return out
    with db.platform() as c:
        schools = [str(r["id"]) for r in c.execute("select id from core.school limit 500").fetchall()]
    for id in schools:
        with db.school_by_id(id) as c:
            for r in c.execute(which).fetchall():
                out.setdefault(r["language"], set()).add(r["id"])
    return out


def _ear(code: str, can: dict) -> Part:
    if code in can.get("hears", []):
        return Part(state="ready")
    missing = his.missing_ear(code)
    if missing is None and his.ear_folders(code):
        return Part(state="ready")  # the model lies here, and his service is not running now
    return Part(state="missing", needs=Model(name=missing.source, gb=missing.gb, licence=missing.licence, yes=missing.yes) if missing and missing.source else None)


def _voice(code: str, can: dict) -> Part:
    own = can.get("voice") == "own" and "own" in his.voices(code)
    if own and his.of(code).voice_heard:
        return Part(state="ready")
    return Part(state="unread" if own else "practice" if code in can.get("speaks", []) else "missing", off=not can)


def of_all(me: Person) -> list[OfLanguage]:
    from school.modules.lessons.sample import class8_words as ten  # content only
    from school.offers import ask
    can = ask("classroom.can", stand_in={})
    read, out = {k: len(v & set(ten.ids())) for k, v in _read(me).items()}, []
    for t in ALL:
        pages = texts.whole(t.code)
        first = t.code == FIRST
        lessons = len(ten.ids()) if t.code in ten.languages() else 0
        out.append(OfLanguage(
            code=t.code, name=t.name, dir=t.dir, ear=_ear(t.code, can), voice=_voice(t.code, can),
            pages=Part(state="missing" if pages["there"] < pages["texts"] or pages["wrong"] else "ready" if first else "unread", there=pages["there"], of=pages["texts"]),
            lessons=Part(state="missing" if lessons < len(ten.ids()) else "ready" if first or read.get(t.code) == len(ten.ids()) else "unread", there=lessons, of=len(ten.ids()), read=read.get(t.code, 0))))
    return out
