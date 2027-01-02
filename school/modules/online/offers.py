"""What the module "online" does for the others (docs/school/CONTRACTS.md).

    online.code(me, wrong=False) -> None       for a call that opens with a code (module 2, /classroom/join): Refused with 429 when this person guessed too often; wrong=True: one more
    online.picture(session, words, jpeg) -> None      one picture of his live face, for the line of the picture (module 2, bridge.py). It returns at once and never fails
    online.over(session) -> None               the lesson has ended: its room ends now and not only with the next round
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import calm, rooms

if TYPE_CHECKING:
    from school.people import Person


def code(me: Person, wrong: bool = False) -> None:
    calm.code(me.id, wrong)


def picture(session: str, words: dict, jpeg: bytes) -> None:
    from . import picture as pictures
    pictures.take(session, words, jpeg)


def over(session: str) -> None:
    from . import picture as pictures
    pictures.over(session)
    rooms.WORK.hurry()
