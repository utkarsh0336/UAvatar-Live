"""Whether a question was understood: 100 questions for each language with what each of them means (spoken_questions.json), read by the same functions as in a class.

trainer/checks/hear.py measures the ear: which words of a recording came back. This measures what counts for the student: whether the class then knew what was asked.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from pathlib import Path

from school.modules.classroom import says, tongue
from school.modules.knowledge import sums
from school.modules.lessons.sample import class8_words as ten

FILE = Path(__file__).with_name("spoken_questions.json")


@cache
def questions(language: str) -> list[dict]:
    return json.loads(FILE.read_text("utf-8"))[language]


@cache
def _lesson(id: str, language: str) -> dict:
    """As the class has it: what he says and what stands on the board of each step."""
    body = ten.body(id, language)[0]
    return {"questions": ten.questions(id, language), "steps": [{"say": s.get("say") or " ".join(p["say"] for p in s.get("parts") or ()), "line": "".join(p["write"] for p in s.get("parts") or ())} for s in body["steps"]]}


def meaning(text: str, language: str, lesson: str = "") -> str:
    """"q1" to "q3": a question that this lesson has ready; "= 2": a sum with its value; "again"; "pass_on": nothing of these, so the books are asked and then the human teacher."""
    if not text.strip():
        return ""
    if says.wants_again(text, language):
        return "again"
    if (figures := tongue.sum_in_figures(text, language)) != text and (worked := sums.work_out(figures, language)):
        return "= " + worked[1].rsplit("= ", 1)[1]
    body = _lesson(lesson or ten.ids()[0], language)
    if found := tongue.which(body, text, language):
        return found["id"]
    return "pass_on"


def right(asked: dict, text: str, language: str) -> bool:
    found = meaning(text, language, asked.get("lesson", ""))
    return found.startswith("= ") and Fraction(found[2:]) == Fraction(asked["value"]) if asked["means"] == "sum" else found == asked["means"]


@dataclass
class Count:
    of: int = 0
    right: int = 0
    wrong: int = 0
    """Another question was answered than the one that was asked. Worse than "I am not sure", so it is counted alone."""


def count(heard: list[dict]) -> dict[tuple[str, str, str], Count]:
    """By language, accent and noise. `heard`: {"language", "n", "heard"} and, from real recordings, "accent" and "noise" (trainer/checks/hear.py writes it)."""
    out: dict[tuple[str, str, str], Count] = {}
    for x in heard:
        asked = questions(x["language"])[x["n"] - 1]
        row = out.setdefault((x["language"], x.get("accent", ""), x.get("noise", "")), Count())
        row.of += 1
        if right(asked, x["heard"], x["language"]):
            row.right += 1
        elif meaning(x["heard"], x["language"], asked.get("lesson", "")) not in ("", "pass_on"):
            row.wrong += 1
    return out
