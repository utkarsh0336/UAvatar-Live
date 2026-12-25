"""The money. Every second of a machine costs, also while it starts and while it waits. In practice mode with the prices of trainer/data/costs.json, as an example.

Before my limit would be passed, no new job and no new machine starts. Everything that is finished stays.
"""
from __future__ import annotations

import math
from collections.abc import Iterable

from ..contract import Estimate, Job
from ..gpu.base import Place
from ..lists import load
from .plan import GUESS, SECONDS

RESERVE = 1.25  # everything may take a quarter longer
LAST_SECONDS = 60  # of each machine are held back: so long it may take until it has really ended


def rupees(place: type[Place], seconds: float) -> float:
    """What so many seconds of one machine cost."""
    return seconds / 3600 * place.usd_per_hour * load("costs")["rupees_per_dollar"]


def most_seconds(place: type[Place], gpus: int, limit_inr: float | None) -> float:
    """So many seconds of machines my limit pays."""
    return math.inf if limit_inr is None or not place.usd_per_hour else limit_inr / rupees(place, 1) - LAST_SECONDS * gpus


def estimate(place: type[Place], gpus: int, jobs: Iterable[Job]) -> Estimate:
    """Time and cost of these jobs. The lesson waits for all the others."""
    work = {job.id: SECONDS[job.kind] * GUESS.get(job.kind, 1) for job in jobs}
    last = sum(s for id, s in work.items() if ".teach." in id)
    seconds = place.start_seconds + (sum(work.values()) - last) / gpus + last
    cost = rupees(place, gpus * seconds)
    return Estimate(gpus=gpus, seconds=round(seconds), inr=round(cost * RESERVE), reserve_inr=round(cost * (RESERVE - 1)))


class Purse:
    """What a run may still spend, in seconds of one machine. What is set aside for the jobs in hand is not in it any more."""

    def __init__(self, left: float) -> None:
        self.left = left

    def take(self, seconds: float, then: float = 0) -> bool:
        """Sets money aside for a job or for the start of a machine. `then`: what has to be there for afterwards. False: my limit does not cover it."""
        if (seconds + then) * RESERVE > self.left:
            return False
        self.left -= seconds * RESERVE
        return True
