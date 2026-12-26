"""His talk with one person, as on a video call (ORDERS.md part 4, HIS TALK; docs/school/modules/M20.md, task 20.1).

The microphone of the page sends its sound all the time while the call is open; `Call.piece` gets every 20 ms. Then:
- He hears by himself that somebody begins and has finished (turns.py). A pause for thinking is no end: what was said so far tells how long he waits.
- He never speaks into a sentence: he answers only after the end of a turn. Interrupted, he is silent at once (the page fades him out by itself within
  0.25 s, the service stops sending), looks and listens, and afterwards takes up his thought again or lets it go.
- At once a small sign that he heard, never the same twice in a row. The first word of the answer is sent while the rest is still being made.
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

from pydantic import BaseModel

from ..contract.models import React, Sound, Status
from . import rules, turns
from .knowledge import Reply
from .speech import Spoken
from .turns import FRAME, RATE, Line

WEAK = 0.75  # below this the ear's words do not decide that a sentence has ended
UNSURE, ASK_BACK = 0.2, 0.35  # how sure the ear is: below the first he asks again, below the second he asks if he understood right
HARD_END = 3.0  # seconds of silence: the turn is over in any case
THINKS = 1.0  # seconds without an answer: he looks as if he thinks
NUDGE = 6.0  # seconds of silence after his question to the student
AHEAD = 0.25  # seconds: a sentence is sent so long before it is to be heard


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
    think: Callable[[str, list[str]], Reply]
    """The question and what was said in the call so far."""
    speak: Callable[[str, str], Spoken]
    """A sentence and its tone."""
    lessons: Callable[[], bool | None] = lambda: True
    """Has the knowledge admin attached a set to him? None: not known."""
    practice: str = ""
    voice: str = ""
    door: str = ""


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
        self.saying: list[tuple[Line, float, float]] = []  # the lines of what he says now that were sent: line, when it is heard, how long
        self.planned: list[Line] = []  # all lines of what he says now, also those not sent yet
        self.last: list[str] = []  # his last answer, for "say it again"
        self.lesson_waits = False  # the lesson was running when the student began
        self.confirm = ""  # "Do you mean ...?" was asked about this
        self.asked_student = False
        self.nudges = 0
        self.rate = 0  # slower after "slower"
        self.ended = False
        self.voice_end = 0.0  # when the voice of the last turn ended
        self.first = {"sign": [], "sound": [], "answer": []}  # seconds after the voice of the student ended, for the measures
        self.signed = False  # the silent sign of this turn was given
        self.last_kind = ""  # the kind of the last turn of the student
        self.waiting_for = set()  # what of the turn has not been measured yet
        self.current = self.carry = ""  # the words of the turn that he works on; those of a turn that the student went on with
        self.spoke = False  # more than the small sign has been said to this turn
        self.asked_name = False
        self.name_asked = 0  # how often he asked again for the name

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
            pause = (turns.PAUSE + 0.0) * FRAME / RATE
            if self.deciding and not self.deciding.done():
                self.deciding.cancel()
                self.habit = min(turns.MORE, self.habit + 0.25)  # this student thinks aloud: more time next time
                self.log("student goes on", after=pause)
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
            if not self.spoke and self.current:  # only his small sign was heard: the student goes on with the same turn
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
        heard = [(line, begins, seconds) for line, begins, seconds in self.saying if begins <= at]
        cut = heard[-1] if heard and at < heard[-1][1] + heard[-1][2] else None
        done = len(heard) - (1 if cut else 0)  # lines that were heard to their end
        rest = self.planned[done:]
        if self.planned and self.planned[0].tone != "sign":
            self.thought = rest + self.thought
        self.speaking.cancel()
        self.saying = []
        self.log("hush", cut=cut[0].text if cut else "", kept=len(self.thought))
        self._task(self.send(CallNews(now="listening", hush=True), b""))

    async def _decide(self) -> None:
        """A pause: what was said so far tells how long he waits. A whole sentence: a short wait; "and", "the", "um": a long one."""
        sound = bytes(self.listener.turn)
        heard, sure = await asyncio.to_thread(self.hands.hear, sound) if len(sound) > turns.SHORTEST * RATE * 2 else ("", 0.0)
        wait = turns.needed(heard or "", self.habit)
        if sure < WEAK and turns.kind(heard or "") not in ("bye", "yes", "no", "stop", "hello", "thanks"):
            wait = max(wait, turns.LONG + self.habit)  # the words of a weak ear do not tell the end of a sentence: the pause has to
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
        self.log("student ends", waited=round(wait, 2), heard=heard or "", sure=round(sure, 2))
        self.working = self._task(self._turn(heard or "", sure, voiced))

    async def _turn(self, text: str, sure: float, voiced: float) -> None:
        self.turns += 1
        turn = f"call{self.turns}"
        if self.carry and turns.kind(text) not in ("question", "name", "nothing"):
            self.carry = ""  # "okay", "stop", "thank you": a word of its own, not the rest of the question before
        text = re.sub(r"\s+", " ", f"{self.carry} {text}").strip()
        self.current, self.carry, self.spoke, self.nudges = text, "", False, 0
        self.waiting_for = {"sound", "answer"}
        kind = turns.kind(text)
        w = turns.words(text)
        if kind == "thanks" and len([x for x in w if x not in ("thank", "thanks", "you", "very", "much")]) in (1, 2) and sure < WEAK:
            kind = "bye"  # "thank U5", "thanks by": a weak ear at the end of a talk; thanks and a short word is a goodbye
        elif self.last_kind == "thanks" and len(w) <= 2 and kind in ("question", "yes", "nothing") and sure < WEAK and voiced >= 0.1:
            kind = "bye"  # "Bye." heard as "five" right after a thank-you
        self.last_kind = kind
        if kind == "nothing" or voiced < 0.1 or (voiced < turns.SHORTEST and sure < UNSURE and len(turns.words(text)) < 2):
            self.log("no turn", why="a short sound" if voiced < turns.SHORTEST else "no word understood")
            if kind == "nothing" and voiced >= 1.0:
                return await self._say(turn, [self.choose("unclear")])
            return await self._go_on(turn, "here")
        self.history.append(Said("student", text, self.now()))
        await self.send(CallNews(now="thinking", heard=text), b"")
        await self.send(Status(type="status", now="thinking"), b"")
        if kind == "yes" and self.confirm:
            text, self.confirm, kind = self.confirm, "", "question"
        elif kind == "no" and self.confirm:
            self.confirm = ""
            return await self._say(turn, ["Then say it once more, please."])
        self.confirm = ""
        name = f", {self.name}" if self.name else ""
        if kind == "yes":
            if self.asked_student and not self.thought and not self.lesson_waits:
                return await self._say(turn, ["Good, then let us go on."])
            return await self._go_on(turn, "here")
        if kind == "stop":
            self.thought = []
            await self._sign(turn, sound=False)
            return await self._go_on(turn, "next", [self.choose("stop")])
        if kind == "again":
            again, self.thought = (self.last or [s.text for s in self.thought]), []
            if self.lesson_waits:
                return await self._go_on(turn, "again", [self.choose("again")])
            return await self._say(turn, [self.choose("again"), *again])
        if kind == "slower":
            self.rate -= 1
            return await self._go_on(turn, "again", [self.choose("slower")])
        if kind == "hello":
            first = not any(s.who == "student" and turns.kind(s.text) == "hello" for s in self.history[:-1])
            hello = self.choose("hello" if first else "hello_again", name=name, teacher=self.teacher)
            return await self._go_on(turn, "here", [hello] if self.thought or self.lesson_waits else [hello, self.choose("open")])
        if kind == "question" and self.asked_name and 1 <= len(turns.words(text)) <= 2 and not self.name:
            kind, text = "name", f"My name is {turns.words(text)[-1]}"  # "Rami." after "What is your name?"
        if kind == "name":
            self.name = turns.name_in(text)
            if not self.name and self.name_asked < 2:
                self.name_asked += 1
                return await self._say(turn, [self.choose("name_again")])
            if not self.name:
                self.asked_name = False
                return await self._say(turn, ["Never mind.", self.choose("open")])
            rest = text[turns.NAME.search(text).end():].strip(" ,.")
            if len(turns.words(rest)) >= 3:  # "I am Dana, and why do we ...": the question too
                await self._say(turn, [self.choose("name", who=self.name)], end=False)
                return await self._answer(turn, rest, sure)
            return await self._go_on(turn, "here", [self.choose("name", who=self.name)] + ([] if self.thought or self.lesson_waits else [self.choose("open")]))
        if kind == "thanks":
            return await self._go_on(turn, "here", [self.choose("thanks")])
        if kind == "bye":
            self.thought, self.lesson_waits = [], False
            await self._say(turn, [self.choose("bye", name=name)])
            self.ended = True
            await self.send(CallNews(now="ended"), b"")
            return
        w = turns.words(text)
        if self.asked_name and not self.name and w and w[0] not in turns.QUESTION_WORDS and (len(w) <= 4 or "name" in w) and (sure < ASK_BACK or "name" in w):
            self.name_asked += 1
            if self.name_asked > 2:  # twice is enough: on without the name
                self.asked_name = False
                return await self._say(turn, ["Never mind.", self.choose("open")])
            return await self._say(turn, [self.choose("name_again")])  # the answer to "What is your name?" was not understood
        if sure < ASK_BACK and voiced < 0.8 and not self.asked_student:
            await self._sign(turn, sound=True)  # a short word after his explanation, "okay": like "mhm" on a call, no question back
            return await self._go_on(turn, "here")
        if sure < UNSURE or (sure < ASK_BACK and (len(w) < 3 or not self._plausible(text))):
            return await self._say(turn, [self.choose("unclear")])
        if sure < ASK_BACK:
            self.confirm = text
            return await self._say(turn, [self.choose("mean", heard=text.rstrip("?.!"))])
        await self._answer(turn, text, sure)

    async def _answer(self, turn: str, text: str, sure: float) -> None:
        await self._sign(turn, sound=True)
        key = " ".join(turns.words(text))
        if key in self.known:
            sentences = [self.choose("said_before"), *self.known[key]]
            return await self._go_on(turn, "again", sentences, back=True, answer=True)
        said = [f"{'Student' if s.who == 'student' else self.teacher}: {s.text}" for s in self.history[-12:]]
        thinking = self._task(self._thinks())
        try:
            reply = await asyncio.to_thread(self.hands.think, text, said)
        finally:
            thinking.cancel()
        if reply.sure and reply.sentences:
            self.known[key] = reply.sentences
            self.log("answer", sure=True, sentences=len(reply.sentences))
            return await self._go_on(turn, "again", reply.sentences, back=True, answer=True)
        self.log("answer", sure=False, kind=reply.kind)
        if reply.kind == "about the lesson":
            lessons = await asyncio.to_thread(self.hands.lessons)
            if lessons is False:
                return await self._go_on(turn, "here", list(turns.SAY["no_lessons"]), answer=True)
            honest = reply.sentences[:1] if reply.sentences and not any(c.isdigit() for c in reply.sentences[0]) else [self.choose("not_known")]
            self.pass_on(text, "not sure")
            return await self._go_on(turn, "again", [*honest, self.choose("passed_on")], back=True, answer=True)
        self.pass_on(text, reply.kind)
        return await self._go_on(turn, "again", [self.choose(reply.kind), *([self.choose("passed_on")] if reply.kind == "personal" else [])], back=True, answer=True)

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

    async def _go_on(self, turn: str, how: Literal["here", "again", "next"], say: list[str] = (), back: bool = False, answer: bool = False) -> None:
        """After the turn: what he says to it, then his thought again or the lesson. `back`: a sentence that leads back to the lesson."""
        thought, self.thought = self.thought, []
        if say:  # a question of his that the student has answered meanwhile is not asked again
            thought = [line for line in thought if not line.text.rstrip().endswith("?")]
        lines = list(say)
        if answer:
            self.last = list(say)
        if thought and how != "next":
            lead = [] if not say else [self.choose("resume")]
            await self._say(turn, lines, end=False, answer=answer)
            more = [Line(lead[0] + " " + thought[0].text[:1].lower() + thought[0].text[1:], 0.4, thought[0].tone)] + thought[1:] if lead else thought
            return await self._speak_lines(turn, more)
        if self.lesson_waits and await asyncio.to_thread(self.hands.lessons) is False:
            self.lesson_waits = False  # without a set he teaches nothing: the lesson stays where it stopped
        if self.lesson_waits:
            if back and say:
                lines.append(self.choose("back"))
            await self._say(turn, lines, end=False, answer=answer)
            self.lesson_waits = False
            await self.send(CallNews(now="speaking", lesson=how if say or how != "again" else "here"), b"")
            await self.send(Status(type="status", now="teaching"), b"")
            self.state = "quiet"
            self.log("lesson goes on", how=how)
            return
        await self._say(turn, lines, answer=answer)

    # --- his voice ---
    async def _say(self, turn: str, sentences: list[str], tone: str = "", end: bool = True, answer: bool = False) -> None:
        if not sentences:
            if end:
                await self._quiet()
            return
        made = turns.lines(sentences, self.rng)
        if tone:
            made = [Line(m.text, m.pause, tone) for m in made]
        await self._speak_lines(turn, made, end=end, answer=answer)

    async def _speak_lines(self, turn: str, made: list[Line], end: bool = True, answer: bool = False) -> None:
        self.speaking = asyncio.current_task()
        self.planned, self.saying = made, []
        self.state = "speaking"
        await self.send(CallNews(now="speaking"), b"")
        await self.send(Status(type="status", now="answering"), b"")
        try:
            nxt = asyncio.ensure_future(asyncio.to_thread(self.hands.speak, made[0].text, self._tone(made[0])))
            heard_at = self.now()
            for i, line in enumerate(made):
                spoken = await nxt
                if i + 1 < len(made):
                    nxt = asyncio.ensure_future(asyncio.to_thread(self.hands.speak, made[i + 1].text, self._tone(made[i + 1])))  # the rest is made meanwhile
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
                self.saying.append((line, begins, spoken.seconds))
                self.history.append(Said("teacher", line.text, begins))
                self.log("says", text=line.text, at=round(begins, 3), seconds=spoken.seconds, pause=line.pause, tone=line.tone, stand_in=spoken.stand_in)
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
        except asyncio.CancelledError:
            if not nxt.done():
                nxt.cancel()
            raise
        finally:
            if self.speaking is asyncio.current_task():
                self.speaking = None
                self.saying, self.planned = [], []
        if end:
            await self._quiet()

    def _tone(self, line: Line) -> str:
        return "numbers" if self.rate < 0 and line.tone != "sign" else line.tone if line.tone != "sign" else "calm"

    async def _quiet(self) -> None:
        self.state = "quiet"
        await self.send(CallNews(now="waiting"), b"")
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
            await self._say("together", [self.choose("together"), self.choose("open")] if not self.in_lesson else [self.choose("together")])

    # --- small things ---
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
