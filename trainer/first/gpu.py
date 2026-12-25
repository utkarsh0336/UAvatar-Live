"""The places where a job can run. To the queue all of them look the same.

A place knows its price, but it never decides about money: the runner (trainer/service/runner.py) counts and stops at my limit.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..lists import load


class Lost(Exception):
    """This GPU has gone in the middle of a job. The job is not to blame and goes to another one."""


class NoGpu(Exception):
    """The place has no GPU for us now. The message says why, in words for the page."""


@dataclass
class Result:
    files: dict[str, bytes]  # by their ending, for example {".mp4": ...}
    measured: list[dict] = field(default_factory=list)  # checks that only the job itself could make


class Place:
    id = name = note = ""
    usd_per_hour = 0.0
    most_gpus = 1
    example = False  # practice: the time and the rupees are examples, nothing is charged
    needs_limit = False  # a rented place never starts without a limit

    def why_not(self) -> str:
        """Empty when jobs can start now. Otherwise the reason, in words for the page."""
        return ""

    def start(self, gpus: int, jobs: list[dict]) -> None:
        """Asks for GPUs for these jobs and comes back at once. Each one joins as soon as it is ready."""
        raise NotImplementedError

    def gpus(self) -> list[str]:
        """The GPUs that are ready now."""
        raise NotImplementedError

    def give(self, gpu: str, job: dict, folder: Path) -> None:
        """Starts one job. Its input files lie in `folder`, the folder of the avatar."""
        raise NotImplementedError

    def result(self, gpu: str) -> Result | None:
        """The result of the job on this GPU, or None while it is at work. Raises Lost."""
        raise NotImplementedError

    def used(self) -> tuple[float, float]:
        """Seconds since the start, and seconds of all GPUs together that have to be paid."""
        raise NotImplementedError

    def stop(self) -> None:
        """Ends everything. Afterwards no GPU of this run is left."""


class Later(Place):
    """A place that a later prompt brings."""

    def why_not(self) -> str:
        return self.note


def _price(id: str) -> dict:
    return next(p for p in load("costs")["places"] if p["id"] == id)


class Desktop(Later):
    id, name, note = "desktop", "My desktop", "Real work on the RTX 3050 comes with prompt 9."


class Amd(Later):
    id, name, note = "amd", "AMD Developer Cloud", "Comes with prompt 13. You decide then."
    usd_per_hour, needs_limit = _price("amd")["usd_per_hour"], True


class Modal(Later):
    id, name, note = "modal", "Modal", "Comes with prompt 13. You decide then."
    usd_per_hour, most_gpus, needs_limit = _price("modal")["usd_per_hour"], 8, True


class RunPod(Later):
    id, name, note = "runpod", "RunPod", "Comes with prompt 13. You decide then."
    usd_per_hour, most_gpus, needs_limit = _price("runpod")["usd_per_hour"], 8, True


def places() -> dict[str, type[Place]]:
    from .practice import Practice
    return {p.id: p for p in (Practice, Desktop, Amd, Modal, RunPod)}


def rupees(place: Place | type[Place], gpu_seconds: float) -> float:
    return gpu_seconds / 3600 * place.usd_per_hour * load("costs")["rupees_per_dollar"]


START_SECONDS = 600  # a rented machine starts and loads the models
RESERVE = 1.25  # late machines, and parts that are made again


def estimate(place: Place | type[Place], gpus: int, jobs: list[dict]) -> dict:
    """Time and cost of these jobs. The lesson waits for all the others. The cost holds a reserve of 25 %. Both are estimates until prompt 14."""
    last = sum(j["seconds"] for j in jobs if j["step"] == "teach")
    seconds = START_SECONDS + sum(j["seconds"] for j in jobs if j["step"] != "teach") / gpus + last
    return {"gpus": gpus, "seconds": round(seconds), "inr": round(rupees(place, gpus * seconds) * RESERVE)}
