"""The worker: a process of its own that only does jobs. The service starts it, tells it what it wants, and watches it.

It takes a job with a lease: the file `lease` in the folder of the job. Only one worker lives at a time, so when a new one begins, every lease that it finds is of
a dead one, and the job is free again. When the service ends, however it ends, the pipe between them closes, and the worker ends at once.

    from the service, one line of JSON:  its number, and an order (trainer/gpu/base.py) for each run
    to the service, one line of JSON:    the number of the last line that was heard, and for each run its seconds and its machines
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import signal
import sys
import threading
import time
from dataclasses import asdict
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO

from ..contract import Job, JobResult
from ..files import alone, gone, move, write
from ..gpu import PLACES
from ..gpu.base import Machine, Order, Place
from ..gpu.practice import ROOM
from ..settings import data

LEASE, RESULT = "lease", "result.json"


def is_open(folder: Path) -> bool:
    """Nobody has this job, and it is not finished."""
    return not (folder / LEASE).exists() and not (folder / RESULT).exists()


def free(folder: Path, why: str) -> None:
    """Somebody else can take this job now. The lease stays under another name: so it is known how often it was begun."""
    try:
        move(folder / LEASE, folder / f"{why}-{1 + len(list(folder.glob(f'{why}-*')))}")
    except FileNotFoundError:
        pass


class Worker:
    def __init__(self, to_service: TextIO) -> None:
        self.to_service = to_service
        self.jobs = data() / "work/jobs"
        self.told: tuple[int, dict[str, Order]] = 0, {}
        self.runs: dict[str, Place] = {}
        self.has: dict[str, Machine] = {}  # job: the machine that has it. Only this one can give it back
        self.news = threading.Event()
        self.said, self.when = [], 0.0
        (data() / "logs").mkdir(exist_ok=True)
        self.log = RotatingFileHandler(data() / "logs/jobs.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True)

    def listen(self) -> None:
        for line in sys.stdin:
            number, orders = json.loads(line)
            self.told = number, {o["run"]: Order(**o) for o in orders}
            self.news.set()
        os._exit(0)  # the service has ended

    def work(self) -> None:
        for folder in self.jobs.glob("*/"):
            free(folder, "lost")
        for folder in (data() / "work/now").glob(f"{ROOM}*"):
            gone(folder)
        while True:
            self.news.clear()
            number, orders = self.told
            for run in set(self.runs) - set(orders):  # it is over
                place = self.runs.pop(run)
                for m in place.machines:
                    if m.state not in ("lost", "ended"):
                        self.give_back(m, "stopped")
                        place.stop(m)
                threading.Thread(target=place.close, daemon=True).start()  # the others do not wait for it
            for run, order in orders.items():
                if run not in self.runs:
                    self.runs[run] = PLACES[order.place](order)
                self.runs[run].order = order
                self.look(self.runs[run])
            self.report(number)
            self.news.wait(0.02 if self.runs else 0.5)

    def look(self, place: Place) -> None:
        """One look at one run: starts machines, gives jobs to them, brings back what is finished."""
        order = place.order
        while len(place.machines) < order.machines and not order.stop:
            place.start()
        for m in place.look():
            if m.state == "finished":
                self.finish(place, m)
            if m.state == "lost":
                self.give_back(m, "lost")
            elif m.state != "ended" and (order.stop or sum(x.paid for x in place.machines) >= order.most - 1e-3):  # my stop or my limit: also in the middle of a job
                self.give_back(m, "stopped")
                place.stop(m)
            elif m.state == "free":
                if job := self.take(order, m):
                    place.give(m, self.jobs / job)
                    self.note(m, "began")
                elif m.idle > order.idle:
                    place.stop(m)

    def take(self, order: Order, m: Machine) -> str:
        """The first job that nobody has. The lease can be written only once, so nobody else gets it."""
        for id in order.jobs:
            if is_open(self.jobs / id):
                try:
                    with open(self.jobs / id / LEASE, "x", encoding="utf-8") as f:
                        json.dump({"worker": os.getpid(), "machine": m.name, "at": datetime.now(timezone.utc).isoformat()}, f)
                    self.has[id] = m
                    return id
                except (FileExistsError, FileNotFoundError):
                    continue
        return ""

    def give_back(self, m: Machine, why: str) -> None:
        """It will not finish its job: somebody else can take it."""
        if self.has.get(m.job) is m:
            del self.has[m.job]
            self.note(m, why)
            free(self.jobs / m.job, "lost")

    def finish(self, place: Place, m: Machine) -> None:
        folder = self.jobs / m.job
        del self.has[m.job]
        try:
            result = place.fetch(m, folder)
        except (OSError, ValueError) as e:
            result = JobResult(job=m.job, error=f"The result did not arrive: {e}.", place=place.id, seconds=m.worked)
        result.gpu = result.gpu or m.name
        write(folder / RESULT, result.model_dump_json(indent=1).encode())  # last: from now on it is finished
        self.note(m, "broke off" if result.error else "finished")

    def note(self, m: Machine, what: str) -> None:
        """The list of all jobs: every beginning and every end, one line each. The avatar stands there as six signs that say nothing."""
        avatar, job = m.job.split(".", 1)
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {hashlib.sha256(avatar.encode()).hexdigest()[:6]}.{job} | {m.name} | {what}"
        self.log.handle(logging.makeLogRecord({"msg": line}))

    def report(self, number: int) -> None:
        """What has happened at once, the seconds ten times a second. Also when nothing happens: it is still here."""
        news = [number, [(run, m.name, m.state, m.job) for run, p in self.runs.items() for m in p.machines]]
        if news != self.said or time.monotonic() > self.when + (0.1 if self.runs else 1):
            self.said, self.when = news, time.monotonic()
            self.to_service.write(json.dumps([number, {run: [p.seconds, [asdict(m) for m in p.machines]] for run, p in self.runs.items()}]) + "\n")
            self.to_service.flush()


def main() -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C is for the service, and the service ends the worker
    to_service = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a tool prints goes into the window, not to the service
    worker = Worker(to_service)
    threading.Thread(target=worker.listen, daemon=True).start()
    with alone(data() / "work/worker.lock"):
        try:
            worker.work()
        except OSError:  # nobody listens any more
            if worker.runs:
                raise


if __name__ == "__main__":
    main()
