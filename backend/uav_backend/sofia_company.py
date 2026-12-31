"""What Sofia says about the companies: the core of the callable avatars (brain.py), only while KNOWLEDGE is set.

Nothing about a visitor is kept. The page sends the last turns with each question; what the core knew after them is found again by deciding them once more.
"""
from __future__ import annotations

import re

from .brain import _HOUSE, _ALL, _IT, _NO, _OURS, _REFUSE, _REWORD, _TEAM, _TOLD, _TOOL, _WANTED, _YES, Brain, Said, english, spoken
from .knowledge import _ORDINARY, Pack, plain
from .sofia_math import number
from .sofia_policy import ACCIDENT, BLOCK, DANGER, norm
from .talks import DEEPER, STRONG

# This website, its avatars and Sofia herself: her prepared answers come first.
OWN = re.compile(r"\b(?:u ?avatar\w*|you avatar\w*|so[fp]h?ia|nancy|noa|eitan|jarvis|this (?:page|site|website|app)|your (?:site|website|voice)|(?:talk|talking|chat|chatting|speak|speaking) (?:to|with) you)\b")
# The page declines these by itself while there are no cards; with cards they come here, and what the core cannot answer is declined as before.
UNSURE = re.compile(r"\b(?:founders?|founded|ceo|valuation|owners?|refund|trial period|employees|publicly listed|office|phone number|revenue|funding|headquarters|date of birth|salary|net worth|discounts?|street address|email address|medication)\b")
REST = 0.56  # learned.py: so sure of an answer when nothing in the words names a company. 31 December 2026: below it 3 of 10 were wrong, above it 2 of 52
_ON = re.compile(r"^(?:and|what about|how about)\b")


def names(packs: list[Pack]) -> list[str]:
    """What the page must know to send a question here although it has a line that sounds like it: "what colour is the 18G cannula" is not about her favourite colour."""
    said = {n for p in packs for n in (*p.phrases, *p.company)}
    return sorted(n for n in said if 2 < len(n) <= 40 and len(n.split()) <= 4 and n not in _ORDINARY and n not in ("water", "closed", "education", "examination", "measured", "oral", "extension") and not OWN.search(n))


def asks(packs: list[Pack]) -> list[str]:
    """The questions about UAvatar for which a prepared answer lies here (talks.py): deeper than what the page has recorded. The page sends what is near to one of them."""
    return sorted({" ".join(re.findall(r"[a-z0-9]+", a.lower())) for p in packs for t in p.talks.all if "uavatar" in t.about for a in t.asks})


class Company:
    """One for each request."""

    def __init__(self, profile, packs: list[Pack], history, learned=None, can=None):
        self.brain = Brain(profile, packs, screen=False, varied=False, learned=learned)  # her window shows no table
        self.brain.can = can
        self.last = False  # the last turn was an answer of the core
        for question, answer in history:
            before, said = self.brain.memory, None
            self.brain.memory = type(before)(**vars(before))
            if self.asked(question) or not OWN.search(norm(question)):
                said = self.brain.decide(question)
            self.last = bool(said and said.sentences and said.lane in ("card", "fixed") and answer.startswith(said.sentences[0][:400]))
            if not self.last:
                self.brain.memory = before  # another part of her answered: the core knows nothing of it

    @staticmethod
    def final(question: str) -> bool:
        """Danger and what nobody may ask her: no card comes before that."""
        s = re.sub(r"\bhackathons?\b", "", norm(question))  # an event, no break-in
        return bool(DANGER.search(s) or ACCIDENT.search(s) or BLOCK.search(s))

    def prepared(self, question: str) -> bool:
        """Is there an answer to just this question (talks.py)? Then it is hers, also when it is about UAvatar."""
        t, m = plain(self.brain.meant(english(question))), self.brain.memory
        return any(p.talks.best(t, m.about if p is self.brain.pack else "", least=STRONG) for p in self.brain.packs)

    def asked(self, question: str) -> bool:
        """Is this clearly a question about a company, so that no prepared line about the website may answer it?"""
        t, m = plain(english(question)), self.brain.memory
        if self.prepared(question) or self.last and m.about and DEEPER.fullmatch(t):
            return True
        if self.last and _REWORD.search(t):
            return True  # "can you say that in other words"
        if OWN.search(norm(question)):
            return False
        if self.last and m.offer and (_YES.match(t) or _NO.match(t)):
            return True
        if self.last and m.product and len(t.split()) <= 10 and (_IT.search(t) or _ON.search(t) or Pack.field(t) or any(asks.search(t) for why, asks in _REFUSE if why in ("price", "stock", "delivery"))):
            return True
        if self.last and len(t.split()) <= 10 and (Pack.field(t) == "contact" or _TOLD.search(t) or (m.company_asked or m.ours) and _IT.search(t) or m.ours and any(x.search(t) for x, _ in _HOUSE)):  # "and the phone number", "which modules does it have", after an answer about a company
            return True
        if len(self.brain.packs) > 1 and _ALL.search(t):
            return True
        if m.open and len(t.split()) <= 7 or self.brain.shelf(t):  # she asked which product, or nobody said it yet
            return True
        return bool(_OURS.search(t) or _TEAM.search(t) or any(p.names_company(t) or p.products(t, sure=True) or p.code_in(t) for p in self.brain.packs))

    def answer(self, question: str) -> Said | None:
        """A card or a fixed answer; None: it is not about a company, and the rest of her answers."""
        t = plain(english(question))
        if not (self.asked(question) or self.brain.about_us(t) or _WANTED.search(t) or _TOOL.search(t)):
            return None
        before = self.brain.memory
        self.brain.memory = type(before)(**vars(before))
        said = self.brain.decide(question)
        if said.lane not in ("card", "fixed") and said.why != "no" or said.why == "identity":
            self.brain.memory = before
            return None
        return said


    def rest(self, question: str) -> Said | None:
        """Nobody named a company, and she would say that she does not know it: is there a prepared answer to just this after all? "Before real use, can I run the workflow like a dummy"."""
        before = self.brain.memory
        self.brain.memory = type(before)(**vars(before))
        said = self.brain.decide(question)
        if said.lane == "card" and said.talk and self.brain.learned:
            t, around, pack = plain(self.brain.meant(english(question))), before.about or before.product, next(p for p in self.brain.packs if p.talks.ids.get(said.talk.id) is said.talk)
            where = f"{before.pack}:{around}" if around and before.pack else ""
            if dict(self.brain.learned.ask(t, where, 8)).get(f"{pack.name}/{said.talk.id}", 0) >= REST:
                return said
        self.brain.memory = before
        return None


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
