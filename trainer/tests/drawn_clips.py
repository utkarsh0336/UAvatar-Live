"""Test clips, drawn from Eitan's cut-outs of the kit: one good clip, and one for each mistake that the checks of a clip have to find.

Nothing here is made by a video model. The clips only move a still cut-out, so that each mistake is exactly the one that is wanted.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ..checks import seeing
from ..checks.clips import GREEN
from ..video import cv2, write_clip

SIDE, FRAMES, RATE = 960, 33, 16
# Each mistake, and the check that has to find it.
MISTAKES = {"end": "first and last picture", "face": "same face", "hands": "hands", "jump": "no jump", "background": "background", "frame": "inside the frame"}


def stage(cutout: Path) -> np.ndarray:
    """The teacher of a cut-out on a square stage of 960 pixels, in the middle, standing on the lower edge: RGBA."""
    picture = Image.open(cutout).convert("RGBA")
    picture = picture.crop(picture.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    picture = picture.resize((round(picture.width * 760 / picture.height), 760), Image.LANCZOS)
    out = Image.new("RGBA", (SIDE, SIDE))
    out.paste(picture, ((SIDE - picture.width) // 2, SIDE - picture.height))
    return np.asarray(out).copy()


def on_green(rgba: np.ndarray) -> np.ndarray:
    """What the clip shows at its beginning or end: the pose on the green wall, RGB."""
    alpha = rgba[..., 3:4] / 255
    return (rgba[..., :3] * alpha + np.array(GREEN) * (1 - alpha)).round().astype(np.uint8)


def _moved(rgba: np.ndarray, dx: float, dy: float) -> np.ndarray:
    return cv2.warpAffine(rgba, np.float32([[1, 0, dx], [0, 1, dy]]), (SIDE, SIDE), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


def _both(rgba: np.ndarray) -> np.ndarray:
    """Colour above, mask below, as in every finished clip."""
    return np.vstack([on_green(rgba), np.repeat(rgba[..., 3:4], 3, axis=2)])


def pictures(pose: np.ndarray, mistake: str = "", other: np.ndarray | None = None, face: np.ndarray | None = None, hands: np.ndarray | None = None) -> Iterator[np.ndarray]:
    """He sways a little and breathes; the first and the last picture are exactly the pose. `mistake` spoils it in one way."""
    for i in range(FRAMES):
        t = i / (FRAMES - 1)
        calm = math.sin(math.pi * t) ** 2
        now = _moved(pose, 6 * calm * math.sin(1.7 * i / RATE * 2 * math.pi / 3), -3 * calm)
        strength = min(1.0, max(0.0, (calm - 0.3) / 0.4))  # a mistake comes and goes softly: so it is not also a jump
        if mistake == "end" and other is not None:  # it ends in another pose, 40 pixels further right
            mix = min(1.0, max(0.0, (t - 0.4) / 0.5))
            now = (now * (1 - mix) + _moved(other, 40 * mix, 0) * mix).astype(np.uint8)
        if mistake == "jump" and i == FRAMES // 2:
            now = _moved(now, 90, 0)
        if mistake == "frame":
            now = _moved(now, 0, -260 * calm)
        if mistake == "face" and face is not None:
            now = _paste(now, face, strength)
        if mistake == "hands" and hands is not None:
            now = _paste(now, hands, strength)
        both = _both(now)
        if mistake == "background" and strength:  # as if the video model had painted something into the green
            blot = both.copy()
            cv2.ellipse(blot, (SIDE * 5 // 6, SIDE // 6), (SIDE // 9, SIDE // 12), 0, 0, 360, (150, 140, 130), -1)
            both = cv2.addWeighted(blot, strength, both, 1 - strength, 0)
        yield both


def _paste(rgba: np.ndarray, patch: np.ndarray, strength: float = 1.0) -> np.ndarray:
    """`patch` is a stage of its own with the same size: what it shows lies on top."""
    alpha = patch[..., 3:4] / 255 * strength
    out = rgba.astype(np.float32)
    out[..., :3] = out[..., :3] * (1 - alpha) + patch[..., :3] * alpha
    out[..., 3:4] = np.maximum(out[..., 3:4], patch[..., 3:4] * strength)
    return out.astype(np.uint8)


def other_face(pose: np.ndarray, photo: Image.Image) -> np.ndarray | None:
    """The head of another person (`photo`), with hair, laid over the head of the pose with a soft edge. None: no face found."""
    here, there = seeing.faces(Image.fromarray(on_green(pose))), seeing.faces(photo)
    if not here or not there:
        return None
    x, y, w, h = _head(here[0].row[:4])
    sx, sy, sw, sh = _head(there[0].row[:4])
    face = photo.crop((int(sx), int(sy), int(sx + sw), int(sy + sh))).resize((int(w), int(h)), Image.LANCZOS).convert("RGBA")
    soft = Image.new("L", face.size)
    ImageDraw.Draw(soft).ellipse((w * 0.08, h * 0.05, w * 0.92, h * 0.98), fill=255)
    face.putalpha(soft.filter(ImageFilter.GaussianBlur(max(2, w / 20))))
    out = Image.new("RGBA", (SIDE, SIDE))
    out.paste(face, (int(x), int(y)))
    return np.asarray(out).copy()


def _head(box) -> tuple[float, float, float, float]:
    """The box of a face, made larger: the whole head with the hair."""
    x, y, w, h = (float(v) for v in box)
    return x - 0.3 * w, y - 0.45 * h, 1.6 * w, 1.6 * h


def two_more_hands(photo: Image.Image, box: tuple[int, int, int, int], to: tuple[int, int], width: int) -> np.ndarray:
    """Both hands of a photo, cut out of it as a rectangle and laid on the stage at `to`, `width` pixels wide."""
    hands = photo.crop(box)
    hands = hands.resize((width, round(hands.height * width / hands.width)), Image.LANCZOS).convert("RGBA")
    out = Image.new("RGBA", (SIDE, SIDE))
    out.paste(hands, to)
    return np.asarray(out).copy()


def write(file: Path, frames: Callable[[], Iterator[np.ndarray]]) -> Path:
    write_clip(file, frames(), (SIDE, 2 * SIDE), RATE)
    return file


def raw(first: np.ndarray, last: np.ndarray | None = None, frames: int = 33, side: int = 640, arm: tuple[float, float] | None = None, shift: bool = True):
    """Like the raw pictures of a video model, 16 a second: he sways, the light and the colours are a little wrong and change, everything is a little soft and noisy.
    `arm`: the place of the hand, as shares of the side: it writes small letters, and what is close to it goes along. `last`: the second pose, he turns into it.
    Gives the pictures and how far the hand has moved in each, as shares of the side."""
    chance, out, ways = np.random.default_rng(7), [], []
    ends = [cv2.resize(p, (side, side), interpolation=cv2.INTER_AREA) for p in (first, first if last is None else last)]
    y, x = np.mgrid[:side, :side].astype(np.float32)
    for i in range(frames):
        t = i / (frames - 1)
        calm, mix = math.sin(math.pi * t) ** 2, min(1.0, max(0.0, (t - 0.3) / 0.4))
        dx, dy = 0.012 * calm * math.sin(1.7 * i / RATE), -0.004 * calm
        hx, hy = (0.02 * calm * math.sin(3.1 * i / RATE * 2), 0.015 * calm * math.sin(5.3 * i / RATE * 2)) if arm else (0.0, 0.0)
        near = np.exp(-((x / side - arm[0]) ** 2 + (y / side - arm[1]) ** 2) / (2 * 0.12 ** 2)) if arm else np.zeros_like(x)
        free = np.clip((side - y) / (0.4 * side), 0, 1)  # the hips stand still
        from_x, from_y = x - side * (dx * free + hx * near), y - side * (dy * free + hy * near)
        now = [cv2.remap(np.dstack([p[..., :3] * (p[..., 3:] / 255.0), p[..., 3]]).astype(np.float32), from_x.astype(np.float32), from_y.astype(np.float32), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REPLICATE) for p in ends]
        mixed = now[0] * (1 - mix) + now[1] * mix
        rgb = mixed[..., :3] + np.float32(GREEN) * (1 - mixed[..., 3:] / 255)
        if shift:
            wrong = np.float32([1.06, 0.97, 1.05]) * (1 - 0.05 * calm) * (1 - t) + np.float32([0.95, 1.0, 1.04]) * (1 - 0.05 * calm) * t
            rgb = cv2.GaussianBlur(rgb * wrong + np.float32([4, -2, 3]), (0, 0), 0.6) + chance.normal(0, 1.2, rgb.shape)
        out.append(np.clip(rgb, 0, 255).round().astype(np.uint8))
        ways.append((dx + hx, dy + hy))
    return np.stack(out), ways
