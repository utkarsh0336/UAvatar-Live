"""The light on a person who faces the class: the same in every pose, and even in a clip.

Each photo has a light of its own, and the video model lets it wander. Both are measured in the same way: how light the skin of the head and the clothes below it are, place by place,
beside the head wherever it is. Only large soft differences count: a fold, a wrinkle and the shadow of a hand stay as they are.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from ..video import cv2

WIDE, HIGH = 144, 200  # the small picture around the head in which the light is measured
UNIT = 72  # so many of its pixels is the head from forehead to chin
MIDDLE = (WIDE / 2, 62)  # there is the middle of the face
MOST = 0.45  # the logarithm of the light changes at most so much
EYE = np.float32([0.2126, 0.7152, 0.0722])
type Head = tuple[float, float, float]  # the middle of the face and its size, in pixels


@dataclass
class Light:
    """For the skin (0) and the clothes (1): the logarithm of the light at each place, how sure it is, and the middle colour."""

    places: np.ndarray  # 2 x HIGH x WIDE
    sure: np.ndarray
    colour: np.ndarray  # 2 x 3, also as logarithms


def _way(head: Head) -> np.ndarray:
    x, y, size = head
    k = UNIT / size
    return np.float32([[k, 0, MIDDLE[0] - k * x], [0, k, MIDDLE[1] - k * y]])


def _skin(rgb: np.ndarray) -> np.ndarray:
    """0 to 1: skin is clearly redder than blue, also in the shadow."""
    return np.clip(((rgb[..., 0] - rgb[..., 2]) / (rgb.sum(-1) + 20) - 0.05) / 0.06, 0, 1)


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


def light(layer: np.ndarray, head: Head, like: np.ndarray | None = None) -> Light:
    """`like`: the small picture that is expected there. What shows something else, a hand before the face, does not count."""
    p = small(layer, head).astype(np.float32)
    rgb, there = p[..., :3], cv2.erode((p[..., 3] > 245).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    if like is not None:
        there *= np.abs(rgb - like[..., :3]).max(-1) < 70
    linear = (np.maximum(rgb, 6) / 255) ** 2.2
    bright, face = np.log(linear @ EYE), _near_face()
    skin = _skin(rgb)
    weights = [there * (skin > 0.6) * (face > 0) * (rgb.sum(-1) > 170), there * (skin < 0.2) * (np.mgrid[:HIGH, :WIDE][0] > MIDDLE[1] + 0.6 * UNIT) * (rgb.sum(-1) > 90)]
    places, sure, colour = [], [], []
    for w, far in zip(weights, (7, 14)):
        w = w.astype(np.float32)
        whole = float(w.sum())
        middle = float((bright * w).sum() / max(whole, 1))
        much = cv2.GaussianBlur(w, (0, 0), far)
        places.append((cv2.GaussianBlur((bright - middle) * w, (0, 0), far)) / (much + 0.03) + middle)
        sure.append(np.full_like(much, whole > 250))
        colour.append(np.log(np.maximum((linear * w[..., None]).sum((0, 1)) / max(whole, 1), 1e-4)))
    return Light(np.stack(places), np.stack(sure), np.stack(colour))


def change(now: Light, want: Light) -> np.ndarray:
    """2 x HIGH x WIDE x 3: what is to be added to the logarithm. The light goes place by place, the colour only as a whole: so the skin gets no spots."""
    sure = np.minimum(now.sure, want.sure)
    tint = (want.colour - want.colour @ EYE[:, None]) - (now.colour - now.colour @ EYE[:, None])
    return ((want.places - now.places)[..., None] + tint[:, None, None]).clip(-MOST, MOST) * sure[..., None]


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
    linear = (rgb / 255) ** 2.2 * np.exp(full[0] * part + full[1] * (1 - part))
    return np.dstack([(255 * np.clip(linear, 0, 1) ** (1 / 2.2)).round().astype(np.uint8), layer[..., 3]])


def same_light(layer: np.ndarray, head: Head, like: np.ndarray, its: Head) -> np.ndarray:
    """A pose with the light that another pose has."""
    return lit(layer, head, change(light(layer, head), light(like, its)))


def apart(a: np.ndarray, its: Head, b: np.ndarray, bs: Head) -> float:
    """The largest difference of the middle colour of the skin and of the clothes, 0 to 255."""
    colours = [255 * np.exp(light(p, h).colour / 2.2) for p, h in ((a, its), (b, bs))]
    return float(np.abs(colours[0] - colours[1]).max())


def even(layers: np.ndarray, heads: list[Head], first: tuple[np.ndarray, Head], last: tuple[np.ndarray, Head]) -> list[np.ndarray]:
    """In a clip the light goes evenly from the first pose to the last. What changes fast is no light, it stays."""
    ends, seen, n = [light(*p) for p in (first, last)], [small(*p).astype(np.float32) for p in (first, last)], len(layers)
    more = []
    for i, (layer, head) in enumerate(zip(layers, heads)):
        t = i / max(1, n - 1)
        want = Light(*((1 - t) * getattr(ends[0], k) + t * getattr(ends[1], k) for k in ("places", "sure", "colour")))
        more.append(change(light(layer, head, (1 - t) * seen[0] + t * seen[1]), want))
    more = np.float32(more)
    more = cv2.sepFilter2D(more.reshape(n, -1), -1, np.ones(1), cv2.getGaussianKernel(9, 1.5), borderType=cv2.BORDER_REPLICATE).reshape(more.shape)
    return [lit(layer, head, m) for layer, head, m in zip(layers, heads, more)]


ZONES = ((-0.1, -0.27), (0.12, -0.27), (-0.22, 0.05), (0.2, 0.05))  # the forehead and the cheeks at the left and at the right, from the middle of the face, as shares of its size


def zones(layer: np.ndarray, head: Head, angle: float = 0) -> list[float]:
    """How light the skin is at four places of the face, 0 to 100. `angle`: so far the head leans, clockwise, in degrees."""
    p = small(layer, head)
    skin = (_skin(p[..., :3].astype(np.float32)) > 0.6) & (p[..., 3] > 245)
    bright = cv2.cvtColor(p[..., :3].astype(np.float32) / 255, cv2.COLOR_RGB2LAB)[..., 0]
    out, turn = [], math.radians(angle)
    for x, y in ZONES:
        x, y = x * math.cos(turn) - y * math.sin(turn), x * math.sin(turn) + y * math.cos(turn)
        a, b, r = int(MIDDLE[1] + y * UNIT), int(MIDDLE[0] + x * UNIT), UNIT // 9
        here = skin[a - r:a + r, b - r:b + r]
        out.append(float(np.median(bright[a - r:a + r, b - r:b + r][here])) if here.mean() > 0.3 else math.nan)
    return out
