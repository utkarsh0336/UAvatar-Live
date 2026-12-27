"""His talk with one person, as on a video call (ORDERS.md part 4, HIS TALK; docs/school/modules/M20.md, task 20.1).

The microphone of the page sends its sound all the time while the call is open; `Call.piece` gets every 20 ms. Then:
- He hears by himself that somebody begins and has finished (turns.py). A pause for thinking is no end: what was said so far tells how long he waits.
- He never speaks into a sentence: he answers only after the end of a turn. Interrupted, he is silent at once (the page fades him out by itself within
  0.25 s, the service stops sending), looks and listens, and afterwards takes up his thought again or lets it go. After a short "okay" into his sentence
  he goes on with the half that was not heard, never again from its first word.
- At once a small sign that he heard, never the same twice in a row. The answer is begun while the student's pause still goes on, and its first word is
  sent while the rest is still being made. Not there in time: a short beginning that was made before the talk ("Hm, let me see.").
- He never says a thing twice in the same way: a sentence that comes again is a new reading; "slower" is really slower, with longer pauses, and in simpler
  words where the knowledge has some. "What does that mean, the scale?" gets the word explained, not the sentence again.
- A name and a goodbye that the ear wrote a little wrongly are understood from their place in the talk.
- Short sentences with pauses and breath; numbers as people say them (the voice gets spoken.py); he remembers the name and what was asked, asks back
  when he did not understand, says honestly when he does not know, greets, says goodbye and finds the way back to the lesson.
- The knowledge comes through the one door (knowledge.py), with the avatar: only from the sets attached to him; without one he has no lessons yet.

The same class serves the live socket (talk.py) and the thirty invented students (students.py). It does not know which voice, ear and mind stand behind
`Hands`: his own voice, the ear and the language model on the rented GPU, or the practice ones of this PC.
"""
from __future__ import annotations

import asyncio
import random
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from pydantic import BaseModel

from ..contract.models import React, Sound, Status
from . import rules, turns
from .knowledge import Reply
from .sound import open_wav, soft_ends, trimmed, wav
from .speech import Spoken, slower
from .turns import FRAME, RATE, Line

WEAK = 0.7  # below this the ear's words do not decide that a sentence has ended
UNSURE, ASK_BACK = 0.2, 0.35  # how sure the ear is: below the first he asks again, below the second he asks if he understood right
HARD_END = 3.0  # seconds of silence: the turn is over in any case
THINKS = 1.0  # seconds without an answer: he looks as if he thinks
NUDGE = 6.0  # seconds of silence after his question to the student
AHEAD = 0.25  # seconds: a sentence is sent so long before it is to be heard
BEGIN_BY, BEGIN_AFTER = 1.4, 0.15  # seconds after the student's voice, and at least after the end of the turn: is the answer not there by then, he begins with a
# short sentence that is ready. Not sooner: a "Good question." before every answer would sound made
SLOWER, AGAIN, PATIENT = 1.18, 1.05, 1.06  # so many times as long: after "slower", said again, and everything else after somebody asked for it slower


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
    ready: Callable[[str, str], bool] = lambda text, tone: False
    """Was this sentence made before, so that it sounds at once?"""
    warm: Callable[[], object] = lambda: None
    """Loads everything before the first "Hello"."""


@dataclass
class Said:
    who: str  # "student" or "teacher"
    text: str
    at: float


@dataclass
class Record:
    """What happened, with the second of the call: for the measures, the tests and the recordings. Never a sound, never a name in a log."""

    events: list[tuple[float, str, dict]] = field(default_factory=list)

    def __call__(self, second: float, what: str, /, **data) -> None:
        self.events.append((round(second, 3), what, data))


class Call:
    def __init__(self, hands: Hands, send: Callable[[BaseModel, bytes], Awaitable[None]], *, teacher: str = "Eitan", mood: str = "cheerful",
                 in_lesson: bool = False, seed: int | None = None, pose: Callable[[], str] = lambda: "ready",
                 pass_on: Callable[[str, str], None] = lambda question, why: None, clock: Callable[[], float] = time.monotonic) -> None:
        self.hands, self.send, self.teacher, self.mood, self.in_lesson = hands, send, teacher, mood, in_lesson
        self.pose, self.pass_on, self.clock = pose, pass_on, clock
        self.rng = random.Random(seed)
        self.choose = turns.Choice(self.rng, {})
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
        self.saying: list[tuple[Line, float, float, tuple]] = []  # the lines of what he says now that were sent: line, when it is heard, how long, its words
        self.planned: list[Line] = []  # all lines of what he says now, also those not sent yet
        self.last: list[str] = []  # his last answer, for "say it again"
        self.lesson_waits = False  # the lesson was running when the student began
        self.confirm = ""  # "Do you mean ...?" was asked about this
        self.asked_student = False
        self.nudges = 0
        self.last_question = ""  # what it answered
        self.told_again = 0  # how often the last answer was said again
        self.pace = 1.0  # a little slower for the rest of the talk after "slower"
        self.keeps = False  # what he says now is a thought that he may take up again; a greeting is none
        self.cut: tuple[Line, str] | None = None  # the sentence in which he was interrupted, and the half of it that nobody heard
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
        what = self.listener.piece(piece)
        if what == "begins":
            self._task(self._begins())
        elif what == "pause" and not self._deciding():
            if not self.signed:  # at once, without a sound: he may only have heard a pause for thinking
                self.signed = True
                self._task(self._silent_sign())
            self.deciding = self._task(self._decide())
        elif what == "goes_on":
            self._task(self.send(CallNews(now="listening"), b""))
            pause = self.listener.paused_for
            if self.deciding and not self.deciding.done():
                self.deciding.cancel()
                if pause >= turns.QUICK:  # this student thinks aloud: more time next time. A short stop at a comma is no thinking
                    self.habit = min(turns.MORE, self.habit + 0.25)
                self.log("student goes on", after=round(pause, 2))
        elif self.listener.speaking and not self._deciding() and (self.listener.silent >= HARD_END or len(self.listener.turn) >= turns.LONGEST * RATE * 2 - FRAME * 2):
            self.deciding = self._task(self._decide())

    async def typed(self, text: str) -> None:
        """A typed sentence ends its turn at once."""
        await self._begins(typed=True)
        self.voice_end = self.now()
        self.working = self._task(self._turn(text, 1.0, 1.0))

    async def stopped(self, playing: bool) -> None:
        """The page has stopped the lesson for the student (it heard him first). `playing`: the lesson was running."""
        self.lesson_waits = self.lesson_waits or playing

    async def close(self) -> None:
        self.ended = True
        for task in (self.speaking, self.deciding, self.working, self.nudging):
            if task and not task.done():
                task.cancel()
        self.log("closed")

    # --- the turn of the student ---
    async def _begins(self, typed: bool = False) -> None:
        self.log("student begins", typed=typed)
        if self.nudging and not self.nudging.done():
            self.nudging.cancel()
        if self._speaks():
            self._hush()
            if not self.spoke and self.current:  # only his short beginning was heard: the student goes on with the same turn
                self.carry, self.thought = self.current, []
                self.log("same turn goes on")
        elif self.working and not self.working.done():
            self.working.cancel()  # he was still thinking about the last turn: the student says more, so it is one turn
            self.carry = self.current
            self.log("thinking dropped")
        self.state = "listening"
        await self.send(CallNews(now="listening"), b"")
        await self.send(Status(type="status", now="listening"), b"")
        for what, id, why in rules.react("student.speaks", self.pose(), self.mood):
            await self.send(React(type="react", what=what, id=id, why=why), b"")

    def _hush(self) -> None:
        """Silent at once. What he did not say yet, beginning with the sentence that was cut, is his thought for later."""
        at = self.now()
        heard = [one for one in self.saying if one[1] <= at]
        cut = heard[-1] if heard and at < heard[-1][1] + heard[-1][2] else None
        done = len(heard) - (1 if cut else 0)  # lines that were heard to their end
        rest = self.planned[done:]
        if self.keeps:
            self.thought = rest + self.thought
            self.cut = (cut[0], turns.rest_of(cut[0].text, cut[3], at - cut[1])) if cut else None
        self.speaking.cancel()
        self.saying = []
        self.log("hush", cut=cut[0].text if cut else "", kept=len(self.thought))
        self._task(self.send(CallNews(now="listening", hush=True), b""))

    async def _decide(self) -> None:
        """A pause: what was said so far tells how long he waits. A whole sentence: a short wait; "and", "the", "um": a long one."""
        sound = bytes(self.listener.turn)
        heard, sure = await asyncio.to_thread(self.hands.hear, sound) if len(sound) > turns.SHORTEST * RATE * 2 else ("", 0.0)
        wait = self._needed(heard or "", sure)
        self._ahead(heard or "", sure, wait)
        while self.listener.silent < wait and self.listener.speaking:
            await asyncio.sleep(0.02)
        if not self.listener.speaking:
            return
        voiced, size = self.listener.voiced, len(self.listener.turn) - self.listener.quiet * FRAME * 2
        self.voice_end = self.now() - self.listener.silent
        whole = self.listener.end()
        self.signed = False
        if size > len(sound) + FRAME * 4:  # more was said after the ear heard it
            heard, sure = await asyncio.to_thread(self.hands.hear, whole)
        if self.listener.paused_for < turns.QUICK:
            self.habit = max(0.0, self.habit - 0.1)  # he spoke without stopping to think: soon he waits no longer than for others
        self.log("student ends", waited=round(self.now() - self.voice_end, 2), heard=heard or "", sure=round(sure, 2))
        self.working = self._task(self._turn(heard or "", sure, voiced))

    def _needed(self, heard: str, sure: float) -> float:
        """How long this pause has to be until the turn is over."""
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
            wait = max(wait, turns.LONG + self.habit)  # the words of a weak ear do not tell the end of a sentence: the pause has to
        return wait

    def _ahead(self, heard: str, sure: float, wait: float) -> None:
        """The pause still goes on, and what was said sounds whole: the answer and the sound of its first sentence are begun now, so that they are there when the turn ends.
        If the student goes on, nobody hears anything of it."""
        if turns.needed(heard) > turns.NORMAL and wait > turns.NORMAL or sure < ASK_BACK or not turns.words(heard):
            return
        text = f"{self.carry} {heard}".strip()
        kind = turns.kind(text)
        if self.asked_name and not self.name:
            name, certain = turns.heard_name(heard)
            if name and certain and kind != "bye":
                self._pick_ahead("name", who=name)
            return
        if kind == "bye":
            self._pick_ahead("bye", name=self._comma_name())
        elif kind == "word" or kind == "question" and len(turns.words(text)) > 2:
            self._task(self._first(self._question(text)[0]))

    def _closing(self) -> bool:
        """The student has just thanked him, stopped him or said okay, and nothing was asked: a talk may end now."""
        return self.last_kind in ("stop", "thanks", "yes", "bye") and not self.asked_student

    def _question(self, text: str) -> tuple[str, str]:
        """What the knowledge is asked, and the word when the student asks about one of his words."""
        word = turns.word_in(text, {w for s in self.history[-12:] if s.who == "teacher" for w in turns.words(s.text)})
        return (f'What does the word "{word}" mean?' if word else text), word

    def _comma_name(self) -> str:
        return f", {self.name}" if self.name else ""

    async def _turn(self, text: str, sure: float, voiced: float) -> None:
        self.turns += 1
        turn = f"call{self.turns}"
        if self.carry and turns.kind(text) not in ("question", "name", "nothing", "word"):
            self.carry = ""  # "okay", "stop", "thank you": a word of its own, not the rest of the question before
        text = re.sub(r"\s+", " ", f"{self.carry} {text}").strip()
        self.current, self.carry, self.spoke, self.nudges = text, "", False, 0
        self.waiting_for = {"sound", "answer"}
        kind, w = turns.kind(text), turns.words(text)
        if kind == "nothing" or voiced < 0.1 or (voiced < turns.SHORTEST and sure < UNSURE and len(w) < 2):
            self.log("no turn", why="a short sound" if voiced < turns.SHORTEST else "no word understood")
            if kind == "nothing" and voiced >= 1.0:
                return await self._say(turn, [self.choose("unclear")])
            return await self._go_on(turn, "here")
        self.history.append(Said("student", text, self.now()))
        await self.send(CallNews(now="thinking", heard=text), b"")
        await self.send(Status(type="status", now="thinking"), b"")
        closing, self.last_kind = self._closing(), ""
        if turns.bye_like(text, closing):
            kind = "bye"
        if kind == "yes" and self.confirm:
            text, self.confirm, kind = self.confirm, "", "question"
        elif kind == "no" and self.confirm:
            self.confirm = ""
            return await self._say(turn, ["Then say it once more, please."])
        self.confirm = ""
        asks = w[0] in turns.QUESTION_WORDS or text.rstrip().endswith("?") or len(w) > 8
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
        if self.asked_name and not self.name and (kind == "name" or not asks and (kind in ("question", "no", "yes") or kind == "stop" and sure < WEAK)):  # the answer to "What is your name?"
            return await self._named(turn, text, sure)
        self.last_kind = kind
        if kind == "yes":
            if self.asked_student and not self.thought and not self.lesson_waits:
                return await self._say(turn, ["Good, then let us go on."])
            return await self._go_on(turn, "here")
        if kind == "stop":
            self.thought = []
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
            await self._say(turn, [self._pick("bye", name=self._comma_name())])
            self.ended = True
            await self.send(CallNews(now="ended"), b"")
            return
        if kind == "word":
            return await self._answer(turn, text)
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
            return await self._say(turn, [self.choose("mean", heard=text.rstrip("?.!"))])
        await self._answer(turn, text)

    async def _named(self, turn: str, text: str, sure: float) -> None:
        """The answer to "What is your name?", or a name that somebody says by himself. Never "I do not know that", and never twice "What was your name?"."""
        name, certain = turns.heard_name(text)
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
        lead = self.choose({"again": "again", "slower": "slower", "not_clear": "other_words"}[kind])
        if kind == "slower":
            self.pace = PATIENT
        if self.lesson_waits:
            self.thought = []
            return await self._go_on(turn, "again", [lead])
        told = [line.text for line in self.thought] if kind == "again" and self.thought else self.last or [line.text for line in self.thought]
        self.thought = []
        if not told:  # nothing was explained yet: his last sentence
            told = [next((s.text for s in reversed(self.history) if s.who == "teacher"), "I am here.")]
        self.told_again += 1
        other = None
        if self.last_question and self.last and (kind != "again" or self.told_again > 1):
            other = self._think(self.last_question, tuple(self.last))
        await self._say(turn, [lead], end=False)
        if other is not None:
            reply = await asyncio.shield(other)
            if reply.sure and reply.sentences and [turns.words(x) for x in reply.sentences] != [turns.words(x) for x in told]:
                told = reply.sentences
                self.last = list(told)
        await self._say(turn, told, answer=True, after=True, pace={"slower": SLOWER, "again": AGAIN}.get(kind, 0.0))

    def _think(self, question: str, before: tuple[str, ...] = ()) -> asyncio.Future:
        """The answer of the knowledge, looked for once: also when it was begun in the student's pause already."""
        key = (" ".join(turns.words(question)), before)
        if key not in self.thinking:
            said = [f"{'Student' if s.who == 'student' else self.teacher}: {s.text}" for s in self.history[-12:]]
            self.thinking[key] = self._task(asyncio.to_thread(self._look, question, said, *([list(before)] if before else [])))
        return self.thinking[key]

    def _look(self, question: str, said: list[str], *before: list[str]) -> Reply:
        """Not known: a second look without the first words, which the ear may have written wrongly ("felt a th and why do we ...")."""
        reply, rest = self.hands.think(question, said, *before), turns.without_lead(question)
        if not reply.sure and reply.kind == "about the lesson" and rest:
            second = self.hands.think(rest, said, *before)
            return second if second.sure else reply
        return reply

    async def _first(self, question: str) -> None:
        """The answer, and the sound of its first sentence."""
        reply = await asyncio.shield(self._think(question))
        if reply.sure and reply.sentences and (made := turns.lines(reply.sentences[:1], self.rng, pace=self.pace)):
            await asyncio.shield(self._make(made[0]))

    async def _answer(self, turn: str, text: str) -> None:
        await self._sign(turn, sound=False)  # the sign at once was silent; no "Mhm" that could fall into a pause: the first sound is the answer
        question, word = self._question(text)
        key = " ".join(turns.words(question))
        if key in self.known:
            sentences = [self.choose("said_before"), *self.known[key]]
            self.last_question, self.told_again = question, 0
            return await self._go_on(turn, "again", sentences, back=True, answer=True)
        first, thinking = self._task(self._first(question)), self._task(self._thinks())
        try:
            begun = await self._begin_with(turn, first, text, word)
            reply = await asyncio.shield(self._think(question))
        finally:
            thinking.cancel()
        self.thinking.pop((key, ()), None)
        if reply.sure and reply.sentences:
            self.known[key] = reply.sentences
            self.last_question, self.told_again = question, 0
            self.log("answer", sure=True, sentences=len(reply.sentences), word=word)
            return await self._go_on(turn, "here" if word else "again", reply.sentences, back=True, answer=True, after=begun)
        self.log("answer", sure=False, kind=reply.kind, word=word)
        if reply.kind == "about the lesson":
            lessons = await asyncio.to_thread(self.hands.lessons)
            if lessons is False:
                return await self._go_on(turn, "here", list(turns.SAY["no_lessons"]), answer=True, after=begun)
            if len(turns.words(text)) <= 2 and not word and not text.rstrip().endswith("?"):  # one word that means nothing here was heard wrongly: he asks back
                return await self._say(turn, [self.choose("unclear")], after=begun)
            honest = reply.sentences[:1] if reply.sentences and not any(c.isdigit() for c in reply.sentences[0]) else [self.choose("word_not_known" if word else "not_known")]
            self.pass_on(text, "not sure")
            return await self._go_on(turn, "again", [*honest, self.choose("passed_on")], back=True, answer=True, after=begun)
        self.pass_on(text, reply.kind)
        return await self._go_on(turn, "again", [self.choose(reply.kind), *([self.choose("passed_on")] if reply.kind == "personal" else [])], back=True, answer=True, after=begun)

    async def _begin_with(self, turn: str, first: asyncio.Future, text: str, word: str) -> bool:
        """The answer is not there in time: a short beginning that was made before the talk, each one once until all were heard. Never when the answer is ready anyway."""
        await asyncio.wait({first}, timeout=max(BEGIN_AFTER, BEGIN_BY - (self.now() - self.voice_end)))
        if first.done():
            return False
        echo = f"The {word}?"
        about = bool(word) or self._plausible(text)
        ready = [echo] if word and self._is_ready(echo, "question") else \
            [b for i, b in enumerate(turns.SAY["begin"]) if (i or about and not word) and self._is_ready(b, "calm")]
        if not ready:
            return False
        fewest = min(self.readings.get(b, 0) for b in ready)
        said = self.rng.choice([b for b in ready if self.readings.get(b, 0) == fewest])
        self.log("begins with", text=said)
        await self._speak_lines(turn, [Line(said, 0.0, "sign")], end=False)
        return True

    def _is_ready(self, text: str, tone: str) -> bool:
        take = self.readings.get(text, 0)
        made = self.making.get((text, tone, take, 1.0))
        return self.hands.ready(text, tone) if not take else made is not None and made.done()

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

    async def _silent_sign(self) -> None:
        """A nod, a look or a tilt of the head and "He heard you" on the page, about 0.3 s after the voice stopped. Never a sound: it may be a pause."""
        what, _, expression, movement = self.signs.next(answer_of_student=self.asked_student, serious=self.mood == "serious", silent=True)
        self.first["sign"].append(round(self.listener.silent, 3))  # seconds since his voice stopped
        self.log("sign", sign=what, silent=True)
        await self.send(CallNews(now="heard"), b"")
        await self.send(React(type="react", what="expression", id=expression, why=f"heard: {what}"), b"")
        if movement:
            for w, id, why in rules.react("student.speaks", self.pose(), self.mood):
                if w == "movement":
                    await self.send(React(type="react", what="movement", id=id, why=f"heard: {what}"), b"")

    async def _sign(self, turn: str, sound: bool) -> None:
        """At once: a look, a nod or a short sound; never the same twice in a row."""
        what, said, expression, movement = self.signs.next(answer_of_student=self.asked_student, serious=self.mood == "serious")
        self.log("sign", sign=what)
        await self.send(React(type="react", what="expression", id=expression, why=f"heard: {what}"), b"")
        if movement:
            for w, id, why in rules.react("student.speaks", self.pose(), self.mood):
                if w == "movement":
                    await self.send(React(type="react", what="movement", id=id, why=f"heard: {what}"), b"")
        if said and sound:
            await self._say(turn, [said], tone="sign", end=False)

    async def _go_on(self, turn: str, how: Literal["here", "again", "next"], say: list[str] = (), back: bool = False, answer: bool = False, after: bool = False) -> None:
        """After the turn: what he says to it, then his thought again or the lesson. `back`: a sentence that leads back to the lesson. `after`: he has begun to speak already."""
        thought, self.thought = self.thought, []
        cut, self.cut = self.cut, None
        if thought and cut and thought[0] is cut[0] and (not cut[1] or not say):
            # nearly all of the sentence was heard: he lets it go. Else, after a short "okay", only the half that nobody heard
            thought = ([Line(cut[1], 0.12, thought[0].tone, thought[0].pace)] if cut[1] else []) + thought[1:]
        if say:  # a question of his that the student has answered meanwhile is not asked again
            thought = [line for line in thought if not line.text.rstrip().endswith("?")]
        lines = list(say)
        if answer:
            self.last = list(say)
        if thought and how != "next":
            lead = [] if not say else [self.choose("resume")]
            await self._say(turn, lines, end=False, answer=answer, after=after)
            more = [Line(lead[0] + " " + thought[0].text[:1].lower() + thought[0].text[1:], 0.55, thought[0].tone, thought[0].pace)] + thought[1:] if lead else thought
            return await self._speak_lines(turn, more, keep=True)
        if self.lesson_waits and await asyncio.to_thread(self.hands.lessons) is False:
            self.lesson_waits = False  # without a set he teaches nothing: the lesson stays where it stopped
        if self.lesson_waits:
            if back and say:
                lines.append(self.choose("back"))
            await self._say(turn, lines, end=False, answer=answer, after=after)
            self.lesson_waits = False
            await self.send(CallNews(now="speaking", lesson=how if say or how != "again" else "here"), b"")
            await self.send(Status(type="status", now="teaching"), b"")
            self.state = "quiet"
            self.log("lesson goes on", how=how)
            return
        await self._say(turn, lines, answer=answer, after=after)

    # --- his voice ---
    async def _say(self, turn: str, sentences: list[str], tone: str = "", end: bool = True, answer: bool = False, after: bool = False, pace: float = 0.0) -> None:
        """`after`: he has begun to speak in this turn already, so a short pause comes first. `pace`: else the one of this talk."""
        if not sentences:
            if end:
                await self._quiet()
            return
        made = turns.lines(sentences, self.rng, first=not after, pace=pace or self.pace)
        if tone:
            made = [Line(m.text, m.pause, tone) for m in made]
        await self._speak_lines(turn, made, end=end, answer=answer, keep=answer)

    def _make(self, line: Line) -> asyncio.Future:
        """The sound of a sentence, made once, also when it was begun ahead. The same sentence later in the talk is another reading."""
        take = self.readings.get(line.text, 0)
        key = (line.text, self._tone(line), take, line.pace)
        if key not in self.making:
            if len(self.making) > 30:  # what was begun ahead and never said
                for old in [k for k, f in self.making.items() if f.done()][:15]:
                    self.making.pop(old)
            self.making[key] = self._task(asyncio.to_thread(self._sound, *key))
        return self.making[key]

    def _sound(self, text: str, tone: str, take: int, pace: float) -> Spoken:
        """The voice, with soft ends; as slow as was asked, and never a sound that was heard before."""
        made = self.hands.speak(text, tone, take, pace)
        if not made.sound:
            return made
        first, syllables = self.lengths.get(text), turns.syllables(text)
        if pace >= SLOWER and not first and self.rates and syllables >= 4:  # other words: slower than he usually speaks, not only than he would have said this
            made = slower(made, min(1.1, max(1.0, syllables / float(np.median(self.rates)) * SLOWER / max(0.1, made.seconds))))
        elif pace < 1.04 and turns.even_flow(text):
            self.rates.append(syllables / max(0.1, made.seconds))
        if pace >= SLOWER and first and made.seconds < (SLOWER - 0.03) * first:
            made = slower(made, min(1.3, SLOWER * first / made.seconds))
        if (text, hash(made.sound)) in self.prints:
            made = slower(made, 1.04 if take % 2 else 0.96)
        self.prints.add((text, hash(made.sound)))
        sound, rate = open_wav(made.sound)
        sound, less = trimmed(sound, rate)
        words = tuple((w, max(0.0, round(at - less, 3)), seconds) for w, at, seconds in made.words)
        return Spoken(wav(soft_ends(sound, rate), rate), round(len(sound) / rate, 3), words, made.stand_in)

    async def _speak_lines(self, turn: str, made: list[Line], end: bool = True, answer: bool = False, keep: bool = False) -> None:
        """`keep`: a thought that he takes up again when he is interrupted in it."""
        self.speaking = asyncio.current_task()
        self.planned, self.saying, self.keeps = made, [], keep
        self.state = "speaking"
        await self.send(CallNews(now="speaking"), b"")
        await self.send(Status(type="status", now="answering"), b"")
        try:
            heard_at = self.now()
            for i, line in enumerate(made):
                mine = self._make(line)
                spoken = await asyncio.shield(mine)
                self.making = {k: f for k, f in self.making.items() if f is not mine}
                self.readings[line.text] = self.readings.get(line.text, 0) + 1
                if line.pace < 1.1:
                    self.lengths.setdefault(line.text, spoken.seconds)
                if i + 1 < len(made):
                    self._make(made[i + 1])  # the rest is made meanwhile
                begins = max(self.now(), heard_at) + line.pause
                if line.pause:
                    await self.send(Sound(type="sound", id=f"{turn}-p{i}", at=0, seconds=line.pause, question=turn, silent=True), b"")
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
                self.log("says", text=line.text, at=round(begins, 3), seconds=spoken.seconds, pause=line.pause, tone=line.tone, stand_in=spoken.stand_in, pace=line.pace, reading=self.readings[line.text])
                heard_at = begins + spoken.seconds
                if line.tone != "sign":
                    self.spoke = True
                    self.asked_student = line.text.rstrip().endswith("?")
                    self.asked_name = "your name" in line.text.lower()
                wait = heard_at - self.now() - AHEAD
                if wait > 0:
                    await asyncio.sleep(wait)
            if (wait := heard_at - self.now()) > 0:
                await asyncio.sleep(wait)
        finally:
            if self.speaking is asyncio.current_task():
                self.speaking = None
                self.saying, self.planned = [], []
        if end:
            await self._quiet()

    def _tone(self, line: Line) -> str:
        """After "slower" he reads as he reads numbers, with short pauses between the words."""
        if line.tone == "sign":
            return "question" if line.text.endswith("?") else "calm"
        return "numbers" if line.pace >= SLOWER and line.tone == "calm" else line.tone

    async def _quiet(self) -> None:
        self.state = "quiet"
        await self.send(CallNews(now="waiting"), b"")
        for b in turns.SAY["begin"]:  # a beginning that was heard gets a new reading while nobody waits
            if self.readings.get(b) and self.hands.ready(b, "calm"):
                self._make(Line(b, 0.0, "sign"))
        if self.asked_student and not self.ended:
            self.nudging = self._task(self._nudge())

    async def _nudge(self) -> None:
        """Nobody answers his question: a friendly word, twice at most; then he helps."""
        await asyncio.sleep(NUDGE)
        if self.listener.speaking or self.ended:
            return
        self.nudges += 1
        if self.nudges <= 2:
            self.log("nudge", n=self.nudges)
            asked = self.asked_student
            await self._say(f"nudge{self.nudges}", [self.choose("nudge")], end=False)
            self.asked_student = asked
            self.nudging = self._task(self._nudge())
        else:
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
        import logging
        logging.getLogger("trainer.live.call").error("The call", exc_info=task.exception())
