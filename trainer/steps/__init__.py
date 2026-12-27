"""The work of the eight steps: one function for each kind of job. It gets the job, the folder in/ and the folder out/, and gives the files and the checks."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PIL import Image

from ..checks import photos
from ..checks.clips import GREEN
from ..contract import Check, Closer, Job
from . import clips, pictures, poses, practice, voice

type Work = Callable[[Job, Path, Path], tuple[dict[str, str], list[Check]]]

REAL: dict[str, Work] = {"picture.make": pictures.make, "pose.make": poses.make, "clip.make": clips.make, "voice.make": voice.make, "voice.read": voice.read,
                         "voice.train": voice.train, "voice.prove": voice.prove, "lesson.make": voice.lesson}


def closer(file: Path) -> list[Closer]:
    """The eyes and the hands in a finished picture or pose, for the page on which I look at it."""
    with Image.open(file) as p:
        picture = p.convert("RGBA")
    wall = Image.new("RGBA", picture.size, (*GREEN, 255))
    wall.alpha_composite(picture)
    return photos.closer(wall.convert("RGB"))


def work(job: Job) -> Work:
    if job.place == "practice":
        return practice.make
    if job.settings.get("candidates"):  # d's pictures of the middle: every candidate is kept with its measures, the owner chooses
        from .look_back import candidates
        return candidates
    if job.kind in REAL:
        return REAL[job.kind]
    raise NotImplementedError("Real work of this kind comes with a later prompt")
