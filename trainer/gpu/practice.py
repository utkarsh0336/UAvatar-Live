"""Practice mode: machines that do not exist. A whole run takes about a minute, nothing is trained and nothing is charged.

They have a clock of their own that runs faster: hours and rupees are examples, at the price of RunPod. A job travels to such a machine as to a rented one: its
folder is copied, done there by trainer/run_job.py, and the result comes back. One machine drops out in every training, to show what happens then.
"""
from __future__ import annotations

import os
import random
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .. import run_job
from ..contract import Job, JobResult
from ..files import gone, move
from ..settings import data
from ..steps import practice
from .base import Machine, Order, Place, RunPod, of_costs

LOST_AT = "write2_1"  # the machine that has this movement drops out in the middle of it, once
ROOM = "practice-"


class Practice(Place):
    id, name, example = "practice", of_costs("practice")["name"], True
    about = "Still pictures and stand-in voices. Time and rupees are examples, nothing is trained and nothing is charged."
    usd_per_hour, start_seconds = RunPod.usd_per_hour, RunPod.start_seconds
    most_gpus, best_gpus = 8, 6

    def __init__(self, order: Order) -> None:
        super().__init__(order)
        pace = float(os.environ.get("TRAINER_PRACTICE_PACE", "0.35"))  # real seconds for each job; the tests have less time
        self.speed = (self.start_seconds + order.expected / max(1, order.machines)) / (pace * max(10, order.many))
        self.last = time.monotonic()
        self.until: dict[str, float] = {}  # what a machine has paid when it has started, or when its job ends
        self.work: dict[str, threading.Thread] = {}
        self.room = Path(tempfile.mkdtemp(prefix=ROOM, dir=data() / "work/now"))

    def start(self) -> None:
        machine = Machine(f"GPU {len(self.machines) + 1}")
        self.machines.append(machine)
        self.until[machine.name] = self.start_seconds

    def look(self) -> list[Machine]:
        """The clock goes from one event to the next at most. It also waits for a drawing that takes longer and for the service, so a slow PC costs no more rupees."""
        real, self.last = time.monotonic() - self.last, time.monotonic()
        living = [m for m in self.machines if m.state in ("starting", "free", "busy")]
        events = (max(1, self.order.idle - m.idle) if m.state == "free" else self.until[m.name] - m.paid for m in living)
        step = min([min(real, 0.25) * self.speed, *events])
        if living:
            step = min(step, (self.order.most - sum(m.paid for m in self.machines)) / len(living))
        if step > 0 and not any(self._waits(id) for id in self.order.jobs):
            self.seconds += step
            for m in living:
                m.paid += step
                m.worked, m.idle = m.worked + step * (m.state == "busy"), (m.idle + step) * (m.state == "free")
        for m in living:
            if m.state != "free" and m.paid >= self.until[m.name] - 1e-6:
                if m.state == "starting":
                    m.state = "free"
                elif not (thread := self.work.get(m.name)):
                    m.state = "lost"
                elif not thread.is_alive():
                    m.state = "finished"
        return self.machines

    def _waits(self, job: str) -> bool:
        """It is finished, and the service has not entered it in the books yet."""
        return (data() / "work/jobs" / job / "result.json").is_file()

    def give(self, machine: Machine, folder: Path) -> None:
        job, there = Job.model_validate_json((folder / "job.json").read_bytes()), self.room / machine.name
        gone(there)
        shutil.copytree(folder, there, ignore=shutil.ignore_patterns("lease", "lost-*", "error-*", "out"))
        lost = practice.mishaps() and job.item == LOST_AT and not any(folder.glob("lost-*"))
        length = 60 * job.minutes * random.Random(job.id).uniform(0.85, 1.15)
        self.until[machine.name] = machine.paid + length * (0.4 if lost else 1)
        machine.state, machine.job, machine.worked = "busy", job.id, 0
        self.work.pop(machine.name, None)
        if not lost:
            self.work[machine.name] = threading.Thread(target=run_job.run, args=(there,), daemon=True)
            self.work[machine.name].start()

    def fetch(self, machine: Machine, folder: Path) -> JobResult:
        there = self.room / machine.name
        machine.state, machine.idle = "free", 0
        result = JobResult.model_validate_json((there / "result.json").read_bytes())
        gone(folder / "out")
        move(there / "out", folder / "out")
        result.seconds = round(machine.worked, 1)
        return result

    def stop(self, machine: Machine) -> None:
        machine.state = "ended"

    def close(self) -> None:
        for thread in self.work.values():
            thread.join(20)
        practice.DRAWN.clear()
        gone(self.room)
