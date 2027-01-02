"""Two ears for a student who speaks Hindi, Hebrew or Spanish, also mixed with English (docs/STRICT_INTERACTION.md, L09; only with the part "languages").

The ear of every day is the English one: quick, and right for English. Beside it one for many languages hears the same sound. It says first which of the four languages it is: left free it finds
languages that nobody spoke. For English the words of the first ear stay. It takes two to five times as long, so nobody waits long for it, except when the last line was in another language
or the English ear does not trust itself: Hindi in an English ear becomes words that do not exist.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future
from concurrent.futures import TimeoutError as Late

from . import language, turns

SHORT, LONG = 0.4, 6.0  # seconds after the English ear. Long: a late answer is better than one to words that nobody said (it needs 5 s on a busy processor, and far less on a card)
UNSURE = -0.5  # below it the English ear does not trust itself (the mean of its tokens, natural logarithm)
LEAST = 0.3  # so much of another language has to be in it; a short "ruko" has nearly nothing of any
LIKE_SPANISH = ("pt", "gl", "ca", "it")  # an ear takes Spanish for one of them. Whether it was Spanish say the words (`fits`)
NEVER = ("ar", "yi", "fa")  # never silently Hebrew: then nobody knows what was said, and he asks


def repeats(text: str) -> bool:
    """An ear in the wrong language says one word for seconds: that is no sentence of anybody."""
    w = turns.words(text) or text.split()
    row = most = 1
    for a, b in zip(w, w[1:]):
        row = row + 1 if a == b else 1
        most = max(most, row)
    return most >= 4 or len(w) >= 9 and len(set(w)) / len(w) < 0.4


def echoes(text: str, hint: str) -> bool:
    """An ear that understands nothing says back what it was told about the lesson ("Find the value of x."), and trusts it."""
    w, told = turns.words(text), turns.words(hint)
    return len(w) >= 3 and any(told[i:i + len(w)] == w for i in range(len(told)))


def among(shares: dict[str, float]) -> str:
    """One of the four, whatever else it may sound like. "": it is clearly none of them."""
    share = {code: shares.get(code, 0.0) for code in language.LANGUAGES}
    share["hi"] += shares.get("ur", 0.0)  # the same language for an ear
    share["es"] += sum(shares.get(code, 0.0) for code in LIKE_SPANISH)
    best = max(share, key=share.__getitem__)
    if (other := max(shares.get(code, 0.0) for code in NEVER)) > share[best] and other >= LEAST:
        return ""
    return best if share[best] >= LEAST else "en"


def fits(text: str, code: str) -> bool:
    """The words belong to the language in which they were written down. An ear that was told "Spanish" writes Italian as it likes."""
    found = language.kind(text)[:2]
    if not found:  # a short line says nothing of itself ("no entiendo"); a long one without one Spanish word is Portuguese or Italian
        return code != "es" or len(language.words(text)) <= 4
    return found == code or code == "hi" and found == "en"  # a mixed line may have more English than Hindi in it


class TwoEars:
    """Of one talk. `first`: the text, how sure (0 to 1, as Hands.hear), and how much the ear trusts it. `other`: the language and the words, None: it is not here.
    `hint`: what the first ear is told about the lesson."""

    def __init__(self, first: Callable[[bytes], tuple[str | None, float, float]], other: Callable[[bytes], tuple[str, str] | None], hint: str = "") -> None:
        self.first, self.other, self.hint = first, other, hint
        self.last = "en"  # the language of the last line
        self._works: Future | None = None

    def hear(self, sound: bytes) -> tuple[str | None, float]:
        asked = None
        if self._works is None or self._works.done():  # one at a time: an ear that lies behind hears nothing old
            asked = self._works = Future()
            threading.Thread(target=self._asks, args=(asked, sound), daemon=True).start()
        text, sure, trusts = self.first(sound)
        if text is None:
            return text, sure
        echo = echoes(text, self.hint)
        if asked is None:
            return ("", 0.0) if echo else (text, sure)
        try:
            found = asked.result(LONG if self.last != "en" or not text or trusts < UNSURE or echo else SHORT)
        except Late:
            return ("", 0.0) if echo else (text, sure)
        if found is None:
            return text, sure
        code, words = found
        if not code:  # Arabic, Italian: what the English ear made of it counts only when it trusts itself
            return (text, sure) if trusts >= UNSURE else ("", 0.0)
        self.last = code
        return (words, 1.0) if code != "en" and words else (text, sure)

    def _asks(self, asked: Future, sound: bytes) -> None:
        try:
            found = self.other(sound)
        except Exception:  # without it he still hears English
            found = None
        if found and found[0]:
            self.last = found[0]  # also when nobody waited for it: a slow computer would else mishear every line that the English ear trusts
        asked.set_result(found)

    def reads(self, text: str) -> None:
        """A typed line of the same talk."""
        self.last = language.Tongue(self.last, sure=True).hear(text).now


def written(text: str, code: str = "hi") -> str:
    """What the ear wrote, or "" when it only repeated itself. Hindi in Latin letters; Hebrew and Spanish as they are."""
    said = language.tidy(language.latin(text)).strip() if code == "hi" else " ".join(text.split())
    return "" if repeats(said) else said
