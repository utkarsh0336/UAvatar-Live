"""A voice that follows the manner of a sentence, not only its pace: VOICE_EITAN=expressive:stand-in. An interface and a stand-in, no more: nothing here loads a model.

Behind it belongs VoxCPM2, as trainer/steps/voice_program.py runs it: a program of its own, one JSON line in, one out. The stand-in answers in the same form with a soft tone,
so the way through a call can be tried. A tone is not a voice, and nobody has to take it for one.

One voice says the whole answer. So this one speaks only when every sentence of an answer is known before its first word and is made in time; else the other voice says all of it."""
from __future__ import annotations

import base64
import io
import json
import re
import subprocess
import threading
import time
import wave
from typing import Protocol

import numpy as np

from .voice_choice import PAUSE, kind_of
from .voices import Voiced

RATE = 24000
IN_TIME_S = 1.2  # so long the caller waits at most for the sentences of an answer that do not lie ready
ABOUT = {"regret": "soft, slow and serious", "joy": "warm and glad", "goodbye": "warm and friendly", "question": "friendly and curious", "code": "clear and slow", "number": "clear and calm"}


class Program(Protocol):
    name: str

    def ask(self, message: dict, within: float) -> dict:
        """One line of voice_program.py: {"say", "about", "like", "seed", "within"} → {"wav": base64, "seconds": ...} or {"error": ...}"""


class StandIn:
    """No voice: a tone of about the right length. `slow_s`: how long it takes for a sentence."""
    name = "stand-in"

    def __init__(self, slow_s: float = 0.0):
        self.slow_s, self.asked = slow_s, []

    def ask(self, message: dict, within: float) -> dict:
        self.asked.append(message)
        if self.slow_s > within:
            time.sleep(within)
            return {"error": "too late"}
        time.sleep(self.slow_s)
        n = int(RATE * max(.4, len(message["say"]) / 15))
        sound = .12 * np.sin(2 * np.pi * 220 * np.arange(n) / RATE) * np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / 480)
        out = io.BytesIO()
        with wave.open(out, "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE), f.writeframes((sound * 32767).astype("<i2").tobytes())
        return {"wav": base64.b64encode(out.getvalue()).decode(), "seconds": round(n / RATE, 2), "stand_in": True}


class Lines:
    """The real program over its two pipes. Nothing starts it: `command` has to be given, and the setting for it does not exist yet (docs/REACTIONS.md, "Needs a yes")."""
    name = "program"

    def __init__(self, command: list[str]):
        self.command, self.lock, self.p, self.got = command, threading.Lock(), None, {}

    def ask(self, message: dict, within: float) -> dict:
        with self.lock:
            if self.p is None:
                self.p = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
                self.p.stdout.readline()  # {"ready": true}
            self.p.stdin.write(json.dumps(message | {"within": within}) + "\n")
            self.p.stdin.flush()
            return json.loads(self.p.stdout.readline() or '{"error": "the program has ended"}')

    def close(self) -> None:
        if self.p is not None:
            self.p.stdin.close()
            self.p.wait(10)


def heard(answer: dict) -> np.ndarray:
    with wave.open(io.BytesIO(base64.b64decode(answer["wav"]))) as f:
        if f.getframerate() != RATE or f.getsampwidth() != 2 or f.getnchannels() != 1:
            raise ValueError("the sound has another form")
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768


def spoken_at_all(sound: np.ndarray, text: str) -> bool:
    """Of 420 sentences that VoxCPM2 was told how to say, one came back as 3.8 s of silence (2 January 2027). A caller must never get that, nor a sentence that was cut off after a word."""
    step = RATE // 50
    loud = np.sqrt(np.square(sound[:len(sound) // step * step].astype(np.float64)).reshape(-1, step).mean(1)) if len(sound) >= step else np.zeros(1)
    voiced = float((loud > max(.003, .05 * loud.max())).sum()) / 50
    return voiced >= max(.15, .025 * len(re.sub(r"\W", "", text)))  # seconds with a voice. The quickest good sentence of 1,114 had 0.04 for each letter


class Expressive(Voiced):
    here_only = True  # the worker on the card does not have it

    def __init__(self, program: Program, name: str, other: Voiced, like: str = "", seed: int = 1, log=print):
        super().__init__(other.tts, f"expressive-{program.name}-{name}", other.cards)
        self.program, self.other, self.like, self.seed, self.log, self.folder = program, other, like, seed, log, other.folder
        self.made_as = f"expressive|{program.name}|{name}|{seed}|{sorted(ABOUT.items())}"  # another voice, another seed or other words for the manner: another sound

    def for_answer(self, texts) -> Voiced:
        """`texts`: every sentence of this answer, or nothing when it is not known yet what will come."""
        until = time.monotonic() + IN_TIME_S
        for text in texts:
            try:
                if self.laid(text) is None:
                    self._remember(text, (self._make(text, until - time.monotonic()) * 32767).astype(np.int16))
            except Exception as e:  # noqa: BLE001 - too late, broken, gone: the caller hears the other voice
                self.log(f"voice: {self.program.name} did not make it in time ({type(e).__name__}), this answer is said by the other voice")
                return self.other
        return self if texts else self.other

    def _make(self, text: str, within: float) -> np.ndarray:
        if within <= 0:
            raise TimeoutError
        answer = self.program.ask({"say": self.as_said(text), "about": ABOUT.get(kind_of(text), "calm and clear"), "like": self.like, "seed": self.seed, "within": within}, within)
        if "wav" not in answer:
            raise RuntimeError(str(answer.get("error", ""))[:80])
        sound = heard(answer)
        if not spoken_at_all(sound, text):
            raise RuntimeError("no voice in the sound")
        return sound

    def _say(self, text: str, cancel=None, rate_scale: float = 1.0):
        """`rate_scale` is not used: the manner is in the sound."""
        return self._make(text, 30.0), 0.0

    def rest(self, before: str) -> float:
        return PAUSE.get(kind_of(before), .25)

    def lay_ready(self, lines, likely=tuple, skip=frozenset()) -> None:
        self.other.lay_ready(lines, likely, skip)

    def warm(self) -> None:
        self.other.warm()


def expressive(name: str, avatar: str, other: Voiced, log=print) -> Expressive:
    if name.lower() == "stand-in":
        log("voice: STAND-IN for an expressive voice. What is heard is a tone, not a voice: only to try the way through a call")
        return Expressive(StandIn(), avatar, other, log=log)
    raise ValueError(f"the expressive voice {name!r} is not connected: a model needs the owner's yes first (docs/REACTIONS.md)")
