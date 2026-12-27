"""An uploaded photo: is it a picture, how large and how light, one person, from which side, which hands, and is it the same person as in the front photo.

The limits of the side were measured on Eitan's 27 pictures of the kit and tried on Noa's; they are in docs/avatar-trainer/STATUS.md. Left and right are
the sides of the picture: "head_45_left" looks to the left edge.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import numpy as np
import pi_heif
from PIL import Image, ImageCms, ImageOps, ImageStat, UnidentifiedImageError

from ..contract import Check, Closer
from ..names import MAYBE_NO_FACE
from . import limit, result, seeing

pi_heif.register_heif_opener()  # the photos of an iPhone. pi-heif only reads, and brings no GPL part
MOST_PIXELS = Image.MAX_IMAGE_PIXELS = 100_000_000  # width × height of one photo; the school's studio refuses the same (school/modules/studio/files.py)
KINDS = ("JPEG", "MPO", "PNG", "WEBP", "HEIF")  # MPO: a JPEG of many phones, with a second picture behind the first
FACES = seeing.FACES
SRGB = ImageCms.createProfile("sRGB")

# The side of the head, from the face mesh: degrees to the side.
FRONT_UP_TO, HALF_UP_TO = 15, 42  # Eitan: front 0 to 8, 45 degrees 25 to 28, side 46 to 59. Noa: 45 degrees up to 38
# The side of the whole body, from MediaPipe pose: the width of the shoulders against the length of the back, and the nose between the ears.
BODY_FRONT, BODY_SIDE, BODY_BEHIND = 0.62, 0.3, 0.95  # Eitan: front 0.71, 45 degrees 0.52 to 0.56, side 0.10 to 0.22; nose 1.04 ear-widths and more at 135
WORDS = {"front": "the front", "45_left": "45° left", "45_right": "45° right", "90_left": "the left side", "90_right": "the right side",
         "135_left": "135° left", "135_right": "135° right", "back": "behind"}
# What each place may show. 90 and 135 degrees are hard to tell apart in a photo, so each lets the other pass. "Left" and "right" are never mixed up.
VIEWS: dict[str, set[str]] = {
    **{p: {"front"} for p in ("head_front", "head_neutral", "head_speaking", "head_listening", "head_looking_up", "body_front", "board_closeup",
                              "board_explaining", "board_listening")},
    "board_pointing": {"front", "45_right"}, "board_looking_back": {"front", "45_right"},  # the board is on the right
    "board_writing": {"90_right", "135_right", "back"},
    **{f"{f}_{a}_{s}": {f"{a}_{s}"} | ({"90_" + s, "135_" + s} if a in ("90", "135") else set()) | ({"back"} if a == "135" else set())
       for f in ("head", "body") for a in ("45", "90", "135") for s in ("left", "right")},
    "head_back": {"back", "135_left", "135_right"}, "body_back": {"back", "135_left", "135_right"},
}


def too_many_pixels(file: Path | BinaryIO) -> str | None:
    """From the header alone, before a single pixel is decoded: the size of a picture that has more pixels than MOST_PIXELS, else None."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # between once and twice the limit Pillow only warns: refused here all the same
            with Image.open(file) as picture:
                w, h = picture.size
        return f"{w:,} × {h:,}" if w * h > MOST_PIXELS else None
    except Image.DecompressionBombError:  # more than twice the limit: Pillow refuses at once
        return f"more than {2 * MOST_PIXELS / 1_000_000:,.0f} million pixels"
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError):
        return None
    finally:
        if hasattr(file, "seek"):
            file.seek(0)


def open_photo(file: Path | BinaryIO) -> Image.Image | None:
    """The upright picture in sRGB, in its full size, without the notes that a phone writes into its files (place, time, device). None: it is no picture."""
    try:
        picture = Image.open(file)
        if picture.format not in KINDS or picture.width * picture.height > MOST_PIXELS:  # from the header: never decoded
            return None
        profile = picture.info.get("icc_profile")
        picture = ImageOps.exif_transpose(picture)
        if profile and picture.mode in ("RGB", "RGBA", "CMYK"):  # for example Display P3 of an iPhone: without this the colours look pale
            try:
                picture = ImageCms.profileToProfile(picture, ImageCms.ImageCmsProfile(BytesIO(profile)), SRGB, outputMode="RGB")
            except (ImageCms.PyCMSError, OSError):
                pass
        picture = picture.convert("RGB")
        picture.info = {}
        return picture
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError, EOFError):
        return None


def count_faces(picture: Image.Image) -> int | None:
    """How many faces are in the picture. None: the small face finder (YuNet, 0.2 MB) is missing on this device."""
    found = seeing.faces(picture)
    return None if found is None else len(found)


@dataclass
class Seen:
    """What the networks see in one photo. None: that network is missing on this device."""

    faces: int | None
    face: seeing.Face | None = None
    turn: tuple[float, float] | None = None
    body: seeing.Body | None = None
    hands: list[np.ndarray] | None = None
    frame: str = ""
    """"head", "half" (at the board), "body" (from head to feet), "": not clear."""
    view: str = ""
    """One of WORDS, "": not clear."""

    @property
    def place(self) -> str:
        """The place that the program would choose. "": it is not sure, I choose."""
        if self.frame in ("head", "body") and self.view and f"{self.frame}_{self.view}" in VIEWS:
            return f"{self.frame}_{self.view}"
        return ""


def see(picture: Image.Image) -> Seen:
    found = seeing.faces(picture)
    seen = Seen(faces=None if found is None else len(found), face=found[0] if found else None)
    if seen.face:
        seen.turn = seeing.turn(picture, seen.face)
    seen.body, seen.hands = seeing.body(picture), seeing.hands(picture)
    seen.frame = _frame(seen, picture.height)
    seen.view = _view(seen)  # it needs the frame
    return seen


def closer(picture: Image.Image, seen: Seen | None = None) -> list[Closer]:
    """What I look at in large before I say "good": the eyes, twice as wide as high, and each hand, as a square."""
    seen, found = seen or see(picture), []

    def add(what: str, x: float, y: float, width: float, height: float) -> None:
        found.append(Closer(what=what, left=round((x - width / 2) / picture.width, 4), top=round((y - height / 2) / picture.height, 4), width=round(width / picture.width, 4)))
    if seen.face and seen.face.row[14] > 0.73:  # below that it is an ear: from behind 0.64 to 0.69, with an eye 0.77 and more
        right, left = seen.face.row[4:6], seen.face.row[6:8]
        wide = max(2.4 * float(np.linalg.norm(left - right)), 0.8 * float(seen.face.row[2]))  # from the side the eyes lie close together
        add("eyes", *((right + left) / 2), wide, wide / 2)
    for points in seen.hands or []:
        low, high = points.min(axis=0), points.max(axis=0)
        side = 1.5 * float((high - low).max())
        add("hand", *((low + high) / 2), side, side)
    return found


def _frame(seen: Seen, height: int) -> str:
    b = seen.body
    if b and max(b.y(27), b.y(28)) <= 0.97 * height and 0.3 * height < (b.y(23) + b.y(24)) / 2 < 0.7 * height:
        return "body"  # the feet are in the picture, the hips in the middle
    if seen.face:
        return "head" if seen.face.height >= 0.28 * height else "half"  # Eitan: head 0.34 and more, at the board 0.27 at most
    if b:
        return "head" if (b.y(11) + b.y(12)) / 2 - b.y(0) >= 0.25 * height else "half"
    return ""


def _shoulders(b: seeing.Body) -> tuple[float, float]:
    """The width of the shoulders against the length of the back, and where the nose is between the ears (in ear-widths, negative: left)."""
    back = abs((b.y(23) + b.y(24)) / 2 - (b.y(11) + b.y(12)) / 2)
    ears = abs(b.x(7) - b.x(8))
    return abs(b.x(11) - b.x(12)) / max(back, 1), (b.x(0) - (b.x(7) + b.x(8)) / 2) / max(ears, 1)


def _view(seen: Seen) -> str:
    b, sure = seen.body, seen.turn[1] if seen.turn else 1.0
    if b and (seen.frame == "body" or not seen.turn):
        wide, nose = _shoulders(b)
        side = "left" if nose < 0 else "right"
        if not seen.face or sure < 0.5 and abs(nose) < 0.3:
            return "back" if wide >= BODY_SIDE else ""  # no face, or one that the mesh does not believe, in the middle of the head
        if wide >= BODY_FRONT:
            return "front"
        if wide < BODY_SIDE:
            return f"90_{side}"
        return f"{'135' if abs(nose) >= BODY_BEHIND else '45'}_{side}"
    if not seen.turn:
        return ""
    degrees, sure = seen.turn
    side, much = "left" if degrees < 0 else "right", abs(degrees)
    if sure < 0.5 and much < HALF_UP_TO:
        return "back"  # the mesh does not believe the face, and it does not look to a side: hair, seen from behind
    if much < FRONT_UP_TO:
        return "front"
    return f"45_{side}" if much < HALF_UP_TO else f"90_{side}"


def face_print(picture: Image.Image) -> np.ndarray | None:
    """The face of the front photo, for the check "same face". None: no face, or SFace is missing."""
    found = seeing.faces(picture)
    return seeing.face_print(picture, found[0]) if found else None


def fingerprint(picture: Image.Image) -> np.ndarray:
    """A grey copy of 32 x 32 pixels. It stays the same when a photo is saved again or made smaller."""
    return np.asarray(picture.convert("L").resize((32, 32), Image.BOX), np.float32)


def double(a: np.ndarray, b: np.ndarray) -> bool:
    """The same photo: on average less than 2 of 255 apart. Eitan's photos saved again as JPEG or WebP, also half as large: 0.66 at most.
    His front photo and his neutral one, the closest two that are not the same: 4.67."""
    return float(np.abs(a - b).mean()) < 2


def check(picture: Image.Image, place: str, front: np.ndarray | None = None, seen: Seen | None = None) -> list[Check]:
    """`place`: which of the 27 pictures it is, "" if nobody knows yet. `front`: the face of the front photo, if there is one."""
    seen = seen or see(picture)
    fewest = 0 if place in MAYBE_NO_FACE or not place else 1
    side, least = max(picture.size), limit("photo", "size").min
    light, range_ = ImageStat.Stat(picture.convert("L")).mean[0], limit("photo", "light")
    found, hands = seen.faces, None if seen.hands is None else len(seen.hands)
    nobody = not place and found == 0 and not seen.body and not hands  # nobody knows the place, and there is no face, no body and no hand: no person at all
    checks = [
        result("photo", "size", side >= least, side, "" if side >= least else f"Too small: {side:,} pixels"),
        result("photo", "light", range_.min <= light <= range_.max, light, "Too dark" if light < range_.min else "Too bright" if light > range_.max else ""),
        result("photo", "one person", None if found is None else fewest <= found <= 1 and not nobody, found,
               "Not checked: the face finder is missing on this device" if found is None
               else "No person found" if nobody else "No face found" if found < fewest else f"{found} people in the picture" if found > 1 else ""),
        _side(seen, place),
        result("picture", "hands", None if hands is None else hands <= limit("picture", "hands").max, hands,
               "Not checked: the hand finder is missing on this device" if hands is None
               else f"{hands} hands in the picture" if hands > limit("picture", "hands").max else ""),
    ]
    mine = seeing.face_print(picture, seen.face) if seen.face and front is not None else None
    if same := same_face(mine, bool(seen.face), seen.view, place, front):
        checks.append(same)
    return checks


def sharp(picture: Image.Image) -> Check:
    """Only for an uploaded photo: a strongly blurred one teaches the models a blurred face."""
    grey = picture.convert("L")
    grey.thumbnail((768, 768))
    a = np.asarray(grey, dtype=np.float32)
    value = float((a[1:-1, 1:-1] * -4 + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]).var())
    if float(a.std()) < 3:  # one colour from edge to edge: there is nothing whose sharpness could be judged (the plain pictures of the tests)
        return result("photo", "sharp", None, value, "Not checked: the picture has no detail")
    least = limit("photo", "sharp").min
    return result("photo", "sharp", value >= least, value, "" if value >= least else "Too blurred")


def _side(seen: Seen, place: str) -> Check:
    degrees = round(seen.turn[0], 1) if seen.turn else None
    wanted = VIEWS.get(place)
    if not wanted:
        return result("picture", "right side", None, degrees, "")  # a hand, or the program chose the place itself: there is nothing to compare
    if not seen.view:
        return result("picture", "right side", None, degrees, "Not checked: the program cannot see the head in this photo")
    ok = seen.view in wanted
    asked = sorted(wanted, key=list(WORDS).index)[0]
    return result("picture", "right side", ok, degrees, "" if ok else f"This photo shows the head from {WORDS[seen.view]}, not from {WORDS[asked]}")


SAME = ("same face", "same face from the side")


def same_face(mine: np.ndarray | None, face: bool, view: str, place: str, front: np.ndarray | None) -> Check | None:
    """Same face as in the front photo. From the side the score is lower and has a limit of its own. From 135 degrees and from behind there is none.
    `mine`: the face of this photo; `face`: whether the photo shows one; `view`: what the program saw."""
    views = VIEWS.get(place) or ({view} if view else set())
    if place == "head_front" or not face or not views:
        return None
    if views <= {"front", "45_left", "45_right"}:
        name = "same face"
    elif views <= {"90_left", "90_right", "135_left", "135_right"} and any(v.startswith("90") for v in views):
        name = "same face from the side"
    else:
        return None
    if front is None:
        return result("picture", name, None, None, "Not checked yet: first a photo from the front")
    if mine is None:
        return result("picture", name, None, None, "Not checked: the face comparison is missing on this device")
    score, least = seeing.same(front, mine), limit("picture", name).min
    return result("picture", name, score >= least, score, "" if score >= least else f"This looks like another person: face score {score:.2f}, at least {least:.2f}")
