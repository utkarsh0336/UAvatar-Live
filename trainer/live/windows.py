"""The practice voice and ear of a Windows PC (windows_program.ps1): for the live talk on a PC where neither his own voice nor Kokoro and faster-whisper are
installed, such as the laptop, on which Windows does not let the library of faster-whisper load. Only what Windows brings along; nothing leaves the PC, nothing is
written to a disk. Practice: the page says so. On with TRAINER_PRACTICE_SPEECH=windows, never by itself, so the tests and the GitHub checks stay without it.
"""
from __future__ import annotations

import base64
import re
import json
import os
import subprocess
import threading
from pathlib import Path

import numpy as np

from ..settings import no_window
from .sound import even, open_wav, times, wav, without_pauses
from .spoken import spoken, tongue

PROGRAM = Path(__file__).with_name("windows_program.ps1")
TEACHER = "Microsoft David Desktop"
STUDENT = "Microsoft Zira Desktop"  # for the invented students of the rehearsal
NAME = "the voice and ear of Windows"


def on() -> bool:
    return os.name == "nt" and os.environ.get("TRAINER_PRACTICE_SPEECH", "") == "windows" and os.environ.get("TRAINER_SPEECH", "") != "off"


class Windows:
    """Two programs, so that he can hear a student while a sentence of his is made."""

    def __init__(self) -> None:
        self._programs: dict[str, subprocess.Popen] = {}
        self._locks = {"speak": threading.Lock(), "hear": threading.Lock()}
        self._voices: dict[str, str] = {}

    def voice_for(self, language: str) -> str:
        """A voice of this PC for Hebrew or Arabic, "" when Windows has none (Settings, Time & language, Speech: each is a voice of its own)."""
        if not self._voices:
            self._voices = {v["name"]: v["culture"] for v in self._ask("speak", {"voices": True})["voices"]}
        return TEACHER if language == "en" else next((name for name, culture in self._voices.items() if culture.lower().startswith(language)), "")

    def _ask(self, kind: str, question: dict) -> dict:
        with self._locks[kind]:
            p = self._programs.get(kind)
            if p is None or p.poll() is not None:
                p = self._programs[kind] = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(PROGRAM)],
                                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=no_window())
                if "ready" not in (p.stdout.readline() or ""):
                    p.kill()
                    raise OSError("The voice of Windows did not start.")
            p.stdin.write(json.dumps(question) + "\n")
            p.stdin.flush()
            out = json.loads(p.stdout.readline() or '{"problem": "ended"}')
            if "problem" in out:
                raise OSError(f"The voice of Windows: {out['problem']}.")
            return out

    def speak(self, text: str, voice: str = TEACHER, rate: int = 0) -> tuple[bytes, float, tuple[tuple[str, float, float], ...]]:
        """WAV, seconds, and the time of each word, estimated by its length within what is to be heard. A voice that cannot read the language is never used: it would
        only say the few numbers in it."""
        if (of := tongue(text)) != "en" and not (voice := self.voice_for(of)):
            raise OSError(f"Windows has no voice for {of} on this PC.")
        out = self._ask("speak", {"speak": spoken(text), "voice": voice, "rate": rate})
        sound, r = open_wav(base64.b64decode(out["wav"]))
        sound = even(sound.astype(np.float32), r)
        seconds = len(sound) / r
        words = without_pauses(times(text, [], seconds), sound, r)
        return wav(sound, r), round(seconds, 3), tuple(tuple(w) for w in words)

    def hear(self, sound: bytes) -> tuple[str, float]:
        """Text and how sure the ear is, 0 to 1. The sound is not kept. A soft voice is made as loud as a normal one first, as the page's microphone does."""
        s = np.frombuffer(sound[:len(sound) // 2 * 2], "<i2").astype(np.float32) / 32768
        if len(s) >= 320:
            loud = np.sqrt((s[:len(s) // 320 * 320].reshape(-1, 320) ** 2).mean(1))
            voice = loud[loud > 0.25 * loud.max()] if loud.max() > 0 else loud
            gain = min(20.0, 0.1 / max(float(np.sqrt((voice ** 2).mean())), 1e-4))
            sound = (np.clip(s * gain, -1, 1) * 32767).astype("<i2").tobytes()
        out = self._ask("hear", {"hear": base64.b64encode(sound).decode()})
        return homophones(str(out.get("text", "")).strip()), float(out.get("sure", 0))

    def close(self) -> None:
        for p in self._programs.values():
            if p.poll() is None:
                p.kill()
        self._programs.clear()


def pcm(sound: bytes) -> bytes:
    """A WAV of any rate as 16 bit, 16,000 a second: what the microphone of the page sends."""
    from .sound import slower_rate
    s, r = open_wav(sound)
    s = slower_rate(s.astype(np.float32), r, 16000) if r != 16000 else s.astype(np.float32)
    return (np.clip(s, -1, 1) * 32767).astype("<i2").tobytes()


_shared: Windows | None = None


def shared() -> Windows:
    global _shared
    _shared = _shared or Windows()
    return _shared


SOUNDS_LIKE = ((r"^high\b", "hi"), (r"\bby\W*$", "bye"), (r"\b(ex|eggs|axe)\b", "x"), (r"^im\b", "I'm"), (r"\bhigh im\b", "hi I'm"), (r"\bthank u5\b", "thank you bye"),
               (r"^story\b(?= what)", "sorry"), (r"^weight(?: of)?\b(?= w)", "wait"), (r"\bwith as\b(?= (three|x))", "what does"), (r"\bslow or\b", "slower"), (r"^felt a(?: th)?\b", "okay"))


def homophones(text: str) -> str:
    """The dictation of Windows knows no lesson: "high im" is "hi I'm", "three ex" is "three x", "thanks by" is "thanks bye", "thank U5" is "thank you bye" (only after "thank": "five" alone may be an answer)."""
    for a, b in SOUNDS_LIKE:
        text = re.sub(a, b, text, flags=re.I)
    return text
