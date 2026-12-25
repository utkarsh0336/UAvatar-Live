"""The checks that need no GPU. They are real in practice mode too. The limits come from trainer/data/checks.json."""
from __future__ import annotations

import io
import os
from functools import cache
from pathlib import Path
from threading import Lock

import numpy as np
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError

from ..lists import load
from ..names import MAYBE_NO_FACE
from ..settings import big

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402

Image.MAX_IMAGE_PIXELS = 100_000_000
FACES = "face_detection_yunet_2023mar.onnx"
GREEN = (0, 0xB1, 0x40)


def limit(what: str, name: str) -> dict:
    return next(c["limit"] for c in load("checks")["checks"] if (c["what"], c["name"]) == (what, name))


def result(name: str, ok: bool | None, value: float | None, say: str = "") -> dict:
    """One check. `ok` is None when it could not be made here; `say` is for the page, and empty when all is well."""
    return {"name": name, "ok": None if ok is None else bool(ok), "value": None if value is None else round(float(value), 3), "say": say}


def open_photo(data: bytes) -> Image.Image | None:
    """The upright picture, without the notes that a phone writes into its files (place, time, device). None: it is no picture."""
    try:
        picture = Image.open(io.BytesIO(data))
        if picture.format not in ("JPEG", "PNG", "WEBP"):
            return None
        return ImageOps.exif_transpose(picture).convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError, SyntaxError):
        return None


_one_at_a_time = Lock()  # the network breaks when two threads use it together: an upload and a run, or two runs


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


def photo(picture: Image.Image, place: str) -> list[dict]:
    """Size, light and one person. `place`: which of the 27 pictures it is; from behind there may be no face."""
    fewest = 0 if place in MAYBE_NO_FACE else 1
    side, least = max(picture.size), limit("photo", "size")["min"]
    light, range_ = ImageStat.Stat(picture.convert("L")).mean[0], limit("photo", "light")
    found = count_faces(picture)
    return [
        result("size", side >= least, side, "" if side >= least else f"Too small: {side:,} pixels"),
        result("light", range_["min"] <= light <= range_["max"], light, "Too dark" if light < range_["min"] else "Too bright" if light > range_["max"] else ""),
        result("one person", None if found is None else fewest <= found <= 1, found,
               "Not checked: the face finder is missing on this device" if found is None
               else "No face found" if found < fewest else f"{found} people in the picture" if found > 1 else ""),
    ]


def clip_picture(both: np.ndarray) -> list[dict]:
    """One picture of a clip: colour above, mask below. The green around the teacher has to be clean."""
    half = both.shape[0] // 2
    colour, mask = both[:half].astype(np.int16), both[half:, :, 0]
    outside = cv2.dilate(mask, np.ones((9, 9), np.uint8)) < 16  # not right at the edge: there the colours are mixed
    if outside.mean() < 0.02:
        return [result("background", None, None, "Not checked: a photo without a cut-out")]
    clean = (np.abs(colour - np.int16(GREEN)).max(axis=2) < 60)[outside].mean()
    least = limit("clip", "background")["min"]
    return [result("background", clean >= least, clean, "" if clean >= least else "the background was not clean")]


def check(job: dict, files: list[Path]) -> list[dict]:
    """The checks of one result. Which ones are possible depends on the kind of the job and on what lies in the file."""
    if job["kind"] == "picture":
        picture = open_photo(files[0].read_bytes())
        return photo(picture, job["item"]) if picture else [result("size", False, None, "This is not a picture")]
    if job["kind"] == "clip" and files[0].suffix == ".jpg":
        return clip_picture(np.asarray(Image.open(files[0]).convert("RGB")))
    return []


def passed(checks: list[dict]) -> bool:
    return all(c["ok"] is not False for c in checks)


def problem(checks: list[dict]) -> str:
    """What is wrong, in the words of the first check that failed."""
    return next((c["say"] for c in checks if c["ok"] is False), "")
