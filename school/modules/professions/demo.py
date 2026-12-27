"""The demo class of task 13.6: module 1's sample lesson, and what its AI teacher answers a visitor. No school, no person, no language model.

He answers only from the sample lesson (trainer/data/sample_lesson.json): its prepared questions, a linear equation worked out step by step,
a greeting, the honest "I am an AI", and otherwise what the lesson itself says when it is not sure or when a question is about something else.
"""
from __future__ import annotations

import json
import os
import re
from fractions import Fraction
from functools import cache
from pathlib import Path

from school.settings import REPO

PICTURES = ("head_front", "head_speaking", "head_listening")  # the three still pictures of the example teacher that a visitor sees
TEACHER = "eitan"  # module 1's example avatar; the live website shows him too


@cache
def lesson() -> dict:
    return json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8"))


def trainer_folder() -> Path:
    """Module 1's private folder on this PC, the same place that module 17 reads (UAVATAR_TRAINER_DATA)."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def sounds() -> dict[str, str]:
    """name -> file of the lesson, only those that the lesson names: lesson-audio/s01.mp3 is called s01."""
    found: dict[str, str] = {}
    def add(file: str | None) -> None:
        if file and (m := re.fullmatch(r"lesson-audio/([\w-]+)\.mp3", file)):
            found[m[1]] = file
    body = lesson()
    for step in body["steps"]:
        add(step.get("audio"))
    for q in body["questions"]:
        for key in ("ready_sentence_audio", "then_audio"):
            add(q.get(key))
        for file in q.get("answer_audio") or []:
            add(file)
    add(body["when_not_sure"].get("audio"))
    return found


def sound_file(name: str) -> Path | None:
    file = sounds().get(name)
    path = trainer_folder() / "practice" / file if file else None
    return path if path and path.is_file() else None


def picture_file(name: str) -> Path | None:
    path = trainer_folder() / "avatars" / TEACHER / "photos" / f"{name}.png"
    return path if name in PICTURES and path.is_file() else None


# ---------------------------------------------------------------- answers
STOP = set("a an the is are am do does did to of on in it its we you i me my what why how which who can could would should please and or so this that be have has with for at by tell".split())
NUMBERS = dict(zip("123456789", "one two three four five six seven eight nine".split()))
LESSON_WORDS = set("x equation scale side sides five fifteen twenty three plus minus equals divide share check answer number hiding riddle step steps solve".split())
HELLO = re.compile(r"^\s*(hi|hello|hey|good (morning|afternoon|evening))\b", re.I)
REAL = re.compile(r"\b(are you (real|human|a (person|robot|human|bot|machine))|(is|are) (he|you) (an? )?ai|who are you|real person)\b", re.I)
EQUATION = re.compile(r"(?<!\w)([+-]?\s*\d*)\s*\*?\s*(?<![a-z])x(?![a-z])\s*(?:([+-])\s*(\d+))?\s*=\s*([+-]?\s*\d+)")


def words(text: str) -> set[str]:
    text = re.sub(r"(\d)\s*x\b", lambda m: f"{NUMBERS.get(m[1], m[1])} x", text.lower())
    return {w for w in re.findall(r"[a-z0-9]+", text) if w not in STOP}


def _number(f: Fraction) -> str:
    return str(f.numerator) if f.denominator == 1 else f"{f.numerator}/{f.denominator}"


def solve(text: str) -> tuple[list[str], str] | None:
    """A linear equation such as "3x + 5 = 20", step by step as the lesson does it: the same on both sides until x stands alone."""
    m = EQUATION.search(text.replace("\u2212", "-").replace("\u00d7", "*").lower())
    if not m:
        return None
    coefficient = m[1].replace(" ", "")
    a = Fraction(-1 if coefficient == "-" else 1 if coefficient in ("", "+") else int(coefficient))
    b = Fraction(int(m[3])) * (-1 if m[2] == "-" else 1) if m[3] else Fraction(0)
    c = Fraction(int(m[4].replace(" ", "")))
    if a == 0:
        return None
    x = (c - b) / a
    ax = "x" if a == 1 else "-x" if a == -1 else f"{_number(a)}x"
    start = f"{ax}{f' + {_number(b)}' if b > 0 else f' - {_number(-b)}' if b < 0 else ''} = {_number(c)}"
    said, chain = [f"Let us solve {start}."], [start]
    if b:
        said.append(f"We {'take away' if b > 0 else 'add'} {_number(abs(b))} on both sides: {ax} = {_number(c - b)}.")
        chain.append(f"{ax} = {_number(c - b)}")
    if a != 1:
        said.append(f"We share both sides by {_number(a)}: x = {_number(x)}.")
        chain.append(f"x = {_number(x)}")
    said.append(f"Check: put {_number(x)} in the place of x, and both sides are equal.")
    return said, " → ".join(chain)


def answer(text: str) -> dict:
    """{"kind", "sentences", "side_note", "sounds"}: sounds are the prepared ones of the lesson, in the practice voice, when there are some."""
    body = lesson()
    if HELLO.match(text) and len(words(text)) <= 3:
        return {"kind": "hello", "sentences": ["Hello! I am Eitan, an AI teacher.", "Ask me about today's riddle: three times x, plus five, gives twenty."], "side_note": "", "sounds": []}
    if REAL.search(text):
        return {"kind": "ai", "sentences": ["I am an AI teacher, not a person.", "My face and my movements come from pictures of a real teacher who agreed to it.",
                                            "In a real class, the human teacher always has the last word."], "side_note": "", "sounds": []}
    if worked := solve(text):
        return {"kind": "sum", "sentences": worked[0], "side_note": worked[1], "sounds": []}
    asked, best, score = words(text), None, 0.0
    for q in body["questions"]:
        if q["about"] != "the lesson":
            continue
        known = words(q["question"]) | words(q.get("shown") or "")
        share = len(asked & known) / len(known) if known else 0
        if len(asked & known) >= 2 and share >= 0.5 and share > score:
            best, score = q, share
    if best:
        name = lambda f: re.fullmatch(r"lesson-audio/([\w-]+)\.mp3", f)[1]  # noqa: E731
        return {"kind": "lesson", "sentences": [*best["answer"], best["then"]] if best.get("then") else list(best["answer"]),
                "side_note": best.get("side_note") or "", "sounds": [name(f) for f in [*best.get("answer_audio", []), best.get("then_audio")] if f]}
    if asked & LESSON_WORDS:
        return {"kind": "unsure", "sentences": ["I am not sure about that.", "In a real class I pass such a question on to your teacher."], "side_note": "", "sounds": []}
    other = next(q for q in body["questions"] if q["about"] != "the lesson")
    return {"kind": "other", "sentences": list(other["answer"]), "side_note": "", "sounds": ["q3-answer1", "q3-answer2"] if other["id"] == "q3" else []}
