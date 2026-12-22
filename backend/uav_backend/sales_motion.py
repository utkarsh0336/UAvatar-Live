"""Versioned, private-input-free Sales motion cues for a future full-body rig.

This module routes authored cue IDs. It neither learns from footage nor renders Nancy.
"""
from dataclasses import dataclass
import re

PROFILE = "nancy-sales-motion-v1"
FACE_PROFILE = "nancy-sales-face-v1"
# Top reps keep the same speech rate before and after an objection (docs/NANCY_SALES_DELIVERY_STYLE.md):
# the calm cue stays in face/hands, not in a slower voice.
VOICE_RATE = {"price_objection": 1.0, "respect_refusal": 1.0}
CHANNELS = frozenset({"face", "torso", "left_hand", "right_hand"})
CUES = frozenset({"neutral_explain", "price_objection", "respect_refusal"})
REFUSAL = re.compile(
    r"\b(?:not interested|no (?:meeting|demo|thanks|follow[- ]up)|please stop|"
    r"(?:don't|do not) (?:call|email|contact|follow up)|take me off)\b", re.I)
PRICE = re.compile(r"\b(?:too expensive|over budget|price|pricing|discount|fixed rate|cost)\b", re.I)


def choose_cue(text: str, stage: str, next_stage: str) -> str:
    text = text[:640].replace("\u2019", "'")
    if next_stage in {"declined", "closed"} or stage == "closed" or REFUSAL.search(text):
        return "respect_refusal"
    if PRICE.search(text):
        return "price_objection"
    return "neutral_explain"


def worker_profile(hello: dict | None) -> str | None:
    if not isinstance(hello, dict) or hello.get("fake") is not False:
        return None
    declared = hello.get("motion_channels")
    if not isinstance(declared, list) or not all(isinstance(x, str) for x in declared):
        return None
    name = hello.get("motion_profile")
    if name == FACE_PROFILE and {"facial_idle", "audio_lips"}.issubset(declared):
        return FACE_PROFILE
    if name == PROFILE and CHANNELS.issubset(declared):
        return PROFILE
    return None


def suitable_worker(hello: dict | None) -> bool:
    return worker_profile(hello) is not None


@dataclass
class MotionGate:
    """Worker-side reference: closed/finalized turns cannot revive after barge-in."""
    latest: int = 0
    active: int | None = None
    cue: str | None = None

    def begin(self, turn: int, cue: str) -> bool:
        if type(turn) is not int or turn <= self.latest or not isinstance(cue, str) or cue not in CUES:
            return False
        self.latest, self.active, self.cue = turn, turn, cue
        return True

    def cancel(self, turn: int) -> None:
        if type(turn) is not int or turn < self.latest:
            return
        self.latest, self.active, self.cue = turn, None, None

    def finished(self, turn: int) -> None:
        if self.active == turn:
            self.cancel(turn)

    def cue_for(self, turn: int) -> str | None:
        return self.cue if self.active == turn else None

