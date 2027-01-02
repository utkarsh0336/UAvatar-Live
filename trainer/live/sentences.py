"""One sentence in the voice of an avatar. VoxCPM2 makes it, faster-whisper hears it at once (both in steps/voice_program.py), and one with a missing word is made
again, three times at most. What was made once is kept in the private folder `spoken/`: the text, the voice with its add-on, and the tone are the key.
"""
from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from .. import languages
from ..checks.voice import words
from ..files import write
from ..lists import load
from ..settings import data
from .aloud import SIGNS
from .spoken import spoken, tongue

# What he says around an answer. All of these are made before the lesson, so they come at once.
READY = ("Let me see.", "One moment, please.", "Let me think about that.", "Let us look at that together.")  # no praise: nothing is checked yet
CLEAR = "Is it clear now?"
GO_ON = "Then let us go on."
ANOTHER_WAY = "Then let me say it in another way."
TO_THE_TEACHER = "Then I will pass your question on to your teacher."
NOT_HEARD = "I could not hear a question. Please ask again, or type it."
ALWAYS = (*READY, CLEAR, GO_ON, ANOTHER_WAY, TO_THE_TEACHER, NOT_HEARD)

TRIES = 3
WAY = 1  # counts up when sentences are made in another way: what is kept from before is not used any more
NUMBERS = {"plus", "minus", "times", "equals", "divided", "squared", "percent", "degrees", "point", "hundred", "thousand", "one", "two", "three", "four", "five", "six",
           "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty",
           "fifty", "sixty", "seventy", "eighty", "ninety"}

type Ask = Callable[[dict], dict]  # one question to the program, for example tools.HAND.ask with the name of the tool


@dataclass(frozen=True)
class Made:
    sound: bytes  # WAV
    seconds: float
    words: tuple[tuple[str, float, float], ...]  # as the page writes them, when each begins and how long it lasts
    understood: float = 1.0
    missing: tuple[str, ...] = ()
    heard: str = ""
    tries: int = 1
    out: tuple[str, ...] | None = None  # why this reading breaks out (reading.py): empty, it is one of his. None: not measured yet
    checked: bool = True  # False: no ear for its language was there, so nobody knows whether every word is in it

SIGNS_SAID = {w for of in SIGNS for sign in "+−×÷=" for w in words(SIGNS[of][sign], of=of)}  # in Hebrew and Arabic the numbers themselves come as figures


def tone_of(text: str, event: str = "", mood: str = "cheerful") -> str:
    """How a sentence of a lesson is meant: one of the tones of voice.json."""
    end = text.rstrip()[-1:]
    if end == "?":
        return "question"
    if event == "board.write" or sum(w in NUMBERS or w.isdigit() or w in SIGNS_SAID for w in words(text)) >= 3:
        return "numbers"
    if mood == "serious":
        return "serious"
    if end == "!" or event == "lesson.end":
        return "praise"
    return "lead" if event in ("lesson.start", "board.point", "board.underline", "board.circle") else "calm"


# What the moment adds to a tone (reactions.voice), written behind it: "calm+clear". It is a part of the tone everywhere, so a sentence in one manner is never played for the other.
MANNERS = {"clear": "a little slower, every word clear, patient", "warm": "warm, with a small smile"}


def manner_of(tone: str) -> tuple[str, str]:
    """"calm+clear": the tone, and what the moment adds to it. One that nobody knows adds nothing."""
    base, _, manner = tone.partition("+")
    return base, manner if manner in MANNERS else ""


def style(tone: str) -> str:
    """How the voice speaks this sentence, in the words of voice.json."""
    styles, (base, manner) = load("voice")["style_for_tone"], manner_of(tone)
    said = styles.get(base, styles["calm"])
    return f"{said}, {MANNERS[manner]}" if manner else said


def make(ask: Ask, text: str, *, about: str = "", like: str = "", addon: str = "", names: Iterable[str] = (), tries: int = TRIES, seed: int = 1) -> Made:
    """`about`: the description of a new voice, or the style in which the voice of the file `like` speaks. The first try with every word counts, else the best."""
    best, n = None, 0
    for n in range(tries):
        said = ask({"say": spoken(text), "shown": text, "about": about, "like": like, "addon": addon, "names": [*names], "seed": seed + n})
        if best is None or said["understood"] > best["understood"]:
            best = said
        if not best["missing"]:  # also where no ear is there: a second try would be as unheard as the first
            break
    return Made(base64.b64decode(best["wav"]), best["seconds"], tuple(tuple(w) for w in best["words"]), best["understood"], tuple(best["missing"]), best["heard"], n + 1, checked=best.get("checked", True))


# --- what was made once ---
def print_of(file: str | Path) -> str:
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()[:16] if file else ""


def folder_of(voice: str) -> Path:
    """`voice`: the print of its sound file. With the avatar this folder goes too."""
    return data() / "spoken" / voice


class Kept:
    """The sentences of one voice. `also`: a folder that came with a lesson, perhaps from another place."""

    def __init__(self, like: str | Path, addon: str | Path = "", also: Path | None = None) -> None:
        self.addon, self.folder, self.also = print_of(addon), folder_of(print_of(like)), also
        self.heights: list[float] = []  # the middle height of each reading that was measured, in hertz: their middle is his usual one

    def name(self, text: str, tone: str, take: int = 0) -> str:
        """`take`: another reading of the same sentence (live/call.py): it has a file of its own."""
        return hashlib.sha256(json.dumps([WAY, spoken(text), style(tone), self.addon, *[take] * bool(take)], ensure_ascii=False).encode()).hexdigest()[:24]

    def get(self, text: str, tone: str, take: int = 0) -> Made | None:
        name = self.name(text, tone, take)
        for folder in filter(None, (self.folder, self.also)):
            try:
                about = json.loads((folder / f"{name}.json").read_text("utf-8"))
                if not about.get("checked", True) and languages.ear_folders(tongue(text)):
                    continue  # made when there was no ear for it. Now there is one: it is made again and heard
                return Made((folder / f"{name}.wav").read_bytes(), about["seconds"], tuple(tuple(w) for w in about["words"]), heard=about["heard"],
                            out=tuple(about["out"]) if "out" in about else None, checked=about.get("checked", True))
            except (OSError, ValueError, KeyError):
                pass
        return None

    def put(self, text: str, tone: str, made: Made, folder: Path | None = None, take: int = 0) -> None:
        """Only a sentence with every word. The list beside the sound is written last."""
        if made.missing:
            return
        place = (folder or self.folder) / self.name(text, tone, take)
        write(place.with_suffix(".wav"), made.sound)
        write(place.with_suffix(".json"), {"text": text, "tone": tone, "seconds": made.seconds, "words": made.words, "heard": made.heard} | ({} if made.out is None else {"out": [*made.out]}) | ({} if made.checked else {"checked": False}))
