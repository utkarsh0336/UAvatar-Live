"""The live lesson: WS /avatars/{id}/live with the messages of PLAN.md, section 10.

The server plans at least two seconds ahead: on every "ready" it sends what comes in the next seconds, as a plan of cues, the lines of the
board, the sounds and the captions. The browser has the exact clock and its sound, draws the ink and tells which stroke is drawn. "Stop"
happens in the browser at once and is told to the server after that, so a slow line does not matter. After a lost connection the browser
says hello again with the last stroke, and the lesson goes on there: the same lesson gives the same plan.
"""
from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Awaitable, Callable

from pydantic import BaseModel, TypeAdapter, ValidationError

from ..contract import Lesson
from ..contract.models import (At, Back, Bye, Caption, Clear, Cue, FromBrowser, FromServer, GoOn, Hello, Line, LiveProblem, Pause, Plan, Question,
                               Reaction, Ready, Sound, Status, Stroke)
from ..contract.models import Problem
from . import interaction, reactions, rules, timeline
from .chooser import chooser

AHEAD = 2.0  # at least so far ahead the plan has to reach
WINDOW = 8.0  # so far each plan reaches
BEHIND = 1.0  # and so far back, for what has begun already
READ = TypeAdapter(FromBrowser)


class Session:
    """One lesson in one browser. It answers each message with the messages for the browser; the connection is not its business."""

    def __init__(self, lesson: Lesson, folder: str, seed: int | None = None) -> None:
        self.lesson, self.folder = lesson, folder
        self.cues = rules.full(lesson, chooser(seed) if seed is not None else None)
        if reactions.on():
            self.cues = sorted([*self.cues, *reactions.in_lesson(lesson, self.cues)], key=lambda c: (c.at, c.what != "view"))
        self.length = timeline.length(self.cues)
        self.steps = {s.id: s for s in lesson.steps}
        self.sent_from = self.sent_to = 0.0
        self.started = False
        self.stroke: At | None = None  # the last stroke that the browser has drawn
        self.state = "loading"

    def answer(self, message: FromBrowser) -> list[FromServer]:
        match message:
            case Hello():
                if message.lesson != self.lesson.id:
                    return [_problem(f"This avatar has no lesson “{message.lesson}”.")]
                start = self.second_of(message.at) if message.at else 0.0
                self.started, self.stroke, self.state = True, message.at, "teaching"
                return [Status(type="status", now="teaching"), *self.plan(start, start + WINDOW)]
            case _ if not self.started:
                return [_problem("Say hello first.")]
            case Ready():
                # A jump back, or the end of what was planned comes near: the next seconds.
                if message.until < self.sent_from - 0.01 or message.until + AHEAD + 1 > self.sent_to:
                    return self.plan(message.until, message.until + WINDOW)
                return []
            case Stroke():
                self.stroke = message.at
                return []
            case Pause():
                self.stroke, self.state = message.at, "paused"
                return [Status(type="status", now="paused")]
            case GoOn():
                self.state = "teaching"
                return [Status(type="status", now="teaching")]
            case Back():
                self.sent_from = self.sent_to = 0.0  # the browser goes back: its next "ready" gets the seconds there
                return []
            case Bye():
                self.state = "ended"
                return [Status(type="status", now="ended")]
        return []

    def pose_at(self, at: At) -> str:
        """The pose in which he stands at this place."""
        t, ways = self.second_of(at), {m.id: m for m in rules.moves().values()}
        body = [c for c in self.cues if c.what == "movement" and c.at <= t + 0.01]
        if not body:
            return "ready"
        way = ways[body[-1].id]
        return way.end if t >= body[-1].at + body[-1].seconds / 2 else way.start

    def second_of(self, at: At) -> float:
        """The second at which this part of a step begins: there the browser goes on, with the stroke that it knows."""
        cue = next((c for c in self.cues if c.step == at.step and c.what == "write" and c.id == str(at.part)), None)
        cue = cue or next((c for c in self.cues if c.step == at.step), None)
        if cue is None:
            raise ValueError(f"The lesson has no step “{at.step}”.")
        return cue.at

    def plan(self, a: float, b: float) -> list[FromServer]:
        """Everything that begins from `a` to `b`, and what has begun a little before and still runs. It replaces what was planned there."""
        a, b = max(0.0, a - BEHIND), min(self.length, b)
        if b >= self.length - 0.01:
            b = self.length + 1  # the end of the lesson: everything
        chosen = [c for c in self.cues if a <= c.at < b or (c.at < a < c.at + c.seconds)]
        start = min([a, *(c.at for c in chosen)])
        chosen = [c for c in self.cues if start <= c.at < b]
        self.sent_from, self.sent_to = start, b
        out: list[FromServer] = [Plan(type="plan", start=round(start, 3), until=round(min(b, self.length), 3), cues=chosen)]
        pages = [c.at for c in self.cues if c.what == "page"]
        for c in chosen:
            step = self.steps.get(c.step)
            if step is None:
                continue
            if c.what == "say":
                out.append(Sound(type="sound", id=step.id, at=c.at, seconds=c.seconds, file=self.folder + step.audio if step.audio else ""))
                out.append(Caption(type="caption", at=c.at, seconds=c.seconds, text=step.say or " ".join(p.say for p in step.parts)))
            if c.what == "write" and c.id == "0" and step.event == "board.write":
                out.append(Line(type="line", step=step.id, page=sum(p <= c.at for p in pages), line=step.line or 1, color=step.color or "white", parts=step.parts))
        return out


def as_sent(m: BaseModel) -> str:
    """A message as it goes over the line. The words that a reaction got for a student who still speaks are only there when they say something (docs/STRICT_INTERACTION.md)."""
    return m.model_dump_json(exclude={"line", "rev", "stable"} if isinstance(m, Reaction) and m.line is None else None)


def _problem(say: str) -> LiveProblem:
    return LiveProblem(type="problem", problem=Problem(say=say))


async def run(receive: Callable[[], Awaitable[str | bytes]], send: Callable[[str | bytes], Awaitable[None]], session: Session, talk: Callable | None = None,
              face: Callable | None = None) -> None:
    """Reads the browser and answers, until it says bye or goes. An answer to a question comes while the browser is read further: `talk` makes the part that
    does it from the function that sends. `face` makes the part with the pictures of the live face in the same way (faces.py). TRAINER_LIVE_DELAY makes each way of the line slower, for the tests."""
    delay = float(os.environ.get("TRAINER_LIVE_DELAY", "0") or 0)
    line: asyncio.Queue[tuple[float, list[str | bytes]]] = asyncio.Queue()
    clock = asyncio.get_running_loop().time

    async def out(m: FromServer, sound: bytes = b"") -> None:
        if faces:
            faces.sees(m, sound)
        line.put_nowait((clock() + delay, [as_sent(m), *[sound] * bool(sound)]))  # a sound directly behind its message

    async def sends() -> None:
        while True:
            when, parts = await line.get()
            if (wait := when - clock()) > 0:
                await asyncio.sleep(wait)
            for part in parts:
                await send(part)
            line.task_done()

    sender = asyncio.create_task(sends())
    faces = face(out) if face else None
    questions = talk(out) if talk else None
    beside = {"call", *({"soft", "measured"} if interaction.parts() else ())}  # the talk as on a video call (call.py, interaction.py): not messages of the contract
    try:
        if questions and interaction.parts():
            await out(interaction.Offer(parts=sorted(interaction.parts())))
        while not sender.done():
            text = await receive()
            if delay:
                await asyncio.sleep(delay)
            if isinstance(text, bytes):
                if questions:
                    questions.hears(text)
                continue
            if any(f'"{x}"' in text[:40] for x in beside) and questions is not None and session.started:
                try:
                    talk_message = json.loads(text)
                except (ValueError, RecursionError):  # brackets in brackets without end
                    talk_message = {}
                if isinstance(talk_message, dict) and isinstance(talk_message.get("type"), str) and talk_message["type"] in beside:
                    if faces and talk_message.get("what") == "stopped":
                        faces.hears(Pause(type="pause", at=session.stroke or At(step=session.lesson.steps[0].id, part=0, stroke=0)))
                    await questions.talks(talk_message)
                    continue
            try:
                message = READ.validate_json(text)
            except ValidationError as wrong:
                first = wrong.errors()[0]
                await out(_problem(f"{'.'.join(str(p) for p in first['loc']) or 'This message'}: {first['msg']}."))
                continue
            try:
                if faces:
                    faces.hears(message)
                if isinstance(message, Question | Clear) and session.started:
                    if questions is None:
                        await out(_problem("Questions cannot be asked here. The lesson goes on."))
                    elif isinstance(message, Question):
                        session.second_of(message.at)  # a place that the lesson does not have is refused
                        session.stroke, session.state = message.at, "answering"
                        await questions.question(message)
                    else:
                        await questions.clear(message)
                    continue
                if isinstance(message, GoOn | Back | Bye) and questions:
                    await questions.stop()
                answers = session.answer(message)
            except ValueError as wrong:
                answers = [_problem(str(wrong))]
            for m in answers:
                await out(m)
            if session.state == "ended":
                sent = asyncio.create_task(line.join())
                await asyncio.wait({sent, sender}, return_when=asyncio.FIRST_COMPLETED)
                sent.cancel()
                return
        sender.result()
    finally:
        if questions:
            await questions.stop()
            if getattr(questions, "call", None):
                await questions.call.close()
        if faces:
            await faces.stop()
        sender.cancel()
        await asyncio.gather(sender, return_exceptions=True)
