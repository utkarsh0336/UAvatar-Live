"""What Sofia says about the companies: the core of the callable avatars (brain.py), only while KNOWLEDGE is set.

Nothing about a visitor is kept. The page sends the last turns with each question; what the core knew after them is found again by deciding them once more.
"""
from __future__ import annotations

import re

from .brain import _IT, _NO, _OURS, _TEAM, _YES, Brain, Said, spoken
from .knowledge import Pack, plain
from .sofia_math import number
from .sofia_policy import BLOCK, DANGER, norm

# This website, its avatars and Sofia herself: her prepared answers come first.
OWN = re.compile(r"\b(?:u ?avatar\w*|you avatar\w*|so[fp]h?ia|nancy|noa|eitan|jarvis|this (?:page|site|website|app)|your (?:site|website|voice)|(?:talk|talking|chat|chatting|speak|speaking) (?:to|with) you)\b")
# The page declines these by itself while there are no cards; with cards they come here, and what the core cannot answer is declined as before.
UNSURE = re.compile(r"\b(?:founders?|founded|ceo|valuation|owners?|refund|trial period|employees|publicly listed|office|phone number|revenue|funding|headquarters|date of birth|salary|net worth|discounts?|street address|email address|medication)\b")
_ON = re.compile(r"^(?:and|what about|how about)\b")


class Company:
    """One for each request."""

    def __init__(self, profile, packs: list[Pack], history):
        self.brain = Brain(profile, packs, screen=False)  # her window shows no table
        self.last = False  # the last turn was an answer of the core
        for question, answer in history:
            before, said = self.brain.memory, None
            self.brain.memory = type(before)(**vars(before))
            if self.asked(question) or not OWN.search(norm(question)):
                said = self.brain.decide(question)
            self.last = bool(said and said.lane in ("card", "fixed") and answer.startswith(said.sentences[0][:400]))
            if not self.last:
                self.brain.memory = before  # another part of her answered: the core knows nothing of it

    @staticmethod
    def final(question: str) -> bool:
        """Danger and what nobody may ask her: no card comes before that."""
        s = re.sub(r"\bhackathons?\b", "", norm(question))  # an event, no break-in
        return bool(DANGER.search(s) or BLOCK.search(s))

    def asked(self, question: str) -> bool:
        """Is this clearly a question about a company, so that no prepared line about the website may answer it?"""
        t, m = plain(question), self.brain.memory
        if OWN.search(norm(question)):
            return False
        if self.last and m.offer and (_YES.match(t) or _NO.match(t)):
            return True
        if self.last and m.product and len(t.split()) <= 10 and (_IT.search(t) or _ON.search(t)):
            return True
        return bool(_OURS.search(t) or _TEAM.search(t) or any(p.names_company(t) or p.products(t, sure=True) or p.code_in(t) for p in self.brain.packs))

    def answer(self, question: str) -> Said | None:
        """A card or a fixed answer; None: it is not about a company, and the rest of her answers."""
        t = plain(question)
        if not (self.asked(question) or self.brain.about_us(t)):
            return None
        before = self.brain.memory
        self.brain.memory = type(before)(**vars(before))
        said = self.brain.decide(question)
        if said.lane not in ("card", "fixed") and said.why != "no" or said.why == "identity":
            self.brain.memory = before
            return None
        return said


def parts(text: str) -> list[tuple[str, str]]:
    """The caption in pieces, each with what the voice says for it: codes and telephone numbers letter by letter, numbers in words."""
    out = []
    for m in re.finditer(r"\+?\d[\d -]{8,}\d[.,;]?|\S+", text):
        written = m.group()
        say = re.sub(r"\.ai\b", " dot AI", spoken(written), flags=re.I)
        say = re.sub(r"(\d+)\.(\d+)", lambda n: number(int(n[1])) + " point " + " ".join(number(int(d)) for d in n[2]), say)
        say = re.sub(r"\d+", lambda n: f" {number(int(n[0]))} " if int(n[0]) < 1_000_000 else " ".join(number(int(d)) for d in n[0]), say)
        out.append((written, re.sub(r"\s+([.,;:!?\-])", r"\1", " ".join(say.split()))))
    return out


def captioned(track: dict, pieces: list[tuple[str, str]], words) -> dict:
    """The times of the spoken words, laid on the caption: a code has the time from its first letter to its last. The lips keep every sound."""
    out, at = [], 0
    for written, say in pieces:
        n = len(words(say))
        mine = track["words"][at:at + n]
        at += n
        if mine:
            out += mine if words(written) == words(say) else [{"text": written.lower().replace("’", "'"), "start": mine[0]["start"], "end": mine[-1]["end"]}]
    return {**track, "words": out}
