"""He listens while a student still speaks, and stops when somebody interrupts him (docs/STRICT_INTERACTION.md). Off by default.

    TRAINER_INTERACTION=stop,pause      a list of parts, or "all"

    listen      his face answers while the student still speaks (L01 to L03). Brings TRAINER_REACTIONS along
    stop        a real interruption stops him at once, "mm-hmm" and a chair do not; then the lesson goes on at the exact place of speech and board (L05, L06)
    pause       he waits as long as the thought needs, and no sound of his falls into a short pause (L04, L07)
    languages   Hindi and English mixed, if the student speaks so (L09)
    manner      short answer first, one small step, real choices: the ten principles (L08, P01 to P10)

Each part works alone. Without the switch every byte on the line is as before (tests/test_interaction.py). The messages here are beside the contract, as those of the call (call.py): only a page
that said that it can read them gets them.
"""
from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel

ON, V = "TRAINER_INTERACTION", 2
PARTS = ("listen", "stop", "pause", "languages", "manner")
WITH_THE_PAGE = {"listen", "stop"}  # the page has its own work in these; the others are only the service


def parts() -> frozenset[str]:
    said = {x.strip() for x in os.environ.get(ON, "").split(",")}
    return frozenset(PARTS if "all" in said else said & set(PARTS))


def grown() -> bool:
    """TRAINER_STUDENTS=adults: he talks about their own things as with a grown-up. Without it a sad or a private word gets the answer for a pupil: no question, a person of trust."""
    return os.environ.get("TRAINER_STUDENTS", "") == "adults"


def agreed(opened: dict) -> frozenset[str]:
    """What holds in this talk. `opened`: the message with which the page opens it, {"interaction": {"v": 2, "parts": [...]}} from a page that knows the new messages."""
    can = opened.get("interaction")
    said = can.get("parts") if isinstance(can, dict) and can.get("v") == V else None
    return parts() - (WITH_THE_PAGE - {x for x in (said if isinstance(said, list) else ()) if isinstance(x, str)})


class Offer(BaseModel):
    """To the page, as soon as the line is open: these parts are switched on here."""

    type: Literal["interaction"] = "interaction"
    v: Literal[2] = V
    parts: list[str]


class Hearing(BaseModel):
    """What the service hears of the student's line: the page shows that he listens."""

    type: Literal["hearing"] = "hearing"
    session_id: str
    line: int
    state: Literal["begins", "goes_on", "pause", "ends", "dropped"]
    at: int  # the sample of the microphone since the talk was opened


class ReactionOff(BaseModel):
    """The words were corrected, or the line was nothing: what was shown from this clause on goes back softly."""

    type: Literal["reaction_off"] = "reaction_off"
    session_id: str
    line: int
    from_clause: int


class Loud(BaseModel):
    """It was a chair, his own echo or "mm-hmm": back to the usual loudness, at the place where he stopped."""

    type: Literal["loud"] = "loud"
    turn_id: int
