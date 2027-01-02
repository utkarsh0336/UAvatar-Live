"""The live face in the lesson: which sentence it speaks now, in which mood, and how far ahead (PLAN.md, sections 9 and 10).

The voice leads. The browser has the clock and the sound; from here come only pictures, a few seconds ahead of what it plays, each with its sentence and its time in it.
A picture that comes too late is dropped there. When the student stops the lesson, nothing more is made for it; the sentences of an answer go first.
"""
from __future__ import annotations

import asyncio
import functools
import io
import subprocess
import wave
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import imageio_ffmpeg
from PIL import Image

from ..contract import Avatar
from ..contract.models import Back, Bye, Cue, FacePicture, FromBrowser, FromServer, GoOn, Hello, Pause, Question, Reaction, Ready, Sound
from ..steps.face import starts
from . import reactions, rules
from .face import NEUTRAL, PER_SECOND, RATE, TAIL, Face, of_this_device
from .session import Session

AHEAD = 3.0  # seconds of pictures that the browser has in its hand
JUMPED = 0.8  # the clock of the browser is so far from where it should be: he went back, or on
SHORTEST = 0.9  # seconds: a look that goes sooner is only a twitch in the live face
AGAIN = 5.0  # seconds: so long after a lost line to the face server it is tried again


@functools.lru_cache(maxsize=64)
def sound_of(file: Path) -> bytes:
    """A sound file of the lesson as 16 bit, 16 kHz, one channel. Empty: it cannot be read."""
    try:
        with wave.open(str(file)) as w:  # one that has this form already needs no program
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2):
                return w.readframes(w.getnframes())
    except (OSError, EOFError, wave.Error):
        pass
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(file), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"], stdin=subprocess.DEVNULL, capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.stdout


def of_wav(sound: bytes, rate: int = RATE) -> bytes:
    """The sound of an answer in the same form, whatever rate the voice speaks with."""
    with wave.open(io.BytesIO(sound)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (rate, 1, 2):
            return w.readframes(w.getnframes())
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", str(rate), "-"], input=sound, capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def calm(mood: str) -> str:
    """How he looks while no rule asks for anything else."""
    return "serious" if mood == "serious" else NEUTRAL


def expression_at(cues: list[Cue], t: float, mood: str) -> str:
    """The mood of the face at this second of the lesson. In a serious lesson nothing cheerful, whatever a plan says."""
    now = [c for c in cues if c.what == "expression" and c.at <= t < c.at + c.seconds]
    want = now[-1].id if now else calm(mood)
    return calm(mood) if want in rules.off_in(mood) else want


class Look(NamedTuple):
    """An expression for some seconds of an answer's sound (reactions.py)."""

    begins: float
    ends: float
    expression: str


@dataclass
class Sentence:
    id: str
    sound: bytes
    of_lesson: float | None  # the second of the lesson at which it begins; None: it belongs to an answer
    at: float = 0.0  # where it begins in its answer
    looks: list[Look] = field(default_factory=list)  # of its answer: also those that come while it is being spoken

    def look(self, t: float, mood: str) -> str:
        """How he looks at this second of it. In a serious lesson nothing cheerful."""
        want = next((x.expression for x in reversed(self.looks) if x.begins <= self.at + t < x.ends), "") or calm(mood)
        return calm(mood) if want in rules.off_in(mood) else want


class Faces:
    """One lesson in one browser. `send` puts one message with its picture on the line."""

    def __init__(self, session: Session, face: Callable[[], Face], pictures: Callable[[], dict[str, Image.Image]], folder: Path, send: Callable[[FromServer, bytes], Awaitable[None]]) -> None:
        self.session, self.make, self.pictures, self.folder, self.send = session, face, pictures, folder, send
        self.face: Face | None = None
        self.answers: deque[Sentence] = deque()
        self.asked = False  # the lesson stands still for a question
        self.at = self.since = 0.0  # the clock of the browser, and when it said so
        self.runs = False
        self.done: dict[str, float] = {}  # by sentence of the lesson: up to where its pictures are sent
        self.turn = 0  # one more: what is being made now is not wanted any more
        self.wake = asyncio.Event()
        self.task: asyncio.Task | None = None
        self.problem = ""
        self.sounded: tuple[str, float, list[Look]] = "", 0.0, []  # the answer that goes to the browser now: its seconds so far, and his looks in it

    # --- what the browser says and gets ---
    def hears(self, m: FromBrowser) -> None:
        if isinstance(m, Hello) and m.face and self.task is None:
            self.task = asyncio.create_task(self._work())
        if isinstance(m, Hello) and m.at:
            self._clock(self.session.second_of(m.at), False)
        elif isinstance(m, Ready):
            self._clock(m.until, None)
        elif isinstance(m, Question) and not self.asked:
            self.asked, self.runs = True, False
            self._drop()
        elif isinstance(m, Pause):
            self._clock(self.now(), False)
        elif isinstance(m, GoOn | Back | Bye):
            self.answers.clear()
            self._drop()
            self.asked = False
            self._clock(self.now(), isinstance(m, GoOn))
        self.wake.set()

    def sees(self, m: FromServer, sound: bytes) -> None:
        """What the browser gets from the others: the sentences of an answer, and with TRAINER_REACTIONS=1 his small reactions in it."""
        if self.task and reactions.on():
            if isinstance(m, Reaction) and m.clock == "output":
                begins = m.offset_samples / m.sample_rate
                self._answer(m.answer)[2].append(Look(begins, begins + max(SHORTEST, (m.attack_ms + m.hold_ms + m.release_ms) / 1000), m.expression))
            elif getattr(m, "hush", False):  # the student speaks: nothing more of what he wanted to say
                self.answers.clear()
                self._drop()
        if self.task and isinstance(m, Sound) and m.question:
            _, at, looks = self._answer(m.question)
            self.sounded = m.question, at + m.seconds, looks
            if sound:
                self.answers.append(Sentence(m.id, sound, None, at, looks))
                self.wake.set()

    def _answer(self, id: str) -> tuple[str, float, list[Look]]:
        if self.sounded[0] != id:
            self.sounded = id, 0.0, []
        return self.sounded

    def _drop(self) -> None:
        self.turn += 1
        try:
            if self.face:
                self.face.stop()
        except OSError:
            pass  # its line is gone: _work sees that too

    def now(self) -> float:
        """The second of the lesson that the browser plays."""
        return self.at + (asyncio.get_running_loop().time() - self.since if self.runs else 0)

    def _clock(self, t: float, runs: bool | None) -> None:
        """`runs` None: only the time is known. Two reports with the same second: it stands still."""
        if runs is None:
            runs = t > self.at + 0.05 or self.runs and t > self.at
        if abs(t - self.now()) > JUMPED:
            self.done = {}
            if not self.asked:
                self._drop()
        self.at, self.since, self.runs = t, asyncio.get_running_loop().time(), runs

    def _close(self) -> None:
        if close := getattr(self.face, "close", None):
            close()
        self.face = None

    async def stop(self) -> None:
        self._drop()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self._close()

    # --- the work ---
    async def _work(self) -> None:
        while True:
            try:
                await self._shows()
            except OSError as e:  # without the live face the lesson goes on: the page shows his still picture or the clip of his mood
                if str(e) != self.problem:
                    print(f"The live face does not work, it is tried again: {e}", flush=True)
                self.problem = str(e)
            self._close()
            await asyncio.sleep(AGAIN)

    async def _shows(self) -> None:
        self.face = await asyncio.to_thread(self.make)
        await asyncio.to_thread(lambda: self.face.start(self.pictures()))
        self.problem = ""
        while True:
            self.wake.clear()
            if sentence := await self._next():
                await self._speak(sentence)
                continue
            try:
                await asyncio.wait_for(self.wake.wait(), 0.25)
            except TimeoutError:
                pass

    async def _next(self) -> Sentence | None:
        if self.answers:
            return self.answers.popleft()
        if self.asked:
            return None
        now = self.now()
        for c in self.session.cues:
            if c.what == "say" and c.id and now < c.at + c.seconds and c.at < now + AHEAD and self.done.get(c.step, 0) < c.seconds:
                sound = await asyncio.to_thread(sound_of, self.folder / self.session.folder / c.id)
                if sound:
                    return Sentence(c.step, sound, c.at)
                self.done[c.step] = c.seconds
        return None

    async def _speak(self, s: Sentence) -> None:
        turn, mood, lesson = self.turn, self.session.lesson.mood, s.of_lesson is not None
        sound = s.sound if lesson else await asyncio.to_thread(of_wav, s.sound)
        begin = max(self.done.get(s.id, 0), self.now() - s.of_lesson) if lesson else 0.0
        face, seen = self.face, lambda at: expression_at(self.session.cues, s.of_lesson + at, mood) if lesson else s.look(at, mood)
        face.expression(seen(begin))
        pictures = face.speak(sound, begin)
        while (picture := await asyncio.to_thread(next, pictures, None)) is not None and turn == self.turn:
            at = FacePicture(type="face", sound=s.id, at=round(picture.at, 3), expression=picture.expression, label=face.label, head=picture.head)
            await self.send(at, picture.jpeg)
            face.expression(seen(picture.at + 1 / PER_SECOND))
            if not lesson:
                continue
            self.done[s.id] = picture.at + 1 / PER_SECOND
            while turn == self.turn and s.of_lesson + picture.at > self.now() + AHEAD:
                await asyncio.sleep(0.05)
        if lesson and turn == self.turn:
            self.done[s.id] = len(sound) / 2 / RATE + TAIL + 1


def of_avatar(a: Avatar, folder: Path, session: Session) -> Callable[[Callable[[FromServer, bytes], Awaitable[None]]], Faces]:
    """The live face of this avatar for `session.run`."""
    return lambda send: Faces(session, of_this_device(), lambda: starts(a, folder), folder, send)
