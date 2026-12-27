"""The voice and the ear of the live lesson: `speak(text, tone)` gives the sound and the time of each word, `hear(sound)` gives the text.

An avatar speaks with its own voice (VoxCPM2, steps/voice_program.py). What was made before the lesson lies in the store and comes at once; an answer is made while he
teaches, and heard before it is played. No room on the graphics card, too slow, or a word is missing: Kokoro speaks this sentence, a stand-in. Kokoro and the ear for
questions run in speech_program.py. Where nothing is installed there is no sound: the answers are read as text, and a typed question works everywhere.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import subprocess
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .. import store
from ..settings import REPO, big
from ..tools import TOOLS, card_is_taken, taken
from . import windows
from .sentences import TRIES, Kept, make, style
from .spoken import spoken

STAND_IN = "am_michael"  # the voice of the sounds of the sample lesson
SPEED = {"calm": 0.95, "numbers": 0.9, "question": 1.0, "praise": 1.03, "serious": 0.92, "lead": 1.0}
MOST_SOUND = 30 * 32000  # half a minute
MOST_KEPT = 40  # sentences of the stand-in that one lesson keeps, about 10 MB
WINDOWS_RATE = {"numbers": -1, "serious": -1, "calm": 0, "question": 0, "praise": 1, "lead": 0}  # the voice of Windows: -10 to 10
PATIENCE = 8.0  # seconds for one sentence of an answer. Then Kokoro speaks it
LIVE_GB = 3.2  # what the own voice took of the graphics card in a lesson (its smaller form, measured beside the answer model, which left 3.4 free)


@dataclass(frozen=True)
class Spoken:
    sound: bytes  # WAV; empty: there is no voice here, only the text
    seconds: float
    words: tuple[tuple[str, float, float], ...]
    stand_in: bool = False  # not the own voice


@dataclass(frozen=True)
class Own:
    """The voice of one avatar: the sound that I chose, its add-on, and what is made already."""

    like: str
    addon: str
    kept: Kept
    names: tuple[str, ...] = ()


def _without_voice(text: str) -> Spoken:
    words, at = [], 0.0
    for w in text.split():
        words.append((w, round(at, 3), 0.38))
        at += 0.38
    return Spoken(b"", round(at + 0.3, 3), tuple(words))


class Speech:
    def __init__(self) -> None:
        # Three programs: he can hear one question while the answer to another is being spoken.
        self._programs: dict[str, subprocess.Popen] = {}
        self._locks = {"speak": threading.Lock(), "hear": threading.Lock(), "own": threading.Lock()}
        self._made: dict[tuple[str, str], Spoken] = {}  # laid ready before the first question, in the voice that was there
        self._stood_in: dict[tuple[str, str], Spoken] = {}  # what the stand-in said in this lesson. What the own voice said lies in its store
        self.own: Own | None = None

    def of(self, own: Own | None) -> Speech:
        """The same programs, with the voice of this avatar."""
        speech = copy.copy(self)
        speech.own, speech._made, speech._stood_in = own, {}, {}
        return speech

    @staticmethod
    def python() -> Path:
        return big("envs/speech") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def kokoro(self) -> bool:
        return os.environ.get("TRAINER_SPEECH", "") != "off" and self.python().is_file() and (big("models/kokoro") / "kokoro-v1.0.onnx").is_file()

    def there(self) -> bool:
        """A voice and an ear: Kokoro and faster-whisper, or for practice those of Windows (windows.py)."""
        return self.kokoro() or windows.on()

    def kind(self) -> str:
        """For the label of the page, in its language: "own" (his own voice), "kokoro" or "windows" (stand-ins), "none"."""
        if self.kokoro():
            return "own" if self.own else "kokoro"
        return "windows" if windows.on() else "none"

    def practice(self) -> str:
        """What stands in for his own voice and the real ear, for the label of the page: "" when nothing does."""
        if self.kokoro():
            return "" if self.own else "the stand-in voice Kokoro"
        return windows.NAME if windows.on() else "no voice and no ear on this device"

    def _works(self, kind: str) -> bool:
        return (p := self._programs.get(kind)) is not None and p.poll() is None

    def _ask(self, kind: str, question: dict) -> dict:
        with self._locks[kind]:
            if not self._works(kind):
                self._start(kind)
            p = self._programs[kind]
            p.stdin.write(json.dumps(question) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline() or '{"problem": "ended"}')

    def _start(self, kind: str) -> None:
        tool = TOOLS["voxcpm"]
        command = [store.python("voxcpm"), "-X", "utf8", REPO / tool.program, store.folder(tool.models[0]), "small"] if kind == "own" else [
            self.python(), "-X", "utf8", REPO / "trainer/live/speech_program.py", big("models"), STAND_IN]
        p = subprocess.Popen(command, cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
        if "ready" not in p.stdout.readline():
            p.kill()
            raise OSError("The program for the voice did not start.")
        self._programs[kind] = p

    def warm(self) -> str:
        """Loads the own voice, before the first answer needs it. Says why not."""
        if self.own is None or os.environ.get("TRAINER_SPEECH", "") == "off":
            return "There is no own voice."
        with self._locks["own"]:
            if self._works("own"):
                return ""
            if not store.there(TOOLS["voxcpm"].models[0]):
                return "The model of the voice is not on this device."
            if card_is_taken():
                return "A job works on the graphics card."
            if why := taken(LIVE_GB):
                return why
            try:
                self._start("own")
            except OSError as e:
                return str(e)
            return ""

    def rest(self) -> None:
        """No lesson is held any more: the graphics card is free for other work."""
        with self._locks["own"]:
            if p := self._programs.pop("own", None):
                p.kill()
                p.wait()

    def speak(self, text: str, tone: str = "calm", own: bool = True) -> Spoken:
        """Sentences that come again and again are made once. Not `own`: the stand-in, also where the own voice could speak."""
        return own and (self._made.get((text, tone)) or self._own(text, tone)) or self._stand_in(text, tone) or _without_voice(text)

    def _own(self, text: str, tone: str) -> Spoken | None:
        if self.own is None:
            return None
        made, until = self.own.kept.get(text, tone), time.monotonic() + PATIENCE
        if made is None and self._works("own"):
            try:
                made = make(lambda q: self._ask("own", q | {"within": until - time.monotonic()}), text, about=style(tone), like=self.own.like, addon=self.own.addon,
                            names=self.own.names, tries=TRIES)
            except (OSError, ValueError, KeyError):  # it ended, or it says that the time is over
                return None
            self.own.kept.put(text, tone, made)
        return Spoken(made.sound, made.seconds, made.words) if made and not made.missing else None

    def _stand_in(self, text: str, tone: str) -> Spoken | None:
        if done := self._stood_in.get((text, tone)):
            return done
        try:
            if windows.on() and not self.kokoro():
                made = Spoken(*windows.shared().speak(text, rate=WINDOWS_RATE.get(tone, 0)), stand_in=True)
            elif self.there():
                out = self._ask("speak", {"speak": spoken(text), "speed": SPEED.get(tone, 1.0), "shown": text})
                made = Spoken(base64.b64decode(out["wav"]), out["seconds"], tuple(tuple(w) for w in out["words"]), stand_in=True)
            else:
                return None
        except (OSError, ValueError, KeyError):
            return None
        self._stood_in[text, tone] = made
        if len(self._stood_in) > MOST_KEPT:
            self._stood_in.pop(next(iter(self._stood_in)))
        return made

    def keep(self, text: str, tone: str = "calm") -> None:
        self._made[text, tone] = self.speak(text, tone)

    def hear(self, sound: bytes, hint: str = "") -> str | None:
        """None: this device cannot hear. Empty: nothing was understood. The sound is not kept."""
        return self.hear_sure(sound, hint)[0]

    def hear_sure(self, sound: bytes, hint: str = "") -> tuple[str | None, float]:
        """The text, and how sure the ear is (0 to 1; faster-whisper gives only what it is sure enough of, so 1)."""
        if not self.there() or os.environ.get("TRAINER_EAR") == "off":  # a test without a spoken question saves its 1.6 GB
            return None, 0.0
        try:
            if windows.on() and not self.kokoro():
                return windows.shared().hear(sound[:MOST_SOUND])
            return self._ask("hear", {"hear": base64.b64encode(sound[:MOST_SOUND]).decode(), "hint": hint}).get("text", ""), 1.0
        except (OSError, ValueError):
            return None, 0.0

    def close(self) -> None:
        for p in self._programs.values():
            p.stdin.close()
        self._programs.clear()


def names(*some: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(filter(None, some)))


def own_voice(like: Path | None, addon: Path | None, made: Path | None, called: Iterable[str]) -> Own | None:
    """`made`: the folder with the sentences that came with the lesson."""
    if like is None or not like.is_file():
        return None
    addon = addon if addon and addon.is_file() and addon.suffix == ".safetensors" else ""
    return Own(str(like), str(addon), Kept(like, addon, made), names(*called))
