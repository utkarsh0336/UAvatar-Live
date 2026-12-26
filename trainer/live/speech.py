"""The voice and the ear of the live lesson: `speak(text, tone)` gives the sound and the time of each word, `hear(sound)` gives the text.

Now Kokoro speaks, a stand-in with the voice of the sample lesson; prompt 11 puts VoxCPM2 behind the same call. Both run in a program of their own
(speech_program.py). Where it is not installed there is no sound: the answers are read as text, and a typed question works everywhere.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from ..settings import REPO, big

STAND_IN = "am_michael"  # the voice of the sounds of the sample lesson
SPEED = {"calm": 0.95, "numbers": 0.9, "question": 1.0, "praise": 1.03, "serious": 0.92, "lead": 1.0}
SIGNS = (("−", " minus "), ("+", " plus "), ("=", " equals "), ("×", " times "), ("·", " times "), ("÷", " divided by "))
MOST_SOUND = 30 * 32000  # half a minute


@dataclass(frozen=True)
class Spoken:
    sound: bytes  # WAV; empty: there is no voice here, only the text
    seconds: float
    words: tuple[tuple[str, float, float], ...]


def speakable(text: str) -> str:
    """Signs as words: “3x + 5” is spoken as “3 x plus 5”."""
    for sign, word in SIGNS:
        text = text.replace(sign, word)
    return re.sub(r"\s+", " ", re.sub(r"(?<=\d)(?=[a-z]\b)", " ", text)).strip()


def _without_voice(text: str) -> Spoken:
    words, at = [], 0.0
    for w in text.split():
        words.append((w, round(at, 3), 0.38))
        at += 0.38
    return Spoken(b"", round(at + 0.3, 3), tuple(words))


class Speech:
    def __init__(self) -> None:
        # Two programs: he can hear one question while the answer to another is being spoken.
        self._programs: dict[str, subprocess.Popen] = {}
        self._locks = {"speak": threading.Lock(), "hear": threading.Lock()}
        self._made: dict[tuple[str, str], Spoken] = {}

    @staticmethod
    def python() -> Path:
        return big("envs/speech") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def there(self) -> bool:
        return os.environ.get("TRAINER_SPEECH", "") != "off" and self.python().is_file() and (big("models/kokoro") / "kokoro-v1.0.onnx").is_file()

    def _ask(self, kind: str, question: dict) -> dict:
        with self._locks[kind]:
            p = self._programs.get(kind)
            if p is None or p.poll() is not None:
                p = self._programs[kind] = subprocess.Popen([self.python(), "-X", "utf8", REPO / "trainer/live/speech_program.py", big("models"), STAND_IN],
                                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
                if p.stdout.readline().strip() != "ready":
                    raise OSError("The program for the voice did not start.")
            p.stdin.write(json.dumps(question) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline() or '{"problem": "ended"}')

    def speak(self, text: str, tone: str = "calm") -> Spoken:
        """Sentences that come again and again are made once."""
        if (text, tone) in self._made:
            return self._made[text, tone]
        try:
            out = self._ask("speak", {"speak": speakable(text), "speed": SPEED.get(tone, 1.0)}) if self.there() else {}
        except (OSError, ValueError):
            out = {}
        if "wav" not in out:
            return _without_voice(text)
        return Spoken(base64.b64decode(out["wav"]), out["seconds"], tuple(tuple(w) for w in out["words"]))

    def keep(self, text: str, tone: str = "calm") -> None:
        self._made[text, tone] = self.speak(text, tone)

    def hear(self, sound: bytes, hint: str = "") -> str | None:
        """None: this device cannot hear. Empty: nothing was understood. The sound is not kept."""
        if not self.there():
            return None
        try:
            return self._ask("hear", {"hear": base64.b64encode(sound[:MOST_SOUND]).decode(), "hint": hint}).get("text", "")
        except (OSError, ValueError):
            return None

    def close(self) -> None:
        for p in self._programs.values():
            p.stdin.close()
        self._programs = {}
