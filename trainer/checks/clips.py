"""A finished clip: the colour picture above, the mask below. Each check of trainer/data/checks.json for clips that needs no GPU is here.

It works on any MP4 of this form. The tip of the stylus needs SAM 2 and comes with prompt 10.
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image

from ..contract import Check
from ..video import cv2, read_clip
from . import limit, photos, result, seeing

GREEN = (0, 0xB1, 0x40)
SAME, TURNED = "same face", "same face half turned"
EVERY, PEOPLE = 4, 8  # the background, the edge and the face in every fourth picture, hands in every eighth
HALF_FROM = 30  # degrees to the right, to the board: from here on his photo from the front is the wrong one to compare with, his half turned photos are nearer
SMALLEST_FACE = 60  # pixels: a smaller face is not compared, SFace needs more
EDGE = 0.005  # the teacher may newly touch at most this share of the upper, left and right edge: a few pixels of a soft border


def check(file: Path, first: np.ndarray | None = None, last: np.ndarray | None = None, front: np.ndarray | None = None, people: int = PEOPLE,
          faces: int = EVERY, turned: Sequence[np.ndarray] = ()) -> list[Check]:
    """`first` and `last`: the two pose pictures in RGB, as the clip has to begin and end. `front`: the face of the front photo.
    `turned`: the faces of the photos on which he is turned halfway to the board. `people`, `faces`: hands and faces in every so many pictures."""
    start = end = before = last_border = None
    beside = between(turned)
    steps, clean, edges, hands, scores, number = [], [], [], [], [], 0
    for number, both in enumerate(read_clip(file), 1):
        half = both.shape[0] // 2
        colour, mask = both[:half], both[half:, :, 0]
        small = cv2.resize(colour, (max(1, colour.shape[1] // 4), max(1, half // 4)), interpolation=cv2.INTER_AREA).astype(np.int16)
        if before is not None:
            steps.append(float(np.abs(small - before).mean()))
        before, end, last_border = small, colour, _border(mask)
        if start is None:
            start = colour.copy()
        if (number - 1) % EVERY == 0:
            clean.append(background(both))
            edges.append(last_border)
        if (number - 1) % people == 0:
            picture = Image.fromarray(np.ascontiguousarray(colour))
            seen = seeing.hands(picture)
            hands.append(None if seen is None else len(seen))
        if (number - 1) % faces == 0:
            scores.append(_face(Image.fromarray(np.ascontiguousarray(colour)), front, beside))
    if not number:
        return [result("clip", "background", False, None, "The clip cannot be read")]
    # A jump comes last: most other mistakes make one too, and the first check that fails gives the reason
    return [_ends(start, end, first, last), *_same(scores, front), _hands(hands), _background(clean), _inside(edges, last_border), _jump(steps)]


def _ends(start: np.ndarray, end: np.ndarray, first: np.ndarray | None, last: np.ndarray | None) -> Check:
    if first is None or last is None:
        return result("clip", "first and last picture", None, None, "Not checked: the pose pictures are not there")
    most = max(apart(start, first), apart(end, last))
    ok = most <= limit("clip", "first and last picture").max
    return result("clip", "first and last picture", ok, most, "" if ok else f"the clip does not begin or end in its pose: {most:.1f} apart")


def apart(picture: np.ndarray, pose: np.ndarray) -> float:
    """The mean difference of two pictures, 0 to 255."""
    if pose.shape[:2] != picture.shape[:2]:
        pose = cv2.resize(pose, picture.shape[1::-1], interpolation=cv2.INTER_AREA)
    return float(np.abs(picture.astype(np.int16) - pose[..., :3].astype(np.int16)).mean())


def between(faces: Sequence[np.ndarray]) -> np.ndarray | None:
    """The middle of several photos of one person. With the best of two photos another person came to 0.59, with the middle of both to 0.54."""
    return np.mean([f / np.linalg.norm(f) for f in faces], axis=0) if len(faces) else None


def _face(picture: Image.Image, front: np.ndarray | None, turned: np.ndarray | None = None) -> tuple[str, float] | None:
    """Which check this picture belongs to and its face score. None if it shows no face from the front or half from the side, or a face that is too small."""
    if front is None:
        return None
    found = seeing.faces(picture)
    if not found or found[0].height < SMALLEST_FACE:
        return None
    turn = seeing.turn(picture, found[0])
    if not turn or turn[1] < 0.5 or abs(turn[0]) >= photos.HALF_UP_TO:
        return None
    mine = seeing.face_print(picture, found[0])
    if mine is None:
        return None
    if turned is not None and turn[0] >= HALF_FROM:
        return TURNED, seeing.same(turned, mine)
    return SAME, seeing.same(front, mine)


def _same(scores: list[tuple[str, float] | None], front: np.ndarray | None) -> list[Check]:
    """One line for the pictures from the front, and one more if he turns halfway to the board and there are photos of that. What one picture alone shows does not count:
    while he blinks his eyes are half closed, and the score falls for that moment. A face that becomes another one stays so for longer."""
    checks = []
    for name in (SAME, TURNED):
        seen = [score for which, score in filter(None, scores) if which == name]
        if seen:
            worst, least = min(map(max, seen, seen[1:])) if len(seen) > 1 else seen[0], limit("clip", name).min
            checks.append(result("clip", name, worst >= least, worst, "" if worst >= least else f"the face changes into another person: face score {worst:.2f}"))
        elif name == SAME:  # the face is not turned to the camera
            checks.append(result("clip", name, None, None, "Not checked: no photo from the front" if front is None else ""))
    return checks


def _hands(found: list[int | None]) -> Check:
    if not found or None in found:
        return result("clip", "hands", None, None, "Not checked: the hand finder is missing on this device")
    most = max(found)
    ok = most <= limit("clip", "hands").max
    return result("clip", "hands", ok, most, "" if ok else f"{most} hands in one picture")


def _jump(steps: list[float]) -> Check:
    """The largest change from one picture to the next, against the usual one and against the changes just before and after it.
    A pose that turns slowly into another changes much, but evenly; a jump is one change alone. A still clip changes by less than half a step: that is the floor."""
    if not steps:
        return result("clip", "no jump", None, None, "")
    usual, side = max(float(np.median(steps)), 0.5), [*steps[:1], *steps, *steps[-1:]]
    times = max(step / max(usual, min(side[i], side[i + 2])) for i, step in enumerate(steps))  # min: a picture that jumps away and back makes two big changes
    ok = times <= limit("clip", "no jump").max
    return result("clip", "no jump", ok, times, "" if ok else f"the teacher jumps: one change is {times:.1f} times the usual one")


def _background(clean: list[float | None]) -> Check:
    if None in clean:
        return result("clip", "background", None, None, "Not checked: a photo without a cut-out")
    ok = min(clean) >= limit("clip", "background").min
    return result("clip", "background", ok, min(clean), "" if ok else "the background was not clean")


def _border(mask: np.ndarray) -> np.ndarray:
    """Where the teacher touches the upper, left and right edge, as one line of yes and no. The lower edge is his: he stands on it."""
    return np.concatenate([mask[:2].max(0), mask[:, :2].max(1), mask[:, -2:].max(1)]) > 128


def _inside(edges: list[np.ndarray], last: np.ndarray | None) -> Check:
    """Where the poses themselves touch an edge (a close-up of the head touches the sides with the shoulders), the clip may too, and a little around it."""
    if not edges:
        return result("clip", "inside the frame", None, None, "Not checked: no picture")
    near = max(3, len(edges[0]) // 50)
    poses = np.convolve((edges[0] | (edges[0] if last is None else last)).astype(np.float32), np.ones(2 * near + 1, np.float32), "same") > 0
    most = max(float((e & ~poses).mean()) for e in edges)
    ok = most <= EDGE
    return result("clip", "inside the frame", ok, most, "" if ok else "the teacher leaves the frame: he touches its edge")


def background(both: np.ndarray) -> float | None:
    """How much of the green around the teacher is really green, 0 to 1. None: there is nothing around him."""
    half = both.shape[0] // 2
    colour, mask = both[:half].astype(np.int16), both[half:, :, 0]
    outside = cv2.dilate(mask, np.ones((9, 9), np.uint8)) < 16  # not right at the edge: there the colours are mixed
    if outside.mean() < 0.02:
        return None
    return float((np.abs(colour - np.int16(GREEN)).max(axis=2) < 60)[outside].mean())
