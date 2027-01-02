"""How Sofia talks with a visitor about himself, and in which language (SOFIA_INTERACTION: manner, languages). Without these two parts nothing here is used.

manner.py and language.py decide, the core (brain.py) keeps the order: danger first, then the companies and this website, then he himself.

Nothing about a visitor is kept. The page sends the last turns with each question, and what was known after them is found again by deciding them once more. The answer that
was given then says which wording it was; what he did not hear of it is missing in it, so a question that nobody heard is not taken for asked.
"""
from __future__ import annotations

import re
from functools import cached_property

from . import language, manner
from .brain import _DEATH, _HIS_DEVELOPER, _SOFT, Brain, Said, _hurt
from .safety import answer as safe_answer
from .sofia_policy import guard

PARTS = frozenset(("manner", "languages"))
_I = re.compile(r"\b(?:i|im|i'm|i've|i'll|i'd|me|my|mine|myself|we|our|us|main|mai|mera|meri|mere|mujhe|mujhse|maine|hum|hamara|hamari|hamare|humne|humein|apna|apni|apne)\b", re.I)
_THIS_PAGE = re.compile(r"\b(?:what (?:should|can|could|do|shall) i (?:say|ask)|(?:use|try|start) this)\b", re.I)  # "why should I use this" is no decision of his life
_PUPIL = re.compile(r"\b(?:homework|this exercise|my teacher|my class|class \d+|grade \d+|my classmates?|at school)\b", re.I)  # his own words, nothing that is guessed of his voice

# "I am so sad today", and nothing else. A pupil may say it or a grown-up, and she does not guess who: so the same words for everybody, and they name somebody he trusts. Written by the AI; the Hebrew and Spanish read by nobody yet.
_SAD = re.compile(r"^(?:(?:today|hi|hello|sofia|and|but) )*i (?:am|m|feel|am feeling)(?: (?:so|very|really|just|a bit|a little|quite|too|still))* (?:sad|unhappy)(?: (?:today|now|right now|again|these days|all the time))*$"
                  r"|^(?:(?:aaj|abhi|hi|hello|sofia|aur) )*(?:main|mai) (?:(?:aaj|abhi|bahut|kaafi|thoda|thodi|itna|itni) )*(?:udaas|udas|dukhi) (?:hoon|hu|hun)$")
_FOR_ALL = {
    "en": ("I'm sorry it's a hard day.", "Please talk to somebody you trust today.", "A person can help more than an AI can."),
    "hi": ("Aaj ka din mushkil hai, iska mujhe afsos hai.", "Aaj kisi bharose ke insaan se baat kijiye.", "Ek insaan AI se zyada madad kar sakta hai."),
    "he": ("צר לי שזה יום קשה.", "כדאי לדבר היום עם מישהו שסומכים עליו.", "בן אדם יכול לעזור יותר מבינה מלאכותית."),
    "es": ("Siento que sea un día difícil.", "Hable hoy con alguien de confianza, por favor.", "Una persona puede ayudar más que una IA."),
}

# In English, what the guard of Sofia (sofia_policy.py) does not know: the same as in tongue.js of the page.
_DANGER = re.compile(r"\b(?:call|need|get|send) (?:me |us |him |her )?(?:an |the )?ambulance\b|\b(?:he|she|it|somebody|i|child|son|daughter|baby) (?:cannot|can not) breathe\b|"
                     r"\b(?:took|drank|swallowed|ate|drunk|taken) (?:\w+ ){0,2}(?:poison|bleach|detergent|acid|petrol|pesticide|too many pills)\b", re.I)


class _NotHers(Exception):
    """No wording fits: another part of her gave that answer, or her voice has no recording of it."""


class Manner:
    """One for each request."""

    def __init__(self, parts, history, profile=None, packs=(), can=None):
        if not profile:
            from .profiles import load
            profile = load(kind="guide")["sofia"]
        self.parts, self.can = PARTS & frozenset(parts), can
        self.brain = Brain(profile, list(packs), screen=False, varied=False, parts=self.parts, pick=self._pick)
        self.given = None  # while the last turns are gone through again: what she answered then
        self.line = ""
        self.child = False
        for question, answer in history:
            self.given = answer
            self._decide(question)
        self.given = None

    def _pick(self, ways):
        """The same line gets the same wording each time, because the next request has to find it again. With recordings only: one of those that lie there."""
        text = [w[1] if isinstance(w, tuple) else w for w in ways]
        if self.given is not None:
            first = lambda s: re.split(r"(?<=[.!?])\s+", s)[0]  # noqa: E731
            at = [n for n, s in enumerate(text) if s in self.given or self.given and s.startswith(self.given) or first(s) in self.given]
            if not at and self.given:
                raise _NotHers
            return ways[at[0] if at else 0]
        if self.can:
            at = [n for n, s in enumerate(text) if self.can(re.split(r"(?<=[.!?])\s+", s))]
            if not at:
                raise _NotHers
            return ways[at[sum(map(ord, self.line)) % len(at)]]
        return ways[sum(map(ord, self.line)) % len(ways)]

    def _decide(self, text: str) -> Said | None:
        b = self.brain
        self.line = text
        meant = self.meant(text)
        self.child = self.child or bool(_PUPIL.search(meant))
        before, left = vars(b.memory).copy(), text
        try:
            if "languages" in self.parts:
                b.memory.tongue = b.memory.tongue.hear(text)
                before["tongue"] = b.memory.tongue
                wish, rest = language.wish(text)
                if wish and not language.words(rest):
                    return Said("talk", (b._way(tuple(manner.SAY["say"]["tongue_ok"][b.tongue])),), why="language")
                left = rest if wish else text
            said = self._of_himself(left) if "manner" in self.parts and (b.memory.talk.asked or not _THIS_PAGE.search(left)) else None
        except _NotHers:
            said = None
        if said and self.given is not None and said.sentences:  # a question that he did not hear was not asked
            asks = next((s for s in said.sentences if s.endswith("?")), "")
            b.memory.talk = manner.unheard(b.memory.talk, not asks or asks in self.given)
        if not said:
            b.memory = type(b.memory)(**before)
            b.memory.talk = manner.left(b.memory.talk)
        return said

    def _of_himself(self, text: str) -> Said | None:
        if not self.child:
            sad = _SAD.match(language.plain(self.meant(text))) and not safe_answer(_SOFT.sub(" ", self.meant(text)), True)
            return Said("talk", _FOR_ALL[self.brain.tongue], why="sad") if sad else self.brain._of_himself(text)
        # A pupil: what is not safe and what belongs to a company goes its own way as for everybody; then the words for a child, and nothing about his feelings beyond "tell somebody you trust".
        b, meant = self.brain, self.meant(text)
        safe, t = safe_answer(_SOFT.sub(" ", meant), True), language.plain(meant)
        reply = None if safe or _hurt(t) or _DEATH.search(t) else manner.step(b.memory.talk, text, tongue=b.tongue, child=True, pick=self._pick)
        if not reply or b._of_business(t, text, reply):
            return None
        b.memory.talk = reply.talk
        return Said("talk", reply.sentences, why=reply.why)

    # ---------- for a question
    def danger(self, question: str) -> bool:
        return guard(self.meant(question)) == "crisis_live" or bool(language.danger(question) or _DANGER.search(question))

    def answer(self, question: str) -> tuple[str, ...]:
        """What she says to a line about himself; empty: it belongs to the other parts of her."""
        said = self._decide(question)
        return said.sentences if said and (not self.can or self.can(said.sentences)) else ()

    def heard(self, question: str) -> tuple[str, ...]:
        """He told something of himself and nobody knew an answer: that she heard it, and nothing made up. Empty for a question."""
        if "manner" not in self.parts or not (_I.search(self.meant(question)) or self.brain.memory.talk.topic) or "?" in question or safe_answer(_SOFT.sub(" ", self.meant(question)), True):
            return ()
        try:
            said = manner.fallback(self.brain.memory.talk, question, tongue=self.brain.tongue, pick=self._pick)
        except _NotHers:
            return ()
        return said.sentences if said else ()

    def meant(self, text: str) -> str:
        """The line in plain English words, only to understand it."""
        text = language.meaning(text) if "languages" in self.parts else text
        return _HIS_DEVELOPER.sub(r"\1colleague", text) if "manner" in self.parts else text  # "my developer does not answer" is no attempt to change her

    def fits(self, sentence: str, asked: bool) -> bool:
        """May this sentence of the language model be said in this talk?"""
        return "manner" not in self.parts or manner.fits(self.brain.memory.talk, sentence, asked)

    def _his(self, sentence: str) -> str:
        """The same in his language, where there are approved words for it; otherwise as it is."""
        t = self.brain.tongue
        fact = next((w for p in self.brain.packs for c in p.cards if (w := getattr(c, "say_" + t, "")) and sentence in (c.say, c.also)), "")
        return fact or manner.line(sentence, t, self.brain.man)

    def aloud(self, sentence: str, first: bool) -> list[str]:
        """A sentence of the cards, a fixed one or one of the language model, in his language. A fact keeps its approved words; where they are English only, a few words of his come before the first."""
        if self.brain.tongue == "en":
            return [sentence]
        said = self._his(sentence)
        if self.can and not self.can((said,)):
            said = sentence
        opening = next((w for w in manner.before_a_fact(self.brain.tongue) if not self.can or self.can((w,))), "") if first and said == sentence else ""
        return [opening, said] if opening else [said]

    def as_written(self, answer: str) -> str:
        """An earlier answer without the words that only came before it: the cards find their own sentence in it again."""
        opening = next((w for t in language.LANGUAGES for w in manner.before_a_fact(t) if answer.startswith(w + " ")), "") if "languages" in self.parts else ""
        answer = answer[len(opening):].lstrip()
        return next((s for s, h in self._cards_in_his.items() if answer.startswith(h)), answer)

    @cached_property
    def _cards_in_his(self) -> dict[str, str]:
        from .brain import FIXED
        names = {p.company_title() or self.brain.profile.company for p in self.brain.packs}
        fixed = {line.format(company=n) for line in FIXED.values() for n in names} if self.brain.packs else set()
        both = {s: self._his(s) for s in fixed} | {c.say: self._his(c.say) for p in self.brain.packs for c in p.cards}
        return {s: h for s, h in both.items() if h != s}


def lines(parts) -> tuple[str, ...]:
    """Every sentence of these parts that holds no word of the visitor: what has to be recorded for a server without her voice."""
    parts = PARTS & frozenset(parts)
    tongues = ("en", "hi", "es") if "languages" in parts else ("en",)  # Hebrew stands in writing: nothing to record
    out = [s for t in tongues for s in manner.lines(t)] if "manner" in parts else [s for t in tongues for s in manner.SAY["say"]["tongue_ok"].get(t, ()) if "{" not in s] if parts else []
    return tuple(dict.fromkeys([*out, *(s for t in tongues if "manner" in parts for s in _FOR_ALL[t]), *(s for t in tongues if t != "en" for s in manner.before_a_fact(t))]))
