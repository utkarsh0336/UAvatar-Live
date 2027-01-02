"""His face answers while a student still speaks (docs/STRICT_INTERACTION.md, L01 to L03; only with TRAINER_INTERACTION=listen).

    the sound so far -> an ear of its own, which only guesses -> what each part of the sentence means (clauses.py) -> a small look -> the page, on the clock of the student's own sound

A guess moves his face and does nothing else: no answer is made from it, it is not written down, and it goes to nobody. One guess at a time, always of the newest sound, and none while the last
ear works: that one goes first. How a student feels is nobody's business here: `person="student"` in clauses.py, and the tone of a voice only makes a look a little stronger or weaker.
clauses.py, clause_rules.json and prosody.py are copies of those in backend/uav_backend (this folder does not import from there); tests/test_listening.py holds them equal.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Collection

from pydantic import BaseModel

from .clauses import LANGUAGES, Line
from .interaction import Hearing, ReactionOff
from .prosody import Ear
from .reactions import Manner
from .turns import RATE

FIRST, NEXT = 0.45, 0.16  # seconds of sound: before the first guess of a line, and new ones before the next
DIP, WHOLE, LONGEST = 6, 5.0, 10.0  # a part of the line is done: at a dip of the voice (pieces of 20 ms) when it has so many seconds, at the latest after the last number
TONE = 5  # pieces that the ear for the tone takes at once


class Listening:
    """Of one talk. Every `at` is a sample of the microphone since the talk was opened."""

    def __init__(self, manner: Manner, guess: Callable[[bytes], str | None] | None, send: Callable[[BaseModel], None], now: Callable[[], float], log: Callable[..., None],
                 task: Callable[[Awaitable], asyncio.Task], languages: Collection[str] = LANGUAGES) -> None:
        self.manner, self.guess, self.send, self.now, self.log, self.task = manner, guess, send, now, log, task
        self.line = Line(manner.seed if manner.seed else manner.session, tuple(languages), session_id=manner.session, person="student")
        self.tone = Ear(RATE)
        self.fresh: list[bytes] = []  # pieces that the ear for the tone has not had yet
        self.open = False
        self.works: asyncio.Task | None = None
        self.rests = False  # the last ear works now
        self._new()

    def _new(self) -> None:
        self.said, self.before, self.start, self.asked_at = "", "", 0, 0  # the words that are sure of earlier parts; the guess before; where the part begins in the sound; how far the last guess went
        self.pose, self.unchecked = "ready", False

    # --- what the call tells ---
    def begins(self, at: int, pose: str, unchecked: bool) -> None:
        self._new()
        self.pose, self.unchecked, self.open = pose, unchecked, True
        self.tone.begins()
        self.line.begins(self.line.line + 1, self.manner.turn, at)
        self._tells("begins", at)

    def piece(self, piece: bytes, turn: bytearray, quiet: int, at: int) -> None:
        """20 ms of the microphone; `turn`: everything of this line so far, `quiet`: pieces of silence at its end."""
        self.fresh.append(piece)
        if len(self.fresh) >= TONE:
            import numpy as np
            self.tone.feed(np.frombuffer(b"".join(self.fresh), "<i2") / 32768)
            self.fresh = []
        if not self.open or self.guess is None or self.rests or self.works is not None and not self.works.done() or quiet > DIP:
            return
        new = (len(turn) - self.asked_at) / 2 / RATE
        if new < (FIRST if self.asked_at == self.start else NEXT):
            return
        part = bytes(turn[self.start:])
        seconds = len(part) / 2 / RATE
        self.asked_at = len(turn)
        self.works = self.task(self._guesses(part, self.line.line, at, done=seconds >= WHOLE and quiet >= DIP - 2 or seconds >= LONGEST))

    async def _guesses(self, part: bytes, line: int, at: int, done: bool) -> None:
        text = await asyncio.to_thread(self.guess, part)
        if text is None:  # there is no ear for it here
            self.guess = None
            return
        if line != self.line.line or not self.open:
            return  # the line is over: an old guess says nothing any more
        whole = f"{self.said} {text}".strip()
        sure = len(self.said)
        for a, b in zip(whole.split(" "), self.before.split(" ")):  # two guesses that say the same are sure enough, but not their last word: it may be half of one
            if a != b:
                break
            sure = max(sure, whole.find(a, sure) + len(a)) if a else sure
        self.before = whole
        self._shows(self.line.heard(whole, sure if self.said or sure else 0, at, self.tone.tone()))
        if done:
            self.said, self.start = whole, self.start + len(part)

    def pause(self, at: int) -> None:
        if self.open:
            self._tells("pause", at)

    def goes_on(self, at: int) -> None:
        if self.open:
            self.line.goes_on(at)
            self._tells("goes_on", at)

    def heard(self, text: str, at: int) -> None:
        """The last ear has read what was said up to this pause: these words are sure. He may still go on."""
        if self.open:
            self.manner.heard = text or self.manner.heard
            self._shows(self.line.settles(text, at, self.tone.tone()) if text else self.line.pause(at))

    def ends(self, at: int) -> None:
        if self.open:
            self.open = False
            self._shows(self.line.ends(at))
            self._tells("ends", at)

    def dropped(self, at: int) -> None:
        """It was nobody: what he showed for it goes."""
        if self.line.line:
            self._shows(self.line.dropped())
            self.open = False
            self._tells("dropped", at)

    # --- out ---
    def _tells(self, state: str, at: int) -> None:
        self.send(Hearing(session_id=self.manner.session, line=self.line.line, state=state, at=at))

    def _shows(self, some: list[dict]) -> None:
        for m in some:
            if m["type"] == "reaction_off":
                self.send(ReactionOff(session_id=m["session_id"], line=m["line"], from_clause=m["from_clause"]))
            elif made := self.manner.listens(m, self.now(), self.pose, self.unchecked):
                self.log("reaction", reaction=made.reaction, phase=made.phase, emotion=made.emotion, turn=made.turn_id, clause=made.clause_id, line=made.line)
                self.send(made)
