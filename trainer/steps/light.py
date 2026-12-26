"""The light on a person who faces the class: the same in every pose, and even in a clip.

Each photo has a light of its own, and the video model lets it wander. Both are measured in the same way: how light the skin of the head and the clothes below it are, place by place,
beside the head wherever it is. Only large soft differences count: a fold, a wrinkle and the shadow of a hand stay as they are.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ..video import cv2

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
