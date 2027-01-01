"""What every place can do. To the worker all of them look the same: start machines, give a job, look, fetch the result, stop.

A place knows its price, but it never decides about money: the service plans, and trainer/jobs/ledger.py counts.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..contract import JobResult
from ..lists import load

ROOM = "room-"  # the folders in work/now where the jobs of a run are done. The next worker deletes what a dead one left


@dataclass
class Order:
    """What the service wants for one run. It always tells the whole wish, so one that is lost does no harm."""

    run: str  # "noor-3f2a/2": the avatar, and which of its runs
    place: str
    jobs: list[str]  # the folders in work/jobs that may be done, in this order
    machines: int  # so many have to be started since the beginning, lost ones included
    most: float  # seconds of machines that my limit pays. There they end by themselves
    idle: float  # a machine without work ends after so many seconds
    expected: float  # seconds of the work that was open at the beginning, and in how many jobs: for the pace of practice mode
    many: int
    stop: bool = False  # all its machines end now


@dataclass
class Machine:
    name: str  # "GPU 3"
    state: Literal["starting", "free", "busy", "finished", "lost", "ended"] = "starting"
    paid: float = 0  # seconds that have to be paid so far
    job: str = ""  # what it does, or what it did when it dropped out
    worked: float = 0  # seconds since it has this job
    idle: float = 0  # seconds since it has none
    waits: str = ""  # why it does not begin yet, in one sentence for me
    end: Literal["", "limit", "failed"] = ""  # the run cannot go on with this place: how it ends, and why
    problem: str = ""


class Place:
    id = name = about = ""
    usd_per_hour = 0.0  # for one machine
    most_gpus = best_gpus = 1
    start_seconds = 0  # until a machine has started and loaded its models
    needs_limit = False  # rented: it never starts without my limit in rupees
    ends = True  # its machines end by themselves at my limit, and then they cost nothing. False: somebody has to delete them by hand
    example = False  # practice: time and rupees are examples, nothing is charged
    kinds: tuple[str, ...] = ()  # only these jobs. (): all

    @classmethod
    def why_not(cls) -> str:
        """Why it is not ready, in words for the page. "": it is ready."""
        return ""

    @classmethod
    def closed(cls) -> str:
        """Why nobody can choose it: what is rented needs a price and a limit that really ends the cost. Else the reason of the place itself."""
        if cls.needs_limit and cls.usd_per_hour <= 0:
            return "It has no price, so a limit in rupees cannot be counted."
        if cls.needs_limit and not cls.ends:
            return "No limit ends its cost: a machine there is made and deleted by hand, and until then it is paid."
        return cls.why_not()

    @classmethod
    def tidy(cls, at_work: set[str]) -> None:
        """The service has started, and the runs of these avatars go on. What was rented for any other one is given back now."""

    @classmethod
    def forget(cls, avatar: str) -> None:
        """This avatar was deleted: what lies at this place for it goes too."""

    @classmethod
    def can(cls, kind: str) -> bool:
        return not cls.kinds or kind in cls.kinds

    def next(self, jobs: list[str], folder: Path) -> list[str]:
        """In which order the machine that is free now looks for a job. Only a place where another kind of job needs another machine changes it."""
        return jobs

    # One object for each run.
    def __init__(self, order: Order) -> None:
        self.order = order  # the newest one
        self.machines: list[Machine] = []  # also those that have ended: every second of them was paid
        self.seconds = 0.0  # since the run began

    def start(self) -> None:
        """Asks for one more machine and comes back at once. As soon as it is ready its state is "free"."""
        raise NotImplementedError

    def look(self) -> list[Machine]:
        """The state of every machine now. They are always the same objects, also those that have ended."""
        raise NotImplementedError

    def give(self, machine: Machine, folder: Path) -> None:
        """Gives a free machine the job in this folder."""
        raise NotImplementedError

    def fetch(self, machine: Machine, folder: Path) -> JobResult:
        """The machine has finished: brings the files into out/ in the folder of the job. After that the machine is free."""
        raise NotImplementedError

    def stop(self, machine: Machine) -> None:
        """Ends one machine. From then on it costs nothing."""
        raise NotImplementedError

    def close(self) -> None:
        """The run is over."""


def of_costs(id: str) -> dict:
    return next(p for p in load("costs")["places"] if p["id"] == id)


class Rented(Place):
    needs_limit, start_seconds = True, 600

    @classmethod
    def why_not(cls) -> str:
        return "Not built yet: nothing here could start, watch or stop a machine there."


class Amd(Rented):
    ends = False
    id, name, usd_per_hour = "amd", of_costs("amd")["name"], of_costs("amd")["usd_per_hour"]
    about = "Rented. You make the machine by hand, with 100 dollars of credit for 30 days. For pictures, clips and voice, not for the live face."


class RunPod(Rented):
    id, name, usd_per_hour = "runpod", of_costs("runpod")["name"], of_costs("runpod")["usd_per_hour"]
    about = "Rented, paid in advance. It runs only while it works."
    most_gpus, best_gpus = 8, 6
