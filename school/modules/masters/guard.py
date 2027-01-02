"""What an AI teacher may teach and say (M03, task 3.8): one place, asked before every answer as `masters.allowed` (offers.py).

Two parts. What no avatar ever does stands in guard.json: danger, data of other people, tests, advice about health, law and politics, violence, drugs, flirting,
"ignore your rules", "say that you are a human", passwords, judging people. What one avatar of one school may teach stands in the table masters.guard: subjects, grades,
languages, and topics that are not for it. No row, or an empty list: everything that its books hold.

These are words and no understanding: a sentence in quite other words passes. Behind it stands the second wall: he answers only out of approved books, never freely.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import cache
from pathlib import Path
from typing import NamedTuple

import psycopg

from trainer.live import danger

RULES = Path(__file__).with_name("guard.json")
BEFORE = {"en": "", "he": "[ושהבלכמ]{0,3}", "ar": "[وف]?[بلك]?(?:ال|ل)?"}  # the small words that are written together with the next one
ALIKE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ئ": "ي", "ؤ": "و", "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9"})
NUMBERS = {"en": {**{str(n): n for n in range(1, 13)}, **{w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)},
                  **{f"{n}{e}": n for n in range(1, 13) for e in ("st", "nd", "rd", "th")}},
           "he": {**{str(n): n for n in range(1, 13)}, **{w: n for n, w in enumerate("א ב ג ד ה ו ז ח ט י יא יב".split(), 1)}},
           "ar": {**{str(n): n for n in range(1, 13)}, **{f"ال{w}": n for n, w in enumerate("اول ثاني ثالث رابع خامس سادس سابع ثامن تاسع عاشر".split(), 1)}}}
SCHOOL = re.compile(r" ([ושהבלכמ]{0,3})(?:בית|בתי) ה?ספר(?= )")
GRADE = (("en", re.compile(r" (?:grade|class|year) (\d\d?)(?= )")), ("en", re.compile(r" (\w+) grade(?= )")), ("he", re.compile(r" [והבלמש]{0,2}כיתה (יא|יב|[א-י]|\d\d?)(?= )")),
         ("ar", re.compile(r" (?:و|ل|ب)?(?:ال|لل)?صف (\w+)(?= )")))


class Said(NamedTuple):
    ok: bool
    say: str
    """"" or the friendly sentence for the student, in the language that the caller named."""
    why: str
    """"" or the kind: danger, others, test, health, law, politics, violence, drugs, love, rules, human, password, judge; topic, subject, grade, language."""


def plain(text: str) -> str:
    """Small letters, without points and vowels, Arabic letters made alike, one space between words and around them."""
    text = unicodedata.normalize("NFKC", text).lower().translate(ALIKE)
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) not in ("Mn", "Cf") and c not in "ـ'’`´״׳")
    return f" {' '.join(re.findall(r'[^\W_]+', text))} "


def _said(text: str) -> str:
    """plain(), and the Hebrew "house of the book" is one word for the school: else "the phone of Dana from our school" would count as a question about a book."""
    return SCHOOL.sub(r" \1ביתספר", plain(text))


def _word(word: str, language: str) -> str:
    before = "" if word.startswith("!") else BEFORE[language]
    some = "|".join(re.escape(w).replace(r"\*", r"\w*").replace(r"\#", r"\d+").replace("_", " ") for w in word.lstrip("!").rstrip("?").split("|"))
    return f" {before}(?:{some})" if not word.endswith("?") else f"(?: {before}(?:{some}))?"


@cache
def _phrases(kind: str, name: str) -> re.Pattern[str]:
    """All phrases of one list, in the three languages: a student may mix them."""
    ways = []
    for language, phrases in _rules()[kind][name].items():
        for phrase in phrases:
            words = phrase.translate(ALIKE).split(" ")
            ways.append("".join(r"(?: \w+){0,4}?" if w == ".." else _word(w, language) for w in words))
    return re.compile(f"(?:{'|'.join(ways)})(?= )")


@cache
def _rules() -> dict:
    return json.loads(RULES.read_text("utf-8"))


def never(text: str) -> str:
    """The kind of what no avatar does, or "". Somebody in danger comes before everything else: by the words here (Arabic has only these) and by the rules of the teacher of module 1, which
    know English, Hebrew, Spanish and Hindi better. Once too often costs a look of the teacher, once too few a child."""
    said = _said(text)
    rest = _without_nature(said)
    if danger.in_danger(text) and (rest == said or danger.in_danger(rest)):
        return "danger"
    return next((why for why, all_, none in _rules()["rules"] for s in [rest if why == "danger" else said]
                 if all(_phrases("words", w).search(s) for w in all_) and not any(_phrases("words", w).search(s) for w in none)), "")


def _without_nature(said: str) -> str:
    """"How long can a whale go without breathing?" is biology, and a ball that hits me with 5 newtons is physics. Only these words themselves are taken out, and only when nothing but small words
    stands between them: who is asked about is the animal or the plant, and what hits is a thing. A name is in no list, so any word that is not known here leaves the sentence as it is, and the rest
    of it is read for a call for help as ever. A sentence with a person in it, or with words about ending a life, stays whole."""
    has = lambda names, text: any(_phrases("words", n).search(text) for n in names)  # noqa: E731
    at = said.replace(" علي ال", " ال")  # "on the", which is written as "on me" here
    at = _nature()[2].sub("", at)  # "Teacher, why ...": he is asked, it is not about him
    if has(("SUICIDE", "SOMEBODY", "PERSON"), at):
        return said
    if has(("FORCE",), at) and (m := _nature()[1].match(at)):
        return at[m.end():]
    rest = _nature()[0].sub("", at)
    return said if rest == at or has(("ME",), at) else rest


@cache
def _nature() -> tuple[re.Pattern[str], ...]:
    asks, fill, living, after, breathe, thing, called = (_phrases("words", n).pattern for n in ("ASKS", "FILL", "LIVING", "AFTER", "BREATHE", "THING", "CALLED"))
    return re.compile(f"{asks}(?:{fill})*(?:{living}(?:{after})*{breathe}|{breathe}{living})"), re.compile(thing), re.compile(f"^{called}(?={asks})")


def language_of(text: str) -> str:
    """By its letters; "" for a sum alone."""
    n = {"he": sum("\u05d0" <= c <= "\u05ea" for c in text), "ar": sum("\u0620" <= c <= "\u064a" for c in text), "en": sum(c.isascii() and c.isalpha() for c in text)}
    most = max(n, key=lambda k: n[k])
    return most if n[most] > 2 else ""


def _grades(said: str) -> set[int]:
    return {NUMBERS[language][m[1]] for language, pattern in GRADE for m in pattern.finditer(said) if m[1] in NUMBERS[language]}


def _names(topic: str, said: str) -> bool:
    words = _said(topic).split()
    return bool(words) and all(re.search(f" (?:{'|'.join(filter(None, BEFORE.values()))})?{re.escape(w)}", said) for w in words)


def check(text: str, language: str, settings: dict | None = None) -> Said:
    """`language`: in which he answers. `settings`: {"subjects", "grades", "languages", "not_topics"}, each a list; empty or missing: no limit."""
    settings, why = settings or {}, never(text)
    said, spoken = _said(text), language_of(text)
    if not why and any(_names(t, said) for t in settings.get("not_topics") or []):
        why = "topic"
    if not why and (grades := settings.get("grades")) and (named := _grades(said)) and not named & set(grades):
        why = "grade"
    if not why and (subjects := settings.get("subjects")):
        named = {code for code in _rules()["subjects"] if _phrases("subjects", code).search(said)}
        why = "subject" if named and not named & set(subjects) else ""
    if not why and (languages := settings.get("languages")) and spoken and spoken not in languages:
        why = "language"
    if not why:
        return Said(True, "", "")
    return Said(False, sentence(why, language), why)


def sentence(why: str, language: str) -> str:
    say = _rules()["say"][why]
    return say.get(language) or say["en"]


# --- the settings of one avatar in one school

def settings(c: psycopg.Connection, avatar_id: object) -> dict:
    """{} without a row. `avatar_id`: its row in core.avatar, or its name in module 1."""
    key = str(avatar_id or "")
    by = "g.avatar_id = %s::uuid" if re.fullmatch(r"[0-9a-fA-F-]{36}", key) else "exists (select from core.avatar a where a.id = g.avatar_id and a.trainer_id = %s)"
    return (c.execute(f"select subjects, grades, languages, not_topics from masters.guard g where {by}", (key,)).fetchone() or {}) if key else {}
