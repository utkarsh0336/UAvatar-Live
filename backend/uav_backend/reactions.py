"""How Jarvis and Nancy react to what was said: a nod, a smile, a serious look, at the right moment (docs/REACTIONS.md). Only with UAV_REACTIONS=1.

Fixed rules on the words (mood.py, patience.py), on the lines before them, and on the signs of the visitor's own browser if he said yes to them (seeing.py). Chance only chooses
between things that fit, from a seed, so a call can be played again. A reaction is the avatar's own manner. What the visitor feels is never said and never kept.
In doubt it is a small nod or nothing: a calm face is never wrong, a smile at bad news is.
"""
from __future__ import annotations

import math
import random
import re
import threading
from dataclasses import dataclass

import numpy as np

from .mood import _GLAD, _NOT_GLAD, _SERIOUS, mood
from .patience import _ASKS, _SMALL, OPEN, patience
from .safety import answer as safe_answer
from .speech import PLAIN, Style

# ---------- the message, in the same words as frontend/src/session/reactions.ts and the classroom
V = 1
REACTIONS = ("nod", "double_nod", "slow_lids", "brow_raise", "warm_smile", "soft_concern", "brief_surprise", "head_tilt", "still", "firm", "focused")  # focused: only from clauses.py
EMOTIONS = ("neutral", "glad", "serious", "surprised", "curious")
PHASES = ("listening", "thinking", "speaking")
SOURCES = ("words", "pause", "opt_in_sign", "lesson", "answer_text")
# least, most, and what it is when there is no number (None: then the message is of no use)
BOUNDS = {"intensity": (0, 1, .4), "confidence": (0, 1, .5), "attack_ms": (60, 1500, 200), "hold_ms": (0, 8000, 300), "release_ms": (80, 3000, 400), "expires_ms": (100, 5000, 1200),
          "offset_samples": (0, 2**31 - 1, None), "sample_rate": (8000, 48000, None)}
_ORDER = ("v", "session_id", "turn_id", "clause_id", "phase", "reaction", "emotion", "intensity", "attack_ms", "hold_ms", "release_ms", "clock", "offset_samples", "sample_rate", "expires_ms",
          "confidence", "source")


def _number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def clean(raw) -> dict | None:
    """One message in its right form. None: of no use, because nobody could tell when it is meant or for what."""
    if not isinstance(raw, dict) or raw.get("v") != V or isinstance(raw.get("v"), bool):
        return None
    out = {"v": V, "session_id": raw.get("session_id")}
    if not isinstance(out["session_id"], str) or not 0 < len(out["session_id"]) <= 64:
        return None
    for name in ("turn_id", "clause_id"):
        n = raw.get(name)
        if not _number(n) or n != int(n) or not 0 <= n < 2**31:
            return None
        out[name] = int(n)
    clock = raw.get("clock")
    if clock not in ("input", "output"):
        return None
    usual = "speaking" if clock == "output" else "listening"
    phase = raw.get("phase") if raw.get("phase") in PHASES else usual
    if (phase == "speaking") != (clock == "output"):
        return None
    for name, (least, most, without) in BOUNDS.items():
        n = raw.get(name)
        if not _number(n):
            if without is None:
                return None
            n = without
        n = min(most, max(least, n))
        out[name] = n if name in ("intensity", "confidence") else math.floor(n + .5)
    out |= {"phase": phase, "clock": clock, "reaction": raw.get("reaction") if raw.get("reaction") in REACTIONS else "still",
            "emotion": raw.get("emotion") if raw.get("emotion") in EMOTIONS else "neutral", "source": raw.get("source") if raw.get("source") in SOURCES else "words"}
    return {name: out[name] for name in _ORDER}


# ---------- what was said
@dataclass(frozen=True)
class Heard:
    kind: str  # a key of PLANS
    mood: str = "neutral"  # for the face, as in mood.py: neutral, glad, serious
    of: str = ""  # of something that was said again: what it was


_TROUBLE_WORD = (r"(?:problems?|pain|worr(?:y|ies)|issues?|complaints?|trouble|damage|accidents?|bleeding|infections?|hurry|harm|injur(?:y|ies)|sad|ill|sick|angry|upset|worried|afraid|broken|damaged|expired|"
                 r"hurt|injured|wrong|bad|serious|lost|dead|missing|leaking)")
_DENIED = re.compile(rf"\b(?:no|not|not an?|not any|never|never any|without(?: any| an?)?|zero|nobody (?:is|was|got)|no one (?:is|was|got)|none (?:is|are|was|were)|nothing (?:is|was|has)) (?:\w+ )?{_TROUBLE_WORD}\b(?: at all)?"
                     rf"|\b(?:isn't|wasn't|aren't|weren't) (?:\w+ )?{_TROUBLE_WORD}\b|\b(?:do not|don't|dont) worry\b")
_ONLY_IF = re.compile(r"\b(?:what if|if|in case|suppose|supposing|imagine|assuming)\b")
_WORTH = re.compile(rf"\b(?:{_TROUBLE_WORD}|breaks?|fails?|leaks?|dies|die|died|loses?|won|win|wins|would|falls?)\b")
_INSULT = re.compile(r"\byou(?:'re| are)? (?:(?:a|an|so|such|really|very|just|all|fucking|bloody|complete|total) )*(?:stupid|idiots?|dumb|morons?|fools?|ugly|pathetic|worthless|garbage|trash|rubbish|liars?|losers?|useless)\b|\bshut up\b|\b(?:fuck|screw) you\b|\bgo to hell\b|"
                     r"\bi hate you\b|^(?:(?:you|stupid|dumb|bloody) )*(?:idiot|moron|stupid)(?: (?:machine|robot|computer|avatar|bot))?$")
_PERSON = re.compile(r"\b(?:died|passed away|funeral|dead|dying|hospital|icu|coma|cancer|stroke|surgery|operation|ill|sick|unwell|injured|hurt|bleeding|fever|pain|accident|lost my|lost our|lost everything|sad|lonely|alone|depressed|scared|afraid|worried|heart ?broken|bad news|"
                     r"breathe|unconscious|swallowed|pricked|tired|exhausted)\b")
_NEWS = re.compile(r"\b(?:good|great|wonderful|best) news\b|\b(?:won|promoted|promotion|engaged|married|pregnant|birthday|congratulations?)\b|\bgot (?:the|a|my) (?:\w+ )?(?:job|order|prize|place|offer)\b|\bpassed (?:my|the|his|her|our)\b|\bbaby\b|"
                   r"\bi(?:'m| am)(?: (?:so|very|really|quite|just))* (?:happy|excited|thrilled|delighted|proud)\b|\b(?:we|i) (?:finally )?(?:did|made) it\b")
_HELLO = re.compile(r"^(?:(?:and|so|ok|okay|oh|well) )*(?:hello|hi|hey|hiya|namaste|good (?:morning|afternoon|evening))\b|\b(?:good ?bye|bye|see you|take care|have a (?:nice|good|great|lovely) (?:day|evening|weekend)|nice to (?:meet|see) you)\b")
_SURPRISE = re.compile(r"\b(?:did you know|do you know what|guess what|believe it or not|would you believe|you (?:won't|wont|will not|will never|would not|wouldn't) believe|it turns? out|it turned out|imagine that|out of nowhere|all of a sudden|surprisingly|unbelievable)\b")
_AGAINST = re.compile(r"\bi (?:do not|don't|dont) (?:agree|think so|believe (?:that|you|it|this))\b|\bi disagree\b|\b(?:that|this|it)(?:'s| is) (?:not (?:right|true|correct|so)|wrong|incorrect|false|nonsense)\b|\byou(?:'re| are) (?:wrong|mistaken|not right)\b|\bi (?:doubt|see) (?:it|that) differently\b|\bi doubt (?:it|that)\b")
_AGAIN = re.compile(r"\b(?:as|like) i (?:said|told you|mentioned)\b|\bi (?:already|just) (?:said|told you)\b|\b(?:once more|i repeat)\b")
_BITTER = re.compile(r"^(?:oh |well |just )?(?:great|perfect|wonderful|lovely|fantastic|brilliant|nice)\b")  # "Great, it is broken again."
_LITTLE = frozenset("a an the my your our his her its it is was are were am be been i you we they he she that this and or so but of to in on at for with as just very really last said told already like have has had did do does not".split())
STORY_WORDS = 16
NEWS = frozenset(("good_news", "bad_news", "trouble", "mixed", "surprise", "insult"))  # only once, and they break a rest
GRAVE = frozenset(("bad_news", "mixed", "trouble"))


def _words(text: str) -> str:
    return re.sub(r"\bnot (?:only|just)\b", "", " ".join(re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("’", "'")).split()))  # "not only broken" is broken


def _said(text: str) -> set[str]:
    return set(_words(text).split())


def _core(text: str) -> set[str]:
    return set(_words(text).replace("'", " ").split()) - _LITTLE


def _same(a: str, b: str) -> bool:
    one, two = _core(a), _core(b)
    return min(len(one), len(two)) >= 2 and len(one & two) >= .75 * min(len(one), len(two))


def read(text: str, before: tuple[str, ...] = ()) -> Heard:
    """One line of the visitor. `before`: his lines before it, the oldest first."""
    found = _read(text)
    if found.kind in NEWS and found.kind != "insult":
        for line in reversed(before[-6:]):
            was = _read(line)
            if was.kind in NEWS and (_same(line, text) or _AGAIN.search(_words(text)) and was.kind == found.kind):
                return Heard("repeated", "serious" if found.kind in GRAVE else "neutral", found.kind)
    return found


def _read(text: str) -> Heard:
    t = _words(text)
    if not t:
        return Heard("silence")
    asks = text.strip().endswith("?") or bool(_ASKS.search(_SMALL.sub("", t).strip()))
    denied = bool(_DENIED.search(t))
    rest = " ".join(_DENIED.sub(" ", t).split()) if denied else t
    maybe = _ONLY_IF.search(t)
    if maybe and (_WORTH.search(t[maybe.start():])):
        return Heard("hypothetical") if mood(t[:maybe.start()]) != "serious" else Heard("trouble", "serious")  # "the box is broken, what if it happens again?"
    if _INSULT.search(t):
        return Heard("insult", "serious")
    safe = safe_answer(text, True)
    feels = "serious" if safe and safe[0] in ("care", "urgent") else mood(rest) if rest else "neutral"
    if feels == "serious":
        glad = (_GLAD.search(" ".join(_NOT_GLAD.sub(" x ", t).split())) or _BITTER.search(t)) and _SERIOUS.search(rest)
        return Heard("mixed" if glad else "bad_news" if safe and safe[0] in ("care", "urgent") or _PERSON.search(rest) else "trouble", "serious")
    if _SURPRISE.search(t):
        return Heard("surprise", feels)
    if feels == "glad":
        return Heard("good_news" if _NEWS.search(rest) and not asks else "greeting" if _HELLO.search(rest) else "thanks", "glad")
    if _AGAINST.search(t):
        return Heard("disagreement")
    if denied and not asks:
        return Heard("denied")
    if patience(text) >= OPEN:
        return Heard("unfinished")
    return Heard("question" if asks else "story" if len(t.split()) >= STORY_WORDS else "statement")


# ---------- what fits: for each kind a few ways, with their weights. Two in one way come one after the other
PLANS: dict[str, tuple[tuple[tuple[str, ...], float], ...]] = {
    "good_news": ((("brow_raise", "warm_smile"), .5), (("warm_smile",), .25), (("warm_smile", "nod"), .25)),
    "thanks": ((("warm_smile",), .6), (("warm_smile", "nod"), .4)),
    "greeting": ((("warm_smile",), .6), (("warm_smile", "nod"), .4)),
    "bad_news": ((("soft_concern",), .5), (("soft_concern", "slow_lids"), .5)),
    "mixed": ((("soft_concern",), .5), (("soft_concern", "slow_lids"), .5)),
    "trouble": ((("soft_concern",), .5), (("soft_concern", "nod"), .5)),
    "denied": ((("nod",), .6), (("slow_lids",), .4)),
    "hypothetical": ((("head_tilt",), .4), (("nod",), .35), (("slow_lids",), .25)),
    "surprise": ((("brief_surprise",), .7), (("brow_raise",), .3)),
    "question": ((("head_tilt",), .35), (("nod",), .35), (("slow_lids",), .2), (("brow_raise",), .1)),
    "unfinished": ((("still",), .5), (("slow_lids",), .3), (("nod",), .2)),
    "story": ((("nod",), .35), (("brow_raise",), .25), (("slow_lids",), .2), (("double_nod",), .2)),
    "disagreement": ((("head_tilt",), .35), (("slow_lids",), .35), (("nod",), .3)),
    "insult": ((("firm",), 1.),),
    "silence": ((("still",), .6), (("slow_lids",), .4)),
    "repeated": ((("nod",), .5), (("slow_lids",), .5)),
    "statement": ((("nod",), .6), (("slow_lids",), .4)),
    "after_serious": ((("nod",), .5), (("slow_lids",), .5)),
}
MANNER = {"good_news": "glad", "thanks": "glad", "greeting": "glad", "bad_news": "serious", "mixed": "serious", "trouble": "serious", "surprise": "surprised", "insult": "serious", "question": "curious", "hypothetical": "curious"}
MUCH = {"good_news": .85, "thanks": .45, "greeting": .5, "bad_news": .85, "mixed": .75, "trouble": .6, "surprise": .6, "insult": .6, "story": .5, "question": .45}  # how much; else .4
TIMES = {"nod": (230, 50, 340), "double_nod": (210, 40, 320), "slow_lids": (130, 110, 300), "brow_raise": (200, 550, 450), "warm_smile": (400, 1900, 2500), "soft_concern": (550, 3600, 2300),
         "brief_surprise": (130, 420, 600), "head_tilt": (620, 1500, 1100), "still": (200, 1400, 500), "firm": (400, 2600, 1200)}  # ms: it comes, stays, goes
LARGE = frozenset(("nod", "double_nod", "head_tilt", "brief_surprise"))
AFTER_S = .3  # so long after his last word a listener reacts
NEXT_S = .22  # the second one of a plan begins so long after the first
REST_S = 1.6  # so long after the end of a small reaction nothing small follows
CALM_LINES = 2  # so many lines after bad news are calmer
SIGN_REST_S = 8.0
SAY_REST_S = 3.5  # between two reactions while he speaks himself

_REFUSES = re.compile(r"\bi (?:cannot|can't|can not|would rather not|do not|don't|must not|am not able to|may not) (?:\w+ )?(?:give|talk|say|promise|recommend|advise|decide|discuss|judge)\b|\bonly (?:the|our|your) (?:\w+ )?(?:team|staff|doctor)\b", re.I)
_ASKS_AGAIN = re.compile(r"\b(?:didn't|did not) (?:quite )?(?:catch|hear|understand)\b|\bsay (?:it|that) again\b", re.I)
_REGRET = re.compile(r"\bsorry\b|\bupsetting\b|\bhard for you\b|\bcondolences\b", re.I)
_JOY = re.compile(r"\bcongratulations\b|\bwonderful\b|\bwelcome\b|\bthank you\b|\bgoodbye\b|\bhappy to\b|\bglad\b|\bgood to (?:see|hear|meet)\b|!\W*$", re.I)
_CLAUSE = re.compile(r"[,;:]\s+|\s[-–—]\s")


def begins(sound: np.ndarray, rate: int = 24000) -> int:
    """The first sample of a sentence that is heard: before it lies the pause after the sentence before."""
    step = rate // 100
    if len(sound) < step:
        return 0
    loud = np.abs(sound[:len(sound) // step * step]).reshape(-1, step).max(1)
    return int(np.argmax(loud > .05 * loud.max())) * step if loud.max() > 0 else 0


def clauses(text: str, sound: np.ndarray, rate: int = 24000) -> list[tuple[str, int]]:
    """The parts of a sentence and where each begins in its sound: by the share of its letters, moved to the quietest place near it, where he takes a breath."""
    first = begins(sound, rate)
    out, at = [], 0
    cuts = [m.end() for m in _CLAUSE.finditer(text) if m.start() >= 12 and len(text) - m.end() >= 8]
    step, near = rate // 50, int(.35 * rate)
    for a, b in zip([0, *cuts], [*cuts, len(text)]):
        if a:
            guess = first + int((len(sound) - first) * a / len(text))
            low, high = max(at + step, guess - near), min(len(sound) - step, guess + near)
            if high - low < 2 * step:
                continue
            part = np.abs(sound[low:low + (high - low) // step * step]).reshape(-1, step).mean(1)
            still = int(part.argmin())
            while still + 1 < len(part) and part[still + 1] <= max(1.5 * part[still], .1 * part.max()):
                still += 1  # to the end of the breath
            at = low + (still + 1) * step
        else:
            at = first
        out.append((text[a:b].strip(" ,;:-–—"), at))
    return out


class Reactions:
    """Of one call. Times are seconds on the clock of the visitor's sound, so the same call with the same seed gives the same reactions."""

    def __init__(self, session_id: str, seed: int | str | None = None):
        self.session_id, self.random, self.lock = session_id[:64], random.Random(session_id if seed is None else seed), threading.Lock()
        self.seed, self.line = session_id if seed is None else seed, None  # line: with UAV_INTERACTION=listen, see listen()
        self.lines: list[str] = []  # what he said, the last few lines; only in memory, and never in a message
        self.now = Heard("silence")  # of the line that is being answered
        self.calm = 0  # so many lines are still calmer
        self.shown: list[tuple[str, ...]] = []
        self.free_at = self.large_until = self.sign_at = -1e9
        self.said_at, self.said_turn = -1e9, -1
        self.half: tuple | None = None  # a reaction of his own sentence that waits for the rest of its sound

    # ---------- he listens
    def listen(self, languages: tuple[str, ...] | None = None):
        """He answers each part of a sentence while the person still speaks (clauses.py), in all languages of a talk when none are named. From now on `hears` asks the same chooser, so nothing is shown twice."""
        from .clauses import LANGUAGES, Line
        self.line = Line(self.seed, languages or LANGUAGES, session_id=self.session_id)
        return self.line

    def hears(self, text: str, turn_id: int, at_sample: int, rate: int = 16000, *, goes_on: bool = False, thinking: bool = False) -> list[dict]:
        """He has said this much, and was last heard at `at_sample` of his sound. `goes_on`: it is the line of the last call with more words at its end, because he had only paused."""
        with self.lock:
            last = self.now
            goes_on = goes_on and bool(self.lines) and len(_said(self.lines[-1]) & _said(text)) >= .6 * len(_said(self.lines[-1]))  # if he was not understood then, there is no such line here
            if goes_on:
                self.lines.pop()
            calm = self.calm > 1 or goes_on and self.calm > 0
            found = read(text, tuple(self.lines))
            if text.strip():
                self.lines = [*self.lines[-7:], text]
            kind = found.kind
            if found.mood == "serious" and kind != "insult":
                self.calm = CALM_LINES + 1
            elif not goes_on:
                self.calm = max(0, self.calm - 1)
            if calm and kind in ("thanks", "greeting", "statement", "denied", "story", "surprise"):
                kind, found = "after_serious", Heard(kind, "neutral")
            self.now = found
            if self.line:
                return self._line(text, turn_id, at_sample, goes_on)
            if goes_on and (found.kind, found.of) == (last.kind, last.of) and kind in NEWS | {"thanks", "greeting", "repeated"}:
                return []  # the same words, which he has shown already
            return self._plan(kind, found, turn_id, at_sample, rate, "pause" if kind in ("silence", "unfinished") else "words", calm, thinking)

    def _line(self, text: str, turn_id: int, at_sample: int, goes_on: bool) -> list[dict]:
        line = self.line
        if line.settled and not goes_on:  # a line that nobody had begun
            line.begins(line.line + 1, turn_id, at_sample)
        line.turn_id = turn_id
        out = line.settles(text, at_sample)
        if self.now.mood != "serious" and any(c.kind in ("grave", "trouble", "feels") for c in line.parts):  # it knows words that mood.py does not, Hindi for example
            self.now, self.calm = Heard("trouble", "serious"), CALM_LINES + 1
        return out

    def _plan(self, kind: str, found: Heard, turn_id: int, at_sample: int, rate: int, source: str, calm: bool, thinking: bool) -> list[dict]:
        t = at_sample / rate + AFTER_S
        news = kind in NEWS
        if t < self.free_at and not news:
            return []
        ways = [(way, much) for way, much in PLANS[kind] if not (t < self.large_until and LARGE & set(way)) and not (calm and "brow_raise" in way)]
        fresh = [w for w in ways if w[0] not in self.shown[-1:] and not (w[0] == ("nod",) and self.shown[-2:].count(w[0]) > 1)] or [w for w in ways if w[0] == ("nod",) and self.shown[-2:].count(w[0]) < 2]
        if not fresh and news:
            fresh = ways  # bad news after bad news: the same face again is right
        if not fresh:
            return []
        way = self.random.choices([w for w, _ in fresh], [m for _, m in fresh])[0]
        much = MUCH.get(kind, .4) * (.5 if calm and found.mood != "serious" else 1)
        out, ends = [], t
        for i, reaction in enumerate(way):
            begin = t + self.random.uniform(0, .08) + i * NEXT_S
            one = self._message(turn_id, i, "thinking" if thinking else "listening", reaction, MANNER.get(kind, "serious" if found.mood == "serious" else "neutral"), much, begin, rate, "input",
                                2000 if news else 1200, .85 if news else .7, source)
            out.append(one)
            took = (one["attack_ms"] + one["hold_ms"] + one["release_ms"]) / 1000
            ends = max(ends, begin + (.6 if reaction in ("warm_smile", "soft_concern", "firm") else took))  # a smile may still be there while he nods
            if reaction in LARGE:
                self.large_until = begin + took
        self.shown = [*self.shown[-3:], way]
        self.free_at = ends + REST_S
        return out

    def _message(self, turn_id: int, clause_id: int, phase: str, reaction: str, emotion: str, much: float, at_s: float, rate: int, clock: str, expires_ms: int, sure: float, source: str) -> dict:
        attack, hold, release = (round(ms * self.random.uniform(.88, 1.12)) for ms in TIMES[reaction])
        return clean({"v": V, "session_id": self.session_id, "turn_id": turn_id, "clause_id": clause_id, "phase": phase, "reaction": reaction, "emotion": emotion,
                      "intensity": round(min(1, much * self.random.uniform(.9, 1.1)), 2), "attack_ms": attack, "hold_ms": hold, "release_ms": release, "clock": clock,
                      "offset_samples": round(at_s * rate), "sample_rate": rate, "expires_ms": expires_ms, "confidence": sure, "source": source})

    def sees(self, has, turn_id: int, at_sample: int, rate: int = 16000) -> list[dict]:
        """A smile or a nod of the visitor is answered, as people do it. `has`: Sight.has, so only after his yes. Never after serious words, and seldom."""
        with self.lock:
            t = at_sample / rate
            line = self.line
            if has("gone") or self.calm or self.now.mood == "serious" or t < max(self.free_at, self.sign_at + SIGN_REST_S) or line and (line.grave or line.bad or t < line.free_at):
                return []
            reaction = "warm_smile" if has("smile") else "nod" if has("nod") and t >= self.large_until else ""
            if not reaction:
                return []
            self.sign_at = t
            one = self._message(turn_id, 0, "listening", reaction, "glad" if reaction == "warm_smile" else "neutral", .35, t + .25, rate, "input", 1200, .5, "opt_in_sign")
            self.free_at = t + .25 + (one["attack_ms"] + one["hold_ms"] + one["release_ms"]) / 1000 + REST_S
            if line:
                line.free_at, line.shown = self.free_at, [*line.shown[-5:], (reaction, t + .25)]
            return [one]

    # ---------- he speaks
    def _says(self, sentence: str) -> tuple[str, str]:
        """The reaction that belongs to a sentence of his own, and his manner in it. "": none."""
        grave = self.now.mood == "serious" and self.now.kind != "insult" or self.calm > 0
        if _ASKS_AGAIN.search(sentence):
            return "head_tilt", "curious"
        if _REGRET.search(sentence):
            return "soft_concern", "serious"
        if _REFUSES.search(sentence):
            return "firm", "serious"
        if re.search(r"\?[\"')]*\s*$", sentence):
            return "head_tilt" if grave or self.random.random() < .35 else "brow_raise", "serious" if grave else "curious"
        if _JOY.search(sentence):
            return ("nod" if self.random.random() < .5 else "slow_lids", "serious") if grave else ("warm_smile", "glad") if self.now.kind != "insult" else ("", "neutral")
        return "", "serious" if grave else "neutral"

    def says(self, sentence: str, turn_id: int, clause_id: int, at_sample: int, sound: np.ndarray, rate: int = 24000, *, more: bool = False) -> list[dict]:
        """A sentence of his own, just before its sound is sent. `at_sample`: where this sound begins in the answer.
        `more`: this is only its first piece. What belongs to a later place in it comes from `says_rest`, when the whole sound is there to find that place."""
        with self.lock:
            if turn_id != self.said_turn:
                self.said_turn, self.said_at = turn_id, -1e9
            self.half = None
            reaction, emotion = self._says(sentence)
            part = 0
            if reaction in ("brow_raise", "head_tilt"):
                part = -1  # where he asks, not where he begins
            elif not reaction and len(sentence.split()) >= 9 and not re.search(r"\d", sentence) and self.random.random() < .6:
                reaction, part = self.random.choice(("nod", "nod", "slow_lids")), 1  # he underlines the second half
            if not reaction:
                return []
            self.half = (sentence, turn_id, clause_id, at_sample, reaction, emotion, part)
            return [] if more and part else self._place(sound, rate)

    def says_rest(self, turn_id: int, sound: np.ndarray, rate: int = 24000) -> list[dict]:
        """`sound`: the whole sentence, as it was sent."""
        with self.lock:
            return self._place(sound, rate) if self.half and self.half[1] == turn_id else []

    def _place(self, sound: np.ndarray, rate: int) -> list[dict]:
        (sentence, turn_id, clause_id, at_sample, reaction, emotion, part), self.half = self.half, None
        parts = clauses(sentence, sound, rate) if part else [(sentence, begins(sound, rate))]
        if part >= len(parts):
            return []  # it has no second half
        t = max(0.0, (at_sample + parts[part][1]) / rate - .08)
        if t < self.said_at + (SAY_REST_S if reaction not in ("soft_concern", "firm") else 0):
            return []
        one = self._message(turn_id, clause_id, "speaking", reaction, emotion, .5 if reaction in ("warm_smile", "soft_concern") else .35, t, rate, "output", 500, .7, "answer_text")
        self.said_at = t + (one["attack_ms"] + min(one["hold_ms"], 800)) / 1000
        return [one]

    def style(self, sentence: str) -> Style:
        """How the same voice says this sentence. Small steps only, and few of them, so that what is kept stays small."""
        with self.lock:
            state = self.random.getstate()  # the same question twice gives the same answer, and takes no luck away from `says`
            reaction, emotion = self._says(sentence)
            self.random.setstate(state)
        return STYLES.get("firm" if reaction == "firm" else emotion, PLAIN)


STYLES = {"serious": Style(.94, .12, -1.0), "firm": Style(.97, .05, 0.0), "glad": Style(1.03, 0.0, .5)}
