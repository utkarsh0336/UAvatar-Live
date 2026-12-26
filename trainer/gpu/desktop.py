"""The graphics card of this PC. It costs only electricity, and does one job at a time: also when two avatars are in training.

A job is done in a copy of its folder, so one that was stopped in the middle leaves nothing behind. Before the first job, and whenever the tool is not loaded, it
looks whether enough graphics memory is free, and waits for it. With `night` in trainer.toml it begins only in these hours; what is begun is finished.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from .. import run_job, store
from ..contract import JobResult
from ..files import gone, move
from ..settings import data, settings
from ..tools import HAND, SIGN, TOOLS, ours_works, taken
from .base import ROOM, Machine, Order, Place, of_costs

LOOK_AGAIN = 10  # seconds between two looks at the memory
NEED = min(t.free_gb for t in TOOLS.values() if t.kinds)


def is_night(hours: str, now: datetime) -> bool:
    """`hours`: "22:00-07:00". Empty: always."""
    if not hours:
        return True
    begin, end = hours.split("-")
    clock = f"{now:%H:%M}"
    return begin <= clock < end if begin < end else clock >= begin or clock < end


class Desktop(Place):
    id, name = "desktop", of_costs("desktop")["name"]
    about = "Costs only electricity. Close other programs that use the graphics card."
    kinds = tuple(kind for tool in TOOLS.values() for kind in tool.kinds)
    has: "Desktop | None" = None  # the run that has the card now

    @classmethod
    def why_not(cls) -> str:
        if missing := [m for t in TOOLS.values() for m in t.models if not store.there(m)]:
            return f"The models are not on this PC yet. This loads them: “python -m trainer.store get {missing[0]}”."
        return "" if ours_works() else taken(NEED)

    def __init__(self, order: Order) -> None:
        super().__init__(order)
        self.began = self.last = time.monotonic()
        self.next = self.signed = 0.0
        self.work: threading.Thread | None = None
        self.room = Path(tempfile.mkdtemp(prefix=ROOM, dir=data() / "work/now"))

    def start(self) -> None:
        self.machines.append(Machine(f"GPU {len(self.machines) + 1}"))

    def look(self) -> list[Machine]:
        now, step = time.monotonic(), time.monotonic() - self.last
        self.seconds, self.last = now - self.began, now
        for m in self.machines:
            if m.state == "busy":
                m.worked += step
                m.paid += step
                if not self.work.is_alive():
                    m.state = "finished"
            elif m.state == "free":
                m.idle += step
            if m.state in ("free", "starting") and now >= self.next:
                self.next = now + LOOK_AGAIN
                m.waits = self._waits()
                m.state = "starting" if m.waits else "free"
                if not m.waits:
                    Desktop.has = self
        if Desktop.has is self and now >= self.signed + 5:
            (self.room / SIGN).touch()
            self.signed = now
        return self.machines

    def _waits(self) -> str:
        hours = settings().night
        if not is_night(hours, datetime.now()):
            if Desktop.has is self:
                self._let_go()
            return f"This PC works only from {hours.replace('-', ' to ')}, as trainer.toml says. It goes on then."
        if Desktop.has not in (None, self):
            return "The graphics card works for another avatar. This one comes after it."
        if HAND.loaded or not (why := taken(NEED)):
            return ""
        from ..live.knowledge import Local  # only now: it takes a second to load
        threading.Thread(target=Local().leave_the_card, daemon=True).start()  # perhaps a lesson was open a moment ago
        return why

    def give(self, machine: Machine, folder: Path) -> None:
        there = self.room / "job"
        gone(there)
        shutil.copytree(folder, there, ignore=shutil.ignore_patterns("lease", "lost-*", "error-*", "out"))
        machine.state, machine.job, machine.worked = "busy", folder.name, 0
        self.work = threading.Thread(target=run_job.run, args=(there,), daemon=True)
        self.work.start()

    def fetch(self, machine: Machine, folder: Path) -> JobResult:
        there = self.room / "job"
        machine.state, machine.idle, self.next = "free" if HAND.loaded else "starting", 0, 0
        result = JobResult.model_validate_json((there / "result.json").read_bytes())
        gone(folder / "out")
        move(there / "out", folder / "out")
        return result

    def _let_go(self) -> None:
        if Desktop.has is self:
            HAND.put_down()
            (self.room / SIGN).unlink(missing_ok=True)
            Desktop.has, self.signed = None, 0.0

    def stop(self, machine: Machine) -> None:
        machine.state = "ended"
        self._let_go()

    def close(self) -> None:
        if self.work:
            self.work.join(20)
        self._let_go()
        gone(self.room)
