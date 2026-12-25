"""A finished clip: the colour picture above, the mask below. The check of the background is here; prompts 5 and 10 add the rest."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..contract import Check
from ..video import cv2, read_clip
from . import limit, result

GREEN = (0, 0xB1, 0x40)


def check(file: Path) -> list[Check]:
    clean = [background(picture) for picture in read_clip(file, every=4)]
    if not clean:
        return [result("clip", "background", False, None, "the clip cannot be read")]
    if None in clean:
        return [result("clip", "background", None, None, "Not checked: a photo without a cut-out")]
    ok = min(clean) >= limit("clip", "background").min
    return [result("clip", "background", ok, min(clean), "" if ok else "the background was not clean")]


def background(both: np.ndarray) -> float | None:
    """How much of the green around the teacher is really green, 0 to 1. None: there is nothing around him."""
    half = both.shape[0] // 2
    colour, mask = both[:half].astype(np.int16), both[half:, :, 0]
    outside = cv2.dilate(mask, np.ones((9, 9), np.uint8)) < 16  # not right at the edge: there the colours are mixed
    if outside.mean() < 0.02:
        return None
    return float((np.abs(colour - np.int16(GREEN)).max(axis=2) < 60)[outside].mean())
