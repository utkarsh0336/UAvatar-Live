"""The sentences around his answers, as they are said in this talk (docs/STRICT_INTERACTION.md, L08 and L09; only with the parts "manner" and "languages").

"I do not know that from our lessons." is right and nobody speaks so: with "manner" it is "I don't know that from our lessons." To a student who mixes Hindi and English he says his own short
sentences the same way; to one who speaks Hebrew or Spanish in that language. What comes from the knowledge or the lesson was checked by a person and stays word for word: only the sentences of turns.py are in here.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import language, turns
from .spoken import by_letters

_SAYS = json.loads(Path(__file__).with_name("small_talk.json").read_text("utf-8"))
SAID: dict[str, dict[str, str]] = _SAYS["said"]  # by language: Hinglish in Latin letters, as people write it in a chat; Hebrew; Spanish
HINGLISH = SAID["hi"]
ASKED: dict[str, dict[str, str]] = _SAYS["asked"]  # what he says around the answer to a question that was typed without a talk (sentences.py)
BEFORE_A_FACT: dict[str, dict[str, list[str]]] = _SAYS["before_a_fact"]  # by the language of the fact, then that of the student. The fact after it stays in the words that a person has checked
SPEAKS, WHICH, ASK_HOME, DANGER = _SAYS["speaks"], _SAYS["which"], _SAYS["ask_home"], _SAYS["danger"]
_SHORT = tuple((re.compile(a), b) for a, b in (
    (r"\bdo not\b", "don't"), (r"\bdid not\b", "didn't"), (r"\bcannot\b", "can't"), (r"\bI am\b(?=[\s,])", "I'm"), (r"\bI will\b", "I'll"), (r"\bI would\b", "I'd"), (r"\b([Ll])et us\b", r"\1et's"), (r"\b([Tt])hat is\b", r"\1hat's"),
    (r"\b([Ii])t is\b", r"\1t's"), (r"\b([Ww])hat is\b", r"\1hat's"), (r"\bYou are\b", "You're")))
OWN = frozenset(s for of in turns.SAY.values() for s in of) | HINGLISH.keys()  # with {name} and {who} still in them


def _form(template: str) -> re.Pattern:
    return re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>.*?)", re.escape(template)), re.S)


_FORMS = tuple((_form(s), s) for s in sorted(OWN, key=len, reverse=True) if "{" in s and s not in ("Hello, {who}.",)) + ((_form("Hello, {who}."), "Hello, {who}."),)


def said(text: str, parts: frozenset[str] = frozenset(), tongue: str = "en") -> str:
    """A sentence as he says it now. One that is not his own small talk comes back as it is, letter for letter."""
    if not parts & {"manner", "languages"}:
        return text
    key, words = text, {}
    if text not in OWN:
        key, words = next(((s, m.groupdict()) for form, s in _FORMS if (m := form.fullmatch(text)) and all(len(v) < 80 for v in m.groupdict().values())), ("", {}))
    if not key:
        return text
    if "languages" in parts and key in SAID.get(tongue, ()):
        return SAID[tongue][key].format(**words)
    if "manner" not in parts:
        return text
    plain = key
    for a, b in _SHORT:
        plain = a.sub(b, plain)
    return plain.format(**words)


def joined(lead: str, sentence: str, parts: frozenset[str] = frozenset(), tongue: str = "en") -> str:
    """"As I said before," and a sentence of the lesson: one flowing sentence. In the other languages the sentence stays whole behind a colon, with its own capital letter."""
    way = said(lead, parts, tongue)
    return f"{way} {sentence}" if way.endswith(":") and not lead.endswith(":") else turns.joined(way, sentence)


_FIXED = {text: code for of in (SAID, ASKED, SPEAKS, WHICH, DANGER, *BEFORE_A_FACT.values(), *ASK_HOME.values()) for code in of if code != "en" for text in (of[code].values() if isinstance(of[code], dict) else of[code])}


@lru_cache(1024)
def tongue_of(text: str) -> str:
    """In which language a sentence of his is to be spoken. By its letters, by the lists here, and by its words."""
    if (code := by_letters(text)) != "en":
        return code
    return _FIXED.get(text) or (code if (code := language.kind(text)[:2]) in ("hi", "es") else "en")
