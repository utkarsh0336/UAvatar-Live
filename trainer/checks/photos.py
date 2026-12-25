"""An uploaded photo: is it a picture, how large, how light, and is there one person in it. Prompt 5 adds the rest."""
from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from threading import Lock
from typing import BinaryIO

import numpy as np
import pillow_heif
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

from ..contract import Check
from ..names import MAYBE_NO_FACE
from ..settings import big
from . import limit, result

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402

pillow_heif.register_heif_opener()  # the photos of an iPhone
Image.MAX_IMAGE_PIXELS = 100_000_000
KINDS = ("JPEG", "MPO", "PNG", "WEBP", "HEIF")  # MPO: a JPEG of many phones, with a second picture behind the first
FACES = "face_detection_yunet_2023mar.onnx"


def open_photo(file: Path | BinaryIO) -> Image.Image | None:
    """The upright picture, without the notes that a phone writes into its files (place, time, device). None: it is no picture."""
    try:
        picture = Image.open(file)
        if picture.format not in KINDS:
            return None
        picture = ImageOps.exif_transpose(picture).convert("RGB")
        picture.info = {}
        return picture
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError, EOFError):
        return None


_one_at_a_time = Lock()  # the network breaks when two threads use it together


@cache
def _finder(file: Path):
    # The network has a fixed input of 640 x 640 pixels and finds faces between 10 and 300 pixels.
    return cv2.FaceDetectorYN.create(str(file), "", (640, 640), 0.6)


def count_faces(picture: Image.Image) -> int | None:
    """How many faces are in the picture. None: the small face finder (YuNet, 0.2 MB) is missing on this device."""
    file = big("models") / FACES
    if not file.is_file():
        return None
    small = picture.copy()
    small.thumbnail((640, 640))
    square = np.zeros((640, 640, 3), np.uint8)
    square[: small.height, : small.width] = np.asarray(small)[..., ::-1]
    with _one_at_a_time:
        found = _finder(file).detect(square)[1]
    return 0 if found is None else len(found)


def check(picture: Image.Image, place: str) -> list[Check]:
    """`place`: which of the 27 pictures it is, "" if nobody knows yet. From behind there may be no face."""
    fewest = 0 if place in MAYBE_NO_FACE or not place else 1
    side, least = max(picture.size), limit("photo", "size").min
    light, range_ = ImageStat.Stat(picture.convert("L")).mean[0], limit("photo", "light")
    found = count_faces(picture)
    return [
        result("photo", "size", side >= least, side, "" if side >= least else f"Too small: {side:,} pixels"),
        result("photo", "light", range_.min <= light <= range_.max, light, "Too dark" if light < range_.min else "Too bright" if light > range_.max else ""),
        result("photo", "one person", None if found is None else fewest <= found <= 1, found,
               "Not checked: the face finder is missing on this device" if found is None
               else "No face found" if found < fewest else f"{found} people in the picture" if found > 1 else ""),
    ]
