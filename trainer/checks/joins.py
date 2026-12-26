"""The joins: every pair of clips that can follow each other. The change from the last picture of one to the first of the next must never be larger than the usual change
between two pictures inside the two clips. Then nobody can see where one ends.

    python -m trainer.checks.joins eitan            the clips that this avatar has now, and its still pictures for the movements that have none
    python -m trainer.checks.joins <folder>         the clips in a folder: <movement>/clip.mp4, or <movement>.mp4
"""
from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..contract import Avatar, Check
from ..lists import load
from ..settings import data
from ..video import cv2, read_clip
from . import limit, result

STILL = 0.7  # of 255. No change can be told from this: a still pose that only goes through the video file comes back up to 0.67 beside itself


@dataclass(frozen=True)
class Ends:
    """What a join needs of one clip."""

    id: str
    begins: str  # the pose
    ends: str
    first: np.ndarray
    last: np.ndarray
    usual: float  # the median change from one picture to the next


@dataclass(frozen=True)
class Join:
    a: str
    b: str
    pose: str
    change: float
    usual: float

    @property
    def times(self) -> float:
        return self.change / max(self.usual, STILL)


def ways() -> dict[str, tuple[str, str]]:
    """Each movement and each expression: the pose it starts in and the pose it ends in."""
    return {m["id"]: (m["from"], m["to"]) for m in load("movements")["movements"]} | {e["id"]: ("face", "face") for e in load("expressions")["expressions"]}


def as_seen(colour: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """As it is seen on the page, in front of a light wall, in a quarter of the size: as in the check "no jump"."""
    share = mask[..., None].astype(np.float32) / 255
    picture = colour * share + 225 * (1 - share)
    return cv2.resize(picture, (160, 160), interpolation=cv2.INTER_AREA)


def ends_of(id: str, file: Path) -> Ends:
    before = first = None
    steps = []
    for both in read_clip(file):
        half = both.shape[0] // 2
        now = as_seen(both[:half], both[half:, :, 0])
        if before is None:
            first = now
        else:
            steps.append(float(np.abs(now - before).mean()))
        before = now
    if first is None:
        raise ValueError(f"The clip of “{id}” cannot be read.")
    return Ends(id, *ways()[id], first, before, float(np.median(steps)) if steps else 0.0)


def still(pose: str, file: Path) -> Ends:
    """The cut-out that stands in for a movement without a clip."""
    with Image.open(file) as p:
        picture = np.asarray(p.convert("RGBA"))
    now = as_seen(picture[..., :3], picture[..., 3])
    return Ends(f"the still picture “{pose}”", pose, pose, now, now, 0.0)


def joins(some: Iterable[Ends]) -> list[Join]:
    """Every pair, the worst first. A clip may also follow itself."""
    some = list(some)
    found = [Join(a.id, b.id, a.ends, float(np.abs(a.last - b.first).mean()), float(np.median([u for u in (a.usual, b.usual) if u] or [0.0])))
             for a in some for b in some if a.ends == b.begins and (a.usual or b.usual)]
    return sorted(found, key=lambda j: -j.times)


def check(some: Iterable[Ends]) -> Check:
    found = joins(some)
    if not found:
        return result("clip", "join", None, None, "Not checked: no clip follows another one")
    worst = found[0]
    ok = worst.times <= limit("clip", "join").max
    return result("clip", "join", ok, worst.times, "" if ok else f"he jumps from “{worst.a}” to “{worst.b}”: {worst.times:.1f} times the usual change")


def _all(files: dict[str, Path]) -> list[Ends]:
    with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        return list(pool.map(ends_of, files, files.values()))


def of_avatar(folder: Path) -> list[Ends]:
    """Its real clips and poses. An avatar of practice mode has none: then the drawn ones."""
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    clips = [r for r in (*a.movements, *a.expressions) if r.state == "done" and r.file.endswith(".mp4")]
    some = [r for r in (*clips, *a.poses) if r.state == "done" and r.file and r.practice == all(r.practice for r in clips)]
    return _all({r.id: folder / r.file for r in some if r in clips}) + [still(r.id, folder / r.file) for r in some if r not in clips]


def of_folder(folder: Path) -> list[Ends]:
    known = ways()
    files = {f.parent.name if f.stem == "clip" else f.stem: f for f in sorted(folder.rglob("*.mp4"))}
    return _all({id: f for id, f in files.items() if id in known})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(errors="replace")  # a window or a file that has no arrow
    where = Path(sys.argv[1])
    clips = of_folder(where) if where.is_dir() else of_avatar(data() / "avatars" / sys.argv[1])
    every = joins(clips)
    for j in every[:20]:
        print(f"{j.times:6.2f} times the usual change   {j.a} → {j.b}   ({j.pose}: {j.change:.2f}, usual {j.usual:.2f})")
    end = check(clips)
    print(f"{len(clips)} clips and still pictures, {len(every)} joins. " + ("No join is larger than the usual change." if end.ok else end.say + "."))
    sys.exit(end.ok is False)
