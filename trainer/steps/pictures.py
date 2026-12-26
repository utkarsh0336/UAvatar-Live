"""Step 2: a side that I did not upload, made by FLUX.2 [klein] from the photos that are there (trainer/data/picture_texts.json).

Four tries with different seeds. Each goes through every check of the photos; the one that passes all of them and looks most like the front photo stays. The other
three stay beside it on the disk. If none passes, the best one says why, and the service plans the job again with four new seeds.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from ..checks import photos
from ..contract import Check, Job
from ..tools import HAND

TRIES = 4
SIZES = {"head": (1024, 1024), "body": (832, 1248), "board": (1248, 832), "hand": (1024, 1024)}


def seeds(job: Job) -> list[int]:
    """Always the same for the same try, and never one that was used before."""
    return [100 * job.attempt + n for n in range(TRIES)]


def score(checks: list[Check]) -> tuple[int, float]:
    """The larger, the better: first the checks that did not fail, then the face."""
    return -sum(c.ok is False for c in checks), max((c.value or 0 for c in checks if c.name.startswith("same face")), default=0)


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    front = photos.face_print(photos.open_photo(given / job.inputs["head_front"])) if job.inputs.get("head_front") else None
    width, height = SIZES[job.item.split("_")[0]]
    tries: list[tuple[tuple[int, float], Path, list[Check]]] = []
    for n, seed in enumerate(seeds(job), 1):
        file = out / f"try-{n}.png"
        HAND.ask("pictures", {"text": job.settings["text"], "pictures": [str(given / name) for name in job.inputs.values()], "seed": seed, "width": width, "height": height, "to": str(file)})
        with Image.open(file) as p:
            found = photos.check(p.convert("RGB"), job.item, front)
        tries.append((score(found), file, found))
    _, best, checks = max(tries, key=lambda t: t[0])
    best.replace(out / "picture.png")
    return {"picture": "picture.png"}, checks
