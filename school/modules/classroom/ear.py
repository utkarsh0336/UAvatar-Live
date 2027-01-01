"""The ear of this computer for one answer: a student says it instead of typing it, where the browser cannot listen by itself (module 5, a quiz).

Only for the student's own device, only with the yes `voice` of the parents, at most half a minute. The sound goes to the avatar's ear on this computer, comes back as text and is
gone. Nothing of it is written down here: the student reads the text, changes it and sends it like a typed answer.
"""
from __future__ import annotations

import anyio
from fastapi import APIRouter, Request
from pydantic import BaseModel

from school import db
from school.languages import FIRST, Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import teacher, tongue

router = APIRouter()
LONGEST = 30 * 32000
WHO = "eitan"  # the ear belongs to the computer, not to one avatar: this one is always there


class CanHear(BaseModel):
    hears: bool
    """This computer hears this language, and this student may speak. False: there is no button for it, typing is always there."""


class Text(BaseModel):
    text: str
    """As the student would type it: a number in figures. "": nothing was understood."""


def _may(me: Person) -> bool:
    with db.school(me) as c:
        return ask("people.agreed", c, me.id, "voice", stand_in=True)


@router.get("/ear")
def can_hear(language: Language = FIRST, me: Person = need("student")) -> CanHear:
    return CanHear(hears=language in teacher.chosen(WHO).can().get("hears", []) and _may(me))


@router.post("/ear")
async def hear(request: Request, language: Language = FIRST, me: Person = need("student")) -> Text:
    """16 bit, 16,000 values a second, one channel."""
    sound = await request.body()
    if not sound or len(sound) > LONGEST:
        raise Refused(422, "The recording is empty or longer than 30 seconds.", code="empty_question")
    return await anyio.to_thread.run_sync(_heard, me, sound, language)


def _heard(me: Person, sound: bytes, language: str) -> Text:
    from .api import UNSURE
    if not _may(me):
        raise Refused(403, "Your parents have not said yes to your voice.", "Type your answer.", code="no_voice_yes")
    text, sure, _ = teacher.chosen(WHO).hear(sound, language) or ("", 0.0, "")
    return Text(text=tongue.answer_in_figures(text, language) if text.strip() and sure >= UNSURE else "")
