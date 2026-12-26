"""Where the head is in a picture: place, size and angle. The live face is put on the moving body with it (PLAN.md, section 9).

All numbers are shares of the width of the picture, so a small clip and a large one have the same.
"""
from __future__ import annotations

import functools
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks import seeing
from ..contract.models import Head
from ..lists import load

SURE = 0.5  # the mesh is so sure at least that it sees a face at all
MOST_TURN = 40  # degrees to the side: beyond that the live face, which looks into the camera, does not fit on this head
FOREHEAD, CHIN, UPPER_LIP, LOWER_LIP = 10, 152, 13, 14
# What does not move when he speaks: the corners of the eyes, the bridge of the nose, the forehead, the temples.
RIGID = [33, 133, 263, 362, 168, 6, 197, 195, 5, 10, 109, 338, 67, 297, 103, 332, 54, 284, 21, 251, 127, 356, 234, 454, 162, 389]


def points_of(picture: Image.Image, near: seeing.Face | None = None) -> tuple[np.ndarray, seeing.Face] | None:
    """The 468 points of the face mesh. `near`: where the face was in the picture before, so that it is not searched for again."""
    if near is None:
        found = seeing.faces(picture)
        if not found:
            return None
        near, rounds = found[0], 4  # as in steps/figure.py: the piece comes from its own points, always in the same way
    else:
        rounds = 1
    points = None
    for _ in range(rounds):
        points = seeing.mesh(picture, near)
        if points is None or points[1] < SURE:
            return None
        low, high = points[0][:, :2].min(axis=0), points[0][:, :2].max(axis=0)
        near = seeing.Face(np.concatenate([low, high - low, near.row[4:]]))
    return points[0], near


def of_points(points: np.ndarray, wide: float) -> Head | None:
    """An open mouth makes a face longer: the chin counts as with closed lips."""
    a, b = points[234], points[454]  # the two cheeks: how far he looks to the side
    if abs(math.degrees(math.atan2(b[2] - a[2], b[0] - a[0]))) > MOST_TURN:
        return None
    top, chin = points[FOREHEAD, :2], points[CHIN, :2] - (points[LOWER_LIP, :2] - points[UPPER_LIP, :2])
    x, y = (top + chin) / 2 / wide
    return Head(x=round(float(x), 5), y=round(float(y), 5), size=round(float(np.linalg.norm(chin - top)) / wide, 5),
                angle=round(math.degrees(math.atan2(float(top[0] - chin[0]), float(chin[1] - top[1]))), 2))


def moved(points: np.ndarray, start: np.ndarray, head: Head) -> Head:
    """The head in another picture of the same face, from everything in it that is rigid. Forehead and chin alone tremble when he speaks, and on the body the live face would
    tremble with them. `start`, `head`: the points and the head of the picture to compare with. Points are shares of the width."""
    a, b = (p[RIGID, 0] + 1j * p[RIGID, 1] for p in (start, points))
    turn = np.vdot(a - a.mean(), b - b.mean()) / np.vdot(a - a.mean(), a - a.mean()).real  # larger and turned, in one complex number
    at = turn * (complex(head.x, head.y) - a.mean()) + b.mean()
    return Head(x=round(float(at.real), 5), y=round(float(at.imag), 5), size=round(head.size * float(abs(turn)), 5), angle=round(head.angle + math.degrees(np.angle(turn)), 2))


def head_of(picture: Image.Image) -> Head | None:
    """None: no face looks this way."""
    found = points_of(picture.convert("RGB"))
    return of_points(found[0], picture.width) if found else None


@functools.lru_cache(maxsize=200)
def _in_file(file: Path) -> dict | None:
    try:
        found = head_of(Image.open(file)) if file.is_file() else None
    except OSError:  # the small models are missing on this device
        return None
    return found and found.model_dump()


def on_poses(poses: dict[str, dict], file: Callable[[str], Path]) -> None:
    """Adds to each pose of the player (timeline.teacher) where his head is, if he looks into the camera: the live face goes there."""
    for p in load("poses")["poses"]:
        if (pose := poses.get(p["id"])) and pose["file"] and p["look"] == "camera":
            pose["head"] = _in_file(file(pose["file"]))
