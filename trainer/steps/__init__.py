"""The work of the eight steps: one function for each kind of job. It gets the job, the folder in/ and the folder out/, and gives the files and the checks."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..contract import Check, Job
from . import practice

type Work = Callable[[Job, Path, Path], tuple[dict[str, str], list[Check]]]


def work(job: Job) -> Work:
    if job.place == "practice":
        return practice.make
    raise NotImplementedError("Real work of this kind comes with a later prompt")
