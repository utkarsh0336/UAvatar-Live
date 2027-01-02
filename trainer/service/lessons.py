"""The lessons of a school in the voice of an avatar: `POST /avatars/{id}/lessons/{lesson}` takes a lesson in the form of contract.Lesson and speaks it beforehand.

Every sentence, the parts of every line on the board with the times of its strokes, the answers that the lesson has ready, and the short sentences that always come
(`also`) are made once. They lie in the folder of the avatar, `school/<lesson>/try-01/` with lesson.json, lesson-audio/ and spoken/, as the sample lesson of
steps/voice.py does, so a screen plays them in the same way. One lesson after the other; a job that broke off goes on with the sentence where it stopped.

His own voice speaks when its program is there (or when every sentence lies in its store). Otherwise the whole lesson is spoken by the stand-in of this device, never
half by one and half by the other, and `practice` says so. A language that no voice here can read, and a device without a voice: the times are worked out from the
words, the sentence has no sound, and the class reads what he says.

While a class runs, the school asks for what nobody could prepare: `POST /avatars/{id}/say` (one sentence now), `POST /avatars/{id}/hear` (a spoken question as text;
the sound is never kept), `GET /avatars/{id}/class` (what this device can do), and `WS /avatars/{id}/class` (his live face, trainer/live/school.py).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import queue
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..contract import Avatar, Lesson, LessonStep
from ..live.room import look
from ..files import gone, write
from ..live import reactions, school
from ..live.sentences import tone_of
from ..live.speech import MOST_SOUND, Speech, Spoken, slower
from ..live.spoken import in_words
from ..names import LESSON
from ..steps.face import starts
from ..steps.voice import GAP, with_the_strokes
from .problems import Refused

log = logging.getLogger("trainer.lessons")
FOLDER, STATE = "school", "state.json"
REST = 60.0  # seconds after the last class: then the graphics card is free for other work
KEEP = 2  # the newest tries of a lesson: a class that runs may still play the one before
NO_LESSON = "This avatar has not spoken such a lesson."


class Order(BaseModel):
    lesson: Lesson
    key: str = Field(pattern=r"^[\w-]{1,64}$")
    """What was ordered: the same key again changes nothing."""
    also: list[str] = Field([], max_length=60)
    """Sentences of the class around the lesson: a greeting, praise, "I pass your question on"."""
    pace: float = Field(1.0, ge=0.6, le=1.6)
    """So many times as long as he speaks by himself: 1.18 is slower."""


class State(BaseModel):
    lesson: str
    key: str
    state: Literal["waiting", "speaking", "done", "failed"] = "waiting"
    done: int = 0
    of: int = 0
    folder: str = ""
    """Where its files lie in the folder of the avatar, with a / at the end."""
    voice: Literal["", "own", "kokoro", "windows", "none"] = ""
    practice: bool = True
    """False: it is his own voice, in every sentence."""
    silent: int = 0
    """So many sentences have no sound here."""
    unheard: int = 0
    """So many sentences of his own voice were not listened to by any ear: there is none for their language on this device."""
    seconds: float = 0
    why: str = ""
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Say(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    tone: str = Field("", max_length=20)
    """Without it: the tone that fits the sentence."""
    own: bool = True
    """False: in the voice of the stand-in, because this lesson was spoken by it. A class never hears two voices for one teacher."""
    pace: float = Field(1.0, ge=0.6, le=1.6)
    manner: Literal["", "warm", "clear"] = ""
    """What the moment adds to the tone: warm after an answer that was checked and is right, clear after a wrong one or when somebody asked for it slower. Only with TRAINER_REACTIONS=1."""
    language: str = Field("", max_length=10)
    """Of the class: for a sentence with nothing but figures in it."""


class Heard(BaseModel):
    text: str
    sure: float
    room: str = ""
    """From the one microphone of a whole class: "two" spoke at once, the room is as "loud" as the voice, or "quiet", nobody spoke. Then no ear has listened."""


class Can(BaseModel):
    """What this device can do for a class now."""

    voice: str
    """own, kokoro, windows (practice) or none."""
    speaks: list[str]
    hears: list[str]


class Superseded(Exception):
    """The lesson was changed and ordered again, or the service ends."""


class Lessons:
    def __init__(self, service) -> None:  # noqa: ANN001 - avatars.Service
        self.service, self.store = service, service.store
        self.states: dict[tuple[str, str], State] = {}
        self.orders: dict[tuple[str, str], Order] = {}
        self.queue: queue.Queue = queue.Queue()
        self.lock, self.ended, self.worker = threading.Lock(), threading.Event(), None
        self.talks: dict[str, tuple[tuple, Speech]] = {}  # by avatar: its voice, for the sentences of a class that nobody could prepare

    # --- the calls ---
    def order(self, id: str, lesson: str, order: Order) -> State:
        self._may(id, lesson)
        at = id, lesson
        with self.lock:
            was = self.states.get(at)
            if was is None or was.key != order.key:
                was = self._read(id, lesson, order.key)
            if was and (was.state == "done" or at in self.orders and self.orders[at].key == order.key):
                self.orders.pop(at, None) if was.state == "done" else None
                self.states[at] = was
                return was
            self.orders[at] = order
            self.states[at] = state = State(lesson=lesson, key=order.key, folder=was.folder if was else self._new(id, lesson))
            self.queue.put(at)
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._work, daemon=True)
                self.worker.start()
            return state

    def state(self, id: str, lesson: str) -> State:
        self._may(id, lesson)
        found = self.states.get((id, lesson)) or self._read(id, lesson)
        if not found:
            raise Refused(404, NO_LESSON)
        return found

    def all(self, id: str) -> list[State]:
        self._may(id)
        folder = self.store.avatars / id / FOLDER
        names = sorted(f.name for f in folder.iterdir() if f.is_dir()) if folder.is_dir() else []
        return [s for name in names if (s := self.states.get((id, name)) or self._read(id, name))]

    # --- while a class runs ---
    def _speech(self, id: str) -> Speech:
        a = self.store.avatar(id)
        own = self.service._voice(a, SimpleNamespace(teacher=a.name, questions=[]), self.store.avatars / a.id)
        key = (own.like, own.addon) if own else ()
        if id not in self.talks or self.talks[id][0] != key:
            self.talks[id] = key, self.service.speech.of(own)
        return self.talks[id][1]

    def can(self, id: str) -> Can:
        speech = self._speech(id)
        return Can(voice=speech.kind(), speaks=speech.speaks(), hears=speech.hears())

    def say(self, id: str, what: Say) -> Response:
        """204: no voice here can say it, and the class reads it."""
        text = in_words(what.text, what.language)
        manner = f"+{what.manner}" if what.manner and reactions.on() else ""
        made = self._speech(id).speak(text, (what.tone or tone_of(text)) + manner, own=what.own, pace=what.pace)
        if not made.sound:
            return Response(status_code=204)
        return Response(made.sound, media_type="audio/wav", headers={"X-Seconds": str(made.seconds), "X-Practice": "1" if made.stand_in or self._speech(id).own is None else "0"})

    async def hear(self, id: str, request: Request, language: str = "en", room: bool = False) -> Heard:
        """16 bit, 16,000 values a second, one channel, at most half a minute. The sound is gone when the answer is there. `room`: it comes from the microphone of the whole class."""
        sound = await request.body()
        if not sound or len(sound) > MOST_SOUND:
            raise Refused(422, "The recording is empty or longer than 30 seconds.")
        if language not in (await run_in_threadpool(self.can, id)).hears:
            raise Refused(409, "No ear on this device hears this language.")
        if room and (why := (await run_in_threadpool(look, sound)).what):
            return Heard(text="", sure=0, room=why)
        text, sure = await run_in_threadpool(self._speech(id).hear_sure, sound, "", language)
        if text is None:
            raise Refused(409, "The ear does not answer now.")
        return Heard(text=text, sure=sure)

    async def join(self, socket: WebSocket, id: str) -> None:
        await socket.accept()
        line = asyncio.Lock()

        async def receive() -> str | bytes | None:
            m = await socket.receive()
            return None if m["type"] == "websocket.disconnect" else m.get("text") if m.get("text") is not None else m.get("bytes")

        async def send(m: dict, jpeg: bytes) -> None:
            async with line:
                await socket.send_json(m)
                if jpeg:
                    await socket.send_bytes(jpeg)
        try:
            a = await run_in_threadpool(self.store.avatar, id)
            speech = await run_in_threadpool(self._speech, id)
            self.service.lessons += 1
            threading.Thread(target=speech.warm, daemon=True).start()
            try:
                await school.run(receive, send, lambda: starts(a, self.store.avatars / id), self.store.avatars / id)
            finally:
                self.service.lessons -= 1
                later = threading.Timer(REST, lambda: self.service.lessons or self.service.speech.rest())
                later.daemon = True
                later.start()
        except Refused as no:
            await socket.close(1008, no.problem.say)
        except (WebSocketDisconnect, RuntimeError):
            pass  # the school has gone; when the class still runs it comes again

    def close(self) -> None:
        self.ended.set()
        self.queue.put(None)

    def _may(self, id: str, lesson: str = "x") -> None:
        self.store.avatar(id)
        if not re.fullmatch(r"[a-z0-9-]{1,40}", lesson):
            raise Refused(404, NO_LESSON)

    # --- the folders ---
    def _tries(self, id: str, lesson: str) -> list[Path]:
        folder = self.store.avatars / id / FOLDER / lesson
        return sorted((f for f in folder.glob("try-*") if f.name[4:].isdigit()), key=lambda f: int(f.name[4:]))

    def _new(self, id: str, lesson: str) -> str:
        last = self._tries(id, lesson)
        return f"{FOLDER}/{lesson}/try-{int(last[-1].name[4:]) + 1 if last else 1:02}/"

    def _read(self, id: str, lesson: str, key: str = "") -> State | None:
        """The newest try, or the one that was ordered with this key. One that is not finished and on which nobody works broke off with the service."""
        for folder in reversed(self._tries(id, lesson)):
            try:
                state = State.model_validate_json((folder / STATE).read_bytes())
            except (OSError, ValueError):
                continue
            if not key or state.key == key:
                return state if state.state in ("done", "failed") else state.model_copy(update={"state": "failed", "why": "broke off"})
        return None

    def _keep(self, id: str, files: dict[str, bytes | dict]) -> None:
        """An avatar that was deleted meanwhile does not come back."""
        with self.store.lock:
            self.store.avatar(id)
            for name, data in files.items():
                write(self.store.file(id, name), data)

    # --- the work ---
    def _work(self) -> None:
        while (at := self.queue.get()) is not None and not self.ended.is_set():
            order, state = self.orders.get(at), self.states.get(at)
            if not order or not state or state.key != order.key or state.state == "done":
                continue
            try:
                self._speak(at[0], order, state)
            except Superseded:
                continue
            except Refused:  # the avatar was deleted
                self.states.pop(at, None)
            except Exception as e:  # noqa: BLE001 - one lesson that fails never holds up the next one
                log.exception("a lesson could not be spoken")
                state.state, state.why = "failed", type(e).__name__
            with self.lock:
                if self.orders.get(at) is order:
                    self.orders.pop(at)

    def _voice(self, a: Avatar, lesson: Lesson, all_: list[tuple[str, str]]) -> tuple[Speech, bool]:
        """Who speaks this lesson, from its first to its last sentence. True: he himself."""
        sample = next((r.file for r in a.others if r.id == "lesson" and r.state == "done" and r.file), "")
        speech = self.service.speech.of(self.service._voice(a, lesson, self.store.file(a.id, sample).parent if sample else self.store.avatars / a.id))
        return speech, speech.own is not None and (not speech.warm() or all(speech.own.kept.get(in_words(text, lesson.language), tone) for text, tone in all_))

    def _speak(self, id: str, order: Order, state: State) -> None:
        at, told, folder = (id, state.lesson), order.lesson.model_copy(deep=True), state.folder
        all_ = sentences(told, order.also)
        speech, own = self._voice(self.store.avatar(id), told, all_)
        state.state, state.of, state.voice, state.practice = "speaking", len(all_), "own" if own else speech.of(None).kind(), not own
        self._keep(id, {folder + STATE: state.model_dump(mode="json")})
        made: dict[str, Spoken] = {}  # a sentence that comes twice is spoken once, in the tone in which it comes first

        def say(text: str, tone: str) -> Spoken:
            if text in made:
                return made[text]
            if self.ended.is_set() or self.orders.get(at) is not order:
                raise Superseded
            place = f"{folder}spoken/{name(text)}"
            if (spoken := self._there(id, place, state.voice)) is None:
                spoken = slower(speech.speak(in_words(text, told.language), tone, own=own), order.pace)
                if spoken.sound:  # the list beside the sound is written last
                    self._keep(id, {f"{place}.wav": spoken.sound, f"{place}.json": {"text": text, "tone": tone, "seconds": spoken.seconds, "words": [list(w) for w in spoken.words],
                                                                                    "voice": state.voice, "stand_in": spoken.stand_in, "checked": spoken.checked}})
            state.practice = state.practice or spoken.stand_in or not spoken.sound  # one sentence that did not come out in his own voice: the class is told
            made[text] = spoken
            state.done, state.silent = len(made), state.silent + (not spoken.sound)
            state.unheard += bool(spoken.sound) and not spoken.checked
            return spoken

        def file(where: str, sound: bytes) -> str:
            if not sound:
                return ""
            self._keep(id, {f"{folder}lesson-audio/{where}.wav": sound})
            return f"lesson-audio/{where}.wav"

        for step in told.steps:
            if step.parts:
                spoken = say(line_of(step), "numbers")
                step.audio = file(step.id, with_the_strokes(step, spoken)) if spoken.sound else without_sound(step, order.pace)
            elif step.say:
                spoken = say(step.say, tone_of(step.say, step.event, told.mood))
                step.audio, step.seconds = file(step.id, spoken.sound), round(spoken.seconds, 2)
        for q in told.questions:
            ready, answer, then = ([say(t, tone_of(t, mood=told.mood)) for t in some if t] for some in ([q.ready_sentence], q.answer, [q.then]))
            q.question_audio = ""  # the students of the class ask themselves
            q.ready_sentence_audio = file(f"{q.id}-ready", ready[0].sound) if ready else ""
            q.answer_audio = [file(f"{q.id}-answer{n}", m.sound) for n, m in enumerate(answer, 1)]
            q.then_audio = file(f"{q.id}-then", then[0].sound) if then else ""
            q.seconds = round(sum(m.seconds + 0.35 for m in (*ready, *answer, *then)), 1)
        if told.when_not_sure.say:
            told.when_not_sure.audio = file("not-sure", say(told.when_not_sure.say, tone_of(told.when_not_sure.say, mood=told.mood)).sound)
        for text in order.also:
            say(text, tone_of(text, mood=told.mood))
        if state.of and state.silent == state.of:
            state.voice = "none"
        told.sound_minutes, told.practice_voice = round(sum(s.seconds for s in told.steps) / 60, 1), state.voice if state.practice else ""
        ready_ = state.model_copy(update={"state": "done", "seconds": round(sum(m.seconds for m in made.values()), 1), "at": datetime.now(timezone.utc)})
        self._keep(id, {folder + LESSON: told.model_dump(mode="json")})
        self._keep(id, {folder + STATE: ready_.model_dump(mode="json")})  # last: whoever reads "done" finds every file
        with self.store.lock:
            old = [] if self.store.leaving[id] else self._tries(id, state.lesson)[:-KEEP]
        for f in old:
            gone(f)
        self.states[at] = ready_

    def _there(self, id: str, place: str, voice: str) -> Spoken | None:
        """This sentence was made, by the same voice, before the job broke off."""
        try:
            about = json.loads(self.store.file(id, f"{place}.json").read_text("utf-8"))
            return Spoken(self.store.file(id, f"{place}.wav").read_bytes(), about["seconds"], tuple(tuple(w) for w in about["words"]), about["stand_in"], about.get("checked", True)) if about["voice"] == voice else None
        except (OSError, ValueError, KeyError):
            return None


def name(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def line_of(step: LessonStep) -> str:
    return ", ".join(p.say.rstrip(",") for p in step.parts)


def sentences(told: Lesson, also: list[str]) -> list[tuple[str, str]]:
    """Everything that is spoken for this lesson, each once, with the tone in which it comes first."""
    steps = [(line_of(s), "numbers") if s.parts else (s.say, tone_of(s.say, s.event, told.mood)) for s in told.steps if s.parts or s.say]
    others = [t for q in told.questions for t in (q.ready_sentence, *q.answer, q.then)] + [told.when_not_sure.say, *also]
    tones: dict[str, str] = {}
    for text, tone in [*steps, *((t, tone_of(t, mood=told.mood)) for t in others if t)]:
        tones.setdefault(text, tone)
    return list(tones.items())


def without_sound(step: LessonStep, pace: float) -> str:
    """A line on the board that nobody can hear here: each part has the time that its words would take, and the hand writes it in that time."""
    at = 0.0
    for p in step.parts:
        p.at, p.speech_seconds = round(at, 2), round(0.38 * len(p.say.split()) * pace + 0.1, 2)
        at += max(p.speech_seconds, p.write_seconds) + GAP
    step.seconds = round(at, 2)
    return ""


def add(app: FastAPI, service) -> Lessons:  # noqa: ANN001
    """The calls of this file, beside those of the contract. web.py: `lessons.add(app, service)`. A second time changes nothing."""
    if (there := getattr(service, "school", None)) is not None:
        return there
    service.school = found = Lessons(service)
    app.add_api_route("/avatars/{id}/lessons", found.all, methods=["GET"], response_model=list[State])
    app.add_api_route("/avatars/{id}/lessons/{lesson}", found.order, methods=["POST"], response_model=State, status_code=202)
    app.add_api_route("/avatars/{id}/lessons/{lesson}", found.state, methods=["GET"], response_model=State)
    app.add_api_route("/avatars/{id}/class", found.can, methods=["GET"], response_model=Can)
    app.add_api_route("/avatars/{id}/say", found.say, methods=["POST"], response_class=Response)
    app.add_api_route("/avatars/{id}/hear", found.hear, methods=["POST"], response_model=Heard)
    app.add_api_websocket_route("/avatars/{id}/class", found.join)
    return found
