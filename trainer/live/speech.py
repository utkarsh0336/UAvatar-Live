"""The voice and the ear of the live lesson: `speak(text, tone)` gives the sound and the time of each word, `hear(sound)` gives the text.

An avatar speaks with its own voice (VoxCPM2, steps/voice_program.py). What was made before the lesson lies in the store and comes at once; an answer is made while he
teaches, and heard before it is played. No room on the graphics card, too slow, or a word is missing: Kokoro speaks this sentence, a stand-in. Kokoro and the ear for
questions run in speech_program.py. Where nothing is installed there is no sound: the answers are read as text, and a typed question works everywhere.
"""
from __future__ import annotations

import base64
import copy
import json
import logging
import os
import subprocess
import threading
import time
import wave
from collections.abc import Callable, Hashable, Iterable
from concurrent.futures import Future
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from .. import languages, store
from ..settings import REPO, big, no_window
from ..tools import TOOLS, card_is_taken, taken
from . import on_card, reading, windows
from .sentences import TRIES, Kept, Made, make, manner_of, style, tone_of
from .sound import open_wav, stretch, wav
from .spoken import spoken, tongue
from .turns import names_of

_LOG = logging.getLogger("trainer.live.ears")
STAND_IN = "am_michael"  # the voice of the sounds of the sample lesson
SPEED = {"calm": 0.95, "numbers": 0.9, "question": 1.0, "praise": 1.03, "serious": 0.92, "lead": 1.0}
MOST_SOUND = 30 * 32000  # half a minute
MOST_KEPT = 40  # sentences of the stand-in that one lesson keeps, about 10 MB
WINDOWS_RATE = {"numbers": -1, "serious": -1, "calm": 0, "question": 0, "praise": 1, "lead": 0}  # the voice of Windows: -10 to 10
QUICKER = {"clear": 0.94, "warm": 1.02}  # what the manner of the moment does to the speed of a stand-in (sentences.MANNERS): Kokoro
WINDOWS_STEPS = {"clear": -1}  # and the voice of Windows
READINGS = 3  # so many times at most a sentence is read, until one reading does not break out (reading.py)
AGAIN_IN = 3.0  # seconds: only with so much of the patience left it is read once more
PATIENCE = 8.0  # seconds for one sentence of an answer. Then Kokoro speaks it
LIVE_GB = 3.2  # what the own voice took of the graphics card in a lesson (its smaller form, measured beside the answer model, which left 3.4 free)


def many_languages() -> Path | None:
    """The ear for students who speak Hindi, Hebrew or Spanish (two_ears.py): Systran/faster-whisper-small, MIT, 0.5 GB, one for both parts of this project. TRAINER_EAR_MIXED: another folder, or off."""
    said = os.environ.get("TRAINER_EAR_MIXED", "").strip()
    folders = [] if said == "off" else [Path(said)] if said else [big("models") / "whisper-small", Path.home() / ".cache/uavatar-live/models/whisper/small"]
    return next((f for f in folders if (f / "model.bin").is_file()), None)


def threads() -> int:
    """So many of the processor the ear gets that only guesses for his face: never so many that the last ear and his voice wait for it."""
    return max(1, min(4, (os.cpu_count() or 2) // 4))


@dataclass(frozen=True)
class Spoken:
    sound: bytes  # WAV; empty: there is no voice here, only the text
    seconds: float
    words: tuple[tuple[str, float, float], ...]
    stand_in: bool = False  # not the own voice
    checked: bool = True  # False: his own voice, and no ear for this language has listened to it


@dataclass(frozen=True)
class Own:
    """The voice of one avatar: the sound that I chose, its add-on, and what is made already."""

    like: str
    addon: str
    kept: Kept
    names: tuple[str, ...] = ()


class Once:
    """The same order twice at the same time is one job: the second one waits for the first and gets the same. Under full load an order that is not answered in time is sent again,
    and his voice made the same sentence twice (tests/test_once.py). What is made is kept elsewhere: here only what is being made now."""

    def __init__(self) -> None:
        self._lock, self._jobs = threading.Lock(), {}

    def __call__[T](self, key: Hashable, work: Callable[[], T]) -> T:
        with self._lock:
            job = self._jobs.get(key)
            if mine := job is None:
                job = self._jobs[key] = Future()
        if mine:
            try:
                job.set_result(work())
            except BaseException as e:  # noqa: BLE001 - whatever it is, nobody waits for ever
                job.set_exception(e)
            finally:
                with self._lock:
                    del self._jobs[key]
        return job.result()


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
        self._locks = {"speak": threading.Lock(), "hear": threading.Lock(), "own": threading.Lock(), "guess": threading.Lock(), "mixed": threading.Lock()}
        self._made: dict[tuple[str, str], Spoken] = {}  # laid ready before the first question, in the voice that was there
        self._stood_in: dict[tuple[str, str], Spoken] = {}  # what the stand-in said in this lesson. What the own voice said lies in its store
        self.ears: dict[str, str] = {}  # where each program that hears works: "card" or "processor"
        self.off_card: set[str] = set()  # these ended on the card: until the service starts again they work on the processor
        self.own: Own | None = None
        self._once = Once()  # of all avatars together: the key says whose voice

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
            try:
                answer = self._line(kind, question)
            except OSError:
                if self.ears.get(kind) != "card":
                    raise
                answer = None
            if answer is None and self.ears.get(kind) == "card":  # the driver of the card fell, and the program with it: the same sentence again, on the processor
                _LOG.warning("The ear (%s) ended on the graphics card and goes on on the processor.", kind)
                self.off_card.add(kind)
                self._start(kind)
                answer = self._line(kind, question)
            answer = answer or {"problem": "ended"}
            for news in answer.pop("news", ()):
                _LOG.warning("The ear (%s): %s", kind, news)
            return answer

    def _line(self, kind: str, question: dict) -> dict | None:
        p = self._programs[kind]
        p.stdin.write(json.dumps(question) + "\n")
        p.stdin.flush()
        said = p.stdout.readline()
        return json.loads(said) if said else None

    def _start(self, kind: str) -> None:
        tool = TOOLS["voxcpm"]
        command = [store.python("voxcpm"), "-X", "utf8", REPO / tool.program, store.folder(tool.models[0]), "small"] if kind == "own" else [
            self.python(), "-X", "utf8", REPO / "trainer/live/speech_program.py", big("models"), STAND_IN, *([kind, str(threads()), *([str(many_languages())] if many_languages() else [])] if kind in ("guess", "mixed") else [])]
        hears = kind in on_card.NEEDS
        keep = LIVE_GB if self.own is not None and not self._works("own") and store.there(TOOLS["voxcpm"].models[0]) else 0.0
        why = ("it ended there" if kind in self.off_card else on_card.place(kind, taken, card_is_taken, keep)) if hears else ""
        env = None if kind == "own" else {**os.environ, "TRAINER_EAR_ON": "card" if hears and not why else "processor"}  # who only speaks needs no room there
        p = subprocess.Popen(command, cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=no_window(), env=env)
        if "ready" not in (said := p.stdout.readline()):
            p.kill()
            if hears and not why:  # not even the start was possible there
                self.off_card.add(kind)
                return self._start(kind)
            raise OSError("The program for the voice did not start.")
        if hears:
            self.ears[kind] = "card" if "card" in said.split()[:2] else "processor"
            _LOG.warning("The ear (%s) works on the %s%s", kind, "graphics card." if self.ears[kind] == "card" else "processor: ", "" if self.ears[kind] == "card" else why or said.strip()[16:])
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
        for kind in on_card.NEEDS:
            with self._locks[kind]:
                if self.ears.get(kind) == "card" and (p := self._programs.pop(kind, None)):
                    p.kill()
                    p.wait()

    def speak(self, text: str, tone: str = "calm", own: bool = True, take: int = 0, pace: float = 1.0) -> Spoken:
        """Sentences that come again and again are made once. Not `own`: the stand-in, also where the own voice could speak.
        `take`: the how-manieth reading of this sentence in a talk (0: the first): a new one each time, as a person never says a thing twice in the same way.
        `pace`: so many times as long (1.18: slower), at the same height."""
        who = (self.own.kept.folder, self.own.addon) if self.own else ()
        return slower(self._once((who, text, tone, own, take), lambda: self._spoken(text, tone, own, take)), pace)

    def _spoken(self, text: str, tone: str, own: bool, take: int) -> Spoken:
        may = languages.voices(tongue(text))  # the setting for this language: trainer/languages.py
        return own and "own" in may and (not take and self._made.get((text, tone)) or self._own(text, tone, take)) or self._stand_in_may(may) and self._stand_in(text, tone, take) or _without_voice(text)

    def _stand_in_may(self, voices: tuple[str, ...]) -> bool:
        return ("kokoro" if self.kokoro() else "windows") in voices

    def ready(self, text: str, tone: str = "calm") -> bool:
        """This sentence would sound at once, in the voice in which he answers: never a beginning of the stand-in before a sentence of his own voice."""
        made = self._made.get((text, tone))
        return made is not None and not (made.stand_in and self.own is not None)

    def warm_talk(self, texts: Iterable[str], mood: str = "cheerful", within: float = 240, often: Iterable[str] = (), more: float = 40) -> dict:
        """Everything that a talk needs, before its first "Hello": his voice, the ear and the stand-in are loaded, and what he says around his answers is laid ready.
        The seconds of each part, and why his own voice is not there. `within`: so many seconds for the sentences; the most needed ones stand first.
        `often`: what almost every talk needs ("What is your name?"): two more readings of each, in `more` seconds at most."""
        said: dict = {}

        def part(name: str, work) -> None:  # noqa: ANN001
            began = time.monotonic()
            out = work()
            said[name] = round(time.monotonic() - began, 1)
            if isinstance(out, str) and out:
                said[f"{name}: not"] = out

        if self.own is not None:
            part("voice", self.warm)
        part("ear", lambda: self.hear(bytes(32000)) and "" or "")
        part("stand-in", lambda: self.there() and self._stand_in("Hello.", "calm") and "" or "")
        ready: list[str] = []

        def sentences() -> None:
            end = time.monotonic() + within
            for text in texts:
                if time.monotonic() > end:
                    break
                self.keep(text, tone_of(text, mood=mood))
                ready.append(text)
        part("sentences", sentences)

        def others() -> None:
            end = time.monotonic() + more
            for take in (1, 2):
                for text in often if self.own is not None and self._works("own") else ():
                    if time.monotonic() < end:
                        self._own(text, tone_of(text, mood=mood), take)
        part("more readings", others)
        return said | {"ready": len(ready)}

    def _own(self, text: str, tone: str, take: int = 0) -> Spoken | None:
        if self.own is None:
            return None
        kept, until = self.own.kept, time.monotonic() + PATIENCE
        made = kept.get(text, tone, take)
        if made is not None and made.out is not None:  # measured once, and it stays so
            return Spoken(made.sound, made.seconds, made.words, checked=made.checked)
        best = self._measured(made, text) if made else None
        for n in range(READINGS if self._works("own") and (best is None or best.out) else 0):
            if n and until - time.monotonic() < AGAIN_IN:
                break
            try:
                new = make(lambda q: self._ask("own", q | {"within": until - time.monotonic()}), text, about=style(tone), like=self.own.like, addon=self.own.addon,
                           names=(*self.own.names, *names_of(text)), tries=TRIES, seed=1 + 10 * take + (1000 * (n + bool(made)) if n or made else 0))
            except (OSError, ValueError, KeyError):  # it ended, or it says that the time is over
                break
            new = self._measured(new, text)
            if best is None or (len(new.missing), len(new.out)) < (len(best.missing), len(best.out)):
                best = new
            if best.missing or not best.out:  # a word is missing after three tries: the stand-in speaks it
                break
        made = best
        if made:
            kept.put(text, tone, made, take=take)
        return Spoken(made.sound, made.seconds, made.words, checked=made.checked) if made and not made.missing else None

    def _measured(self, made: Made, text: str) -> Made:
        """With what this reading has that his others do not have. His usual height comes from the readings before it."""
        try:
            m = reading.measured(made.sound, made.words)
        except (ValueError, EOFError, wave.Error):
            return replace(made, out=())
        heights = self.own.kept.heights
        out = reading.breaks_out(m, text, float(np.median(heights)) if len(heights) >= 5 else 0.0)
        if m and m.middle and "head voice" not in out:
            heights.append(m.middle)
        return replace(made, out=tuple(out))

    def readings(self, text: str, tone: str = "calm") -> int:
        """How many readings of this sentence are there already in his own voice: one of them is chosen by chance, so that two talks do not begin with the same sound."""
        if not self.ready(text, tone):
            return 0
        n = 1
        while self.own and n < 5 and (made := self.own.kept.get(text, tone, n)) and not made.missing:
            n += 1
        return n

    def _stand_in(self, text: str, tone: str, take: int = 0) -> Spoken | None:
        if take:  # Kokoro and Windows read a sentence the same way each time: here another reading is a little quicker or slower
            first = self._stand_in(text, tone)
            return first and slower(first, (0.95, 1.06, 0.92, 1.03)[(take - 1) % 4])
        if done := self._stood_in.get((text, tone)):
            return done
        base, manner = manner_of(tone)
        try:
            if windows.on() and not self.kokoro():
                made = Spoken(*windows.shared().speak(text, rate=WINDOWS_RATE.get(base, 0) + WINDOWS_STEPS.get(manner, 0)), stand_in=True)
            elif self.there() and ((of := tongue(text)) == "en" or (other := languages.only_talk(of))):  # Kokoro reads no Hebrew and no Arabic
                out = self._ask("speak", {"speak": spoken(text), "speed": SPEED.get(base, 1.0) * QUICKER.get(manner, 1.0), "shown": text, **({} if of == "en" else {"voice": other["kokoro"], "reads": other["reads"]})})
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

    def hears(self) -> list[str]:
        """The languages that an ear of this device understands. The one of Windows is for practice and knows only English."""
        if not self.there() or os.environ.get("TRAINER_EAR") == "off":
            return []
        return [x for x in languages.CODES if languages.ear_folders(x)] if self.kokoro() else ["en"]

    def speaks(self) -> list[str]:
        """The languages in which something sounds here, by his own voice or by a stand-in."""
        kinds = {self.kind(), self.of(None).kind()}
        return [x for x in languages.CODES if any(k in kinds and (k == "own" or k == "kokoro" and x == "en" or k == "windows" and windows.shared().voice_for(x)) for k in languages.voices(x))]

    def hear(self, sound: bytes, hint: str = "", language: str = "en") -> str | None:
        """None: this device cannot hear. Empty: nothing was understood. The sound is not kept."""
        return self.hear_sure(sound, hint, language)[0]

    def hear_sure(self, sound: bytes, hint: str = "", language: str = "en") -> tuple[str | None, float]:
        """The text, and how sure the ear is (0 to 1; faster-whisper gives only what it is sure enough of, so 1)."""
        if language not in self.hears():  # an English ear is never asked for another language. TRAINER_EAR=off: a test without a spoken question saves its 1.6 GB
            return None, 0.0
        try:
            if windows.on() and not self.kokoro():
                return windows.shared().hear(sound[:MOST_SOUND])
            return self._ask("hear", {"hear": base64.b64encode(sound[:MOST_SOUND]).decode(), "hint": hint, "language": language}).get("text", ""), 1.0
        except (OSError, ValueError):
            return None, 0.0

    def hear_how(self, sound: bytes, hint: str = "") -> tuple[str | None, float, float]:
        """As hear_sure, and how much the English ear trusts its own words (two_ears.UNSURE)."""
        if not self.kokoro() or "en" not in self.hears():
            return (*self.hear_sure(sound, hint), 0.0)
        try:
            heard = self._ask("hear", {"hear": base64.b64encode(sound[:MOST_SOUND]).decode(), "hint": hint, "language": "en"})
            return heard.get("text", ""), 1.0, float(heard.get("trusts", 0.0))
        except (OSError, ValueError):
            return None, 0.0, 0.0

    def mixed(self, sound: bytes) -> tuple[str, str] | None:
        """One of the four languages, and what was said, Hindi in Latin letters; for English without the words. ("", ""): none of them. None: this device has no ear for it."""
        if not self.kokoro() or many_languages() is None:
            return None
        try:
            heard = self._ask("mixed", {"mixed": base64.b64encode(sound[:MOST_SOUND]).decode()})
            return (heard["language"], heard["text"]) if "language" in heard else None
        except (OSError, ValueError):
            return None

    def guess(self, sound: bytes, language: str = "en") -> str | None:
        """What a student has said so far, for the face only (listening.py). None: there is no quick ear here. It has a program of its own, so that the last ear never waits for it."""
        if not self.kokoro() or "en" not in self.hears():
            return None
        try:
            return self._ask("guess", {"guess": base64.b64encode(sound[-MOST_SOUND:]).decode(), **({"language": language} if language != "en" else {})}).get("text", "")
        except (OSError, ValueError):
            return None

    def close(self) -> None:
        for p in self._programs.values():
            p.stdin.close()
        self._programs.clear()


def slower(spoken: Spoken, pace: float) -> Spoken:
    """The same reading, `pace` times as long, with the times of its words."""
    if abs(pace - 1) < 0.005:
        return spoken
    if not spoken.sound:
        return Spoken(b"", round(spoken.seconds * pace, 3), tuple((w, round(a * pace, 3), round(s * pace, 3)) for w, a, s in spoken.words), spoken.stand_in, spoken.checked)
    sound, rate = open_wav(spoken.sound)
    made = stretch(sound, rate, pace)
    by = len(made) / max(1, len(sound))
    return Spoken(wav(made, rate), round(len(made) / rate, 3), tuple((w, round(a * by, 3), round(s * by, 3)) for w, a, s in spoken.words), spoken.stand_in, spoken.checked)


def names(*some: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(filter(None, some)))


def own_voice(like: Path | None, addon: Path | None, made: Path | None, called: Iterable[str]) -> Own | None:
    """`made`: the folder with the sentences that came with the lesson."""
    if like is None or not like.is_file():
        return None
    addon = addon if addon and addon.is_file() and addon.suffix == ".safetensors" else ""
    return Own(str(like), str(addon), Kept(like, addon, made), names(*called))
