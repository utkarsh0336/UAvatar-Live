"""His talk with one person, as on a video call (ORDERS.md part 4, HIS TALK; docs/school/modules/M20.md, task 20.1).

The microphone of the page sends its sound all the time while the call is open; `Call.piece` gets every 20 ms. Then:
- He hears by himself that somebody begins and has finished (turns.py). A pause for thinking is no end: what was said so far tells how long he waits.
- He never speaks into a sentence: he answers only after the end of a turn. Interrupted, he is silent at once (the page fades him out by itself within
  0.25 s, the service stops sending), looks and listens, and afterwards takes up his thought again or lets it go. After a short "okay" into his sentence
  he goes on with the next whole thought, or begins the sentence again when little of it was heard; never in the middle of a phrase. A thought that was
  interrupted by a question, and that question's answer by an "okay", is not lost: he comes back to it.
- At once a small sign that he heard, never the same twice in a row. The answer is begun while the student's pause still goes on, and its first word is
  sent while the rest is still being made. Not there in time (WHEN): a short beginning that was made before the talk ("Hm, let me see."), a second one of another
  kind, then a sentence of the lesson or "Let me come back to that.", and he does come back to it. Never silence, and never a sum that was not checked.
- He never says a thing twice in the same way: a sentence that comes again is a new reading; "slower" is the sentence that was too fast, really slower, with
  small pauses inside; "I do not understand" gets simpler words where the knowledge has some. "What does that mean, the scale?" gets the word explained, not the sentence again.
- A name and a goodbye that the ear wrote a little wrongly are understood from their place in the talk.
- Short sentences with pauses and breath; numbers as people say them (the voice gets spoken.py); he remembers the name and what was asked, asks back
  when he did not understand, says honestly when he does not know, greets, says goodbye and finds the way back to the lesson.
- The knowledge comes through the one door (knowledge.py), with the avatar: only from the sets attached to him; without one he has no lessons yet.

The same class serves the live socket (talk.py) and the thirty invented students (students.py). It does not know which voice, ear and mind stand behind
`Hands`: his own voice, the ear and the language model on the rented GPU, or the practice ones of this PC.
"""
from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np
from pydantic import BaseModel

from ..contract.models import React, Reaction, Sound, Status
from . import danger, frame, language, mixed, reactions, rules, stopping, turns
from . import manner as ways  # `manner` is the word for his small reactions in here
from .interaction import Loud
from .knowledge import Reply
from .listening import Listening
from .sound import open_wav, rate_of, soft_ends, spaced, trimmed, wav
from .speech import Spoken, slower
from .turns import FRAME, RATE, Line

WEAK, WEAK_WAIT, WEAK_MOST = 0.7, 1.9, 2.0  # below the first the ear's words do not decide that a sentence has ended: so many seconds of silence do, for a student who thinks aloud a little more
FREE = 0.93  # seconds of silence of which nothing of his is heard: a pause for thinking is often that long (part "pause")
A_CHILD = {"trust", "friend", "energy", "word", "start", "middle"}  # answers of manner.py that are only for a pupil
EXERCISE = re.compile(r"\b(exercise|homework|question|sum|task|line|sentence|test|exam|sawaal|sawal)\b", re.I)
AFTER_HIS_QUESTION = 1.5  # and so long a student may think in the middle of an answer to him
UNSURE, ASK_BACK = 0.2, 0.35  # how sure the ear is: below the first he asks again, below the second he asks if he understood right
HARD_END = 3.0  # seconds of silence: the turn is over in any case
THINKS = 1.0  # seconds without an answer: he looks as if he thinks
NUDGE = 6.0  # seconds of silence after his question to the student
AHEAD = 0.25  # seconds: a sentence is sent so long before it is to be heard
# WHEN: how long nobody hears him while something is still being made, all limits in one place (tests/test_call.py, TheSlowAnswer: a knowledge that needs 15 s).
# Seconds after the student's last word. Not sooner: a "Good question." before every answer would sound made
BEGIN_BY, BEGIN_AFTER = 1.4, 0.15  # the answer is not there: a short beginning that is ready; at least so long after the end of the turn
SECOND_BY = 2.5  # still not: a second beginning, of another kind
TRUE_BY = 4.5  # still not: something true that is there already, the lesson's own sentence; else "Let me come back to that.", and the turn is the student's again
BREATH = 0.25  # between two of these
OTHER_BY = 1.5  # after "Sure, I will go slower.": simpler words are not there, so he says the same words, slower
MOST_ASKED = 10  # questions at the knowledge at the same time, of one talk
SOUND_BY = 1.5  # between two of his sentences: his voice is not ready with the next one, so a short beginning fills the time
LATEST = 40.0  # an answer that he owes and that is not there by then: he says honestly that he will ask the teacher
SLOWER, AGAIN, PATIENT = 1.2, 1.05, 1.06  # so many times as long: after "slower" (17 % fewer syllables a second, without the pauses), said again, and everything else after somebody asked for it slower
INSIDE = (0.16, 0.28)  # seconds of each small pause inside a sentence after "slower"
HUM, HUMS = 0.3, 2  # before how many of his explanations a "Hm." is heard, and at most so often in a talk, never in two turns one after the other


class CallNews(BaseModel):
    """What the page needs to know about the call, beside the messages of the contract."""

    type: Literal["call"] = "call"
    now: Literal["open", "listening", "heard", "thinking", "speaking", "waiting", "ended"]
    """"heard": the student made a pause and he has shown without a sound that he heard; the student may go on."""
    hush: bool = False
    """The student began while he spoke: everything that is still to be heard of him is dropped."""
    heard: str = ""
    lesson: Literal["", "here", "again", "next"] = ""
    """The lesson goes on: where it stopped, at the beginning of its sentence, or with the next sentence."""
    practice: str = ""
    """What stands in for his voice, his ear or his knowledge on this device, in English for the log."""
    pong: bool = False
    """The answer to a "ping" of the page: the service is there. `now` means nothing then."""
    voice: str = ""
    """For the label in the language of the page: "own" (his own voice), "kokoro" or "windows" (stand-ins), "none"."""
    door: str = ""
    """Where his answers come from: "school" (the knowledge base of the school), "stand-in" (knows only the sample lesson), "local" (this PC)."""


@dataclass
class Hands:
    """What he hears, thinks and says with. All three are slow and are called beside the call, never inside it."""

    hear: Callable[[bytes], tuple[str | None, float]]
    """Text and how sure, 0 to 1. None: this device cannot hear."""
    think: Callable[..., Reply]
    """The question and what was said in the call so far; as a third value the sentences that were not clear: then in other, simpler words."""
    speak: Callable[..., Spoken]
    """A sentence, its tone, the how-manieth reading of it in this talk (0: the first), and the pace (1.18: so many times as long)."""
    lessons: Callable[[], bool | None] = lambda: True
    """Has the knowledge admin attached a set to him? None: not known."""
    practice: str = ""
    voice: str = ""
    door: str = ""
    lesson_says: Callable[[], list[str]] = lambda: []
    """What the lesson has said so far, step by step: true and checked by a person."""
    ready: Callable[[str, str], bool] = lambda text, tone: False
    """Was this sentence made before, so that it sounds at once?"""
    readings: Callable[[str, str], int] = lambda text, tone: 1
    """How many readings of it are there: a talk begins with one of them, chosen by chance."""
    guess: Callable[[bytes], str | None] | None = None
    """What was said so far, while the student still speaks: only for his face (listening.py). None: there is no such ear."""
    warm: Callable[[], object] = lambda: None
    """Loads everything before the first "Hello"."""
    reads: Callable[[str], None] = lambda text: None
    """A typed line: the ears learn from it which language is spoken."""
    heard_in: Callable[[], str] = lambda: ""
    """In which language the ears took the last line. "": they do not know."""


@dataclass
class Said:
    who: str  # "student" or "teacher"
    text: str
    at: float


@dataclass
class Owed:
    """A question that he will come back to: its answer is still being made."""

    text: str
    question: str
    word: str
    first: asyncio.Future  # the answer and the sound of its first sentence
    since: float
    turns: int

    @property
    def key(self) -> str:
        return turns.key(self.question)


@dataclass
class Record:
    """What happened, with the second of the call: for the measures, the tests and the recordings. Never a sound, never a name in a log."""

    events: list[tuple[float, str, dict]] = field(default_factory=list)

    def __call__(self, second: float, what: str, /, **data) -> None:
        self.events.append((round(second, 3), what, data))


class Call:
    def __init__(self, hands: Hands, send: Callable[[BaseModel, bytes], Awaitable[None]], *, teacher: str = "Eitan", mood: str = "cheerful",
                 in_lesson: bool = False, seed: int | None = None, pose: Callable[[], str] = lambda: "ready",
                 pass_on: Callable[[str, str], None] = lambda question, why: None, clock: Callable[[], float] = time.monotonic, manner: reactions.Manner | None = None,
                 parts: Collection[str] = (), grown: bool = False, home: str = "en") -> None:
        """`manner`: his small reactions (reactions.py), for a page that can read them. None: everything on the line is as it was before they existed.
        `parts`: what of interaction.py is agreed for this talk. Empty: as before, byte for byte. `grown`: the students are adults (interaction.grown).
        `home`: the language of the lesson. In it are the facts, and in it he speaks until a student clearly speaks another one."""
        self.hands, self.send, self.teacher, self.mood, self.in_lesson = hands, send, teacher, mood, in_lesson
        self.pose, self.pass_on, self.clock = pose, pass_on, clock
        self.rng = random.Random(seed)
        self.choose = turns.Choice(self.rng, {})
        self.pick = self.rng.choice  # one of several wordings of manner.py
        self.signs = turns.Signs(self.rng)
        self.listener = turns.Listener()
        self.state = "quiet"
        self.start = clock()
        self.record = Record()
        self.history: list[Said] = []
        self.name = ""
        self.known: dict[str, list[str]] = {}  # questions asked before, and his answer
        self.habit = 0.0
        self.turns = 0
        self.speaking: asyncio.Task | None = None
        self.deciding: asyncio.Task | None = None
        self.working: asyncio.Task | None = None
        self.nudging: asyncio.Task | None = None
        self.thought: list[Line] = []  # what he still wanted to say when he was interrupted
        self.later: list[Line] = []  # a thought from before, which he will take up after what he says now
        self.hums, self.hummed = 0, -9  # how often he said "Hm." before an explanation, and in which turn
        self.takes: dict[str, list[int]] = {}  # which readings of a sentence are there, in the order of this talk
        self.nod_after = 0.0  # so many seconds of the student's voice, then a sign while he still speaks (0: not in this turn)
        self.saying: list[tuple[Line, float, float, tuple]] = []  # the lines of what he says now that were sent: line, when it is heard, how long, its words
        self.planned: list[Line] = []  # all lines of what he says now, also those not sent yet
        self.last: list[str] = []  # his last answer, for "say it again"
        self.lesson_waits = False  # the lesson was running when the student began
        self.confirm = ""  # "Do you mean ...?" was asked about this
        self.asked_student = False
        self.nudges = 0
        self.last_question = ""  # what it answered
        self.earlier: tuple[str, list[str]] = "", []  # the question and the answer before that one: the thought that he goes back to
        self.told_again = 0  # how often the last answer was said again
        self.pace = 1.0  # a little slower for the rest of the talk after "slower"
        self.keeps = False  # what he says now is a thought that he may take up again; a greeting is none
        self.cut: tuple[Line, bool] | None = None  # the sentence in which he was interrupted, and whether most of it was heard
        self.last_kind = ""  # of the student's last turn: after "stop", "thanks" and "okay" a talk may end
        self.name_heard = ""  # he asked "Ben, is that right?"
        self.readings: dict[str, int] = {}  # how often each sentence was heard: the next time it is another reading
        self.lengths: dict[str, float] = {}  # seconds of its first reading
        self.rates: list[float] = []  # syllables a second, as he usually speaks
        self.prints: set[tuple[str, int]] = set()  # the sounds that were heard: never one of them again
        self.making: dict[tuple, asyncio.Future] = {}  # sentences whose sound is being made
        self.thinking: dict[tuple, asyncio.Future] = {}  # answers that are being looked for
        self.picked: dict[tuple, str] = {}  # a greeting that was chosen ahead, so that its voice is there in time
        self.ended = False
        self.voice_end = 0.0  # when the voice of the last turn ended
        self.first = {"sign": [], "sound": [], "answer": []}  # seconds after the voice of the student ended, for the measures
        self.signed = False  # the silent sign of this turn was given
        self.waiting_for = set()  # what of the turn has not been measured yet
        self.current = self.carry = ""  # the words of the turn that he works on; those of a turn that the student went on with
        self.spoke = False  # more than the small sign has been said to this turn
        self.asked_name = False
        self.name_asked = 0  # how often he asked again for the name: once at most
        self.unanswered = ""  # the question that he works on: he has begun to speak, but its answer was not told yet
        self.owed: Owed | None = None  # "Let me come back to that."
        self.lesson_runs = False  # the lesson goes on: he says nothing into it
        self.manner = manner
        self.samples = 0  # of the microphone since the talk was opened: the clock of what he shows while he listens
        self.sounded: dict[str, float] = {}  # seconds of sound of each answer that went to the page, its pauses too: the clock of what he shows while he speaks
        self.unchecked = False  # this turn answers a question of his, and nobody has checked it
        self.parts = frozenset(parts)
        self.listening = Listening(manner, hands.guess, lambda m: self._task(self.send(m, b"")), self.now, self.log, self._task) if manner and "listen" in self.parts else None
        self.home = home
        self.tongue = language.Tongue(home, sure=True) if home in language.LANGUAGES[1:] else language.Tongue()  # in which language the student is answered (part "languages")
        self.heard_as: dict[str, str] = {}  # the English reading of what he said in Hebrew or Spanish → his own words
        self.about = ways.Talk()  # what the student wants to reach and what is in the way, as he said it himself; it lives as long as the talk (part "manner")
        self.taken: tuple | None = None  # both as they were before this turn: a turn that nobody was answered to is taken back with them
        self.grown = grown
        self.as_child = False  # his last question was one for a child
        self.exact: set[str] = set()  # sentences of the knowledge: checked, so they stay as they are
        self.own_way: set[str] = set()  # and those of manner.py, which are in the student's language already
        self.maybe: stopping.Maybe | None = None  # a sound in his sentence that may be a student
        self.stands: float | None = None  # since this second of the call his voice stands still on the page, until it is clear what the sound was
        self.free_from = 0.0  # no sound of his before this second of the call: the student may only think (part "pause")
        self.stood = 0.0  # and so many seconds it has stood still in what he says now: everything after it is heard later

    # --- the clock ---
    def now(self) -> float:
        return self.clock() - self.start

    def log(self, what: str, **data) -> None:
        self.record(self.now(), what, **data)

    # --- in ---
    async def open(self, greet: bool = True) -> None:
        await self.send(CallNews(now="open", practice=self.hands.practice, voice=self.hands.voice, door=self.hands.door), b"")
        self.log("open")
        if greet:
            self.working = self._task(self._greet())

    async def _greet(self) -> None:
        began = self.now()
        await asyncio.to_thread(self.hands.warm)  # everything is loaded before his first "Hello"
        self.log("warm", seconds=round(self.now() - began, 2))
        lessons = await asyncio.to_thread(self.hands.lessons)
        hello = self.choose("hello", name="", teacher=self.teacher)
        if lessons is False:
            await self._say("hello", [hello, *turns.SAY["no_lessons"]])
        else:
            await self._say("hello", [hello, "What is your name?"])

    def piece(self, piece: bytes) -> None:
        """20 ms of the microphone. Called for every piece, also in silence: the silence is counted in pieces."""
        if self.ended:
            return
        self.listener.loud = 1.6 if self._speaks() else 1.0
        self.samples += FRAME
        what = self.listener.piece(piece)
        if self.listening:
            self.listening.piece(piece, self.listener.turn, self.listener.quiet, self.samples)
        elif self.manner and self.listener.speaking and self.listener.quiet == reactions.DIP and self.listener.voiced > reactions.VOICED:
            self._shows(self.manner.dip(self.now(), self.samples, self.pose(), self.unchecked))
        if "stop" in self.parts and (self.maybe or what == "begins" and self._speaks()):
            return self._perhaps()
        if self.nod_after and self.listener.speaking and self.listener.voiced > self.nod_after:
            self.nod_after = 0.0
            self._task(self._silent_sign(0.0, speaking=True))
        if what == "begins":
            self.nod_after = self.rng.uniform(1.2, 2.4) if self.rng.random() < 0.6 and not self.manner else 0.0
            self._task(self._begins())
        elif what == "pause" and not self._deciding():
            self._paused()
        elif what == "goes_on":
            self._task(self.send(CallNews(now="listening"), b""))
            pause = self.listener.paused_for
            if self.listening:
                self.listening.goes_on(self.samples)
            if self.deciding and not self.deciding.done():
                self.deciding.cancel()
                if pause >= turns.QUICK:  # this student thinks aloud: more time next time. A short stop at a comma is no thinking
                    self.habit = min(turns.MORE, self.habit + 0.25)
                self.log("student goes on", after=round(pause, 2))
        elif self.listener.speaking and not self._deciding() and (self.listener.silent >= HARD_END or len(self.listener.turn) >= turns.LONGEST * RATE * 2 - FRAME * 2):
            self.deciding = self._task(self._decide())

    def _paused(self) -> None:
        if self.listening:
            self.listening.pause(self.samples)
        if not self.signed:  # at once, without a sound: he may only have heard a pause for thinking
            self.signed = True
            self._task(self._silent_sign(self.rng.choice((0.0, 0.0, 0.12, 0.25, 0.4))) if not self.manner else self._heard_him())
        self.deciding = self._task(self._decide())

    # --- a sound while he speaks (stopping.py), only with the part "stop" ---
    def soft(self, silent: bool, playing: bool) -> None:
        """The page has made him softer, because somebody may be speaking; `silent`: it is a voice, so he stands still there. `playing`: the lesson was running."""
        if "stop" not in self.parts or self.ended or self.listener.speaking and not self.maybe:
            return  # the student's turn goes on already
        self.maybe = self.maybe or stopping.Maybe(self.samples)
        self.maybe.playing = self.maybe.playing or playing
        if silent and self.stands is None and self._speaks():
            self.stands = self.now()

    def _perhaps(self) -> None:
        """Every 20 ms until it is clear what the sound is."""
        m = self.maybe = self.maybe or stopping.Maybe(self.samples)
        ear, since = self.listener, (self.samples - m.at) / RATE
        if not ear.speaking:
            if since > stopping.CLICK and not ear.voice or since > stopping.MOST:
                self._loud("no voice")
        elif ear.voiced >= stopping.REAL:
            self._real()
        elif ear.quiet == stopping.ASK and m.asked is None:
            m.asked = self._task(self._what_was_it(m, bytes(ear.turn), ear.voiced))

    async def _what_was_it(self, m: stopping.Maybe, sound: bytes, voiced: float) -> None:
        heard, _ = await asyncio.to_thread(self.hands.hear, sound)
        while self.maybe is m and self.listener.quiet < stopping.SHORT:
            if self.listener.voiced > voiced + 0.06:  # he says more: the next silence asks again
                m.asked = None
                return
            await asyncio.sleep(0.02)
        if self.maybe is not m:
            return
        says = self.saying[-1][0].text if self.saying else ""
        answers = says.rstrip().endswith("?") and turns.words(heard or "")  # "yes" into his own question is an answer
        if stopping.his_own(heard or "", says) or stopping.only_follows(heard or "") and not answers:
            self.listener.end()
            return self._loud(heard or "no word")
        self._real()

    def _loud(self, why: str) -> None:
        """Nobody wants to speak: he goes on at the same syllable."""
        self.maybe, silent = None, 0.0
        if self.stands is not None:
            silent, self.stands = self.now() - self.stands, None
            self.stood += silent
        self.log("loud", why=why, silent=round(silent, 2))
        self._task(self.send(Loud(turn_id=self.turns), b""))

    def _real(self) -> None:
        """A student wants to speak. What he says now is his turn, from its first word on."""
        m, self.maybe = self.maybe, None
        self.lesson_waits = self.lesson_waits or m.playing
        self._task(self._begins())
        if self.listener.paused and not self._deciding():
            self._paused()

    def _heard_until(self) -> float:
        """The second of his own sound: it stands still while he does."""
        return self.now() - self.stood - (self.now() - self.stands if self.stands is not None else 0.0)

    async def _until(self, second: float) -> None:
        """Until this second of his own sound."""
        while (wait := second - self._heard_until()) > 0:
            await asyncio.sleep(wait)
            if "stop" not in self.parts:
                return

    async def typed(self, text: str) -> None:
        """A typed sentence ends its turn at once."""
        self.hands.reads(text)
        await self._begins(typed=True)
        if self.listening:
            self.listening.heard(text, self.samples)
            self.listening.ends(self.samples)
        elif self.manner:
            self._shows(self.manner.hears(text, self.now(), self.samples, self.pose(), self.unchecked))
        self.voice_end = self.now()
        self.working = self._task(self._turn(text, 1.0, 1.0))

    async def stopped(self, playing: bool) -> None:
        """The page has stopped the lesson for the student (it heard him first). `playing`: the lesson was running."""
        self.lesson_waits = self.lesson_waits or playing

    async def close(self) -> None:
        self.ended = True
        self._open_question()
        for task in (self.speaking, self.deciding, self.working, self.nudging):
            if task and not task.done():
                task.cancel()
        self.log("closed")

    # --- the turn of the student ---
    async def _begins(self, typed: bool = False) -> None:
        self.log("student begins", typed=typed)
        self.maybe = None
        if self.nudging and not self.nudging.done():
            self.nudging.cancel()
        if self._speaks():
            self._hush()
            if not self.spoke and self.current:  # only his short beginning was heard: the student goes on with the same turn
                self.carry, self.thought = self.current, []
                self._taken_back()
                self.log("same turn goes on")
            elif self.unanswered:  # a word into the lesson's own sentence, while the answer was still being made: it is not lost
                self._owes(self.unanswered)
        elif self.working and not self.working.done():
            self.working.cancel()  # he was still thinking about the last turn: the student says more, so it is one turn
            self.carry = self.current
            self._taken_back()
            self.log("thinking dropped")
        self.stands, self.stood = None, 0.0
        self.state, self.lesson_runs, self.unanswered = "listening", False, ""
        if self.manner:
            self.unchecked = self.asked_student and not self.asked_name
            self.manner.begins(self.now())
        if self.listening:
            self.listening.begins(self.samples, self.pose(), self.unchecked)
        await self.send(CallNews(now="listening"), b"")
        await self.send(Status(type="status", now="listening"), b"")
        for what, id, why in rules.react("student.speaks", self.pose(), self.mood):
            await self.send(React(type="react", what=what, id=id, why=why), b"")

    def _taken_back(self) -> None:
        if self.taken:
            (self.tongue, self.about), self.taken = self.taken, None

    def _hush(self) -> None:
        """Silent at once. What he did not say yet, beginning with the sentence that was cut, is his thought for later."""
        at = self._heard_until()
        heard = [one for one in self.saying if one[1] <= at]
        cut = heard[-1] if heard and at < heard[-1][1] + heard[-1][2] else None
        done = len(heard) - (1 if cut else 0)  # lines that were heard to their end
        rest = [line for line in self.planned[done:] if line.tone != "sign"]
        if self.about.asked and "manner" in self.parts:  # a question that the student has not heard to its end was not asked
            open_ = next((line for line in self.planned[done:] if line.text.endswith("?")), None)
            self.about = ways.unheard(self.about, open_ is None or cut is not None and open_ is cut[0] and turns.heard_enough(cut[0].text, cut[3], at - cut[1]))
        if self.keeps or self.later:
            self.thought = (rest if self.keeps else []) + self.later + self.thought
            self.later = []
            self.cut = (cut[0], turns.heard_enough(cut[0].text, cut[3], at - cut[1])) if cut and self.keeps else None
            again = self.thought[1:] if self.cut and self.cut[1] else self.thought
            if again:  # should it be only an "okay", he goes on at once
                self._make(again[0])
        self.speaking.cancel()
        self.saying = []
        self.log("hush", cut=cut[0].text if cut else "", kept=len(self.thought))
        self._task(self.send(CallNews(now="listening", hush=True), b""))

    async def _decide(self) -> None:
        """A pause: what was said so far tells how long he waits. A whole sentence: a short wait; "and", "the", "um": a long one."""
        sound = bytes(self.listener.turn)
        slow = self._task(self._slow_ear()) if self.manner and not self.listening else None
        if self.listening:
            self.listening.rests = True
        try:
            heard, sure = await asyncio.to_thread(self.hands.hear, sound) if len(sound) > turns.SHORTEST * RATE * 2 else ("", 0.0)
        finally:
            if slow:
                slow.cancel()
            if self.listening:
                self.listening.rests = False
        if self.listening:
            if self.listener.speaking:
                self.listening.heard(heard if heard and sure >= UNSURE else "", self.samples)
        elif self.manner and heard and sure >= UNSURE and self.listener.speaking:
            self._shows(self.manner.hears(heard, self.now(), self.samples, self.pose(), self.unchecked))
        wait = self._needed(heard or "", sure)
        self._ahead(heard or "", sure, wait)
        while self.listener.silent < wait and self.listener.speaking:
            await asyncio.sleep(0.02)
        if not self.listener.speaking:
            return
        voiced, size = self.listener.voiced, len(self.listener.turn) - self.listener.quiet * FRAME * 2
        self.voice_end = self.now() - self.listener.silent
        if "pause" in self.parts:
            self.free_from = self.voice_end + FREE
        whole = self.listener.end()
        self.signed = False
        if size > len(sound) + FRAME * 4:  # more was said after the ear heard it
            heard, sure = await asyncio.to_thread(self.hands.hear, whole)
        if self.listener.paused_for < turns.QUICK:
            self.habit = max(0.0, self.habit - 0.1)  # he spoke without stopping to think: soon he waits no longer than for others
        if self.listening:
            self.listening.ends(self.samples)
        self.log("student ends", waited=round(self.now() - self.voice_end, 2), heard=heard or "", sure=round(sure, 2))
        self.working = self._task(self._turn(heard or "", sure, voiced))

    def _needed(self, heard: str, sure: float) -> float:
        """How long this pause has to be until the turn is over."""
        raw, heard = heard, self._read(heard)
        wait = turns.needed(heard, self.habit)
        w = turns.words(heard)
        if self.asked_name and not self.name and w and (w[-1] in turns.HANGING - {"then"} or w[-1] in ("name", "hello", "hi")):
            return turns.LONG if w[-1] not in ("hello", "hi") else turns.NORMAL  # "Um", "my name is": the name comes only now
        if self.asked_name and not self.name and not self.carry and 0 < len(w) <= 8:  # the answer to "What is your name?"
            name, certain = turns.heard_name(heard)
            if certain and w[-1] == name.lower():
                return turns.AT_NAME  # he said it and stops: he is greeted at once, and what comes next is a new turn
            return turns.NORMAL
        if turns.bye_like(heard, self._closing()):
            return turns.QUICK
        if sure < WEAK and turns.kind(heard) not in ("bye", "yes", "no", "stop", "hello", "thanks", "slower", "again", "word"):
            wait = max(wait, min(WEAK_WAIT + self.habit, WEAK_MOST))  # the words of a weak ear do not tell the end of a sentence: the pause has to
        return self._patient(raw, heard, wait) if "pause" in self.parts else wait

    def _patient(self, raw: str, heard: str, wait: float) -> float:
        """With the part "pause" (docs/STRICT_INTERACTION.md, L04 and L07). No turn ends inside a short pause; what leads on in Hindi or in both languages gets its time too, and so does
        the answer to a question of his. What he says to a whole sentence is made meanwhile (`_ahead`), so nobody waits longer for it."""
        meant = mixed.meant(heard)
        kind = turns.kind(meant)
        if raw != heard and mixed.unfinished(raw, self.tongue.now):
            wait = max(wait, turns.LONG + self.habit)
        elif meant != heard:  # "ek baar phir se", "haan": whole
            wait = min(wait, turns.needed(meant, self.habit))
        elif mixed.leads_on(heard):
            wait = max(wait, turns.LONG + self.habit)
        if self.asked_student and not self.asked_name and kind in ("question", "nothing"):
            wait = max(wait, AFTER_HIS_QUESTION)
        return min(max(wait, FREE - 0.02), HARD_END)

    async def _free(self) -> None:
        """Until a short pause would be over. A student who begins again just now is heard first: then this turn is dropped, and no sound of it was ever heard."""
        while self.now() < self.free_from or self.listener.voice and not self.listener.speaking:
            await asyncio.sleep(0.01)

    def _ahead(self, heard: str, sure: float, wait: float) -> None:
        """The pause still goes on, and what was said sounds whole: the answer and the sound of its first sentence are begun now, so that they are there when the turn ends.
        If the student goes on, nobody hears anything of it."""
        raw, heard = heard, self._read(heard)
        if turns.needed(heard) > turns.NORMAL and wait > turns.NORMAL or sure < ASK_BACK or not turns.words(heard):
            return
        text = heard if self._another(heard) else f"{self.carry} {heard}".strip()
        kind = turns.kind(text)
        if self.asked_name and not self.name:
            name, certain = turns.heard_name(heard)
            name = mixed.name(raw, asked=True) or name
            if name and certain and kind != "bye":
                self._pick_ahead("name", who=name)
            return
        if kind == "bye":
            self._pick_ahead("bye", name=self._comma_name())
        elif kind == "word" or kind == "question" and len(turns.words(text)) > 2:
            question = self._question(text)[0]
            if turns.key(question) not in self.known:
                self._task(self._first(question))
            elif ("before", turns.key(question)) not in self.picked:
                self.picked["before", turns.key(question)] = said = self._before(turns.key(question))[0]
                self._make(turns.lines([said], self.rng, pace=self.pace)[0])

    def _closing(self) -> bool:
        """The student has just thanked him, stopped him or said okay, and nothing was asked: a talk may end now."""
        return self.last_kind in ("stop", "thanks", "yes", "bye") and not self.asked_student

    def _read(self, text: str) -> str:
        """Hebrew and Spanish as plain English, for the rules (mixed.read). Everything else, and everything without the part "languages", as it is."""
        return mixed.read(text, self.tongue.now) if "languages" in self.parts else text

    def _question(self, text: str) -> tuple[str, str]:
        """What the knowledge is asked, and the word when the student asks about one of his words."""
        text = self._read(text) if self.home == "en" else text
        word = turns.word_in(text, {w for s in self.history[-12:] if s.who == "teacher" for w in turns.words(s.text)})
        return (f'What does the word "{word}" mean?' if word else turns.question_in(text) or text), word

    def _comma_name(self) -> str:
        return f", {self.name}" if self.name else ""

    async def _turn(self, text: str, sure: float, voiced: float) -> None:
        self.turns += 1
        turn, text = f"call{self.turns}", turns.names_right(text)
        noise = voiced < 0.1 or voiced < turns.SHORTEST and sure < UNSURE and len(turns.words(text)) < 2
        read = self._read(text)
        if self.carry and (self._another(text) or not noise and turns.kind(read) not in ("question", "name", "nothing", "word")):
            # another question, or "okay", "thank you": a word of its own, not the rest of the question before. That one is answered afterwards; "stop" lets it go
            if self._whole(self.carry) and turns.kind(read) != "stop" and turns.key(self._question(self.carry)[0]) != turns.key(self._question(text)[0]):
                self._owes(self.carry)
            self.carry = ""
        if self.carry and noise:  # a cough while he was thinking: the question stands
            text, voiced = "", 1.0
        text = re.sub(r"\s+", " ", f"{self.carry} {text}").strip()
        self.current, self.carry, self.spoke, self.nudges = text, "", False, 0
        self.waiting_for = {"sound", "answer"}
        self.taken = self.tongue, self.about
        wish, own = self._tongue_of(text)
        if danger.in_danger(text):  # before everything else. The human teacher gets it on the list, as every question that he cannot answer
            self.about, self.thought, self.last_kind = ways.left(self.about), [], "own"
            self.pass_on(text, "personal")
            own = danger.SAYS.get(self.tongue.now) or danger.SAYS["en"]
            self.own_way.update(own)
            return await self._say(turn, list(own))
        said, text = text, self._read(text)  # from here on the rules read English; what is shown, answered and passed on are his own words
        self.heard_as = {text: said}
        kind, w = self._kind(text), turns.words(text)
        if kind == "nothing" or voiced < 0.1 or (voiced < turns.SHORTEST and sure < UNSURE and len(w) < 2):
            self.log("no turn", why="a short sound" if voiced < turns.SHORTEST else "no word understood")
            if self.listening:
                self.listening.dropped(self.samples)
            if kind == "nothing" and voiced >= 1.0:
                return await self._say(turn, [self.choose("unclear")])
            return await self._go_on(turn, "here")
        self.history.append(Said("student", text if self.home == "en" else said, self.now()))
        await self.send(CallNews(now="thinking", heard=said), b"")
        await self.send(Status(type="status", now="thinking"), b"")
        if wish:
            return await self._go_on(turn, "here", [wish])
        closing, was, self.last_kind = self._closing(), self.last_kind, ""
        if turns.bye_like(text, closing):
            kind = "bye"
        if not w:  # letters that no rule here reads
            return await self._answer(turn, said)
        if kind == "question" and sure < WEAK and len(w) <= 3 and w[-1] in ("ok", "okay"):
            kind = "yes"  # "folk a okay": "okay okay" into his sentence, never a question to the books
        if kind == "yes" and self.confirm:
            text, self.confirm, kind = self.confirm, "", "question"
        elif kind == "no" and self.confirm:
            self.confirm = ""
            return await self._say(turn, ["Then say it once more, please."])
        self.confirm = ""
        if w[0] in turns.WH or kind in ("word", "thanks", "hello", "bye", "again", "slower", "not_clear"):
            self.unchecked = False  # after "What would you like to know?" this is no answer that somebody would have to check
        asks = w[0] in turns.QUESTION_WORDS or bool(turns.question_in(text)) or text.rstrip().endswith("?") or len(w) > 8
        if self.name_heard:
            maybe, self.name_heard = self.name_heard, ""
            if kind == "yes":
                self.name = maybe
                return await self._greeted(turn, [self._pick("name", who=maybe)])
            if kind in ("no", "name") or not asks and len(w) <= 4 and kind == "question":  # "No, Dan."
                self.name = turns.heard_name(" ".join(x for x in w if x not in ("no", "not", "nope")))[0]
                return await self._greeted(turn, [self._pick("name", who=self.name) if self.name else self.choose("welcome")])
        if not self.name and kind != "name" and re.search(r"\bname is\b", text, re.I) and not asks:
            kind = "name"  # "why name is no off": his name, heard wrongly
        if "manner" in self.parts and (reply := self._of_himself(own, text, kind, was)):
            return await self._about_himself(turn, reply)
        if self.asked_name and not self.name and (kind == "name" or not asks and (kind in ("question", "no", "yes") or kind == "stop" and sure < WEAK)):  # the answer to "What is your name?"
            return await self._named(turn, text, sure)
        self.last_kind = kind
        if kind == "yes":
            if self.asked_student and not self.thought and not self.lesson_waits:
                return await self._say(turn, ["Good, then let us go on."])
            return await self._go_on(turn, "here")
        if kind == "wait":
            return await self._waits(turn, "open" if stopping.announces(text) else "stop")
        if kind == "stop":
            self.thought, self.owed = [], None
            await self._sign(turn, sound=False)
            return await self._go_on(turn, "next", [self.choose("stop")])
        if kind in ("again", "slower", "not_clear"):
            return await self._say_again(turn, kind)
        if kind == "hello":
            first = not any(s.who == "student" and turns.kind(s.text) == "hello" for s in self.history[:-1])
            hello = self.choose("hello" if first else "hello_again", name=self._comma_name(), teacher=self.teacher)
            return await self._go_on(turn, "here", [hello] if self.thought or self.lesson_waits else [hello, *await self._open()])
        if kind == "name":
            return await self._named(turn, text, sure)
        if kind == "thanks":
            self.thought = []  # enough of it: he lets it go
            return await self._go_on(turn, "here", [self.choose("thanks")])
        if kind == "bye":
            self.thought, self.lesson_waits = [], False
            await self._say(turn, [*([turns.SAY["open_question"][0]] if self._open_question() else []), self._pick("bye", name=self._comma_name())])
            self.ended = True
            await self.send(CallNews(now="ended"), b"")
            return
        if kind == "word":
            return await self._answer(turn, text if self.home == "en" else said)
        if len(w) <= 2 and not asks and not self.asked_student and not self._from_the_talk(w):  # "felt a": an "okay" that was heard wrongly, never a question to the books
            await self._sign(turn, sound=False)
            return await self._go_on(turn, "here")
        if sure < ASK_BACK and voiced < 0.8 and not self.asked_student:
            await self._sign(turn, sound=False)  # a short word after his explanation, "okay": a nod, no question back, no sound into a pause
            return await self._go_on(turn, "here")
        if sure < UNSURE or (sure < ASK_BACK and (len(w) < 3 or not self._plausible(text))):
            return await self._say(turn, [self.choose("unclear")])
        if sure < ASK_BACK:
            self.confirm = text
            return await self._say(turn, [self.choose("mean", heard=said.strip("?.!¿¡ "))])
        await self._answer(turn, text if self.home == "en" else said)

    # --- with the parts "languages" and "manner" ---
    def _tongue_of(self, text: str) -> tuple[str, str]:
        """In which language he answers from now on. Two values: his answer when the student only asked for a language, and what else the student said."""
        if "languages" not in self.parts:
            return "", text
        perhaps = language.kind(text)
        self.tongue = language.Tongue(perhaps[:2], sure=True) if perhaps.endswith("?") and perhaps[:2] == self.hands.heard_in() and not self.tongue.asked else self.tongue.hear(text)
        if language.lost(text) or self.tongue.ask:  # "I do not speak English", or twice nobody could say which language it was
            self.own_way.update(frame.WHICH[self.tongue.now])
            return frame.WHICH[self.tongue.now][0], ""
        wish, rest = language.wish(text)
        if not wish or language.words(rest):
            return "", rest if wish else text
        said = self.rng.choice(frame.SPEAKS.get(wish) or ways.SAY["say"]["hindi_ok" if wish == "hi" else "english_ok"][wish])
        self.own_way.add(said := ways.fill(said, {}, man=True))
        return said, rest

    def _asked(self, question: str) -> str:
        """A question in Hindi or mixed, as the English that the lessons are searched for. English stays as it was said."""
        return mixed.question(question) if "languages" in self.parts and language.kind(question).startswith("hi") else question

    def _in_kind(self, text: str) -> str:
        """A sentence of his own small talk, as it is said to this student now (frame.py). What comes from the knowledge stays as it is."""
        return text if not self.parts or text in self.exact or text in self.own_way else frame.said(text, self.parts, self.tongue.now)

    def _joined(self, lead: str, sentence: str) -> str:
        return frame.joined(lead, sentence, self.parts, self.tongue.now)

    def _of_the_lesson(self, text: str) -> bool:
        """It is about what is taught here: a number, x, or a word of the lesson. That goes to the checked knowledge, never to small talk."""
        text = self._read(text)
        w = set(turns.words(text))
        if w & ((turns.NUMBERS.keys() | turns.NUMBERS.values()) - {"one", "1"} | {"x", "y"}) or any(c.isdigit() for c in text):
            return not turns.WEEK.search(text)
        plain = lambda of: {turns.stem(x) for x in of if len(x) > 3 and x not in turns.SMALL and x not in turns.ORDINARY}  # noqa: E731
        return bool(plain(w) & plain(x for s in (*self.hands.lesson_says(), *self.exact) for x in turns.words(s)))

    def _of_himself(self, own: str, text: str, kind: str, was: str) -> ways.Reply | None:
        """What the student wants to get done, what is in the way, something that he did, a choice, a worry (manner.py). None: it is about the lesson, or a short word of the talk."""
        open_ = bool(self.about.asked or self.about.only_listen)
        if kind in ("bye", "hello", "thanks", "wait", "slower", "again") or kind == "name" and "name" in turns.words(text) or kind in ("yes", "no") and not open_ and was != "own" or kind == "not_clear" and (self.last or self.thought or self.lesson_waits):
            return None
        if kind == "stop" and not open_ and len(turns.words(self._read(own))) < 3:
            return None
        if self._of_the_lesson(own) and not (open_ and not turns.question_in(text) and not own.rstrip().endswith("?")):
            self.about = ways.left(self.about)
            return None
        said = tuple(s.text for s in self.history if s.who == "teacher")
        step = lambda child: ways.step(self.about, own, tongue=self.tongue.now, man=True, child=child, pick=self.pick, said=said, familiar=True)  # noqa: E731
        reply = None if self.grown else step(True)
        # Nobody knows here how old a student is. So a thing at home, a sad or lonely day go the way of a child: nothing is asked, a person of trust is named. And an exercise goes in small steps
        self.as_child = bool(reply) and (reply.why in A_CHILD or self.as_child and self.about.asked == "blocker" or reply.why == "blocker" and bool(EXERCISE.search(self._read(own))))
        return reply if self.as_child else step(False)

    async def _about_himself(self, turn: str, reply: ways.Reply) -> None:
        """Said, and then he waits for the student: the lesson does not run on over a thing that somebody has on his mind. It goes on when nothing is open any more."""
        self.about, self.last_kind, self.unchecked = reply.talk, "own", False
        self.log("about himself")  # and not what it was about: that stays in the talk
        sentences = list(reply.sentences)
        self.own_way.update(sentences)
        if self.lesson_waits and not self.about.only_listen and not sentences[-1].endswith("?") and reply.why not in ("heard", "listen"):
            return await self._go_on(turn, "again", sentences, back=True)
        await self._say(turn, sentences)

    def _kind(self, text: str) -> str:
        """What kind of turn this is (turns.kind). With the part "stop" there is one more: "wait". With "languages" also what is said in Hindi or mixed."""
        if "stop" in self.parts and (stopping.waits(text) or stopping.announces(text)):
            return "wait"
        return turns.kind(mixed.meant(text) if self.parts & {"stop", "languages"} else text)

    async def _waits(self, turn: str, says: str = "stop") -> None:
        """"Wait", "ruko": he is quiet until the student wants to go on. What he was saying and the lesson stay where they are. "I have a question": the same, and he asks for it (`says`: "open")."""
        self.asked_student = False
        await self._say(turn, [self.choose(says)], tone="sign")
        self.nudging = self._task(self._still_waits(self.turns))

    async def _still_waits(self, turn: int) -> None:
        await asyncio.sleep(stopping.PATIENT)
        if self.turns == turn and self.state == "quiet" and not self.listener.speaking and not self.ended:
            await self._say(f"wait{turn}", [stopping.WHEN_YOU_WANT], tone="sign")

    async def _named(self, turn: str, text: str, sure: float) -> None:
        """The answer to "What is your name?", or a name that somebody says by himself. Never "I do not know that", and never twice "What was your name?"."""
        name, certain = turns.heard_name(text)
        name = mixed.name(self.heard_as.get(text, ""), asked=True) or name  # in its own letters
        told = turns.NAME.search(text)
        rest = text[told.end():].strip(" ,.") if told else ""
        if not name:
            if sure < UNSURE and not self.name_asked:  # hardly a word was understood
                self.name_asked += 1
                return await self._say(turn, [self.choose("name_again")])
            return await self._greeted(turn, [self.choose("welcome")])
        if not certain or sure < ASK_BACK:
            self.name_heard = name
            return await self._say(turn, [self.choose("name_right", who=name)])
        self.name = name
        if len(turns.words(rest)) >= 3:  # "I am Dana, and why do we ...": the question too
            await self._say(turn, [self._pick("name", who=name)], end=False)
            return await self._answer(turn, re.sub(r"^(and|so|but)\b\s*", "", rest, flags=re.I))
        await self._greeted(turn, [self._pick("name", who=name)])

    async def _greeted(self, turn: str, hello: list[str]) -> None:
        self.asked_name = False
        await self._go_on(turn, "here", hello + ([] if self.thought or self.lesson_waits else await self._open()))

    async def _open(self) -> list[str]:
        """"What would you like to know?", only from an avatar that has lessons."""
        return [] if await asyncio.to_thread(self.hands.lessons) is False else [self.choose("open")]

    async def _say_again(self, turn: str, kind: str) -> None:
        """"Again": a new reading of the same words. "Slower" and "I do not understand": other, simpler words where the knowledge has some; after "slower" really slower."""
        lead, pace = self.choose({"again": "again", "slower": "slower", "not_clear": "other_words"}[kind]), {"slower": SLOWER, "again": AGAIN}.get(kind, 0.0)
        if kind == "slower":
            self.pace = PATIENT
        if self.lesson_waits:
            self.thought = []
            return await self._go_on(turn, "again", [lead])
        manner = reactions.voice(kind) if self.manner else ""
        told = [line.text for line in self.thought] if kind != "not_clear" and self.thought else self.last or [line.text for line in self.thought]
        self.thought = []
        if not told:  # nothing was explained yet: his last sentence
            told = [next((s.text for s in reversed(self.history) if s.who == "teacher"), "I am here.")]
        self.told_again += 1
        other = None
        if self.last_question and self.last and kind != "slower" and (kind != "again" or self.told_again > 1):  # "slower" is the sentence that was too fast, no other one
            other = self._think(self.last_question, tuple(self.last))
        else:
            self._make(replace(turns.lines(told[:1], self.rng, pace=pace)[0], manner=manner))  # made while he says "Sure, I will go slower."
        await self._say(turn, [lead], end=False)
        if other is not None:
            await asyncio.wait({other}, timeout=OTHER_BY)  # not longer: then the same words, slower
            reply = other.result() if other.done() else None
            if reply and reply.sure and reply.sentences and [turns.words(x) for x in reply.sentences] != [turns.words(x) for x in told]:
                told = reply.sentences
                self.last = list(told)
        await self._say(turn, told, answer=True, after=True, pace=pace, manner=manner)

    def _think(self, question: str, before: tuple[str, ...] = ()) -> asyncio.Future:
        """The answer of the knowledge, looked for once: also when it was begun in the student's pause already."""
        key = (turns.key(question), before)
        if key not in self.thinking:
            if sum(not x.done() for x in self.thinking.values()) >= MOST_ASKED:  # asked again when it comes again
                return self._task(asyncio.sleep(0, Reply(kind="about the lesson", sure=False)))
            said = [f"{'Student' if s.who == 'student' else self.teacher}: {s.text}" for s in self.history[-12:]]
            self.thinking[key] = self._task(asyncio.to_thread(self._look, question, said, *([list(before)] if before else [])))
        return self.thinking[key]

    def _look(self, question: str, said: list[str], *before: list[str]) -> Reply:
        """Not known: a second look without the first words, which the ear may have written wrongly ("felt a th and why do we ...")."""
        def think(asked: str) -> Reply:
            if self.ended:  # the page has gone: nobody waits for it, and with a paid door each question costs
                return Reply(kind="about the lesson", sure=False)
            reply = self.hands.think(asked, said, *before)
            if self.in_lesson or not reply.sentences:
                return reply
            spoken_of = {w for s in [*self.history] for w in turns.words(s.text)}  # "Think of the scale again.", and nobody spoke of a scale
            return reply.model_copy(update={"sentences": [turns.first_time(s, spoken_of) for s in reply.sentences]})
        try:
            reply, rest = think(question), turns.without_lead(question)
            if not reply.sure and reply.kind == "about the lesson" and rest:
                second = think(rest)
                return second if second.sure else reply
            return reply
        except Exception:  # noqa: BLE001 - whatever breaks behind the door: he says honestly that he does not know, and is never silent because of it
            logging.getLogger("trainer.live.call").exception("The knowledge")
            return Reply(kind="about the lesson", sure=False)

    async def _first(self, question: str) -> None:
        """The answer, and the sound of its first sentence."""
        reply = await asyncio.shield(self._think(question))
        if reply.sure and reply.sentences and (made := turns.lines(reply.sentences[:1], self.rng, pace=self.pace)):
            await asyncio.shield(self._make(made[0]))

    async def _answer(self, turn: str, text: str) -> None:
        await self._sign(turn, sound=False)  # the sign at once was silent; no "Mhm" that could fall into a pause: the first sound is the answer
        question, word = self._question(self._asked(text))
        key = turns.key(question)
        if key in self.known:
            self.earlier = self.last_question, self.last
            self.last_question, self.told_again = question, 0
            return await self._go_on(turn, "again", self._before(key), back=True, answer=True, last=self.known[key])
        if self.owed and self.owed.key == key and not self.owed.first.done():  # he has promised it already
            return await self._go_on(turn, "again", [self.choose("still")])
        first, thinking, self.unanswered = self._task(self._first(question)), self._task(self._thinks()), text
        try:
            begun, there = await self._until_there(turn, first, text, question, word)
        finally:
            thinking.cancel()
        if there:
            self.unanswered = ""
            return await self._tell(turn, text, question, word, await asyncio.shield(self._think(question)), begun)
        self.log("comes back to it later")
        if self.thought or self.lesson_waits:  # his thought or the lesson goes on meanwhile
            self._owes(text)
            return await self._go_on(turn, "again", [self.choose("later")], back=True, after=begun)
        await self._say(turn, [self.choose("later")], end=False, after=begun)
        await asyncio.wait({first}, timeout=BREATH)
        self.unanswered = ""
        if first.done():
            reply = await asyncio.shield(self._think(question))
            return await self._tell(turn, text, question, word, reply, True, lead="have_it" if reply.sure else "")
        self._owes(text)
        await self._say(turn, [self.choose("meanwhile")], after=True)

    async def _until_there(self, turn: str, first: asyncio.Future, text: str, question: str, word: str) -> tuple[bool, bool]:
        """Until the answer and the sound of its first sentence are there, he goes on like a person (WHEN): a short beginning, a second one of another kind, then something true
        that is there already. Never when the answer is ready anyway. Two values: he has begun to speak; the answer is there (else he comes back to it later)."""
        begun, kinds, ours, words_there = False, set(), "", lambda: (found := self.thinking.get((turns.key(question), ()))) is not None and found.done()
        spare = (turns.SAY["begin"][2], turns.SAY["second"][1])
        if not any(self._is_ready(b, "calm") for b in turns.SAY["begin"][1:]):  # none was laid ready before the talk: two are made now, when the answer does not come at once
            await asyncio.wait({first}, timeout=max(0.01, BEGIN_BY / 2 - (self.now() - self.voice_end)))
            for s in spare if not first.done() else ():
                self._make(Line(s, 0.0, "sign"))
        for by, what in ((BEGIN_BY, "begin"), (SECOND_BY, "second"), (TRUE_BY, "true")):
            await asyncio.wait({first}, timeout=max(BREATH if begun else BEGIN_AFTER, by - (self.now() - self.voice_end)))
            if first.done():
                return begun, True
            if what == "second" and self.now() - self.voice_end > TRUE_BY - BEGIN_BY:
                continue  # the first one was long: something true comes next, not later than it should
            if what == "second" and not words_there() and not word and (own := turns.from_the_lesson(question, self.hands.lesson_says())):
                ours = self._joined(self.choose("our_lesson"), own)
                self._make(Line(ours, 0.0))  # while he says the second beginning
            if what != "true":
                line = Line(self._beginning(what, kinds, text, word), 0.0, "sign")
            elif words_there():  # only his voice still works at it
                line = Line(next((s for s in turns.SAY["have_it"] if self._is_ready(s, "calm")), ""), 0.0, "sign")
            else:
                line = Line(ours if ours and self._make(Line(ours, 0.0)).done() else "", 0.0)
            if line.text:
                self.log("begins with", text=line.text)
                await self._speak_lines(turn, [line], end=False)
                begun = True
        await asyncio.wait({first}, timeout=BREATH if begun else BEGIN_AFTER)
        return begun, first.done() or words_there()

    def _beginning(self, what: str, kinds: set[str], text: str = "", word: str = "") -> str:
        """A short beginning that was made before the talk, each one once until all were heard, and never one of a kind that was just heard. "": none is ready."""
        echo = f"The {word}?"
        about = bool(word) or self._plausible(text)
        ready = [echo] if what == "begin" and word and self._is_ready(echo, "question") else \
            [b for i, b in enumerate(turns.SAY[what]) if (what != "begin" or i or about and not word) and turns.KIND_OF.get(b, "look") not in kinds and self._is_ready(b, "calm")]
        if not ready:
            return ""
        fewest = min(self.readings.get(b, 0) for b in ready)
        said = self.rng.choice([b for b in ready if self.readings.get(b, 0) == fewest])
        kinds.add("echo" if said == echo else turns.KIND_OF.get(said, "look"))
        return said

    async def _tell(self, turn: str, text: str, question: str, word: str, reply: Reply, after: bool, lead: str = "") -> None:
        """The answer, or honestly that he does not know. `lead`: a sentence before it, when he comes back to a question."""
        self.thinking.pop((turns.key(question), ()), None)
        before = [self.choose(lead)] if lead else []
        if "manner" in self.parts and not (reply.sure and reply.sentences) and not word and not self._of_the_lesson(text) and not (text.rstrip().endswith("?") or turns.words(text)[:1] and turns.words(text)[0] in turns.QUESTION_WORDS):
            # he told something that is not in the lessons: no "I do not know that", and no third person hears of it
            if more := ways.fallback(self.about, self.heard_as.get(text, text), tongue=self.tongue.now, man=True, pick=self.pick, familiar=True):
                return await self._about_himself(turn, more)
        if reply.sure and reply.sentences:
            self.exact.update(reply.sentences)
            self.known[turns.key(question)] = reply.sentences
            self.earlier = self.last_question, self.last
            self.last_question, self.told_again = question, 0
            self.log("answer", sure=True, sentences=len(reply.sentences), word=word)
            if "languages" in self.parts and not before and not after and (lead := frame.BEFORE_A_FACT.get(self.home, {}).get(self.tongue.now)):
                before = [self.rng.choice(lead)]
                self.own_way.update(before)
            return await self._go_on(turn, "here" if word else "again", [*before, *reply.sentences], back=True, answer=True, after=after, last=reply.sentences)
        self.log("answer", sure=False, kind=reply.kind, word=word)
        if "languages" in self.parts and (ask := frame.ASK_HOME.get(self.home, {}).get(self.tongue.now)):  # the lessons are searched in their own language only
            self.own_way.update(ask)
            return await self._go_on(turn, "again", list(ask), back=True, answer=True, after=after)
        theirs = self.heard_as.get(text, text)
        if reply.kind == "about the lesson":
            lessons = await asyncio.to_thread(self.hands.lessons)
            if lessons is False:
                return await self._go_on(turn, "here", list(turns.SAY["no_lessons"]), answer=True, after=after)
            if len(turns.words(text)) <= 2 and not word and not lead and not text.rstrip().endswith("?"):  # one word that means nothing here was heard wrongly: he asks back
                return await self._say(turn, [self.choose("unclear")], after=after)
            honest = reply.sentences[:1] if reply.sentences and not any(c.isdigit() for c in reply.sentences[0]) else [self.choose("word_not_known" if word else "not_known")]
            self.pass_on(theirs, "not sure")
            return await self._go_on(turn, "again", [*before, *honest, self.choose("passed_on")], back=True, answer=True, after=after)
        self.pass_on(theirs, reply.kind)
        return await self._go_on(turn, "again", [*before, self.choose(reply.kind), *([self.choose("passed_on")] if reply.kind == "personal" else [])], back=True, answer=True, after=after)

    # --- a question that he comes back to ---
    def _whole(self, text: str) -> bool:
        """A question that stands alone: "How do I check my answer?", not "the one on the board" and not "what does"."""
        text = self._read(text)
        q = turns.question_in(text) or text
        return turns.kind(q) in ("question", "word") and len(turns.words(q)) >= 4 and turns.words(q)[0] in turns.QUESTION_WORDS and turns.needed(q) <= turns.NORMAL

    def _another(self, text: str) -> bool:
        """A whole question after a whole question: not its rest, but another one."""
        return bool(self.carry) and self._whole(self.carry) and self._whole(text)

    def _owes(self, text: str) -> None:
        question, word = self._question(text)
        if turns.key(question) in self.known or self.owed and self.owed.key == turns.key(question):
            return
        self._open_question()  # one at a time: an older one goes to the human teacher
        self.owed = Owed(text, question, word, self._task(self._first(question)), self.voice_end, self.turns)
        self._task(self._pays(self.owed))

    def _open_question(self) -> bool:
        """The talk ends, or something else came: a question that he still owes goes to the human teacher, so that it is not lost."""
        owed, self.owed = self.owed, None
        if owed:
            self.pass_on(owed.text, "not sure")
        return owed is not None

    async def _pays(self, owed: Owed) -> None:
        """The answer that he promised, as soon as it is there and nobody speaks. While the lesson goes on it waits for the student's next turn (`_go_on`)."""
        await asyncio.wait({owed.first}, timeout=max(0.1, LATEST - (self.now() - owed.since)))
        while self.owed is owed and not self.ended:
            busy = self.state != "quiet" or self.listener.speaking or self._deciding() or self._speaks() or self.lesson_runs or self.working and not self.working.done()
            if not busy:
                if self.nudging and not self.nudging.done():
                    self.nudging.cancel()
                self.owed, self.waiting_for, self.spoke, self.current = None, set(), True, ""
                self.state = "speaking"
                self.log("answer later", after=round(self.now() - owed.since, 2))
                reply = self._reply_of(owed)
                self.working = self._task(self._tell(f"later{self.turns}", owed.text, owed.question, owed.word, reply, False,
                                                     lead="have_it" if reply.sure and owed.turns == self.turns else "to_before"))
                return
            await asyncio.sleep(0.05)

    def _reply_of(self, owed: Owed) -> Reply:
        found = self.thinking.get((owed.key, ()))
        return found.result() if found is not None and found.done() else Reply(kind="about the lesson", sure=False)

    def _before(self, key: str) -> list[str]:
        """The same question again: "As I said before, think of the scale again.", one flowing sentence, and the rest of the answer."""
        return [self.picked.pop(("before", key), None) or self._joined(self.choose("said_before"), self.known[key][0]), *self.known[key][1:]]

    def _is_ready(self, text: str, tone: str) -> bool:
        text = self._in_kind(text)
        take = self._take(text, tone)
        made = self.making.get((text, tone, take, 1.0))
        return made is not None and made.done() or self.readings.get(text, 0) < len(self.takes[text]) and self.hands.ready(text, tone)

    def _take(self, text: str, tone: str) -> int:
        """Which reading of this sentence comes next: first those that are there, in an order of this talk, so that two talks do not begin with the same sound; then new ones."""
        if text not in self.takes:
            many = max(1, self.hands.readings(text, tone))
            self.takes[text] = self.rng.sample(range(many), many)
        n = self.readings.get(text, 0)
        return self.takes[text][n] if n < len(self.takes[text]) else n

    def _pick(self, what: str, **fill: str) -> str:
        """As `choose`; what was chosen ahead is taken, because its sound is there."""
        return self.picked.pop((what, *fill.values()), None) or self.choose(what, **fill)

    def _pick_ahead(self, what: str, **fill: str) -> None:
        key = (what, *fill.values())
        if key not in self.picked:
            self.picked[key] = self.choose(what, **fill)
        self._make(turns.lines([self.picked[key]], self.rng, pace=self.pace)[0])

    async def _thinks(self) -> None:
        await asyncio.sleep(THINKS)
        for what, id, why in rules.react("answer.preparing", self.pose(), self.mood, waited=THINKS):
            await self.send(React(type="react", what=what, id=id, why=why), b"")
        if self.manner:
            await asyncio.sleep(reactions.STILL_THINKS)
            self._shows(self.manner.thinks(self.now(), self.samples, self.pose()))

    # --- his small reactions (reactions.py), only for a page that reads them ---
    def _shows(self, reaction: Reaction | None) -> None:
        if reaction:
            self.log("reaction", reaction=reaction.reaction, phase=reaction.phase, emotion=reaction.emotion, turn=reaction.turn_id, clause=reaction.clause_id)
            self._task(self.send(reaction, b""))

    async def _heard_him(self) -> None:
        """A pause: "He heard you" on the page, as always. What he shows comes from the words, a moment later (`_decide`)."""
        self.first["sign"].append(round(self.listener.silent, 3))
        self.log("sign", sign="heard", silent=True, speaking=False)
        await self.send(CallNews(now="heard"), b"")

    async def _slow_ear(self) -> None:
        await asyncio.sleep(reactions.SLOW_EAR)
        self._shows(self.manner.pause(self.now(), self.samples, self.pose()))

    async def _silent_sign(self, after: float = 0.0, speaking: bool = False) -> None:
        """A nod, a look or a tilt of the head and "He heard you" on the page, 0.3 s after the voice stopped or `after` seconds later, never always the same. Never a sound: it
        may be a pause. `speaking`: now and then the head moves while the student still speaks, as people do."""
        silent = self.listener.silent
        if after:
            await asyncio.sleep(after)
            if self._speaks():  # he answers already: no look afterwards
                return
        what, _, expression, movement = self.signs.next(answer_of_student=self.asked_student, serious=self.mood == "serious", silent=True)
        self.log("sign", sign=what, silent=True, speaking=speaking)
        if not speaking:
            self.first["sign"].append(round(silent + after, 3))  # seconds since his voice stopped
            await self.send(CallNews(now="heard"), b"")
        await self.send(React(type="react", what="expression", id=expression, why=f"heard: {what}"), b"")
        if movement:
            for w, id, why in rules.react("student.speaks", self.pose(), self.mood):
                if w == "movement":
                    await self.send(React(type="react", what="movement", id=id, why=f"heard: {what}"), b"")

    async def _sign(self, turn: str, sound: bool) -> None:
        """At once: a look, a nod or a short sound; never the same twice in a row."""
        if self.manner:
            return  # he has reacted to the words already, while the pause still went on
        what, said, expression, movement = self.signs.next(answer_of_student=self.asked_student, serious=self.mood == "serious")
        self.log("sign", sign=what)
        await self.send(React(type="react", what="expression", id=expression, why=f"heard: {what}"), b"")
        if movement:
            for w, id, why in rules.react("student.speaks", self.pose(), self.mood):
                if w == "movement":
                    await self.send(React(type="react", what="movement", id=id, why=f"heard: {what}"), b"")
        if said and sound:
            await self._say(turn, [said], tone="sign", end=False)

    async def _go_on(self, turn: str, how: Literal["here", "again", "next"], say: list[str] = (), back: bool = False, answer: bool = False, after: bool = False,
                     last: list[str] = ()) -> None:
        """After the turn: what he says to it, then his thought again or the lesson. `back`: a sentence that leads back to the lesson. `after`: he has begun to speak already.
        `last`: the answer alone, for "say it again"."""
        thought, self.thought = self.thought, []
        cut, self.cut = self.cut, None
        if thought and cut and thought[0] is cut[0] and cut[1]:
            thought = thought[1:]  # most of the sentence was heard: the next whole thought. Else the sentence again, from its beginning
        if thought and not say:
            thought[0] = replace(thought[0], pause=0.05)  # after a short "okay" at once
        if say:  # a question of his that the student has answered meanwhile is not asked again
            thought = [line for line in thought if not line.text.rstrip().endswith("?")]
        lines = list(say)
        if answer:
            self.last = list(last or say)
        if thought and how != "next":
            back_to = thought[0].text.startswith((*turns.SAY["resume"], *map(self._in_kind, turns.SAY["resume"])))  # interrupted in "Where was I? Yes, ...": not a second one before it
            more = [Line(thought[0].text if back_to else self._joined(self.choose("resume"), thought[0].text), 0.55, thought[0].tone, thought[0].pace)] + thought[1:] if say else thought
            self.later = more if say else []  # interrupted in what comes first, he still comes back to it
            await self._say(turn, lines, end=False, answer=answer, after=after, then=more[0])
            self.later = []
            goes_on = "stop" in self.parts and self.lesson_waits and await asyncio.to_thread(self.hands.lessons) is not False
            await self._speak_lines(turn, more, keep=True, end=not goes_on)
            if say and answer and self.earlier[0]:  # he has finished his thought: "say that once more" means this one, not the word that he explained in between
                self.last_question, self.last = self.earlier
            if goes_on:  # until now he said "Let us go on with the lesson." after a second question, and the lesson stood still
                await self._lesson_goes_on(how)
            return
        if self.lesson_waits and await asyncio.to_thread(self.hands.lessons) is False:
            self.lesson_waits = False  # without a set he teaches nothing: the lesson stays where it stopped
        if self.lesson_waits:
            if say and how != "next" and self.owed and self.owed.first.done() and self.owed.turns < self.turns and (reply := self._reply_of(self.owed)).sure:
                self.known[self.owed.key] = reply.sentences  # the answer that he owes since a turn before: now, the lesson does not go on yet
                lines += [self.choose("to_before"), *reply.sentences]
                back, self.owed = True, None
            if back and say:
                lines.append(self.choose("back"))
            await self._say(turn, lines, end=False, answer=answer, after=after)
            return await self._lesson_goes_on(how if say or how != "again" else "here")
        await self._say(turn, lines, answer=answer, after=after)

    async def _lesson_goes_on(self, how: Literal["here", "again", "next"]) -> None:
        self.lesson_waits, self.lesson_runs = False, True
        await self.send(CallNews(now="speaking", lesson=how), b"")
        await self.send(Status(type="status", now="teaching"), b"")
        self.state = "quiet"
        self.log("lesson goes on", how=how)

    # --- his voice ---
    async def _say(self, turn: str, sentences: list[str], tone: str = "", end: bool = True, answer: bool = False, after: bool = False, pace: float = 0.0,
                   then: Line | None = None, manner: str = "") -> None:
        """`manner`: what the moment adds to the tone of these sentences. `after`: he has begun to speak in this turn already, so a short pause comes first. `pace`: else the one of this talk. `then`: what he says after it."""
        if not sentences:
            if end:
                await self._quiet()
            return
        made = turns.lines(sentences, self.rng, first=not after, pace=pace or self.pace)
        if tone:
            made = [Line(m.text, m.pause, tone) for m in made]
        if manner:
            made = [replace(m, manner=manner) for m in made]
        if pace >= SLOWER:
            made[0] = replace(made[0], pause=round(self.rng.uniform(0.16, 0.26), 2))  # the slow sentence follows its announcement at once
        elif answer and not after:
            made = self._alive(made)
        await self._speak_lines(turn, made, end=end, answer=answer, keep=answer, then=then)

    def _alive(self, made: list[Line]) -> list[Line]:
        """An explanation needs a moment, and not always the same one: a greeting comes faster. Now and then he says "Hm." before it, where that is there in his own voice."""
        if self.hums < HUMS and self.turns > self.hummed + 1 and self.rng.random() < HUM and self._is_ready("Hm.", "calm"):
            self.hums, self.hummed = self.hums + 1, self.turns
            return [Line("Hm.", 0.05, "sign"), replace(made[0], pause=round(self.rng.uniform(0.2, 0.35), 2)), *made[1:]]
        least, most = (0.0, 0.05) if "pause" in self.parts else (0.1, 0.5)  # with "pause" the moment has passed before already
        return [replace(made[0], pause=round(self.rng.uniform(least, most), 2)), *made[1:]]

    def _make(self, line: Line) -> asyncio.Future:
        """The sound of a sentence, made once, also when it was begun ahead. The same sentence later in the talk is another reading."""
        line = replace(line, text=self._in_kind(line.text))
        tone = self._tone(line)
        key = (line.text, tone, self._take(line.text, tone), line.pace)
        if key not in self.making:
            if len(self.making) > 30:  # what was begun ahead and never said
                for old in [k for k, f in self.making.items() if f.done()][:15]:
                    self.making.pop(old)
            self.making[key] = self._task(asyncio.to_thread(self._sound, *key))
        return self.making[key]

    def _sound(self, text: str, tone: str, take: int, pace: float) -> Spoken:
        """The voice, with soft ends; as slow as was asked, and never a sound that was heard before."""
        slow = pace >= SLOWER
        made = self.hands.speak(text, tone, take, 1.0 if slow else pace)
        if not made.sound:
            return slower(made, pace) if slow else made
        sound, rate = open_wav(made.sound)
        sound, less = trimmed(sound, rate)
        made = Spoken(wav(sound, rate), round(len(sound) / rate, 3), tuple((w, max(0.0, round(at - less, 3)), seconds) for w, at, seconds in made.words), made.stand_in)
        first, syllables = self.lengths.get(text), turns.syllables(text)
        if slow:  # against the sentence that was too fast; other words: against how he usually speaks
            usual = first or (syllables / float(np.median(self.rates)) if self.rates and syllables >= 4 else made.seconds)
            made = slower(made, min(1.45, max(1.0, SLOWER * usual / max(0.1, made.seconds))))
            sound, rate = open_wav(made.sound)
            rng = random.Random(text)
            sound, put = spaced(sound, rate, [(made.words[i][1] - 0.01, rng.uniform(*INSIDE)) for i in turns.places(text) if i < len(made.words)])
            made = Spoken(wav(sound, rate), round(len(sound) / rate, 3), tuple((w, round(at + sum(long for where, long in put if where <= at + 0.06), 3), seconds) for w, at, seconds in made.words),
                          made.stand_in)
        elif pace < 1.04 and turns.even_flow(text):
            self.rates.append(syllables / max(0.1, made.seconds))
        if (text, hash(made.sound)) in self.prints:
            made = slower(made, 1.04 if take % 2 else 0.96)
        self.prints.add((text, hash(made.sound)))
        sound, rate = open_wav(made.sound)
        return Spoken(wav(soft_ends(sound, rate), rate), round(len(sound) / rate, 3), made.words, made.stand_in)

    async def _speak_lines(self, turn: str, made: list[Line], end: bool = True, answer: bool = False, keep: bool = False, then: Line | None = None) -> None:
        """`keep`: a thought that he takes up again when he is interrupted in it. `then`: what comes after it, made meanwhile."""
        self.speaking = asyncio.current_task()
        plain = {self._in_kind(line.text): line.text for line in made}  # as it stands in turns.py: what he has asked with it
        made = [replace(line, text=self._in_kind(line.text)) for line in made]
        self.planned, self.saying, self.keeps = list(made), [], keep
        self.stood = 0.0
        self.state = "speaking"
        await self.send(CallNews(now="speaking"), b"")
        await self.send(Status(type="status", now="answering"), b"")
        try:
            if self.free_from:
                await self._free()
                self.free_from = 0.0
            heard_at = self._heard_until()
            for i, line in enumerate(made):
                mine, kinds = self._make(line), set()
                if line.pace >= SLOWER and self.readings.get(line.text) and not mine.done():  # "slower" comes at once: a new reading if it is there in time, else the one that was heard
                    await asyncio.wait({mine}, timeout=max(0.02, heard_at + line.pause - self._heard_until()))
                    if not mine.done():
                        mine = self._task(asyncio.to_thread(self._sound, line.text, line.tone, self.takes[line.text][0], line.pace))
                while not (await asyncio.wait({mine}, timeout=max(0.05, heard_at + line.pause + SOUND_BY - self._heard_until())))[0]:
                    if not (filled := self._in_kind(self._beginning("second", kinds))):  # his voice needs long for this sentence: "Let me think how to say it."
                        break
                    self.planned.insert(len(self.saying), Line(filled, 0.0, "sign"))
                    filler = self.planned[len(self.saying)]
                    heard_at = await self._utter(turn, i, filler, heard_at, self._make(filler))
                await asyncio.shield(mine)
                if following := made[i + 1] if i + 1 < len(made) else then:
                    self._make(following)  # the rest is made meanwhile
                heard_at = await self._utter(turn, i, line, heard_at, mine, answer and line.tone != "sign", plain.get(line.text, line.text))
            await self._until(heard_at)
        finally:
            if self.speaking is asyncio.current_task():
                self.speaking = None
                self.saying, self.planned = [], []
        if end:
            await self._quiet()

    async def _utter(self, turn: str, i: int, line: Line, heard_at: float, mine: asyncio.Future, answer: bool = False, plain: str = "") -> float:
        """One sentence goes to the page. When it has been heard; it comes back a little before that."""
        spoken = await asyncio.shield(mine)
        self.making = {k: f for k, f in self.making.items() if f is not mine}
        self.readings[line.text] = self.readings.get(line.text, 0) + 1
        if line.pace < 1.1:
            self.lengths.setdefault(line.text, spoken.seconds)
        begins = max(self._heard_until(), heard_at) + line.pause
        if line.pause:
            await self.send(Sound(type="sound", id=f"{turn}-{len(self.history)}-p{i}", at=0, seconds=line.pause, question=turn, silent=True), b"")
        if self.manner:
            start = self.sounded.get(turn, 0.0) + line.pause
            self.sounded[turn] = start + spoken.seconds
            if line.tone != "sign":  # "Hm.", "Let me see.": small enough by themselves
                made = self.manner.says(line.text, turn, start, begins, self.pose(), spoken.words, rate_of(spoken.sound) or RATE, unchecked=self.unchecked)
                if made:
                    await self.send(made, b"")  # before its sentence: the page and the live face know it when the sound begins
                    self.log("reaction", reaction=made.reaction, phase=made.phase, emotion=made.emotion, turn=made.turn_id, clause=made.clause_id)
        await self.send(Sound(type="sound", id=f"{turn}-{len(self.history)}-{i}", at=0, seconds=spoken.seconds, question=turn, text=line.text,
                              words=[{"word": w, "at": a, "seconds": s} for w, a, s in spoken.words], silent=not spoken.sound), spoken.sound)
        if "sound" in self.waiting_for:
            self.waiting_for.discard("sound")
            self.first["sound"].append(round(begins - self.voice_end, 3))
        if answer and "answer" in self.waiting_for:
            self.waiting_for.discard("answer")
            self.first["answer"].append(round(begins - self.voice_end, 3))
        self.saying.append((line, begins, spoken.seconds, spoken.words))
        self.history.append(Said("teacher", line.text, begins))
        self.log("says", text=line.text, at=round(begins + self.stood, 3), seconds=spoken.seconds, pause=line.pause, tone=line.tone, stand_in=spoken.stand_in, pace=line.pace, reading=self.readings[line.text])
        if line.tone != "sign":
            self.spoke = True
            self.asked_student = line.text.rstrip().endswith("?") or (plain or line.text) in turns.SAY["open"]  # "Ask me anything about our lesson.": now he waits for something too
            self.asked_name = "your name" in (plain or line.text).lower()
        await self._until(begins + spoken.seconds - AHEAD)
        return begins + spoken.seconds

    def _tone(self, line: Line) -> str:
        """After "slower" he reads as he reads numbers, with short pauses between the words."""
        if line.tone == "sign":
            return "question" if line.text.endswith("?") else "calm"
        tone = "numbers" if line.pace >= SLOWER and line.tone == "calm" else line.tone
        return f"{tone}+{line.manner}" if line.manner else tone

    async def _quiet(self) -> None:
        self.state = "quiet"
        self.log("the student's turn")
        await self.send(CallNews(now="waiting"), b"")
        for b in (s for what in turns.WAITING for s in turns.SAY[what]):  # a beginning that was heard gets a new reading while nobody waits
            if self.readings.get(b, 0) >= len(self.takes.get(b, [0])) and self.hands.ready(b, "calm"):
                self._make(Line(b, 0.0, "sign"))
        if self.asked_student and not self.ended:
            self.nudging = self._task(self._nudge())

    async def _nudge(self) -> None:
        """Nobody answers his question: a friendly word, twice at most; then he helps."""
        await asyncio.sleep(NUDGE)
        if self.listener.speaking or self.ended:
            return
        self.nudges += 1
        if self.about.asked and "manner" in self.parts:  # a question about his own things: once a friendly word, no hint and no second question
            if self.nudges == 1:
                await self._say("nudge1", [turns.SAY["nudge"][0]], tone="sign")
            return
        if self.nudges <= 2:
            self.log("nudge", n=self.nudges)
            asked = self.asked_student
            await self._say(f"nudge{self.nudges}", [self.choose("still" if self.owed else "nudge")], end=False)
            self.asked_student = asked
            self.nudging = self._task(self._nudge())
        elif not self.owed:
            self.log("nudge", n=self.nudges)
            self.asked_student = False
            await self._say("together", [self.choose("together"), *await self._open()] if not self.in_lesson else [self.choose("together")])

    # --- small things ---
    def _from_the_talk(self, w: list[str]) -> bool:
        """One of these words was said by him in this talk."""
        said = {x for s in self.history if s.who == "teacher" for x in turns.words(s.text) if len(x) > 2}
        return any(x in said for x in w)

    def _plausible(self, text: str) -> bool:
        """Something that he may ask back about: a question, or words that were said in this call. "Of name is my of" is not."""
        w = turns.words(text)
        known = {x for s in self.history if s.who == "teacher" for x in turns.words(s.text) if len(x) > 2}
        return bool(w) and (w[0] in turns.QUESTION_WORDS or sum(x in known for x in w) >= 2)

    def _speaks(self) -> bool:
        return self.speaking is not None and not self.speaking.done()

    def _deciding(self) -> bool:
        return self.deciding is not None and not self.deciding.done()

    def _task(self, work: Awaitable) -> asyncio.Task:
        task = asyncio.ensure_future(work)
        task.add_done_callback(_quietly)
        return task


def _quietly(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception():
        logging.getLogger("trainer.live.call").error("The call", exc_info=task.exception())
