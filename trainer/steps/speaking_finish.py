"""What a raw speaking film still needs before the lesson plays it, made on the processor, in two halves. Between them the film may go through the late pass on a card.

The first half: python -m trainer.steps.speaking_finish raw <run> <run>/repaired [piece ...]     from raw film to raw film: the same size, the same number of pictures
    mouth      teeth, tongue and lips keep the colours that they have in the good pictures of the same film; a single picture that is unlike both of its neighbours becomes like them
    seams      the network makes 28 pictures at once. In the first one of each run he jumps down by about half a pixel, gets darker for five pictures and sharper for eight
    blinks     what is more than one in three seconds goes: his open eyes from the picture before and after it
<folder>/<piece>/raw.mkv, result.json, and film.mp4 to look at. In <run>/repaired the late pass finds them (gpu step late --repaired), and gpu films takes them into the lesson.

The second half: python -m trainer.steps.speaking_finish lesson <run> <folder> [piece ...]     the films of a try as the lesson would play them; for a lesson, steps/speaking_lesson.py does it
    later      every picture comes one picture later
    quiet      the film ends where his hands rest, his lips are nearly closed and his eyes are open
    and he is cut out (`finished` in speaking_lesson.py)
It takes the repaired films of the run where there are some. --from <folder>: those of the late pass, or any other. --two: two films at a time, if 4 GB of memory are free.

Why, and how it was measured (27 December, the ten films of the first try and the four of the second one): three judges named each of these faults with the second at which they saw it.
The sound. "Today we look for a number that is hiding. Its name is x. ... Three times this number, plus five": in eight films, in each of the six places with m, mb or p, his lips
closed 46 ms before the closed sound began and opened 14 ms after it had ended. One picture later they close as it begins (6 ms early) and open 54 ms after it; two pictures later they
close 34 ms late and stay closed for 94 ms of the vowel. How loud he is fits best 1 to 2 pictures later, but a mouth goes ahead of the loudness in every real film too. So it is one."""
from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks import seeing
from ..video import cv2, read_clip, write_clip
from . import speaking
from .speaking_program import TALK, Film, with_sound

RATE = 25
LATER = 1  # pictures

# --- the points of the face mesh ---
INNER = (78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95)  # the inner edge of the lips, all around
OUTER = (61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146)
LIDS = ((33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7), (263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249))
OPEN = ((159, 145, 33, 133), (386, 374, 362, 263))  # the upper and the lower lid, the two corners
STILL = (33, 133, 362, 263, 168, 6, 197, 195, 5, 127, 356, 234, 454, 117, 346, 50, 280)  # what does not move when he blinks
BROW, CHIN, NOSE = 10, 152, 1


def watched(pictures: Iterable[np.ndarray], each: Callable[[int, np.ndarray, np.ndarray], None] = lambda n, p, points: None) -> np.ndarray:
    """The face mesh in every picture: number x 468 x 2, in pixels, nan where there is no face. The face is looked for once and then followed by its own points: that is three times
    faster than to look for it in every picture, and the points tremble less."""
    out, face, home = [], None, None
    for n, rgb in enumerate(pictures):
        picture, found = Image.fromarray(rgb), None
        if face is not None:
            found = seeing.mesh(picture, face)
        if not found or found[1] < 0.5:
            face = next(iter(seeing.faces(picture) or []), None)
            found = face and seeing.mesh(picture, face)
            home = found and face.row[:2] - found[0][:, :2].mean(0)
        if found and found[1] >= 0.5:
            points = found[0][:468, :2].astype(np.float32)
            face = seeing.Face(face.row.copy())
            face.row[:2] = points.mean(0) + home
        else:
            points, face = np.full((468, 2), np.nan, np.float32), None
        out.append(points)
        each(n, rgb, points)
    return np.stack(out)


def opening(points: np.ndarray, pairs=((13, 14), (312, 317), (82, 87))) -> np.ndarray:
    """How far his lips are apart, in shares of the distance between his eyes."""
    wide = np.linalg.norm(points[:, 33] - points[:, 263], axis=1)
    return np.mean([np.linalg.norm(points[:, a] - points[:, b], axis=1) for a, b in pairs], axis=0) / np.maximum(wide, 1e-6)


def eyes(points: np.ndarray) -> np.ndarray:
    """How far his eyes are open: the height in shares of the width."""
    between = lambda a, b: np.linalg.norm(points[:, a] - points[:, b], axis=1)  # noqa: E731
    return np.mean([between(a, b) / np.maximum(between(c, d), 1e-6) for a, b, c, d in OPEN], axis=0)


def _soft(v: np.ndarray, low: float, high: float) -> np.ndarray:
    t = np.clip((v - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


# --- a small part of a picture around some points ---
@dataclass
class Part:
    left: int
    top: int
    rgb: np.ndarray

    @classmethod
    def of(cls, rgb: np.ndarray, points: np.ndarray, more: float) -> Part:
        """The points and `more` pixels around them."""
        low, high = np.floor(points.min(0) - more).astype(int), np.ceil(points.max(0) + more).astype(int) + 1
        left, top = np.clip(low, 0, [rgb.shape[1] - 2, rgb.shape[0] - 2])
        return cls(int(left), int(top), rgb[top:max(top + 2, high[1]), left:max(left + 2, high[0])].copy())

    def mask(self, points: np.ndarray, wider: float = 0.0, soft: float = 0.8) -> np.ndarray:
        """0 to 1: inside of these points, `wider` pixels beyond them, with a soft edge."""
        fine, (high, wide) = 4, self.rgb.shape[:2]
        shape = np.zeros((high * fine, wide * fine), np.uint8)
        cv2.fillPoly(shape, [np.round((points - [self.left, self.top] + 0.5) * fine).astype(np.int32)], 255)
        if wider:
            size = 2 * round(abs(wider) * fine) + 1
            shape = (cv2.dilate if wider > 0 else cv2.erode)(shape, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size)))
        return cv2.GaussianBlur(cv2.resize(shape, (wide, high), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), soft)


def _onto(other: Part, points: np.ndarray, part: Part, to: np.ndarray) -> np.ndarray:
    """The other part, carried by its points onto the points of this one: moved, turned, a little stretched."""
    a, b = points - [other.left, other.top], to - [part.left, part.top]
    way = np.linalg.lstsq(np.column_stack([a, np.ones(len(a))]), b, rcond=None)[0].T.astype(np.float32)
    return cv2.warpAffine(other.rgb, way, part.rgb.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.float32) / 255, cv2.COLOR_RGB2LAB)


def _rgb(lab: np.ndarray) -> np.ndarray:
    return np.clip(cv2.cvtColor(lab.astype(np.float32), cv2.COLOR_LAB2RGB) * 255, 0, 255)


# --- the mouth ---
BINS = np.arange(0, 101, 10)  # of the light
UNLIKE = 6.0  # of the colour numbers a and b: so far from the usual colour of his mouth a pixel may be


@dataclass
class Colours:
    """The colours of his mouth, from all pictures of the film: the wrong ones are few. `inside`: for each light the usual a and b of teeth, tongue and the dark behind them.
    `lips`: so much yellow there is for each red. `red`: how red they usually are."""

    inside: np.ndarray
    lips: float
    red: float

    @classmethod
    def of(cls, parts: list[Part], points: list[np.ndarray]) -> Colours:
        inside, lips = [], []
        for part, p in zip(parts, points):
            lab, inner, outer = _lab(part.rgb), part.mask(p[list(INNER)], soft=0.4) > 0.8, part.mask(p[list(OUTER)], -1.0, 0.4) > 0.8
            inside.append(lab[inner])
            lips.append(lab[outer & (part.mask(p[list(INNER)], 1.5, 0.4) < 0.05)])
        inside, lips = np.concatenate(inside), np.concatenate(lips)
        usual = np.array([[4.0, 3.0]] * len(BINS), np.float32)
        natural = inside[(inside[:, 1] > -1) & (inside[:, 2] > 0) & (inside[:, 1] < 25)]  # on a mouth nothing is green, blue or violet
        for n, light in enumerate(BINS):
            near = natural[np.abs(natural[:, 0] - light) < 8]
            if len(near) > 80:
                usual[n] = np.clip(np.median(near[:, 1:], axis=0), [0, 1], [12, 14])
        red = lips[lips[:, 1] > 8]
        if len(red) < 200:
            return cls(usual, 0.6, 24.0)
        return cls(usual, float(np.clip(np.median(red[:, 2] / red[:, 1]), 0.35, 1.1)), float(np.clip(np.median(red[:, 1]), 14, 34)))


def natural(lab: np.ndarray, his: Colours) -> tuple[np.ndarray, np.ndarray]:
    """The same picture with the colours of a mouth, the light stays; and how much each pixel was changed, 0 to 1."""
    light, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    usual = np.stack([np.interp(light, BINS, his.inside[:, i]) for i in (0, 1)], axis=-1)
    red = _soft(a, 9, 16)  # lips and tongue: there the yellow has to fit to the red. Else teeth and the dark
    full = np.minimum(a, his.red + 0.3 * np.maximum(a - his.red, 0))  # neon is also too red
    wanted = np.stack([full * red + usual[..., 0] * (1 - red), np.maximum(b, full * his.lips) * red + usual[..., 1] * (1 - red)], axis=-1)
    green, blue = usual[..., 0] - a, np.where(red > 0.5, 0.75 * a * his.lips - b + UNLIKE / 2, usual[..., 1] - b)
    much = _soft(np.maximum(green, blue), UNLIKE / 2, UNLIKE * 1.5)
    much = np.maximum(much, cv2.GaussianBlur(much, (0, 0), 0.8))
    out = lab.copy()
    out[..., 1:] = lab[..., 1:] * (1 - much[..., None]) + wanted * much[..., None]
    return out, much


# A mouth of which one half is black, or teeth like a clump: the colours are right then, the shape is not
UPPER, LOWER = (78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308), (78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308)  # the inner edge from corner to corner
OPEN_ENOUGH = 0.05  # of the distance between his eyes: below it nothing is seen of the inside
PLACES = 22  # from corner to corner
WRONG, BESIDE, CLEAN = 4.0, 2.3, 1.0  # so far, on average, the colours of the inside are from those of a mouth, as the eye sees it (less in the dark): the shape is broken
#                                        too; so far it is also in the picture beside it; the picture is good
WORST = 9.0  # in a run that is too long to replace all of it
SHORT = 5  # pictures. A longer run keeps its shapes: his mouth would stand still behind the lips
ALIKE = 0.035  # of the distance between his eyes: so far, on average, the edges of the lips may be from those of the picture that gives its inside
AS_OPEN = 0.75  # of how far his mouth is open: a mouth that is nearly closed is not pulled up, its teeth would be blurred


def _edges(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, np.ndarray, np.ndarray]:
    """The mouth in its own directions: the left corner, the way to the right one, how wide it is, and how far the edges of the lips are from that line at PLACES places."""
    corner, way = points[78], points[308] - points[78]
    wide = float(max(1.0, np.linalg.norm(way)))
    way = way / wide
    down, at = np.float32([-way[1], way[0]]), np.linspace(0, 1, PLACES)
    edges = []
    for line in (UPPER, LOWER):
        of = points[list(line)] - corner
        edges.append(np.interp(at, np.maximum.accumulate(of @ way / wide), of @ down))
    return corner, way, wide, edges[0], edges[1]


def _taken(part: Part, points: np.ndarray, at: np.ndarray, between: np.ndarray) -> np.ndarray:
    """The pixels at these places of the mouth: `at` from corner to corner, `between` from the upper to the lower lip."""
    corner, way, wide, upper, lower = _edges(points - [part.left, part.top])
    places = np.linspace(0, 1, PLACES)
    high, low = np.interp(at, places, upper), np.interp(at, places, lower)
    off = high + between * (low - high)
    x, y = corner[0] + at * wide * way[0] - off * way[1], corner[1] + at * wide * way[1] + off * way[0]
    return cv2.remap(part.rgb, x.astype(np.float32), y.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def carried(other: Part, others: np.ndarray, part: Part, points: np.ndarray) -> np.ndarray:
    """The inside of another mouth in the lips of this one: every place keeps its share of the way between the corners and between the lips."""
    corner, way, wide, upper, lower = _edges(points - [part.left, part.top])
    y, x = np.mgrid[:part.rgb.shape[0], :part.rgb.shape[1]].astype(np.float32)
    x, y = x - corner[0], y - corner[1]
    at = np.clip((x * way[0] + y * way[1]) / wide, 0, 1)
    places = np.linspace(0, 1, PLACES)
    high, low = np.interp(at, places, upper), np.interp(at, places, lower)
    return _taken(other, others, at, np.clip((-x * way[1] + y * way[0] - high) / np.maximum(low - high, 1.0), -0.3, 1.3))


def slips(parts: list[Part | None], points: np.ndarray, lips: np.ndarray, his: Colours) -> dict[int, int]:
    """The pictures in which the network lost his mouth, and for each the good picture whose inside takes its place: the lips have nearly the same shape there, and it is near. How
    they are found: wherever the shape was broken (one half black, teeth like a clump or a net), much of it was green, blue or violet too. A run of them gets one and the same."""
    size = np.linalg.norm(points[:, 33] - points[:, 263], axis=1)
    wrong, light, fine = np.zeros((3, len(parts)))
    for n, part in enumerate(parts):
        if part and lips[n] > OPEN_ENOUGH:
            inner, lab = part.mask(points[n][list(INNER)], soft=0.4), _lab(part.rgb)
            middle = lambda v: float((v * inner).sum() / max(1.0, inner.sum()))  # noqa: E731
            light[n], fine[n] = middle(lab[..., 0]), middle(np.abs(cv2.Laplacian(lab[..., 0], cv2.CV_32F))) / size[n]
            wrong[n] = middle(np.abs(natural(lab, his)[0] - lab).sum(-1) * np.clip(lab[..., 0] / 30, 0.2, 1))
    known = np.array([n for n, part in enumerate(parts) if part])
    if len(known) < 2:
        return {}
    shape = {n: np.concatenate([np.stack(e[3:]).ravel(), [e[2]]]) / size[n] for n in known for e in [_edges(points[n])]}
    good = np.array([n for n in known if lips[n] > OPEN_ENOUGH and wrong[n] < CLEAN], int)
    good = good[fine[good] >= 0.8 * np.median(fine[good])] if len(good) else good  # not one that is blurred by a fast movement
    out = {}
    for run in _broken(wrong) if len(good) else ():
        far = np.array([np.mean([np.abs(shape[g] - shape[k]).mean() for k in run]) for g in good])
        far[lips[good] < AS_OPEN * lips[run].mean()] = 1
        best = int(np.argmin(far + 0.0001 * np.abs(good - run[0]) + 0.0012 * np.abs(light[good] - light[run].mean())))
        if far[best] < ALIKE:
            out |= dict.fromkeys(run, int(good[best]))
    return out


def _broken(wrong: np.ndarray) -> list[list[int]]:
    """The short runs of pictures without a mouth that can be used, with what is not good right beside them; of a long one only the worst pictures, if those are few."""
    out, taken = [], set()
    for much in (WRONG, WORST):
        bad, n = {k for k in np.flatnonzero(wrong > much).tolist() if k not in taken}, 0
        while n < len(wrong):
            run = []
            while n in bad:
                run.append(n)
                n += 1
            n += 1
            if not 0 < len(run) <= SHORT:
                continue
            while len(run) < SHORT:
                beside = [k for k in (run[0] - 1, run[-1] + 1) if 0 <= k < len(wrong) and k not in taken and BESIDE < wrong[k] <= much]
                if not beside:
                    break
                run = sorted([*run, max(beside, key=lambda k: wrong[k])])
            out.append(run)
            taken |= set(run)
    return out


def mended(n: int, parts: list[Part | None], points: np.ndarray, his: Colours, tone: np.ndarray, apart: float, other: int | None = None) -> np.ndarray:
    """The mouth of picture n. `tone`: what the colour of his lips needs in this picture to be as it is around it. `other`: the
    picture whose inside of the mouth is taken. Outside of the lips nothing changes."""
    part, p = parts[n], points[n]
    lips, inner = part.mask(p[list(OUTER)], 0.3), part.mask(p[list(INNER)], 0.7)
    lab = _lab(part.rgb)
    if other is not None:
        lab = lab + (_lab(carried(parts[other], points[other], part, p)) - lab) * inner[..., None]
    elif 0 < n < len(parts) - 1 and parts[n - 1] and parts[n + 1] and apart > 0.02:
        around = [_lab(_onto(parts[i], points[i][list(OUTER)], part, p[list(OUTER)])) for i in (n - 1, n + 1)]
        far = lambda x, y: float((np.abs(x - y).sum(-1) * inner).sum() / max(1.0, inner.sum()))  # noqa: E731
        both, beside = far(*around), min(far(lab, around[0]), far(lab, around[1]))
        alone = float(_soft(np.float32(beside / max(8.0, both)), 1.5, 2.2))  # this picture alone is different: its neighbours are alike
        lab = lab + (sum(around) / 2 - lab) * (alone * inner)[..., None]
    lab, _ = natural(lab, his)
    lab[..., 1:] += tone * (lips * (1 - inner))[..., None]
    # The network draws a comb or a net of black lines over his teeth. Real gaps between teeth are faint from here
    filled = cv2.morphologyEx(lab[..., 0], cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    lab[..., 0] += np.maximum(filled - lab[..., 0] - 6, 0) * 0.6 * _soft(filled, 50, 65) * inner
    return part.rgb + (_rgb(lab) - part.rgb) * lips[..., None]


def tones(parts: list[Part | None], points: np.ndarray, his: Colours) -> np.ndarray:
    """What the colour of his lips needs in every picture (a and b): single pictures and short runs with neon pink lips become as the pictures around them."""
    seen = np.full((len(parts), 2), np.nan, np.float32)
    for n, part in enumerate(parts):
        if part:
            ring = part.mask(points[n][list(OUTER)], -1.0, 0.4) * (1 - part.mask(points[n][list(INNER)], 1.0, 0.4))
            lab, _ = natural(_lab(part.rgb), his)
            seen[n] = (lab[..., 1:] * ring[..., None]).sum((0, 1)) / max(1e-3, ring.sum())
    if np.isnan(seen).all():
        return np.zeros_like(seen)
    usual = np.nanmedian(seen, axis=0)
    wide = np.pad(np.where(np.isnan(seen), usual, seen), ((12, 12), (0, 0)), mode="edge")
    around = 0.5 * np.median(np.lib.stride_tricks.sliding_window_view(wide, 25, axis=0), axis=-1) + 0.5 * usual
    need = np.nan_to_num(around - seen)
    return np.sign(need) * np.maximum(np.abs(need) - 1.0, 0)


# --- the seams between two runs of the network ---
FALLS = np.float32([1, 0.31, 0.15, 0.06])  # how he goes on to fall in the pictures after the jump, measured in the silent films
TALL = 141.0  # pixels from his brow to his chin in the films in which this was measured. In a larger film he jumps further
HEAD = 0.35  # of what his chest falls, his head does
DARK = np.float32([-1.36, -1.25, -1.45, -1.75, -1.15, -0.6, -0.28, -0.12]) / 1.36  # his light after a seam against before it
COLOURS = np.float32([-1.8, -0.95, -1.3])  # of 255, red, green, blue, in the first picture after a seam
SHARP = np.float32([5, 5, 5.8, 6.2, 5.6, 3.8, 2.6, 2.0, 1.5, 0.8]) / 100  # so much more fine detail
FIRST, NEXT = TALK.first, TALK.new  # the seams of FlashTalk; another network has them at other places (speaking_program.Shape)
REACH = NEXT // 2  # pictures on both sides over which a jump is spread


def seams(pictures: int) -> list[int]:
    """The first picture of every run of the network but the first."""
    return list(range(FIRST, pictures, NEXT))


def _fallen(a: np.ndarray, b: np.ndarray, where: tuple[int, int, int, int]) -> float:
    """So many pixels this part of him went down from the one picture to the next one."""
    left, top, right, bottom = (max(0, v) for v in where)
    one, two = a[top:bottom, left:right], b[top:bottom, left:right]
    if min(one.shape) < 24:
        return np.nan
    points = cv2.goodFeaturesToTrack(one, 150, 0.005, 6, blockSize=5)
    if points is None or len(points) < 8:
        return np.nan
    how = {"winSize": (15, 15), "maxLevel": 2, "criteria": (3, 30, 0.003)}
    there, ok, _ = cv2.calcOpticalFlowPyrLK(one, two, points, None, **how)
    back, too, _ = cv2.calcOpticalFlowPyrLK(two, one, there, None, **how)
    good = (ok.ravel() == 1) & (too.ravel() == 1) & (np.abs(back - points).max(axis=(1, 2)) < 0.15)
    return float(np.median((there - points)[good][:, 0, 1])) if good.sum() >= 8 else np.nan


BEFORE, AFTER = 4, 6  # pictures around a seam in which his own movement is seen


def jump(falls: np.ndarray, usual: float, trust: float) -> float:
    """How far he jumps in the first picture of a run. `falls`: how far he went down into each picture from BEFORE pictures before the seam on. His own movement goes on smoothly (a
    curve of the second degree), the jump does not. Where his movement hides it, what is usual counts."""
    at = np.arange(len(falls)) - BEFORE
    shape = np.zeros(len(falls))
    for n, v in enumerate(FALLS):
        shape[at == n] = v
    known = ~np.isnan(falls)
    if known.sum() < 7:
        return usual
    ways = np.column_stack([np.ones(len(at)), at / 5, (at / 5) ** 2, shape])[known]
    found, *_ = np.linalg.lstsq(ways, falls[known], rcond=None)
    left = falls[known] - ways @ found
    unsure = float((left @ left) / max(1, len(left) - 4) * np.linalg.inv(ways.T @ ways)[3, 3])
    share = trust**2 / (trust**2 + unsure)
    return float(np.clip(share * found[3] + (1 - share) * usual, -0.3, 2.5))


def spread(pictures: int, jumps: dict[int, float]) -> np.ndarray:
    """What every picture has to go down so that a jump becomes a slow way over REACH pictures on both sides, which nobody sees. Far from a seam it is 0."""
    out = np.zeros(pictures)
    for seam, size in jumps.items():
        whole, at = size * FALLS.sum(), np.arange(pictures) - seam
        fell = size * np.array([FALLS[:max(0, min(len(FALLS), n + 1))].sum() for n in at])
        out += whole * _soft(at.astype(float), -REACH, REACH) - fell
    return out


def _over(pictures: int, shape: np.ndarray) -> np.ndarray:
    out = np.zeros(pictures)
    for seam in seams(pictures):
        some = shape[:pictures - seam]
        out[seam:seam + len(some)] += some
    return out


# --- blinks ---
EVERY = 3.0  # seconds: one blink in so many is enough. A person has 3 to 5 in twelve seconds
SHUT, NEARLY = 0.5, 0.85  # of how far his eyes are usually open


def shut(open_: np.ndarray) -> list[tuple[int, int]]:
    """Every blink: the first and the last picture in which his lids are on their way."""
    usual = float(np.nanmedian(open_))
    closed, out = np.nan_to_num(open_, nan=usual) < SHUT * usual, []
    for n in np.flatnonzero(closed):
        if out and n <= out[-1][1]:
            continue
        a = b = n
        while a > 0 and open_[a - 1] < NEARLY * usual:
            a -= 1
        while b < len(open_) - 1 and open_[b + 1] < NEARLY * usual:
            b += 1
        out.append((a, b))
    return out


def too_many(all_: list[tuple[int, int]], every: float = EVERY) -> list[tuple[int, int]]:
    """Which of them go: what comes sooner than `every` seconds after one that stays."""
    out, last = [], -1e9
    for a, b in all_:
        if a - last < every * RATE:
            out.append((a, b))
        else:
            last = b
    return out


def awake(part: Part, points: np.ndarray, others: list[tuple[Part, np.ndarray, float]]) -> np.ndarray:
    """His open eyes from the pictures before and after the blink (`others`: the part, its points, its share), carried by the points of his face, softly over the closed ones."""
    here = list(STILL)
    seen = sum(_onto(p, q[here], part, points[here]).astype(np.float32) * share for p, q, share in others)
    out = part.rgb.astype(np.float32)
    for side in LIDS:
        at = np.mean([_moved(q[list(side)], q[here], points[here]) for _, q, _ in others], axis=0)  # where the open lids would be in this picture
        wide = float(np.ptp(at[:, 0]))
        mask = part.mask(np.concatenate([at, points[list(side)]])[cv2.convexHull(np.concatenate([at, points[list(side)]]).astype(np.float32), returnPoints=False).ravel()],
                         0.13 * wide, max(1.0, 0.055 * wide))
        ring = (mask > 0.05) & (mask < 0.6)
        light = (out - seen)[ring].mean(axis=0) if ring.any() else 0
        out = out + (seen + light - out) * mask[..., None]
    return np.clip(out, 0, 255)


def _moved(points: np.ndarray, from_: np.ndarray, to: np.ndarray) -> np.ndarray:
    way = np.linalg.lstsq(np.column_stack([from_, np.ones(len(from_))]), to, rcond=None)[0]
    return (np.column_stack([points, np.ones(len(points))]) @ way).astype(np.float32)


# --- where it ends ---
REST = 0.4  # seconds in which his hands have to be quiet before the end


def ends(hands: np.ndarray, lips: np.ndarray, open_: np.ndarray, spoken: int) -> int:
    """The last picture of the film: after his last word, his hands rest, his lips are nearly closed, his eyes are open. The latest place that is about as good as the best one."""
    n, some = len(hands), round(REST * RATE)
    first = min(n - 1, spoken + some)
    if n - first < 3:
        return n - 1
    if np.isnan(lips[first:]).all():
        return n - 1  # nobody is seen
    moved = np.array([hands[max(0, k - some):min(n, k + 2)].max() for k in range(first, n)])
    usual = max(1e-6, float(np.nanmedian(open_)))
    closed = np.nan_to_num(np.clip(0.8 - open_[first:] / usual, 0, 1), nan=1.0)
    cost = moved / max(0.35, float(np.percentile(hands, 25))) + 12 * np.nan_to_num(lips[first:], nan=0.2) + 8 * closed
    return first + int(np.flatnonzero(cost <= cost.min() + 0.6)[-1])


# --- the whole film ---
@dataclass
class Found:
    """What was seen in the raw film, and what will be done."""

    points: np.ndarray
    chest: np.ndarray
    head: np.ndarray
    gone: list[tuple[int, int]]
    all_blinks: list[tuple[int, int]]
    jumps: dict[int, float]
    mouths: list[Part | None]
    looks: list[Part | None]
    lips: np.ndarray
    colours: Colours | None
    tone: np.ndarray
    slips: dict[int, int]


def look(pictures: Iterable[np.ndarray]) -> Found:
    """The first time through the film."""
    mouths, looks, falls = [], [], {}
    before: list[np.ndarray] = []

    def each(n: int, rgb: np.ndarray, p: np.ndarray) -> None:
        there, grey = not np.isnan(p).any(), cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        mouths.append(Part.of(rgb, p[list(OUTER)], 6) if there else None)
        looks.append(Part.of(rgb, np.concatenate([p[list(LIDS[0])], p[list(LIDS[1])]]), 0.12 * (p[CHIN, 1] - p[BROW, 1])) if there else None)
        run = (n - FIRST + BEFORE) % NEXT
        if there and before and n >= FIRST - BEFORE and run < BEFORE + AFTER:
            seam = n - run + BEFORE
            high, middle = p[CHIN, 1] - p[BROW, 1], p[NOSE, 0]
            chest = (int(middle - 0.8 * high), int(p[CHIN, 1] + 0.35 * high), int(middle + 0.8 * high), int(p[CHIN, 1] + 1.1 * high))
            head = (int(p[234, 0]) - 6, int(p[BROW, 1] - 0.35 * high), int(p[454, 0]) + 6, int(p[NOSE, 1]))
            falls.setdefault(seam, np.full((2, BEFORE + AFTER), np.nan))[:, run] = _fallen(before[0], grey, chest), _fallen(before[0], grey, head)
        before[:] = [grey]

    points = watched(pictures, each)
    many = len(points)
    size = float(np.nanmedian(points[:, CHIN, 1] - points[:, BROW, 1])) / TALL if not np.isnan(points).all() else 1.0
    first = {k: jump(v[0], 0.45 * size, 0.3 * size) for k, v in falls.items() if k < many}
    usual = float(np.median([*first.values()])) if first else 0.0
    chest = {k: jump(falls[k][0], usual, 0.3 * size) for k in first}
    head = {k: jump(falls[k][1], HEAD * chest[k], 0.12 * size) for k in first}
    lips, open_ = opening(points), eyes(points)
    known = [n for n in range(many) if mouths[n] and lips[n] > 0.03]
    his = Colours.of([mouths[n] for n in known], [points[n] for n in known]) if len(known) > 5 else None
    all_ = shut(open_) if not np.isnan(open_).all() else []
    gone = [b for b in too_many(all_) if b[0] > 0 and b[1] < many - 1]
    return Found(points, spread(many, chest), spread(many, head), gone, all_, chest, mouths, looks, lips, his, tones(mouths, points, his) if his else np.zeros((many, 2), np.float32),
                 slips(mouths, points, lips, his) if his else {})


def better(pictures: Iterable[np.ndarray], f: Found) -> Iterator[np.ndarray]:
    """The second time: every picture without its faults."""
    many = len(f.points)
    dark, sharp = _over(many, DARK), _over(many, SHARP)
    for n, rgb in enumerate(pictures):
        out, p = rgb.astype(np.float32), f.points[n]
        if f.colours and f.mouths[n]:
            _put(out, f.mouths[n], mended(n, f.mouths, f.points, f.colours, f.tone[n], float(f.lips[n]), f.slips.get(n)))
        if blink := next((b for b in f.gone if b[0] <= n <= b[1]), None):
            a, b = blink[0] - 1, blink[1] + 1
            if f.looks[n] and f.looks[a] and f.looks[b]:
                share = (n - a) / (b - a)
                _put(out, f.looks[n], awake(f.looks[n], p, [(f.looks[a], f.points[a], 1 - share), (f.looks[b], f.points[b], share)]))
        if sharp[n] > 0:
            out += (cv2.GaussianBlur(out, (0, 0), 0.7) - out) * min(1.0, 2.6 * sharp[n])
        if dark[n]:
            out -= COLOURS * -dark[n]
        if not np.isnan(p).any() and max(abs(f.chest[n]), abs(f.head[n])) > 0.01:
            out = _down(out, f.head[n], f.chest[n], p[CHIN, 1], p[CHIN, 1] + 0.35 * (p[CHIN, 1] - p[BROW, 1]))
        yield np.clip(out, 0, 255).round().astype(np.uint8)


def _put(out: np.ndarray, part: Part, rgb: np.ndarray) -> None:
    high, wide = rgb.shape[:2]
    out[part.top:part.top + high, part.left:part.left + wide] = rgb


def _down(rgb: np.ndarray, head: float, chest: float, chin: float, breast: float) -> np.ndarray:
    """His head goes down by one part of a pixel, his chest by another; between chin and breast one goes over into the other."""
    high, wide = rgb.shape[:2]
    rows = np.arange(high, dtype=np.float32)
    down = head + (chest - head) * _soft(rows, float(chin), float(breast))
    x = np.broadcast_to(np.arange(wide, dtype=np.float32), (high, wide))
    return cv2.remap(rgb, x, np.broadcast_to((rows - down.astype(np.float32))[:, None], (high, wide)).copy(), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def mouth(rgb: np.ndarray, points: np.ndarray, other: np.ndarray, share: float = 1.0) -> np.ndarray:
    """The picture with the lips and teeth of `other`: the same moment in the same film before the late pass. The skin around them says how much the light differs."""
    lips, wide = points[list(OUTER)], float(np.linalg.norm(points[33] - points[263]))
    here, there = (Part.of(p, lips, 0.35 * wide) for p in (rgb, other))
    inside, around = here.mask(lips, 0.05 * wide, 0.035 * wide), here.mask(lips, 0.16 * wide, 0.02 * wide)
    ring = (around > 0.5) & (inside < 0.05)
    light = np.median(here.rgb[ring].astype(np.float32) - there.rgb[ring], axis=0)
    out, k = rgb.copy(), inside[..., None] * share
    _put(out, here, np.clip(here.rgb * (1 - k) + (there.rgb + light) * k, 0, 255).round().astype(np.uint8))
    return out


def mouths(film: Path, other: Path, spans: Iterable[Iterable[int]], out: Path) -> int:
    """`film` came from the late pass, `other` is the one that it was made from. In the pictures of `spans` (first, last) the late pass drew teeth like a grid: his mouth stays the one of
    `other` there, half of it in the picture before and after. Gives how many pictures changed."""
    from .speaking_lesson import frames_of

    share: dict[int, float] = {}
    for a, b in spans:
        share |= {n: max(share.get(n, 0), 1.0 if a <= n <= b else 0.5) for n in range(a - 1, b + 2)}
    new, changed = None, 0
    for n, (p, q) in enumerate(zip(frames_of(film), frames_of(other), strict=True)):
        if n in share and not np.isnan((points := watched([q])[0])[0, 0]):
            p, changed = mouth(p, points, q, share[n]), changed + 1
        new = new or Film(out, p.shape[1::-1])
        new.add(p[None])
    new.close()
    return changed


def spoken(piece: dict) -> int:
    """The picture in which his last word ends."""
    last = piece.get("sentences") or [{"at": 0.0, "seconds": 0.0}]
    return round((last[-1]["at"] + last[-1]["seconds"]) * RATE)


# --- the second half ---
@dataclass
class Rest:
    pictures: int
    last: int  # the picture with which the film ends
    eyes: np.ndarray


def quiet(pictures: Iterable[np.ndarray], after: int) -> Rest:
    """Where the film ends. `after`: the picture of his last word. Only what comes behind the last word on every sound (speaking.AFTER) may go: a pause of the lesson stays."""
    small = []
    points = watched(pictures, lambda n, rgb, p: small.append(cv2.resize(cv2.cvtColor(rgb[rgb.shape[0] * 2 // 3:], cv2.COLOR_RGB2GRAY), None, fx=0.25, fy=0.25,
                                                                         interpolation=cv2.INTER_AREA).astype(np.float32)))
    hands = np.array([0.0, *(float(np.abs(b - a).mean()) for a, b in zip(small, small[1:]))])
    open_ = eyes(points)
    return Rest(len(points), ends(hands, opening(points), open_, max(after, len(points) - round(speaking.AFTER * RATE))), open_)


def later(pictures: Iterable[np.ndarray], last: int) -> Iterator[np.ndarray]:
    """The first picture is held for LATER pictures: so nothing is lost at either end but what `quiet` cuts away."""
    for n, picture in enumerate(pictures):
        if n > last:
            return
        for _ in range(1 + LATER * (n == 0)):
            yield picture


# --- a whole run ---
def raw(run: Path, piece: dict, films: Path, to: Path) -> dict:
    """The first half for one film."""
    from .speaking_lesson import blinks, frames_of

    began, here, out = time.monotonic(), films / piece["id"], to / piece["id"]
    out.mkdir(parents=True, exist_ok=True)
    f = look(frames_of(here / RAW))
    new = None
    for picture in better(frames_of(here / RAW), f):
        new = new or Film(out / f"part-{RAW}", picture.shape[1::-1])
        new.add(picture[None])
    new.close()
    left = eyes(f.points)
    for a, b in f.gone:
        left[a:b + 1] = np.nanmedian(left)
    said = {"blinks": blinks([None if np.isnan(v) else float(v) for v in left]), "blinks_taken_away": len(f.gone), "mouths_replaced": len(f.slips), "jumps": [round(v, 2) for v in f.jumps.values()], "faces": int((~np.isnan(f.points[:, 0, 0])).sum())}
    result = json.loads((here / RESULT).read_text("utf-8"))
    if new.many != result["pictures"]:
        raise ValueError(f"The raw film of {piece['id']} holds {new.many} pictures instead of {result['pictures']}")
    with_sound(out / f"part-{RAW}", run / "jobs" / piece["voice"] if piece.get("voice") else None, out / "film.mp4")
    (out / f"part-{RAW}").replace(out / RAW)
    (out / RESULT).write_text(json.dumps(result | {"finish": said}, indent=1), "utf-8")
    return {"piece": piece["id"], "pictures": new.many, "took": round(time.monotonic() - began, 1), **said}


def lesson(run: Path, piece: dict, films: Path, to: Path) -> dict:
    """The second half for one film of a try, and look.mp4: he before a plain wall, with his voice."""
    from .speaking_lesson import finished

    began, here, out = time.monotonic(), films / piece["id"], to / piece["id"]
    about = finished(here / RAW, piece, run / "jobs" / piece["picture"], out)
    silent = out / "part-look.mp4"
    write_clip(silent, (before(p, PLAIN) for p in read_clip(out / "clip.mp4")), tuple(piece["size"]), RATE, quality=14)
    with_sound(silent, run / "jobs" / piece["voice"] if piece.get("voice") else None, out / "look.mp4")
    silent.unlink()
    return {"piece": piece["id"], "took": round(time.monotonic() - began, 1), **about}


RAW, RESULT, REPAIRED = "raw.mkv", "result.json", "repaired"
PLAIN = (226, 224, 218)  # a light wall: every green line around him is seen on it


def before(both: np.ndarray, wall: np.ndarray | tuple[int, int, int]) -> np.ndarray:
    """One picture of a clip (colour above, mask below) before a wall."""
    high = len(both) // 2
    much = both[high:, :, :1].astype(np.float32) / 255
    return (both[:high] * much + np.float32(wall) * (1 - much)).round().astype(np.uint8)


HALVES = {"raw": raw, "lesson": lesson}


def _one(what: str, *of) -> dict:
    cv2.setNumThreads(2)
    try:
        return HALVES[what](*of)
    except Exception as e:  # noqa: BLE001 - the other films go on
        return {"piece": of[1]["id"], "problem": f"{type(e).__name__}: {e}"}


def main(what: str, run: Path, to: Path, some: list[str], films: Path | None = None, at_once: int = 1, shown: Callable[[str], None] = lambda line: print(line, flush=True)) -> list[dict]:
    """Every film of the run that has come, or only `some`. What is there already and newer than the film it is made from stays."""
    came = run / "came/done" if (run / "came/done").is_dir() else run / "done"
    if to.resolve() in (run.resolve(), came.resolve()):
        raise SystemExit("The films as they came are never written over: give another folder.")
    all_ = json.loads((run / "jobs/pieces.json").read_text("utf-8"))
    if strange := set(some) - {p["id"] for p in all_}:
        raise SystemExit(f"There is no piece {', '.join(sorted(strange))}.")
    todo = []
    for piece in all_:
        folder = next((f for f in ([films] if films else [came] if what == "raw" else [run / REPAIRED, came]) if (f / piece["id"] / RAW).is_file() and (f / piece["id"] / RESULT).is_file()), None)
        ready = to / piece["id"] / (RESULT if what == "raw" else "look.mp4")
        if folder and (not some or piece["id"] in some) and not (ready.is_file() and ready.stat().st_mtime > (folder / piece["id"] / RAW).stat().st_mtime):
            todo.append((what, run, piece, folder, to))
    to.mkdir(parents=True, exist_ok=True)
    out = []
    with ProcessPoolExecutor(at_once) as pool:
        for one in as_completed([pool.submit(_one, *t) for t in todo]):
            out.append(one.result())
            shown(json.dumps(out[-1]))
    return out


if __name__ == "__main__":
    words = sys.argv[1:]
    two = "--two" in words
    words = [w for w in words if w != "--two"]
    given = Path(words.pop(words.index("--from") + 1)) if "--from" in words[:-1] else None
    words = [w for w in words if w != "--from"]
    if len(words) < 3 or words[0] not in HALVES:
        raise SystemExit("python -m trainer.steps.speaking_finish raw|lesson <run> <folder> [piece ...] [--from <folder with films>] [--two]")
    if any("problem" in m for m in main(words[0], Path(words[1]), Path(words[2]), words[3:], given, 1 + two)):
        raise SystemExit(1)
