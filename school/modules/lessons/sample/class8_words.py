"""The ten lessons of class8.py in Hebrew and Arabic, and the questions they have prepared in every language.

One lesson, several languages: the steps, their ids, the board and the facts are those of the English plan; only the words change. So a class can hear one language while a student
reads another, sentence by sentence. The words lie in words/<language>.json, in the order of the English steps, as a translator can read them. A line of the board without words of
its own is read by trainer/live/aloud.py, the same program that checks the voice.
Nobody who speaks Hebrew or Arabic as a mother tongue has read them yet; who has is kept for each lesson (module languages), never here.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from trainer.live.aloud import aloud

from .. import maker
from . import class8

WORDS = Path(__file__).with_name("words")
SAME_EVERYWHERE = {"start": "start", "end": "end"}  # the greeting and the goodbye, which are the same in every lesson


@cache
def words(language: str) -> dict:
    return json.loads((WORDS / f"{language}.json").read_text("utf-8"))


def languages() -> tuple[str, ...]:
    """The languages in which there are words for the ten lessons, English first: one file each."""
    return ("en", *sorted((f.stem for f in WORDS.glob("*.json") if f.stem != "en"), reverse=True))


def ids() -> list[str]:
    return [p["id"] for p in class8.LESSONS]


def plan(id: str, language: str) -> dict:
    """The plan of maker.build in this language. KeyError: there is no such lesson. ValueError: a step of it has no words."""
    english = next((p for p in class8.plans() if p["id"] == id), None)
    if english is None:
        raise KeyError(id)
    if language == "en":
        return english
    all_, mine = words(language), words(language)["lessons"][id]
    texts, steps = iter(mine["steps"]), []
    for n, step in enumerate(english["steps"], 1):
        kind, extra = step[0], [step[-1]] if isinstance(step[-1], dict) else []
        if kind == "page":
            steps.append(step)
        elif kind in SAME_EVERYWHERE or step is class8.QUESTION:
            steps.append([kind, all_[SAME_EVERYWHERE.get(kind, "ask")], *extra])
        else:
            try:
                text = next(texts)
            except StopIteration:
                raise ValueError(f"{id}, {language}: step {n} has no words.") from None
            if kind == "write":
                steps.append([kind, _line(step[1], text, language, n), *extra])
            elif not isinstance(text, str) or not text.strip():
                raise ValueError(f"{id}, {language}: step {n} has no words.")
            else:
                steps.append([kind, *step[1:-1 - len(extra)], text, *extra])
    if left := list(texts):
        raise ValueError(f"{id}, {language}: {len(left)} texts more than steps.")
    return {**english, "language": language, "title": mine["title"], "goals": mine["goals"], "steps": steps}


def _line(english: list, text: object, language: str, n: int) -> list:
    """[[say, write], …] of one line of the board."""
    if text is None:
        return [[aloud(write.lstrip(", "), language), write] for _, write in english]
    if isinstance(text, list) and text and isinstance(text[0], list):
        return text  # another line on the board: “LCD = 6” is English
    if not isinstance(text, list) or len(text) != len(english):
        raise ValueError(f"{language}: step {n} has {len(english)} parts on the board and other words.")
    return [[say, write] for say, (_, write) in zip(text, english)]


def questions(id: str, language: str) -> list[dict]:
    """In the form of trainer/contract LessonQuestion. “help”: the same in simpler words, for a student who asks for it."""
    return [{"id": q["id"], "student": "", "at": {"step": "s01"}, "about": "the lesson", "question": q["question"], "answer": q["answer"], "question_audio": "", "answer_audio": [], "seconds": 0,
             "note": q["help"]} for q in words(language)["lessons"].get(id, {}).get("questions", [])]


def body(id: str, language: str) -> tuple[dict, dict[str, int]]:
    """The whole lesson in the form `Lesson`, and which step says which fact."""
    made, links = maker.build(plan(id, language))
    if language != "en":
        made["when_not_sure"] = {"say": words(language)["not_sure"], "audio": ""}
    return made | {"questions": questions(id, language)}, links
