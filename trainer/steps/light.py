"""The light on a person who faces the class: the same in every pose, and even in a clip.

Each photo has a light of its own, and the video model lets it wander. Both are measured in the same way: how light the skin of the head and the clothes below it are, place by place,
beside the head wherever it is. Only large soft differences count: a fold, a wrinkle and the shadow of a hand stay as they are.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import NamedTuple

import numpy as np

from ..video import cv2
from . import held

WIDE, HIGH = 144, 200  # the small picture around the head in which the light is measured
UNIT = 72  # so many of its pixels is the head from forehead to chin
MIDDLE = (WIDE / 2, 62)  # there is the middle of the face
MOST, TINT = 0.45, 12  # the logarithm of the light, and a and b, change at most so much
EYE = np.float32([0.2126, 0.7152, 0.0722])
PASSES = 3
TINTED = 5
SIDES = 0.5  # in a clip the face follows the light from side to side so far
type Head = tuple[float, float, float]  # the middle of the face and its size, in pixels


@dataclass
class Light:
    """For the skin (0) and the clothes (1): the logarithm of the light and the colour (a and b of LAB) at each place, how sure that is, the middle of it, and the middle colour in RGB."""

    places: np.ndarray  # 2 x HIGH x WIDE x 3
    sure: np.ndarray  # 2 x HIGH x WIDE
    middle: np.ndarray  # 2 x 3
    colour: np.ndarray  # 2 x 3


def _way(head: Head) -> np.ndarray:
    x, y, size = head
    k = UNIT / size
    return np.float32([[k, 0, MIDDLE[0] - k * x], [0, k, MIDDLE[1] - k * y]])


def _skin(rgb: np.ndarray) -> np.ndarray:
    """0 to 1: skin is clearly redder than blue, also in the shadow."""
    return np.clip(((rgb[..., 0] - rgb[..., 2]) / (rgb.sum(-1) + 20) - 0.05) / 0.06, 0, 1)


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb.astype(np.float32) / 255, cv2.COLOR_RGB2LAB)


def _near_face() -> np.ndarray:
    """1 on the head and the neck with the open collar, 0 from the chest on. The hands lie lower."""
    y, x = np.mgrid[:HIGH, :WIDE].astype(np.float32)
    y, x = (y - MIDDLE[1]) / UNIT, (x - MIDDLE[0]) / UNIT
    return np.clip((1.15 - np.hypot(x / 0.62, np.where(y > 0, y / 1.3, y / 0.85))) / 0.2, 0, 1)


def small(layer: np.ndarray, head: Head) -> np.ndarray:
    """The person around the head, always in the same size and place."""
    k = UNIT / head[2]
    soft = cv2.GaussianBlur(layer, (0, 0), 0.4 / k) if k < 0.8 else layer
    return cv2.warpAffine(soft, _way(head), (WIDE, HIGH), flags=cv2.INTER_LINEAR)


def light(layer: np.ndarray, head: Head, like: np.ndarray | None = None, tinted: float = 7) -> Light:
    """`like`: the small picture that is expected there. What shows something else, a hand before the face, does not count."""
    p = small(layer, head).astype(np.float32)
    rgb, there = p[..., :3], cv2.erode((p[..., 3] > 245).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    if like is not None:
        there *= np.abs(rgb - like[..., :3]).max(-1) < 70
    linear = (np.maximum(rgb, 6) / 255) ** 2.2
    bright, face = np.log(linear @ EYE)[..., None], _near_face()
    tint = _lab(rgb)[..., 1:]
    skin = _skin(rgb)
    weights = [there * (skin > 0.6) * (face > 0) * (rgb.sum(-1) > 170), there * (skin < 0.2) * (np.mgrid[:HIGH, :WIDE][0] > MIDDLE[1] + 0.6 * UNIT) * (rgb.sum(-1) > 90)]
    places, sure, middle, colour = [], [], [], []
    for w, far in zip(weights, (7, 14)):
        w = w.astype(np.float32)
        whole = max(float(w.sum()), 1)

        def softly(what: np.ndarray, far: float) -> np.ndarray:
            middle = (what * w[..., None]).sum((0, 1)) / whole
            total = cv2.GaussianBlur((what - middle) * w[..., None], (0, 0), far).reshape(what.shape)
            return total / (cv2.GaussianBlur(w, (0, 0), far)[..., None] + 0.01) + middle
        places.append(np.dstack([softly(bright, far), softly(tint, tinted if far == 7 else far)]))
        middle.append((np.dstack([bright, tint]) * w[..., None]).sum((0, 1)) / whole)
        sure.append(np.full(w.shape, float(whole > 250), np.float32))
        colour.append(255 * ((linear * w[..., None]).sum((0, 1)) / whole) ** (1 / 2.2))
    return Light(np.stack(places), np.stack(sure), np.stack(middle), np.stack(colour))


def change(now: Light, want: Light) -> np.ndarray:
    """2 x HIGH x WIDE x 3, place by place: what is to be added to the logarithm of the light, and then to a and b. More light alone makes the colour stronger too: skin would get orange."""
    more = (want.places[..., :1] - now.places[..., :1]).clip(-MOST, MOST)
    tint = (want.places[..., 1:] - now.places[..., 1:] * np.exp(more / 3)).clip(-TINT, TINT)
    return np.concatenate([more, tint], axis=-1) * np.minimum(now.sure, want.sure)[..., None]


def whole(light: Light) -> Light:
    """The same light at every place."""
    return replace(light, places=np.broadcast_to(light.middle[:, None, None], light.places.shape))


def lit(layer: np.ndarray, head: Head, more: np.ndarray) -> np.ndarray:
    """The person with this change. Far from the head it is that of the nearest place."""
    size = layer.shape[1::-1]
    full = [cv2.warpAffine(m.astype(np.float32), _way(head), size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE) for m in more]
    face = cv2.warpAffine(_near_face(), _way(head), size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)[..., None]
    rgb = layer[..., :3].astype(np.float32)
    # inside the face a beard and hair go with the skin; at the collar the colour says what is what
    skin = cv2.GaussianBlur(_skin(cv2.GaussianBlur(rgb, (0, 0), 1.5)), (0, 0), 2)[..., None]
    y = np.mgrid[:size[1], :size[0]][0].astype(np.float32)[..., None]
    above = np.clip((head[1] + 0.52 * head[2] - y) / (0.08 * head[2]), 0, 1)
    part = face * np.maximum(skin, above)
    much = full[0] * part + full[1] * (1 - part)
    colour = _lab(255 * np.clip((rgb / 255) ** 2.2 * np.exp(much[..., :1]), 0, 1) ** (1 / 2.2))
    hair = part - face * skin  # it gets the light, but no colour: a shine in it would turn blue
    colour[..., 1:] += much[..., 1:] * np.clip(colour[..., :1] / 45 - 0.3, 0, 1) * (1 - hair)
    rgb = 255 * cv2.cvtColor(colour, cv2.COLOR_LAB2RGB)
    return np.dstack([np.clip(rgb, 0, 255).round().astype(np.uint8), layer[..., 3]])


def same_light(layer: np.ndarray, head: Head, like: np.ndarray, its: Head) -> np.ndarray:
    """A pose with the light that another pose has. The light goes over once and softly: more of it burns white places into the neck. The colour of the skin comes closer in some steps."""
    layer = lit(layer, head, change(light(layer, head), light(like, its)))
    want = light(like, its, tinted=TINTED)
    for _ in range(PASSES - 1):
        more = change(light(layer, head, tinted=TINTED), want)
        more[..., 0] = 0
        layer = lit(layer, head, more)
    return layer


def apart(a: np.ndarray, its: Head, b: np.ndarray, bs: Head) -> float:
    """The largest difference of the middle colour of the skin and of the clothes, 0 to 255."""
    colours = [light(p, h).colour for p, h in ((a, its), (b, bs))]
    return float(np.abs(colours[0] - colours[1]).max())


def even(layers: np.ndarray, heads: list[Head], first: tuple[np.ndarray, Head], last: tuple[np.ndarray, Head]) -> list[np.ndarray]:
    """In a clip the light goes evenly from the first pose to the last. All of the face gets one change and all of the clothes another one, and the face softly a part of what
    differs from side to side: when he turns a little, the folds and the shadow of the nose go to other places, and those are real. What changes fast is no light, it stays."""
    ends, seen, n = [light(*p) for p in (first, last)], [small(*p).astype(np.float32) for p in (first, last)], len(layers)
    more, face = [], _near_face()[..., None]
    for i, (layer, head) in enumerate(zip(layers, heads)):
        t = i / max(1, n - 1)
        want = Light(*((1 - t) * getattr(ends[0], k) + t * getattr(ends[1], k) for k in ("places", "sure", "middle", "colour")))
        now = light(layer, head, (1 - t) * seen[0] + t * seen[1])
        one = change(whole(now), whole(want))
        side = change(now, want)[0] - one[0]
        side -= (side * face).sum((0, 1)) / face.sum()
        one[0] += SIDES * cv2.GaussianBlur(side, (0, 0), 14)
        more.append(one)
    more = np.float32(more)
    more = cv2.sepFilter2D(more.reshape(n, -1), -1, np.ones(1), cv2.getGaussianKernel(9, 1.5), borderType=cv2.BORDER_REPLICATE).reshape(more.shape)
    return [lit(layer, head, m) for layer, head, m in zip(layers, heads, more)]


ZONES = ((-0.1, -0.27), (0.12, -0.27), (-0.22, 0.05), (0.2, 0.05))  # the forehead and the cheeks at the left and at the right, from the middle of the face, as shares of its size


def zones(layer: np.ndarray, head: Head, angle: float = 0) -> list[float]:
    """How light the skin is at four places of the face, 0 to 100. `angle`: so far the head leans, clockwise, in degrees."""
    p = small(layer, head)
    skin = (_skin(p[..., :3].astype(np.float32)) > 0.6) & (p[..., 3] > 245)
    bright = _lab(p[..., :3])[..., 0]
    out, turn = [], math.radians(angle)
    for x, y in ZONES:
        x, y = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
        a, b, r = int(MIDDLE[1] + y * UNIT), int(MIDDLE[0] + x * UNIT), UNIT // 9
        here = skin[a - r:a + r, b - r:b + r]
        out.append(float(np.median(bright[a - r:a + r, b - r:b + r][here])) if here.mean() > 0.3 else math.nan)
    return out


# --- he turns: from a pose that faces the class to one that faces the board, or back ---
MARKS = ((10, 0, 25), (50, 35, 65), (90, 75, 100))  # percent of the pixels, from dark to light: here the light of the clothes is measured, and their colour in the pixels around it
STEEP = (0.5, 2)  # so much flatter or steeper the light of the clothes may get between two marks
LATER = 0.2  # of the clip: so much later than the hand his head turns
TALL, SIZE = 0.3, 0.213  # of the side of the picture: from the hair to the chin, and from the forehead to the chin. All poses share one frame, so it is the same in all


class Shape(NamedTuple):
    """What helps to tell the parts of one person apart, in pixels: from the top of the hair to the chin, the size of the head; and a light, 0 to 100, between that of the hair and of the clothes."""
    tall: float
    size: float
    between: float


def _top(layer: np.ndarray) -> int:
    rows = np.flatnonzero((layer[..., 3] > 200).sum(1) > layer.shape[1] / 50)
    return int(rows[0]) if len(rows) else 0


def shape(pose: np.ndarray, head: Head | None = None) -> Shape:
    """`head`: where the face is seen."""
    side = len(pose)
    tall, size = (head[1] + head[2] / 2 - _top(pose), head[2]) if head else (TALL * side, SIZE * side)
    y = np.arange(side)[:, None] - _top(pose)
    rgb = pose[..., :3].astype(np.float32)
    bright, him = _lab(rgb)[..., 0], (pose[..., 3] > 250) & (_skin(rgb) < 0.2)
    hair, clothes = bright[him & (y < tall / 2)], bright[him & (y > tall + 0.6 * size)]
    if min(len(hair), len(clothes)) < 200 or np.percentile(clothes, 10) < np.median(hair) + 12:
        return Shape(tall, size, -99)  # dark clothes: only the place says what is hair
    return Shape(tall, size, float(np.median(hair) + np.percentile(clothes, 10)) / 2)


def parts(layer: np.ndarray, of: Shape) -> np.ndarray:
    """4 x height x width, 0 to 1: the clothes, the skin of the head, the skin of the hands, the hair."""
    rgb = layer[..., :3].astype(np.float32)
    y = np.arange(len(layer), dtype=np.float32)[:, None] - _top(layer) - of.tall  # from the chin down
    bright = _lab(cv2.GaussianBlur(rgb, (0, 0), 1))[..., 0]
    skin = _skin(cv2.GaussianBlur(rgb, (0, 0), 0.8)) * np.clip((bright - 22) / 8, 0, 1)  # brown hair is as red as skin, but dark
    low = np.clip(y / (0.15 * of.size) - 3, 0, 1)
    at_the_neck, below = np.clip(y / (0.1 * of.size) + 2, 0, 1), np.clip(y / (0.2 * of.size) - 2.5, 0, 1)
    hair = (1 - skin) * (1 - at_the_neck + at_the_neck * (1 - below) * np.clip((of.between - bright) / 10 + 0.5, 0, 1))
    return np.stack([1 - skin - hair, skin * (1 - low), skin * low, hair]).clip(0, 1).astype(np.float32)


def _stylus(layer: np.ndarray, below: float) -> np.ndarray:
    """1 on the white stylus in a hand, 0 elsewhere, softly."""
    out = np.zeros(layer.shape[:2], np.float32)
    found = [line for hand in held._skin(layer) if np.flatnonzero(hand.any(1))[0] > below and (line := held.line(layer, hand)) and line.long > 40]
    if found:
        line = max(found, key=lambda one: one.long)
        ends = (line.tip - 3 * held._way(line.angle), line.end + 3 * held._way(line.angle))
        cv2.line(out, *(tuple((16 * e).astype(int).tolist()) for e in ends), 1.0, max(3, round(line.wide + 3)), cv2.LINE_8, 4)
        low = layer[..., :3].min(-1)
        whiter = cv2.morphologyEx(low, cv2.MORPH_TOPHAT, held._ellipse(17)).astype(np.float32)  # than what lies around it
        out = cv2.GaussianBlur(out, (0, 0), 0.8) * np.clip((whiter - 8) / 20, 0, 1)
    return out


def _seen(layer: np.ndarray, of: Shape) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The colours in LAB, the parts, the clothes at the marks (3 x light, a and b) and the middle light of each part. NaN: there is too little of it."""
    lab, his, others = _lab(layer[..., :3]), parts(layer, of), 1 - _stylus(layer, _top(layer) + of.tall)
    inner = cv2.erode((layer[..., 3] > 245).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    marks, middle = np.full((3, 3), np.nan), np.full(4, np.nan)
    for k, part in enumerate(his):
        found = lab[(part * others > 0.9) & inner]
        if len(found) < 150:
            continue
        middle[k] = np.median(found[:, 0]) if k == 3 else found[:, 0].mean()  # a shine in the hair says nothing about the rest of it
        if k == 0:
            found = found[np.argsort(found[:, 0])]
            at = np.linspace(0, 100, len(found))
            marks = np.array([[np.percentile(found[:, 0], q), *found[(at >= a) & (at <= b)][:, 1:].mean(0)] for q, a, b in MARKS])
    soft = np.stack([cv2.GaussianBlur(part, (0, 0), 1) for part in his])  # at the edge of a hand both changes blend, else a dark line comes there
    return lab, soft * others, marks, middle


def _curve(bright: np.ndarray, now: np.ndarray, want: np.ndarray) -> np.ndarray:
    """The light of the clothes so that the three marks come where they should be. It rises everywhere, so no fold turns round."""
    steps = np.clip(np.diff(want) / np.maximum(np.diff(now), 1), *STEEP) * np.diff(now)
    want = np.array([max(want[1] - steps[0], 0), want[1], want[1] + steps[1]])
    out = np.interp(bright, now, want)
    out = np.where(bright < now[0], bright * want[0] / max(now[0], 1), out)
    return np.where(bright > now[2], want[2] + (bright - now[2]) * min(1, steps[1] / max(now[2] - now[1], 1)), out)


def turn(layers: np.ndarray, first: np.ndarray, last: np.ndarray, of: Shape, away: bool, each: Callable[..., Iterable] = map) -> list[np.ndarray]:
    """While he turns, the video model lets his shirt shine up and fall back, and lets skin and hair get dark all at once. Here the light of the clothes goes evenly from the one pose to
    the other: dark, middle and light places each go their own way, so what was burnt out gets its folds back, and the colour goes along. Skin and hair really get darker when he turns
    away from the class (`away`), but evenly over the whole turn; they keep their colour."""
    *seen, begin, end = each(lambda p: _seen(p, of), [*layers, first, last])
    t = np.linspace(0, 1, len(layers))
    late = np.clip((t - LATER) / (1 - LATER) if away else t / (1 - LATER), 0, 1)
    soft = lambda t: t * t * (3 - 2 * t)
    ways = np.stack([soft(t), soft(late), soft(t), soft(late)], axis=1)  # clothes, head, hands, hair

    def between(a: np.ndarray, b: np.ndarray, way: np.ndarray) -> np.ndarray:
        a, b = np.where(np.isnan(a), b, a), np.where(np.isnan(b), a, b)
        return a + way * (b - a)

    def one(layer: np.ndarray, way: np.ndarray, now: tuple[np.ndarray, ...]) -> np.ndarray:
        lab, his, marks, middle = now
        new, want = lab.copy(), between(begin[2], end[2], way[0])
        if not np.isnan(marks + want).any():
            tint = (want - marks)[:, 1:].clip(-TINT, TINT)
            tint[0] = tint[1]  # how grey the darkest folds are is different in every pose; what is burnt out has lost its colour and gets it back
            clothes = np.dstack([_curve(lab[..., 0], marks[:, 0], want[:, 0])] + [lab[..., 1 + k] + np.interp(lab[..., 0], marks[:, 0], tint[:, k]) for k in (0, 1)])
            new += his[0][..., None] * (clothes - lab)
        more = np.nan_to_num((between(begin[3], end[3], way) + 16) / (middle + 16), nan=1).clip(0.7, 1.3)  # less light: all three get less in the same way
        for k in (1, 2, 3):
            new += his[k][..., None] * (np.float32([16, 0, 0]) + lab) * (more[k] - 1)
        new[..., 0] = new[..., 0].clip(0, 100)
        rgb = 255 * cv2.cvtColor(new.astype(np.float32), cv2.COLOR_LAB2RGB)
        return np.dstack([np.clip(rgb, 0, 255).round().astype(np.uint8), layer[..., 3]])
    return list(each(one, layers, ways, seen))


def clothes(layer: np.ndarray, of: Shape) -> float:
    """How light his clothes are, 0 to 100. NaN: they are hardly seen."""
    half = cv2.resize(layer, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    his = (parts(half, Shape(of.tall / 2, of.size / 2, of.between))[0] > 0.9) & (cv2.erode((half[..., 3] > 245).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    return float(_lab(half[..., :3])[..., 0][his].mean()) if his.sum() > 200 else math.nan
