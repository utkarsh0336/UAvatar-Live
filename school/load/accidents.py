"""What goes wrong in the middle of a lesson, on purpose (plan 1.10, prompt 17): `python -m school.load --face --accidents`.

    line       the line of one student breaks
    card       the rented card is gone: no picture any more, until another one is there
    avatar     the whole service of the avatar is killed, and started again a few seconds later
    limit      the money for live faces is used up, and a day later there is some again
    service    the service of the school is killed in the middle of everything and started again, as Docker does it

After each one the run measures, screen by screen, how long it took until the line was there again and until his face was, and by how much the second of the lesson is wrong then. The class
goes on within WITHIN seconds at the same stroke, or the run ends with a mistake. It is this PC with stand-ins: a real card needs minutes to start, and nothing here makes that shorter.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

WITHIN = 30.0  # seconds: the plan's promise
STROKE = 1.0  # seconds: the lesson goes on where it was, by its own clock, which may be a slower one
OFF = 3.0  # seconds that the service of the avatar stays away
GIVES_UP = 60.0
ALL = ("line", "card", "avatar", "limit", "service")


@dataclass
class Told:
    what: str
    minute: float
    lines: float = 0.0  # seconds until the last screen had its line again (0: no line broke)
    faces: float = 0.0  # seconds until the last screen saw his face again, from the moment in which one could be there
    stroke: float = 0.0  # by how many seconds the lesson is wrong afterwards
    lost: list[str] = field(default_factory=list)  # what did not come back

    @property
    def good(self) -> bool:
        return not self.lost and max(self.lines, self.faces) <= WITHIN and abs(self.stroke) <= STROKE


@dataclass
class Crew:
    """What the run can do to the programs that it started itself (__main__.own)."""

    kill_avatar: Callable[[], None]
    start_avatar: Callable[[], None]
    card: Callable[[bool], None]  # the stand-in card is there, or gone
    money: Callable[[bool], None]  # the limits of the operator: enough, or used up
    kill_service: Callable[[], None]
    start_service: Callable[[], None]


async def _until(what: Callable[[], bool], since: float) -> float | None:
    while not what():
        if time.monotonic() - since > GIVES_UP:
            return None
        await asyncio.sleep(0.05)
    return time.monotonic() - since


async def happen(what: str, crew: Crew, teacher, people: list, began: float) -> Told:  # noqa: ANN001
    """`people`: everybody with a screen, the teacher and the big screen too. The teacher presses no button meanwhile (Day.still), so the clock of the lesson runs by itself."""
    told, all_ = Told(what, round((time.monotonic() - began) / 60, 1)), [p for p in people if p.screen]
    sees = [p for p in all_ if p.wants != "none"]
    before, at = await teacher.second(), time.monotonic()
    broken: list = []
    if what == "line":
        broken = [next(p for p in all_ if p.role == "student")]
        broken[0].screen.cut()
        faces = broken
    elif what == "service":
        broken = all_
        await asyncio.to_thread(crew.kill_service)
        await asyncio.to_thread(crew.start_service)
        faces = sees
    else:
        gone, back = {"card": (lambda: crew.card(False), lambda: crew.card(True)), "avatar": (crew.kill_avatar, crew.start_avatar), "limit": (lambda: crew.money(False), lambda: crew.money(True))}[what]
        await asyncio.to_thread(gone)
        faces = sees
        if what == "limit" and await _until(lambda: all(time.monotonic() - p.face_at > 1 for p in sees), at) is None:
            told.lost.append("the face went on without money")
        await asyncio.sleep(OFF)
        now = await teacher.second()
        if now is None or abs(now - before - (time.monotonic() - at) * teacher.rate) > STROKE:
            told.lost.append("the lesson stood still without his face")
        await asyncio.to_thread(back)
    there = time.monotonic() if what in ("card", "avatar", "limit") else at
    if broken:
        took = await _until(lambda: all(p.line_at > at for p in broken), at)
        told.lines = round(took or GIVES_UP, 1)
        if took is None:
            told.lost.append(f"{sum(p.line_at <= at for p in broken)} lines did not come back")
    if faces:
        sees_him = lambda p: p.face_at > max(there, p.line_at if broken else 0)  # noqa: E731
        took = await _until(lambda: all(map(sees_him, faces)), there)
        told.faces = round(took or GIVES_UP, 1)
        if took is None:
            told.lost.append(f"the face did not come back on {sum(not sees_him(p) for p in faces)} of {len(faces)} screens")
    after = await teacher.second()
    if after is None or before is None:
        told.lost.append("nobody knows the second of the lesson")
    else:
        told.stroke = round(after - before - (time.monotonic() - at) * teacher.rate, 2)
    return told


async def go(which: tuple[str, ...], crew: Crew, day, teacher, people: Callable[[], list], out: list[Told]) -> None:  # noqa: ANN001
    """One after the other, spread over the lesson. Each goes into `out` when it is over, so that a run that is stopped still tells it."""
    space = day.seconds / (len(which) + 1)
    start = day.began + day.arrive
    for n, what in enumerate(which, 1):
        await asyncio.sleep(max(0.0, start + n * space - time.monotonic()))
        day.still = True
        try:
            await teacher.runs()
            out.append(await happen(what, crew, teacher, people(), start))
            print(line(out[-1]), flush=True)
        finally:
            day.still = False


def line(t: Told) -> str:
    words = {"line": "one student's line broke", "card": "the rented card was gone", "avatar": "the avatar's service was killed", "limit": "the money for faces was used up", "service": "the school's service was killed"}
    return (f"Minute {t.minute:g}: {words[t.what]}. " + (f"Lines back after {t.lines:g} s. " if t.what in ("line", "service") else "") + f"His face back after {t.faces:g} s. "
            f"The lesson is {abs(t.stroke):g} s off. " + ("GOOD" if t.good else "NOT GOOD" + (": " + "; ".join(t.lost) if t.lost else "")))
