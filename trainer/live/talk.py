"""One question in the live lesson, from "stop" to "go on" (PLAN.md, section 11).

The browser has stopped already. Then: listen, a ready sentence at once, the answer sentence by sentence, the side note, "Is it clear now?". Not clear:
another way with a new example, twice at most, then the human teacher. Then on with the next stroke. More questions wait in a queue. What he cannot
answer goes on the list for the human teacher: only the words of the question and the place in the lesson, never a sound and never a name.
"""
from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from ..contract.models import Answer, At, Clear, FromServer, LiveProblem, Problem, Question, React, SideNote, Sound, Status, View
from . import knowledge as contents
from . import danger, frame, interaction, language, mixed, reactions, rules, turns
from .call import Call, CallNews, Hands
from .sentences import ALWAYS, ANOTHER_WAY, CLEAR, GO_ON, NOT_HEARD, READY, TO_THE_TEACHER, manner_of, tone_of
from .session import Session
from .speech import MOST_SOUND, Speech, Spoken, many_languages
from .two_ears import TwoEars

ANOTHER_WAYS = 2
WAIT_FOR_CLEAR = 12.0  # after his last word: nobody says anything, so he goes on
MOST_WAITING = 10


RESTS = "The lesson waits. Press “Go on” when you want to go on."  # after a call for help


def prepare(speech: Speech, not_sure: str, mood: str = "cheerful") -> None:
    for text in (*ALWAYS, not_sure):
        speech.keep(text, tone_of(text, mood=mood))


@dataclass
class Waiting:
    id: str
    at: At
    text: str = ""
    sound: bytes = b""


class Talk:
    def __init__(self, session: Session, source: contents.Knowledge, speech: Speech, send: Callable[[FromServer, bytes], Awaitable[None]],
                 pass_on: Callable[[str, str, str], None], has: reactions.Has | None = None) -> None:
        """`has`: the expressions and movements of this avatar, for his small reactions (reactions.py)."""
        self.session, self.source, self.speech, self.send, self.pass_on, self.has = session, source, speech, send, pass_on, has
        self.queue: deque[Waiting] = deque()
        self.speaks: tuple[Question, bytearray] | None = None  # a student is speaking now
        self.task: asyncio.Task | None = None
        self.said = 0  # sounds so far
        self.asked = 0  # questions so far: the ready sentences take turns
        self.tongue = "en"  # of the question that was typed or asked with the button held down (part "languages")
        self.ears: TwoEars | None = None
        self.rests = False  # somebody has called for help: the lesson waits until "Go on" is pressed
        self.wants: asyncio.Future[bool] | None = None
        self.now = ""
        self.lasts = 0.0  # seconds of sound that were sent since the last question to the student
        self.call: Call | None = None  # the talk as on a video call, while the page has it open (call.py)
        self.rest = b""  # of the microphone, less than one piece
        # Which avatar asks the door for contents: the service gives its id to `pass_on` (service/avatars.py), and that is its name in module 1.
        self.avatar = str(getattr(pass_on, "args", ("",))[0] or "")
        self._lessons: bool | None = None

    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    async def question(self, m: Question) -> None:
        if m.sound == "begins":
            if not self.speech.there():
                return await self.tell(LiveProblem(type="problem", problem=Problem(say="This device cannot hear. Type your question, please.")))
            self.speaks = (m, bytearray())
            await self.status("listening")
            return await self.body("student.speaks", m.at)
        if m.sound == "ends":
            if self.speaks is None or self.speaks[0].id != m.id:
                return
            sound, self.speaks = bytes(self.speaks[1]), None
            return await self.take(Waiting(m.id, m.at, sound=sound or b"\0\0"))
        if m.text.strip():
            await self.take(Waiting(m.id, m.at, text=m.text))

    def hears(self, piece: bytes) -> None:
        piece = piece[:MOST_SOUND]  # a page sends 20 ms at a time; more would hold up every other line
        if self.call:  # the microphone is open all the time: every 20 ms to the call
            data, size = self.rest + piece, turns_frame()
            whole = len(data) // size * size
            for i in range(0, whole, size):
                self.call.piece(data[i:i + size])
            self.rest = data[whole:]
            return
        if self.speaks and len(self.speaks[1]) < MOST_SOUND:
            self.speaks[1].extend(piece)

    # --- the talk as on a video call ---
    async def talks(self, m: dict) -> None:
        """A message of the page for the call: open, close, stopped (the page stopped the lesson for the student), typed."""
        what = m.get("what")
        if m.get("type") == "soft":
            if self.call:
                self.call.soft(bool(m.get("silent")), bool(m.get("playing")))
            return
        if what == "open":
            if self.call:
                await self.call.close()
            hands = self._hands(bool(m.get("lesson", True)))
            await asyncio.to_thread(hands.lessons)  # the door says in its first answer what it is
            hands.door = contents.door_of(self.source)
            self.call = Call(hands, self.send, teacher=self.session.lesson.teacher, mood=self.session.lesson.mood, in_lesson=bool(m.get("lesson", True)),
                             pose=lambda: self.session.pose_at(self.session.stroke) if self.session.stroke else "ready",
                             pass_on=lambda question, why: self.pass_on(question, self.session.stroke.step if self.session.stroke else "", why), manner=self._manner(m), home=self.session.lesson.language, parts=interaction.agreed(m), grown=interaction.grown())
            await self.call.open(greet=bool(m.get("greet", False)))
            self.warming = asyncio.ensure_future(asyncio.to_thread(self._rest_ready, self.call))  # what he says around his answers is made beside the talk
        elif self.call is None:
            return
        elif what == "ping":  # the page asks every second whether the service is still there; a proxy may hold a socket open after the service is gone
            await self.send(CallNews(now="open", pong=True), b"")
        elif what == "close":
            await self.call.close()
            self.call = None
        elif what == "stopped":
            await self.call.stopped(bool(m.get("playing")))
        elif what == "typed" and str(m.get("text", "")).strip():
            await self.call.typed(str(m["text"])[:contents.MOST_QUESTION])

    def _manner(self, m: dict) -> reactions.Manner | None:
        """Only with the switch, and only for a page that says with "open" that it reads them: {"reactions": 1, "session": "<its name for this talk>"}."""
        name = m.get("session")
        if not reactions.on() or m.get("reactions") != 1 or not isinstance(name, str) or not 0 < len(name) <= 64:
            return None
        return reactions.Manner(name, self.session.lesson.mood, has=self.has)

    def _rest_ready(self, call: Call) -> None:
        """In a thread of its own; it ends with the talk, also when the page is only closed."""
        here = lambda: self.call is call and not call.ended  # noqa: E731
        call.hands.warm()
        for text in turns.FIXED:
            while here() and (call.state != "quiet" or call.listener.speaking):
                time.sleep(0.1)  # nobody waits for his answer because of it
            if not here() or not self.speech.there():
                return
            if not call.hands.ready(text, "calm"):
                self.speech.keep(text, tone_of(text, mood=self.session.lesson.mood))

    def _hands(self, in_lesson: bool = True) -> Hands:
        lesson = self.session.lesson

        def lesson_says() -> list[str]:
            """In the lesson only what was said until now; in a talk alone, the whole lesson."""
            if lessons() is False:
                return []
            place, _ = self._place(self.session.stroke or At(step=lesson.steps[0].id, part=0, stroke=0))
            return place.said + ([] if in_lesson else place.later)

        def think(question: str, said: list[str], before: list[str] = ()) -> contents.Reply:
            at = self.session.stroke or At(step=lesson.steps[0].id, part=0, stroke=0)
            place, sums = self._place(at)
            place = place.model_copy(update={"said": [*place.said, *said]})
            asked = contents.Asked(question=question, place=place, language=lesson.language, avatar=self.avatar, before=list(before))
            return contents.answer(self.source, asked, sums)

        def lessons() -> bool | None:
            if self._lessons is None:
                self._lessons = contents.has_lessons(self.source, self.avatar, lesson.language, lesson.title)
            return self._lessons

        def hear(sound: bytes) -> tuple[str | None, float]:
            return self.speech.hear_sure(sound, f"A lesson: {lesson.title}.")

        parts, guess, reads, heard_in = interaction.parts(), self.speech.guess, lambda text: None, lambda: ""
        if "languages" in parts and lesson.language in language.LANGUAGES and many_languages():
            ears = TwoEars(lambda sound: self.speech.hear_how(sound, f"A lesson: {lesson.title}."), self.speech.mixed, f"A lesson: {lesson.title}.")
            hear, guess, reads, heard_in = ears.hear, lambda sound: self.speech.guess(sound, ears.last), ears.reads, lambda: ears.last

        def toned(text: str, tone: str) -> str:
            base, manner = manner_of(tone)
            base = tone_of(text, mood=lesson.mood) if base == "calm" else base
            return f"{base}+{manner}" if manner else base

        def warm() -> dict | None:
            """Before his first "Hello": everything is loaded, and his short beginnings are there."""
            if not self.speech.there():
                return None
            if "listen" in parts:
                self.speech.guess(bytes(16000))  # its ear for the face is loaded too
            if "languages" in parts:
                self.speech.mixed(bytes(16000))
            first = [t for t in ("What is your name?", *(t for what in turns.WAITING for t in turns.SAY[what])) if not self.speech.ready(t, toned(t, "calm"))]
            return self.speech.warm_talk(first, lesson.mood) if first else None

        practice = [p for p in (self.speech.practice(), "the knowledge of this PC" if self.source.name == "local" else "") if p]
        return Hands(hear=hear, guess=guess if "listen" in parts else None, think=think, speak=lambda text, tone, take=0, pace=1.0: self.speech.speak(text, toned(text, tone), take=take, pace=pace),
                     ready=lambda text, tone: self.speech.ready(text, toned(text, tone)), readings=lambda text, tone: self.speech.readings(text, toned(text, tone)), warm=warm, reads=reads, heard_in=heard_in,
                     lessons=lessons, lesson_says=lesson_says, practice=" and ".join(practice), voice=self.speech.kind(), door=contents.door_of(self.source))

    async def take(self, w: Waiting) -> None:
        if len(self.queue) >= MOST_WAITING:
            return await self.tell(LiveProblem(type="problem", problem=Problem(say="There are ten questions waiting already. Ask this one a little later.")))
        if self.busy():
            self.queue.append(w)
            many = len(self.queue)
            return await self.status(self.now or "answering", f"{many} question{'s' if many > 1 else ''} waiting.")
        self.task = asyncio.create_task(self._all(w))

    async def clear(self, m: Clear) -> None:
        if self.wants and not self.wants.done():
            self.wants.set_result(m.clear)

    async def stop(self) -> None:
        """The student wants to go on now, or has gone. An open call stays open."""
        self.queue.clear()
        self.speaks = None
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self.task, self.rests = None, False

    # --- one after the other ---
    async def _all(self, w: Waiting) -> None:
        await self._one(w)
        while self.queue:
            await self._one(self.queue.popleft())
        self.now = ""
        self.session.state = "paused" if self.rests else "teaching"
        await self.status(self.session.state, RESTS if self.rests else "")  # the browser goes on with the next stroke when it has played everything; after a call for help it waits for "Go on"

    async def _one(self, w: Waiting) -> None:
        await self.status("thinking")
        await self.tell(View(type="view", at=0, view="close"))
        ready = READY[self.asked % len(READY)]
        self.asked += 1
        text = w.text.strip()
        self.tongue = self._tongue_of(text)
        if danger.in_danger(text):
            return await self._to_a_person(w, text)
        await self.say(w.id, self._in_kind(ready))
        thinks = asyncio.create_task(self._thinks(w.at))
        try:
            place, sums = self._place(w.at)
            if w.sound:
                hint = f"A lesson: {self.session.lesson.title}. {' '.join(place.board[-2:])}"
                text = (await asyncio.to_thread(self._hear, w.sound, hint) or "").strip()
                self.tongue = self._tongue_of(text)
                if not text:
                    thinks.cancel()
                    return await self.say(w.id, NOT_HEARD)
                if danger.in_danger(text):
                    return await self._to_a_person(w, text)
            meant = mixed.question(text) if self.tongue == "hi" else mixed.read(text, self.tongue) if self.tongue != "en" else text  # the lessons are searched in English
            asked = contents.Asked(question=meant, place=place, language=self.session.lesson.language)
            for turn in range(ANOTHER_WAYS + 1):
                reply = await asyncio.to_thread(contents.answer, self.source, asked, sums)
                thinks.cancel()
                fixed = self.session.lesson.when_not_sure.say
                sentences = reply.sentences if reply.sure else [fixed]
                await self.status("answering")
                await self.tell(Answer(type="answer", question=w.id, heard=text, sentences=sentences, sure=reply.sure, about_lesson=reply.kind == "about the lesson",
                                       passed_on=not reply.sure, sources=reply.sources))
                if not reply.sure:
                    self.pass_on(text, w.at.step, reply.kind if reply.kind != "about the lesson" else "not sure")
                    return await self.say(w.id, self._in_kind(fixed))
                if lead := frame.BEFORE_A_FACT["en"].get(self.tongue):  # the fact itself stays in the words that a person has checked
                    await self.say(w.id, lead[self.asked % len(lead)])
                own = True  # as soon as the stand-in had to speak, it speaks the rest of this answer: the voice does not change to and fro
                for i, sentence in enumerate(sentences):
                    own = not (await self.say(w.id, sentence, own)).stand_in
                    if i == 0 and reply.side_note:
                        await self.tell(SideNote(type="side_note", question=w.id, text=reply.side_note, at=self.session.second_of(w.at)))
                if await self._clear(w.id):
                    if not self.queue:
                        await self.say(w.id, self._in_kind(GO_ON))
                    return
                if turn < ANOTHER_WAYS:
                    await self.status("thinking")
                    await self.say(w.id, self._in_kind(ANOTHER_WAY))
                    asked = asked.model_copy(update={"before": [*asked.before, *sentences]})
            self.pass_on(text, w.at.step, "not clear")
            await self.say(w.id, self._in_kind(TO_THE_TEACHER))
        finally:
            thinks.cancel()

    async def _to_a_person(self, w: Waiting, text: str) -> None:
        """A student says that somebody is in danger: before everything else, and with every switch off. No language model is asked, no advice is given; the human teacher sees it at once."""
        self.rests = True
        self.pass_on(text, w.at.step, "personal")
        sentences = list(danger.SAYS.get(language.Tongue().hear(text).now) or danger.SAYS["en"])  # in the language of the call itself, also in a lesson that has only one
        await self.status("answering")
        await self.tell(Answer(type="answer", question=w.id, heard=text, sentences=sentences, sure=False, about_lesson=False, passed_on=True, sources=[]))
        for sentence in sentences:
            await self.say(w.id, sentence)

    def _tongue_of(self, text: str) -> str:
        """In which language a question of the button "Ask" is answered: only with the part "languages", and in a lesson in English."""
        return language.Tongue().hear(text).now if text and "languages" in interaction.parts() and self.session.lesson.language == "en" else "en"

    def _hear(self, sound: bytes, hint: str) -> str | None:
        if "languages" in interaction.parts() and self.session.lesson.language == "en" and many_languages():
            self.ears = self.ears or TwoEars(lambda s: None, self.speech.mixed)
            self.ears.first, self.ears.hint = lambda s: self.speech.hear_how(s, hint), hint  # of this moment: the board has other lines now
            return self.ears.hear(sound)[0]
        return self.speech.hear(sound, hint)

    def _in_kind(self, text: str) -> str:
        return frame.ASKED.get(self.tongue, {}).get(text, text)

    async def _clear(self, id: str) -> bool:
        await self.say(id, self._in_kind(CLEAR))
        self.wants = asyncio.get_running_loop().create_future()
        await self.status("answering", CLEAR)
        try:
            return await asyncio.wait_for(self.wants, self.lasts + WAIT_FOR_CLEAR)
        except TimeoutError:
            return True
        finally:
            self.wants, self.lasts = None, 0.0

    async def _thinks(self, at: At) -> None:
        await asyncio.sleep(rules.THINK_AFTER)
        await self.body("answer.preparing", at, waited=rules.THINK_AFTER)

    def _place(self, at: At) -> tuple[contents.Place, list[str]]:
        """What was said and written up to here; and everything of the lesson, for the check of the sums."""
        lesson, said, board, later, all_of_it = self.session.lesson, [], [], [], []
        here = False
        for step in lesson.steps:
            words = step.say or " ".join(p.say for p in step.parts)
            line = "".join(p.write for p in step.parts) if step.event == "board.write" else ""
            all_of_it += [t for t in (words, line) if t]
            if not here:
                said += [words] * bool(words)
                board += [line] * bool(line)
            else:
                later += [t for t in (words, line) if t]
            here = here or step.id == at.step
        return contents.Place(lesson=lesson.id, title=lesson.title, step=at.step, said=said, board=board, later=later), all_of_it

    # --- to the browser ---
    async def tell(self, m: FromServer) -> None:
        await self.send(m, b"")

    async def status(self, now: str, say: str = "") -> None:
        self.now = now
        await self.tell(Status(type="status", now=now, say=say))

    async def body(self, event: str, at: At, waited: float = 0.0) -> None:
        cues = rules.react(event, self.session.pose_at(at), self.session.lesson.mood, waited=waited)
        for what, id, why in cues:
            await self.tell(React(type="react", what=what, id=id, why=why))

    async def say(self, question: str, text: str, own: bool = True) -> Spoken:
        spoken: Spoken = await asyncio.to_thread(self.speech.speak, text, tone_of(text, mood=self.session.lesson.mood), own)
        self.said += 1
        self.lasts += spoken.seconds
        words = [{"word": w, "at": a, "seconds": s} for w, a, s in spoken.words]
        await self.send(Sound(type="sound", id=f"{question}-{self.said}", at=0, seconds=spoken.seconds, words=words, question=question, text=text, silent=not spoken.sound), spoken.sound)
        return spoken


def turns_frame() -> int:
    return turns.FRAME * 2
