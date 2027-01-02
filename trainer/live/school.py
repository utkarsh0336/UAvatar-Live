"""The avatar in a class of the school: `WS /avatars/{id}/class` (trainer/service/lessons.py). The school has the clock, the words and the rules; from here comes his live face.

    the class says    {"type": "hello", "face": "practice" | "10.0.0.5:8790" | ""}   first. "": no face, but his voice stays loaded as long as the class runs
                      {"type": "plan", "folder", "mood", "sounds": [{"id", "file", "at", "seconds", "expression"}]}   the sentences of the lesson on the clock
                      {"type": "clock", "t", "playing", "wait", "rate"}               after every change: start, stop, one step back, an answer that holds the lesson
                      {"type": "answer", "id", "file" | the WAV as the next message, "expression"}   one sentence that is said now, outside of the lesson
                      {"type": "hush"}                                               he is stopped: nothing more of this answer
    the class gets    {"type": "face", "sound", "at", "expression", "label", "head"} (contract.FacePicture), then the picture as JPEG
                      with "small" in the hello: every second picture once more in a small size, with "small": true, for phones and weak lines
                      {"type": "away", "say"}                                        the face server does not answer. It is tried again; the class shows his clips meanwhile

The sound leads here too: a picture belongs to a second of a sentence, and each screen shows it when its loudspeaker is there (frontend/src/teacher/player/face.ts).
"""
from __future__ import annotations

import asyncio
import functools
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from pydantic import BaseModel, ValidationError

from ..contract.models import Cue, FacePicture
from ..video import cv2
from . import faces, reactions, rules
from .face import PER_SECOND, Face, PracticeFace, ServerFace
from .faces import Faces, Look, Sentence
from .school_words import ClassAnswer, ClassClock, ClassHello, ClassHush, ClassPlan, FromClass

BURST, QUICKER = 3.0, 1.5  # an answer: so many seconds of pictures at once, then so many times as quickly as he speaks. Else one sentence filled the line of every screen


SMALL = 288  # pixels of a small picture, about 10 kB


@functools.lru_cache(maxsize=64)
def small(jpeg: bytes) -> bytes:
    picture = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    return cv2.imencode(".jpg", cv2.resize(picture, (SMALL, SMALL), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()


@dataclass
class Plan:
    """What Faces wants to know of a lesson. A cue "say": step is the name of the sound on the screens, id its file."""

    folder: str = ""
    cues: list[Cue] = field(default_factory=list)
    lesson: SimpleNamespace = field(default_factory=lambda: SimpleNamespace(mood="cheerful"))


class ClassFaces(Faces):
    """One class. The same work as in a talk with one student, but the clock is the one of the school."""

    def __init__(self, face: Callable[[], Face], pictures: Callable[[], dict[str, Image.Image]], folder: Path, send: Callable[[object, bytes], Awaitable[None]], small: bool = False) -> None:
        super().__init__(Plan(), face, pictures, folder, self._in_time)
        self.out, self.rate, self.began, self.small = send, 1.0, {}, small

    def takes(self, m: BaseModel, sound: bytes = b"") -> None:
        if isinstance(m, ClassPlan):
            lesson = [Cue(at=s.at, seconds=s.seconds, step=s.id, what="say", id=s.file, why="the school") for s in m.sounds]
            moods = [Cue(at=s.at, seconds=s.seconds, step=s.id, what="expression", id=s.expression, why="the school") for s in m.sounds if s.expression]
            self.session.folder, self.session.cues, self.session.lesson.mood, self.done = m.folder, lesson + moods, m.mood, {}
            self._drop()
        elif isinstance(m, ClassClock):
            self._set(m)
        elif isinstance(m, ClassAnswer) and sound:
            looks = [Look(0, rules.MOST, m.expression)] if m.expression and reactions.on() else []  # the school says it only after it has checked the answer
            self.answers.append(Sentence(m.id, sound, None, looks=looks))
        elif isinstance(m, ClassHush):
            self.answers.clear()
            self.began.clear()
            self._drop()
        self.wake.set()

    def _set(self, m: ClassClock) -> None:
        loop = asyncio.get_running_loop()
        if abs(m.t - self.now()) > faces.JUMPED:
            self.done = {}
            if not self.answers and not m.wait:  # he was sent to another place: what is being made for the old one is not wanted
                self._drop()
        self.at, self.since, self.runs, self.rate = m.t, loop.time() + m.wait, m.playing, m.rate

    def now(self) -> float:
        """The second of the lesson that the screens play. While an answer holds the lesson it stands still, and the pictures of what comes after it are made already."""
        return self.at + max(0.0, asyncio.get_running_loop().time() - self.since) * self.rate if self.runs else self.at

    async def _in_time(self, m: FacePicture, jpeg: bytes) -> None:
        if not any(c.step == m.sound for c in self.session.cues):
            time = asyncio.get_running_loop().time
            began = self.began.setdefault(m.sound, time())
            while m.sound in self.began and m.at > BURST + QUICKER * (time() - began):
                await asyncio.sleep(0.05)
            if m.sound not in self.began:  # he was stopped
                return
        await self.out(m, jpeg)
        if self.small and round(m.at * PER_SECOND) % 2 == 0:
            await self.out(m.model_dump(mode="json") | {"small": True}, await asyncio.to_thread(small, jpeg))

    async def _shows(self) -> None:
        try:
            await super()._shows()
        except OSError as e:
            await self.out({"type": "away", "say": str(e)[:200]}, b"")
            raise


def maker(face: str) -> Callable[[], Face]:
    return PracticeFace if face == "practice" else lambda: ServerFace(face)


async def run(receive: Callable[[], Awaitable[str | bytes | None]], send: Callable[[dict, bytes], Awaitable[None]], pictures: Callable[[], dict[str, Image.Image]], folder: Path) -> None:
    """One class from its hello to its end. `receive` gives None when the line has ended."""
    line = asyncio.Lock()

    async def out(m: object, jpeg: bytes) -> None:
        async with line:  # a picture follows its own words
            await send(m if isinstance(m, dict) else m.model_dump(mode="json"), jpeg)

    shown: ClassFaces | None = None
    waits: ClassAnswer | None = None  # its sound is the next message
    try:
        while (said := await receive()) is not None:
            if isinstance(said, bytes):
                if shown and waits:
                    shown.takes(waits, said)
                waits = None
                continue
            try:
                m = FromClass.validate_json(said)
            except ValidationError:
                continue  # a newer school says something that this service does not know yet
            if isinstance(m, ClassHello):
                if shown:
                    await shown.stop()
                shown = ClassFaces(maker(m.face), pictures, folder, out, m.small) if m.face else None
                if shown:
                    shown.task = asyncio.create_task(shown._work())
            elif isinstance(m, ClassAnswer) and not m.file:
                waits = m
            elif shown and isinstance(m, ClassAnswer):
                if sound := await asyncio.to_thread(_own_file, folder, m.file):
                    shown.takes(m, sound)
            elif shown:
                shown.takes(m)
    finally:
        if shown:
            await shown.stop()


def _own_file(folder: Path, file: str) -> bytes:
    """A sound in his folder, as WAV. Nothing outside of it."""
    place = (folder / file).resolve()
    return place.read_bytes() if folder.resolve() in place.parents and place.suffix == ".wav" and place.is_file() else b""

