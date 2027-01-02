"""The demo class of task 13.6: module 1's sample lesson, and what its AI teacher answers a visitor. No school, no person, no language model.

He answers only from the sample lesson (trainer/data/sample_lesson.json): its prepared questions, a sum that sums.py surely understood and worked out,
a greeting, the honest "I am an AI" (words.py), and otherwise that he did not understand, or what the lesson says when a question is about something else.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from school.offers import ask
from school.settings import REPO

from . import sums, words
from .words import SAY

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
MOST_LETTERS = 120  # of one question
SECONDS = 3.0  # for one answer; what takes longer is not understood
_workers = ThreadPoolExecutor(2, thread_name_prefix="uav-demo-answer")  # apart from the threads of the service: whatever a visitor writes, the others go on
_question = lambda id: next(q for q in lesson()["questions"] if q["id"] == id)


@cache
def riddle() -> str:
    """The equation of the sample lesson, as it stands on the board: 3x + 5 = 20."""
    return next("".join(p["write"] for p in s["parts"]) for s in lesson()["steps"] if s["event"] == "board.write")


def _said(kind: str, language: str, sentences: list[str], side_note: str = "", sounds: list[str] | None = None) -> dict:
    return {"kind": kind, "language": language, "sentences": sentences, "side_note": side_note, "sounds": sounds or []}


def _prepared(id: str) -> dict:
    """A prepared question of the lesson, with its sounds in the practice voice. They are in English."""
    q = _question(id)
    name = lambda f: re.fullmatch(r"lesson-audio/([\w-]+)\.mp3", f)[1]  # noqa: E731
    return _said("lesson" if q["about"] == "the lesson" else "other", "en", [*q["answer"], *([q["then"]] if q.get("then") else [])], q.get("side_note") or "",
                 [name(f) for f in [*q.get("answer_audio", []), q.get("then_audio")] if f])


def _sum(found: sums.Look, language: str) -> dict:
    """The sentences for what sums.py worked out."""
    say, word = SAY[language], lambda v: SAY[language][f"{v}_word"][0] if v in ("every", "none") else v
    by_word = lambda by: f"({by})" if language == "he" and by.startswith("\u2212") else by  # ב-(−3)
    v = (found.claim or found.value).partition(" = ")[2]
    values = {"equation": found.equation, "other": found.other, "claim": found.claim, "value": word(found.value), "second": word(found.second), "left": found.left, "right": found.right,
              "x": found.x, "arabic": found.arabic, "n": found.n, "v": v, "many": " + ".join([found.x] * found.n)}
    fill = lambda key, **more: [line.format(**values | more) for line in say[key]]
    steps = [s for what, by, now in found.steps for s in fill(what, by=by_word(by), now=now)]
    way = " \u2192 ".join([found.equation, *(now for _, _, now in found.steps)])
    out, note = fill("letter") if found.arabic else [], ""
    if found.kind in ("solved", "every", "none"):
        out, note = out + fill("solve") + steps + fill("check" if found.kind == "solved" else found.kind), way
    elif found.kind == "claim_no":
        after = fill("solve") + steps if found.steps else fill("none") if found.value == "none" else []
        out, note = out + fill("claim_no") + after, way if found.steps else ""
    elif found.kind == "meaning":
        out += fill("meaning") + (fill("sum_of") if found.n <= 6 else [])
        note = f"{found.equation} = {values['many']}" if found.n <= 6 else ""
    else:
        out += fill(found.kind)
        note = {"value": f"{found.equation} = {found.value}", "number_yes": found.equation, "claim_yes": f"{found.equation} \u2192 {found.claim}",
                "riddle_yes": f"{found.equation} \u2192 {found.claim}"}.get(found.kind, "")
    return _said("sum", language, out, note)


# From which step on he explains which part, when somebody does not understand. The steps are those of the sample lesson.
AGAIN = {"s01": "again_riddle", "s06": "again_balance", "s08": "again_take", "s12": "again_share", "s17": "again_check", "s21": "again_all"}


def _again(at: int) -> str:
    part = "again_riddle"
    for step in lesson()["steps"][:at + 1]:
        part = AGAIN.get(step["id"], part)
    return part


def answer(text: str, page: str = "en", at: int = 0) -> dict:
    """{"kind", "language", "sentences", "side_note", "sounds"}: only from the sample lesson, or a sum that was surely understood and worked out. `page`: the language
    of the page, for a question without words. `at`: the step of the lesson that he is at, for "I don't understand". sounds are the prepared ones of the lesson, in the practice voice, when there are some."""
    text = text[:MOST_LETTERS]
    language = words.language_of(text, page)
    own = lambda kind, key: _said(kind, language, [line.format(riddle=riddle()) for line in SAY[language][key]])
    if words.needs_a_person(text) or ask("masters.allowed", None, None, text, language, limits={}, stand_in={}).get("why") == "danger":  # the one list for all: also who is hit or cannot breathe
        return own("care", "care")
    if words.asks_who(text):
        return own("ai", "ai")
    if words.is_hello(text) and not words.looks_like_a_sum(text):
        return own("hello", "hello")
    try:
        found = sums.look(text, riddle())
    except sums.NotSure:
        found = "not sure"
    if isinstance(found, sums.Look):
        if found.kind == "meaning" and found.equation == "3x" and language == "en":
            return _prepared("q1")
        return _sum(found, language)
    if words.not_clear(text):
        return own("lesson", _again(at))
    if words.thanks(text):
        return own("hello", "thanks")
    if words.asks_my_class(text):
        return own("about", "my_class")
    if words.asks_cost(text):
        return own("about", "cost")
    if words.asks_both_sides(text):
        return _prepared("q2") if language == "en" else own("lesson", "both")
    if words.asks_x(text):
        return own("lesson", "x")
    if words.looks_like_a_sum(text):
        return own("unsure", "unsure_sum")
    if words.about_the_lesson(text):
        return own("unsure", "unsure")
    return _prepared("q3") if language == "en" else own("other", "other")


def answer_in_time(text: str, page: str = "en", at: int = 0) -> dict:
    """answer(), in a thread of its own and with a time limit: what takes longer is said to be not understood, and the service never waits for it."""
    work = _workers.submit(answer, text, page, at)
    try:
        return work.result(timeout=SECONDS)
    except TimeoutError:
        work.cancel()
        language = page if page in SAY else "en"
        return _said("unsure", language, SAY[language]["unsure_sum"])


# ---------------------------------------------------------------- how far a visitor can be
def steps_in(seconds: float) -> int:
    """How many steps of the lesson can be over after so many seconds. The page says how far it came; nobody has finished a lesson that he has just begun."""
    left, done = seconds * 1.1 + 2, 0
    for step in lesson()["steps"]:
        left -= (step.get("seconds") or 0) + (step.get("wait") or 0)
        if left < 0:
            break
        done += 1
    return done
