"""Small reactions of the teacher, from what was said and when (docs/REACTIONS.md: the same words and the same bar as in the calls of the public demo). Off by default.

    TRAINER_REACTIONS=1    the live talk sends them to a page that says it can read them (call.py), and the live face takes the look of an answer (faces.py)

Without the switch every message is as before (tests/test_reactions.py). The rules are plain: words and pauses in, one reaction out. Chance only makes two nods a little
different, and the same seed gives the same talk. In a class the reason is always the teaching: a student speaks, stops, asks for "slower" or "again", an answer that was
checked, the words of the lesson, a question, silence. Never how a student feels: words about that change nothing. An answer that is not checked gets no nod, no smile and no praise.

`Manner` keeps what a talk needs: a rest between two reactions, never the same one twice in a row, one movement of the body at a time, and quiet after something grave. What a
reaction looks like comes from the lists of this avatar (`look`): what he does not have becomes his calm look, never another feeling. While his hand is at the board only his
face moves, and only a little.
"""
from __future__ import annotations

import os
import random
import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field

from ..contract import Avatar, Cue, Lesson
from ..contract.models import Reaction
from . import interaction, rules, turns

ON = "TRAINER_REACTIONS"
REST, REST_SURE, REST_LARGE, REST_BODY, REST_PRAISE, SAME = 1.4, 0.2, 3.0, 6.0, 2.5, 9.0  # seconds from one reaction to the next: any, one whose words are clear (it may follow a nod at
# the end of his sentence), a large one, one of the body, praise with the body, the same one
SURE = 0.8
REST_DIP = (2.4, 4.2)  # while a student speaks on: not at every dip, and not as a clock
DIP, VOICED = 6, 1.2  # he reacts while a student still speaks in a short dip of the voice (pieces of 20 ms), after so many seconds of it
SLOW_EAR = 0.35  # seconds after the pause began: the ear has not written the words yet, so a small sign comes without them
STILL_THINKS = 2.5  # seconds after he began to look as if he thinks
LARGE = {"nod", "double_nod", "head_tilt", "brief_surprise"}
CHEERFUL = {"warm_smile", "brief_surprise"}  # never in a serious lesson, and never after something grave
PRAISE = {"nod", "double_nod", "warm_smile"}  # never for an answer that is not checked
SMALL = {"nod": "slow_lids", "double_nod": "slow_lids", "head_tilt": "slow_lids", "brief_surprise": "brow_raise", "firm": "still"}  # at the board: only the face
SMALL_MOST = 0.3
SHAPE = {  # milliseconds: comes, stays, goes; and how strong
    "nod": (180, 120, 320, 0.4), "double_nod": (180, 420, 360, 0.45), "slow_lids": (160, 120, 260, 0.3), "brow_raise": (160, 500, 360, 0.4), "warm_smile": (260, 1300, 700, 0.5),
    "soft_concern": (320, 1600, 700, 0.45), "brief_surprise": (140, 450, 420, 0.5), "head_tilt": (300, 900, 500, 0.35), "still": (200, 300, 400, 0.2), "firm": (280, 1100, 500, 0.4),
    "focused": (300, 2200, 1100, 0.45)}
# What comes nearest to it in expressions.json; the first one that this avatar has. None of them: his calm look
LOOKS = {"nod": ("go_on", "yes"), "double_nod": ("yes", "go_on"), "slow_lids": ("neutral",), "brow_raise": ("waiting",), "warm_smile": ("smile",), "soft_concern": ("serious",),
         "brief_surprise": ("surprise", "waiting"), "head_tilt": ("listening",), "still": (), "firm": ("serious",),
         "focused": ("listening",)}  # attentive, for a difficulty with the matter; "serious" is a caring look and would say too much
BODY = {"nod": ("listen_3", "listen_8"), "double_nod": ("listen_4",)}  # "I am following you"; a tilt takes one of the neutral movements of listening

GRAVE = re.compile(r"\b(died|dies|dead|death|deaths|dying|killed|murdered|funeral|hospital|ill|sick|hurt|injured|wounded|victims?|war|wars|starved|lost (my|his|her|their|our) "
                   r"(job|jobs|home|homes|house|father|mother|parents|life|lives)|broken|damaged|late again|(is|are|was|does|do|did) ?n[o']t work(ing)?|nobody called)\b", re.I)
DENIED = re.compile(r"(\b(no|not|never|nobody|none|without|nothing)|n't)(\s+(?!(and|but|because)\b)[\w']+){0,2}\s*$", re.I)
IF = re.compile(r"\b(if|suppose|imagine|in case)\b", re.I)
SURPRISE = re.compile(r"\b(did you know|guess what|(won't|will not|wouldn't) believe|believe it or not|surprising(ly)?|amazing(ly)?|incredible|nobody expected)\b", re.I)
INSULT = re.compile(r"\byou(?: are|'re)?(?: \w+){0,2} (stupid|dumb|idiots?|moron|useless)\b|\bshut up\b", re.I)
THANKS = re.compile(r"\b(thank you|thanks)\b|\byou(?: are|'re)(?: very| so| really)? (helpful|kind)\b", re.I)
SORRY = re.compile(r"\b(i am|i'm) (very |so )?sorry (to hear|for|about)\b", re.I)
WARM = re.compile(r"\b(congratulations|wonderful|well done|you are welcome|gladly|nice to meet you|good to (see|have)|goodbye|bye|hello|hi|thank you)\b", re.I)
REFUSES = re.compile(r"\b(i cannot|i can't|i would rather not|i will stay with)\b", re.I)
NOT_KNOWN = re.compile(r"\b(i do not know|do not tell me|no good words)\b", re.I)


def on() -> bool:
    return os.environ.get(ON, "") == "1" or "listen" in interaction.parts()  # who listens with his face reacts with it too


@dataclass(frozen=True)
class Want:
    """What fits here, the best first. Empty: nothing, he simply goes on."""

    some: tuple[tuple[str, str], ...] = ()  # reaction, emotion
    source: str = "words"
    sure: float = 0.8
    at: str = ""
    """The word of his sentence at which it comes; "": at its beginning; "end": at its last word."""


NOTHING = Want()
QUIETLY = (("slow_lids", "serious"),)


def grave(text: str) -> bool:
    """Something that nobody smiles at, really said: not "nobody was hurt" and not "what if it breaks?"."""
    return not IF.search(text) and any(not DENIED.search(text[:m.start()]) for m in GRAVE.finditer(text))


def to_student(text: str, before: Sequence[str] = (), answering: bool = False, after_grave: bool = False) -> Want:
    """What fits to these words of a student. `before`: his lines before this one. `answering`: he answers a question, and nobody has checked that yet."""
    kind, key = turns.kind(text), turns.key(text)
    if kind == "nothing":
        return Want((("slow_lids", "neutral"),), "pause", 0.5)
    if INSULT.search(text):
        return Want((("still", "neutral"),))  # never scolding, and no sign of agreement
    if grave(text):
        return Want(QUIETLY)
    if turns.needed(text) >= turns.LONG:  # it stops in the air: he waits
        return Want((("slow_lids", "neutral"),) if answering else (("nod", "neutral"), ("slow_lids", "neutral")), "pause", 0.6)
    if after_grave:
        return Want(QUIETLY, sure=0.6)
    if key in map(turns.key, before) or re.match(r"(as|like) i (said|told)", text, re.I):
        return Want((("slow_lids", "neutral"),) if answering else (("nod", "neutral"), ("slow_lids", "neutral")))
    if kind in ("thanks", "hello", "bye") or THANKS.search(text) or kind == "name" and _a_name(text):
        return Want((("warm_smile", "glad"), ("nod", "glad")), sure=0.9)
    if kind == "yes" and not answering:
        return Want((("double_nod", "neutral"), ("nod", "neutral"), ("slow_lids", "neutral")))  # "okay", "that makes sense"
    if kind in ("slower", "again", "not_clear"):
        return Want((("nod", "neutral"), ("slow_lids", "neutral")), sure=0.9)  # "yes, I will": it is no answer of a student
    if SURPRISE.search(text):
        return Want((("brow_raise", "surprised"),))
    if kind in ("question", "word") and (IF.search(text) or text.rstrip().endswith("?") or turns.words(text)[0] in turns.QUESTION_WORDS or turns.question_in(text)):
        return Want((("head_tilt", "curious"), ("slow_lids", "neutral")) if answering else (("head_tilt", "curious"), ("nod", "neutral"), ("slow_lids", "neutral")))
    if answering:
        return Want((("head_tilt", "curious"), ("slow_lids", "neutral")))
    return Want((("nod", "neutral"), ("slow_lids", "neutral")), sure=0.6)


def _a_name(text: str) -> bool:
    """"My name is Dana.", and not "I am calling from Oslo." or "I am tired."."""
    m = turns.NAME.search(text)
    return bool(m) and (m[1].lower() in turns.KNOWN or "name" in turns.words(text))


def to_line(text: str, first: bool = True, checked: bool | None = None, unchecked: bool = False, after_grave: bool = False) -> Want:
    """What fits to a sentence of his own. `checked`: the student's answer was right or wrong, said with the first sentence. `unchecked`: he answers to an answer that nobody has checked."""
    said = lambda *some, sure=0.8, at="": Want(some, "answer_text", sure, at)  # noqa: E731
    if SORRY.search(text) or grave(text):
        return said(("soft_concern", "serious"), ("slow_lids", "serious"))
    if after_grave:
        return said(*QUIETLY, sure=0.6)
    if first and checked is not None:
        return said(("warm_smile", "glad"), ("nod", "glad"), sure=1.0) if checked else said(("head_tilt", "neutral"), ("slow_lids", "neutral"), sure=1.0)
    if text.rstrip().endswith("?"):
        return said(("brow_raise", "curious"), ("head_tilt", "curious"), at="end")
    if REFUSES.search(text):
        return said(("still", "neutral"))
    if NOT_KNOWN.search(text):
        return said(("head_tilt", "neutral"), ("slow_lids", "neutral"))
    if (m := SURPRISE.search(text)) and not DENIED.search(text[:m.start()]):
        return said(("brief_surprise", "surprised"), ("brow_raise", "surprised"), at=turns.words(m[0])[0])
    if WARM.search(text) and not unchecked:
        return said(("warm_smile", "glad"), ("nod", "glad"))
    if turns.IMPORTANT.search(text):
        return said(("firm", "neutral"), ("slow_lids", "neutral"))
    if turns.RESULT.search(text) and not unchecked:
        return said(("nod", "neutral"), sure=0.7, at="end")
    return NOTHING


def voice(kind: str = "", checked: bool | None = None, mood: str = "cheerful") -> str:
    """The manner of his voice that belongs to the same moment (sentences.MANNERS): clear after "slower", "again", "I do not understand" and after a wrong answer, warm after a right one."""
    if kind in ("slower", "again", "not_clear") or checked is False:
        return "clear"
    return "warm" if checked and mood != "serious" else ""


# --- what this avatar has for it ---
@dataclass(frozen=True)
class Has:
    """The expressions and movements of this avatar that are finished."""

    expressions: frozenset[str]
    movements: frozenset[str]

    @classmethod
    def of(cls, a: Avatar) -> Has:
        done = lambda results: frozenset(r.id for r in results if r.state == "done" and r.file and r.word != "again")  # noqa: E731
        return cls(done(a.expressions), done(a.movements))


def look(reaction: str, mood: str, has: Has | None = None, phase: str = "speaking", checked: bool | None = None) -> str:
    """The expression for it. In a serious lesson nothing cheerful; what he does not have becomes his calm look."""
    calm = "serious" if mood == "serious" else "listening" if phase == "listening" else "neutral"
    ids = LOOKS[reaction]
    if mood == "serious":  # there "serious" nods very slightly; "go on" smiles
        ids = ("serious",) if reaction in ("nod", "double_nod", "slow_lids") else ids
    elif reaction == "warm_smile" and checked:
        ids = ("big_smile", *ids)
    elif reaction == "head_tilt" and checked is False:
        ids = ("check_that", *ids)
    elif reaction == "slow_lids" and phase == "listening":
        ids = ("listening",)
    off = rules.off_in(mood)
    return next((i for i in ids if i not in off and (has is None or i in has.expressions)), calm)


@dataclass
class Manner:
    """One talk with one student. Every second is one of the talk's clock; `samples`: of the student's sound since the talk was opened."""

    session: str
    mood: str = "cheerful"
    seed: int = 0
    has: Has | None = None
    turn: int = 0
    clause: int = 0
    last: str = ""
    last_at: float = -99.0
    large_at: float = -99.0
    body_at: float = -99.0
    next_dip: float = 0.0  # seconds of rest before the next sign into a speaking student
    heard: str = ""  # the student's words of this turn
    before: list[str] = field(default_factory=list)
    after_grave: int = 0  # so many turns of the student he stays quiet: no smile for "thank you" two seconds after a death
    sombre: bool = False  # he has said something grave in this answer
    answer: str = ""  # the answer that the clock of his sound belongs to

    def __post_init__(self) -> None:
        self.rng = random.Random(f"{self.session} {self.seed}")  # its own: the other choices of the talk stay what they are

    # --- what happens ---
    def begins(self, at: float) -> None:
        """A student begins: a new turn. What still waits of the one before is over (the page drops it)."""
        if self.heard:
            self.after_grave = 2 if grave(self.heard) else max(0, self.after_grave - 1)
            self.before = [*self.before[-5:], self.heard]
        self.turn, self.clause, self.heard, self.answer, self.sombre = self.turn + 1, 0, "", "", False
        self.body_at = at  # he turns to the student now (rules.react): no second movement over it

    def dip(self, at: float, samples: int, pose: str, answering: bool) -> Reaction | None:
        """The student speaks on; a short dip of the voice. Nobody knows the words yet."""
        if at - self.last_at < self.next_dip:
            return None
        self.next_dip = self.rng.uniform(*REST_DIP)
        some = (("nod", "neutral"), ("slow_lids", "neutral")) if not answering and not self.after_grave and self.rng.random() < 0.6 else (("slow_lids", "neutral"),)
        return self._take(Want(some, "pause", 0.4), "listening", at, samples, turns.RATE, pose, unchecked=answering)

    def pause(self, at: float, samples: int, pose: str) -> Reaction | None:
        """A pause, and the ear still works, or nothing was said for long."""
        return self._take(Want((("slow_lids", "neutral"),), "pause", 0.5), "listening", at, samples, turns.RATE, pose)

    def hears(self, text: str, at: float, samples: int, pose: str, answering: bool = False) -> Reaction | None:
        """The words of the student up to this pause."""
        self.heard = text or self.heard
        want = to_student(text, self.before, answering, self.after_grave > 0)
        return self._take(want, "listening", at, samples, turns.RATE, pose, unchecked=answering and "glad" not in {e for _, e in want.some} and turns.kind(text) not in ("slower", "again", "not_clear"))

    def listens(self, m: dict, at: float, pose: str, unchecked: bool = False) -> Reaction | None:
        """What clauses.py has chosen while the student still speaks, as this avatar can show it. The rules of a teacher stand above it: no praise for an answer that nobody has checked, nothing
        cheerful in a serious lesson, at the board only the face. When and how often is decided there already."""
        reaction, writes, serious = m["reaction"], pose.startswith("write") or pose == "turned", self.mood == "serious"
        if reaction in PRAISE and unchecked:
            reaction = "slow_lids"
        reaction = SMALL.get(reaction, reaction) if writes else reaction
        if reaction in CHEERFUL and (serious or self.after_grave):
            return None
        self.last, self.last_at = reaction, at
        if reaction in LARGE:
            self.large_at = at
        return Reaction(**m | {"reaction": reaction, "emotion": "serious" if serious and m["emotion"] in ("glad", "surprised") else m["emotion"],
                               "intensity": min(m["intensity"], SMALL_MOST) if writes else m["intensity"], "expression": look(reaction, self.mood, self.has, "listening"),
                               "movement": "" if writes else self._body(reaction, "listening", at, pose, None)})

    def thinks(self, at: float, samples: int, pose: str) -> Reaction | None:
        return self._take(Want((("slow_lids", "neutral"),), "pause", 0.4), "thinking", at, samples, turns.RATE, pose)

    def says(self, text: str, answer: str, start: float, at: float, pose: str, words: Iterable[tuple[str, float, float]] = (), rate: int = turns.RATE, checked: bool | None = None,
             unchecked: bool = False) -> Reaction | None:
        """A sentence of his own goes to the page. `start`: the second of this answer's sound at which it begins; `at`: when that is heard."""
        if answer != self.answer:  # a word of his own after his answer ("Take your time."): its sound has a clock of its own
            self.turn += bool(self.answer)
            self.answer, self.clause, first = answer, 0, True
        else:
            first = False
        quiet = self.sombre or self.after_grave > 0 or grave(self.heard)
        want = to_line(text, first, checked, unchecked, quiet)
        self.sombre = self.sombre or grave(text)
        if not want.some and self.rng.random() < 0.35:
            want = Want((("slow_lids", "neutral"),), "answer_text", 0.3)
        where, words = 0.0, list(words)
        if want.at == "end" and words:
            where = words[-1][1]
        elif want.at:
            where = next((w[1] for w in words if turns.words(w[0]) == [want.at]), 0.0)
        made = self._take(want, "speaking", at + where, round((start + where) * rate), rate, pose, checked=checked if first else None, unchecked=unchecked)
        self.clause += made is None  # every sentence has its number, also one without a reaction
        return made

    # --- one of them, or none ---
    def _take(self, want: Want, phase: str, at: float, samples: int, rate: int, pose: str, checked: bool | None = None, unchecked: bool = False) -> Reaction | None:
        if at - self.last_at < (REST_SURE if want.sure >= SURE else REST):
            return None
        writes, serious = pose.startswith("write") or pose == "turned", self.mood == "serious"
        for reaction, emotion in want.some:
            reaction = SMALL.get(reaction, reaction) if writes else reaction
            if reaction in CHEERFUL and (serious or self.after_grave or self.sombre) or reaction in PRAISE and unchecked:
                continue
            if reaction == self.last and at - self.last_at < SAME or reaction in LARGE and at - self.large_at < REST_LARGE:
                continue
            comes, stays, goes, strong = SHAPE[reaction]
            by = self.rng.uniform(0.88, 1.12)
            strong = min(strong * by, SMALL_MOST if writes else 1.0)
            movement = "" if writes else self._body(reaction, phase, at, pose, checked)
            self.last, self.last_at = reaction, at
            if reaction in LARGE:
                self.large_at = at
            clause, self.clause = self.clause, self.clause + 1
            return Reaction(type="reaction", session_id=self.session, turn_id=self.turn, clause_id=clause, phase=phase, reaction=reaction, emotion="serious" if serious and emotion in ("glad", "surprised")
                            else emotion, intensity=round(strong, 2), attack_ms=round(comes * by), hold_ms=round(stays * by), release_ms=round(goes * by), clock="output" if phase == "speaking" else "input",
                            offset_samples=max(0, samples), sample_rate=rate, expires_ms=800 if phase == "speaking" else 1200, confidence=want.sure, source=want.source,
                            answer=self.answer if phase == "speaking" else "", expression=look(reaction, self.mood, self.has, phase, checked), movement=movement)
        return None

    def _body(self, reaction: str, phase: str, at: float, pose: str, checked: bool | None) -> str:
        """A movement from the present pose that says the same, "" when there is none or he has just moved."""
        ways = rules.moves()
        if checked and reaction == "warm_smile":
            ids: Collection[str] = ("praise_1", "praise_2")
        elif phase == "listening":
            ids = rules.neutral(pose, "listen") if reaction == "head_tilt" else BODY.get(reaction, ())
        else:
            return ""
        ids = [i for i in ids if ways[i].start == pose == ways[i].end and (self.has is None or i in self.has.movements) and i not in rules.off_in(self.mood)]
        if not ids or at - self.body_at < (REST_PRAISE if checked else REST_BODY):
            return ""
        self.body_at = at
        return self.rng.choice(ids)


# --- in a prepared lesson ---
REST_LESSON = 12.0  # seconds between two looks that the lesson did not ask for


def of_words(text: str, mood: str = "cheerful", sombre: bool = False) -> str:
    """The expression that the words of a prepared sentence ask for, "" for his calm look. `sombre`: something grave was said before it. The school may ask it too: no numpy, no voice, no list of an avatar."""
    want = to_line(text, first=False, unchecked=True) if text else NOTHING  # `unchecked`: no smile because of a word like "well done" in the middle of a lesson
    reaction = next((r for r, _ in want.some if r not in ("slow_lids", "still") and not (r in CHEERFUL and (sombre or mood == "serious"))), "")
    id = look(reaction, mood) if reaction else ""
    return "" if id == ("serious" if mood == "serious" else "neutral") else id


def in_lesson(lesson: Lesson, cues: list[Cue]) -> list[Cue]:
    """Looks that the words of the lesson ask for, beside those of rules.py: a question, something surprising, something grave, something to remember. Not while he writes, never over a
    look that is there, and always the same for the same lesson. No movement: the body keeps its plan."""
    looks = [(c.at, c.at + c.seconds) for c in cues if c.what == "expression" and c.why != "mood.serious"]
    writes = [(c.at, c.at + c.seconds) for c in cues if c.what == "write"]
    steps, out, last, sombre = {s.id: s for s in lesson.steps}, [], -99.0, False
    for c in sorted((c for c in cues if c.what == "say"), key=lambda c: c.at):
        text = steps[c.step].say if c.step in steps else ""
        sombre = sombre or grave(text)
        id = of_words(text, lesson.mood, sombre)
        seconds = min(c.seconds, rules.MOST)
        free = not any(a < c.at + seconds and c.at < b for a, b in (*looks, *writes))
        if id and free and c.at - last >= REST_LESSON:
            last = c.at
            out.append(Cue(at=c.at, seconds=round(seconds, 3), step=c.step, what="expression", id=id, why="the words of the lesson"))
    return out
