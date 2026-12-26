"""The stylus in a hand that lifts it. Between two poses with another grip the video model loses the stylus: it goes from the hand and grows again as a torn line. Both poses
show it whole, and the hand is there in every picture. So the stylus is drawn again where the hand holds it. Where its place cannot be measured surely, nothing is drawn.

All lengths here are pixels of a picture of 640 x 640."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..video import cv2


class Lost(Exception):
    """The stylus is gone and its place is not sure: the clip needs a new try."""


@dataclass
class Line:
    tip: np.ndarray
    end: np.ndarray
    angle: float  # degrees from upright, plus: the tip leans to the left
    wide: float

    @property
    def long(self) -> float:
        return float(np.linalg.norm(self.end - self.tip))


@dataclass
class Place:
    out: np.ndarray  # where it leaves the hand
    angle: float
    above: float  # so much of it stands out of the hand
    front: float  # so much of the rest is seen in front of the hand, from the fingers downwards: 0 to 1
    old: Line | None = None  # what the model shows of it there


def _ellipse(size: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def _way(angle: float) -> np.ndarray:
    return np.array([np.sin(np.radians(angle)), np.cos(np.radians(angle))])


def _warm(layer: np.ndarray, soft: float) -> np.ndarray:
    c = cv2.GaussianBlur(layer[..., :3].astype(np.float32), (0, 0), soft)
    return c[..., 0] - c[..., 2]


def _skin(layer: np.ndarray) -> list[np.ndarray]:
    skin = cv2.morphologyEx(((_warm(layer, 1.5) > 22) & (layer[..., 3] > 200)).astype(np.uint8), cv2.MORPH_OPEN, _ellipse(9))
    count, names, stats, _ = cv2.connectedComponentsWithStats(skin)
    return [names == i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] > 800]


def _hands(layers: np.ndarray, middle: int) -> list[np.ndarray]:
    """The hand with the stylus from `middle` back to the first picture."""
    low = [p for p in _skin(layers[middle]) if np.flatnonzero(p.any(1))[0] > 0.5 * len(p)]
    lines = [line(layers[middle], p) for p in low]
    if not any(lines):
        raise Lost("no hand with a stylus")
    out = [low[max((k for k in range(len(low)) if lines[k]), key=lambda k: lines[k].long)]]
    for i in range(middle - 1, -1, -1):
        same = [(int((p & out[-1]).sum()), k, p) for k, p in enumerate(_skin(layers[i]))]
        if not same or max(same)[0] == 0:
            raise Lost("the hand is not seen")
        out.append(max(same)[2])
    return out[::-1]


def line(layer: np.ndarray, held: np.ndarray) -> Line | None:
    """The longest narrow white line at this hand, its upper end first. A finger may lie over it close to the tip."""
    rgb = layer[..., :3].astype(np.int16)
    low = rgb.min(-1).astype(np.uint8)
    around = cv2.dilate(held.astype(np.uint8), np.ones((61, 61), np.uint8)) > 0
    hat = cv2.morphologyEx(low, cv2.MORPH_TOPHAT, _ellipse(17))
    white = (hat > 35) & (low > 120) & (np.ptp(rgb, axis=-1) < 60) & (layer[..., 3] > 100) & around
    touching = cv2.dilate(held.astype(np.uint8), np.ones((9, 9), np.uint8))
    count, names, stats, _ = cv2.connectedComponentsWithStats(white.astype(np.uint8))
    best = None
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] < 25:
            continue
        ys, xs = np.nonzero(names == i)
        points = np.column_stack([xs, ys]).astype(np.float64)
        values, ways = np.linalg.eigh(np.cov((points - points.mean(0)).T) + 1e-6 * np.eye(2))
        along = ways[:, 1] * (np.sign(ways[1, 1]) or 1)
        if values[1] < 9 * values[0] or touching[ys, xs].mean() < 0.15:
            continue
        steps, off = np.arange(-130, 131), np.arange(-9, 9.5, 0.5)
        at = (points.mean(0) + steps[:, None] * along)[:, None] + off[None, :, None] * np.array([-along[1], along[0]])
        seen = cv2.remap(white.astype(np.float32), np.float32(at[..., 0]), np.float32(at[..., 1]), cv2.INTER_LINEAR)
        on = np.flatnonzero(seen[:, np.abs(off) <= 3].max(1) > 0.5)
        first = last = 130
        while (more := on[(on < first) & (on >= first - 19)]).size:
            first = int(more.min())
        while (more := on[(on > last) & (on <= last + 3)]).size:
            last = int(more.max())
        there = on[(on >= first) & (on <= last)]
        bright = cv2.remap(hat.astype(np.float32), np.float32(at[..., 0]), np.float32(at[..., 1]), cv2.INTER_LINEAR)[:, np.abs(off) <= 3].max(1)
        clear = there[(there <= 150) | (bright[there] > 0.6 * np.median(bright[there]))]  # a fold of the shirt may go on from its end, less white
        if len(clear) and clear.max() - first > 70:
            there, last = clear, int(clear.max())
        if len(there) and (best is None or last - first > best.long):
            ends = [points.mean(0) + steps[k] * along for k in (first, last)]
            best = Line(ends[0], ends[1], float(np.degrees(np.arctan2(along[0], along[1]))), float(np.median(seen[there].sum(1)) * 0.5))
    return best


def _above(layer: np.ndarray, found: Line) -> float:
    """So far from the tip the line goes until a finger lies over it, or skin on both sides of it."""
    warm, way = _warm(layer, 1.0), _way(found.angle)
    for k in np.arange(2, found.long, 0.5):
        x, y = found.tip + way * k
        here = [warm[min(int(y), len(layer) - 1), int(np.clip(x + s, 0, len(layer) - 1))] for s in (-7, -2, -1, 0, 1, 2, 7)]
        if min(here[1:-1]) > 22 or min(here[0], here[-1]) > 22:
            return float(k)
    return found.long


def _top(held: np.ndarray, before: float | None) -> np.ndarray:
    """Where the stylus leaves the hand: its highest place. Is that flat, like the top of a fist, it is the place there that is nearest to the one before."""
    ys, xs = np.nonzero(held)
    left, right = np.percentile(xs[ys <= ys.min() + 6], [5, 95])
    free = 0 if before is None else max(0.0, (right - left) / 2 - 7)
    return np.array([(left + right) / 2 + np.clip((before or 0) - (left + right) / 2, -free, free), ys.min() + 3.0])


def _threads(rgb: np.ndarray) -> np.ndarray:
    """Narrow light upright lines, longer than a button is high: what the video model leaves of the stylus. A seam of the shirt goes on, a thread ends."""
    light = cv2.morphologyEx(rgb.min(2), cv2.MORPH_TOPHAT, np.ones((1, 9), np.uint8))
    lines = cv2.morphologyEx(cv2.morphologyEx(light, cv2.MORPH_DILATE, np.ones((1, 3), np.uint8)), cv2.MORPH_OPEN, np.ones((12, 1), np.uint8))
    seam = cv2.morphologyEx(lines, cv2.MORPH_OPEN, np.ones((30, 1), np.uint8))
    return np.where(seam > 0.5 * lines, 0, lines).astype(np.uint8)


def _at_threads(layer: np.ndarray, place: np.ndarray) -> np.ndarray:
    """Do such threads stand right above this place, they show better than the hand where the stylus was. But it stays at the top of the hand."""
    x, y = np.clip(place, 20, len(layer) - 20).round().astype(int)
    row = np.median(_threads(layer[..., :3])[y - 19:y - 3, x - 10:x + 11], axis=0) - 4.0
    if row.max() < 10:
        return place
    much = np.clip(row, 0, None)
    return np.array([place[0] + np.clip(float((much * np.arange(-10, 11)).sum() / much.sum()), -5, 5), place[1]])


def places(layers: np.ndarray, middle: int) -> tuple[dict[int, Place], Line, Line]:
    """Where the stylus belongs in each picture between the last whole one at the beginning and `middle`, and the two whole ones. Nothing if it is never lost."""
    hands = _hands(layers, middle)
    lines = [line(p, h) for p, h in zip(layers, hands)]
    highest = [int(np.flatnonzero(h.any(1))[0]) for h in hands]
    last = lines[middle]
    if last is None or last.long < 70:
        raise Lost("the stylus is not whole in the middle")

    def in_front(i: int) -> bool:
        return lines[i] is not None and lines[i].long > 0.75 * last.long and abs(lines[i].tip[1] - highest[i]) < 25

    def upright(i: int) -> bool:
        """Only its upper half stands out of the hand."""
        return lines[i] is not None and lines[i].wide > 4 and lines[i].long > 45 and lines[i].tip[1] < highest[i] + 5
    grown = next((i for i in range(middle, 0, -1) if not in_front(i - 1)), 0)  # from here on the model shows the whole line
    if grown <= 1:
        return {}, last, last
    if not upright(1):
        raise Lost("the stylus is not whole at the beginning")
    begin = next(i for i in range(1, middle) if not upright(i + 1))
    if begin >= grown - 1:
        return {}, last, last
    first = lines[begin]
    above = _above(layers[begin], first), _above(layers[middle], last)
    if grown - begin > 14 or not 3 < above[1] < 25:
        raise Lost("the stylus is lost for too long")
    aside = last.tip + _way(last.angle) * above[1] - _top(hands[middle], None)  # the highest place of the hand is not exactly where the stylus lies
    out, before = {}, float((first.tip + _way(first.angle) * above[0])[0])
    for i in range(begin + 1, middle):
        angle = float(np.interp(i, [begin, grown, middle], [first.angle, lines[grown].angle, last.angle]))
        length = above[0] * (above[1] / above[0]) ** min(1, (i - begin) / (grown - begin))
        place = _top(hands[i], before)
        if i >= grown:
            place += aside
            seen = lines[i].tip + _way(lines[i].angle) * length
            if np.linalg.norm(seen - place) > 9:
                raise Lost("hand and stylus do not fit together")
            place = (place + seen) / 2
        else:
            place = _at_threads(layers[i], place)
        out[i], before = Place(place, angle, length, float(i >= grown), lines[i] if i >= grown else None), float(place[0])
    for i in range(grown - 1, begin, -1):  # where a part of the line is seen already, the hand has opened
        found, place = lines[i], out[i]
        if found is None or found.long < 25 or abs(found.angle - place.angle) > 15 or np.linalg.norm(found.tip - place.out) > 20:
            break
        place.front, place.old = 1.0, found
    opens = min((i for i, p in out.items() if p.front), default=middle)
    for i, part in zip((opens - 1, opens), UNCOVERED):  # the hand turns and uncovers it bit by bit
        if i in out:
            out[i].front = part
    area = [int(h.sum()) for h in hands]
    ways = np.array([p.out for p in out.values()])
    if ways.min() < 40 or ways.max() > len(layers[0]) - 40:
        raise Lost("the hand is at the edge of the picture")
    if any(not 0.6 < area[i + 1] / area[i] < 1.6 for i in range(begin + 1, middle)) or len(ways) > 2 and np.abs(np.diff(ways, 2, axis=0)).max() > 28:
        raise Lost("the hand cannot be followed")
    return out, first, last


UNCOVERED = 0.3, 0.65  # what is seen of the rest in the two pictures in which the hand opens
COVERED = 11  # so much of it lies under the finger tips, when the rest is in front of the hand
SHUTTER = 0.28  # of the way from picture to picture: so far a moving hand is blurred


def _beside(p: Place, side: int) -> tuple[np.ndarray, np.ndarray]:
    """For every pixel: how far along the stylus from its tip, and how far beside it."""
    y, x = np.mgrid[0:side, 0:side].astype(np.float32)
    way = _way(p.angle)
    tip = p.out - way * p.above
    return (x - tip[0]) * way[0] + (y - tip[1]) * way[1], (x - tip[0]) * way[1] - (y - tip[1]) * way[0]


def _without_rests(rgb: np.ndarray, p: Place) -> np.ndarray:
    """Takes out the torn line and the bristles at the finger tips. What was behind them is filled in from around."""
    side = len(rgb)
    y, x = np.mgrid[0:side, 0:side].astype(np.float32)
    now, calm = rgb.astype(np.float32), cv2.medianBlur(rgb, 11).astype(np.float32)
    near = np.hypot((x - p.out[0]) / 20, (y - p.out[1] + 4) / 22) < 1.3
    narrow = np.abs(x - p.out[0]) < np.where(y < p.out[1] - 2, 7, 15)  # above the hand a button of the shirt may be close
    skin = cv2.GaussianBlur(calm, (0, 0), 1)
    bristles = near & narrow & ((now - calm).max(2) > 14) & (now.mean(2) > calm.mean(2) - 6) & (skin[..., 0] - skin[..., 2] < 35)
    bristles |= near & (narrow | (y > p.out[1])) & (now.min(2) - calm.min(2) > 14)
    bristles |= (np.abs(x - p.out[0]) < 16) & (y < p.out[1]) & (y > p.out[1] - 24) & (_threads(rgb) > 9)
    if p.old is not None:
        way = _way(p.old.angle)
        along, beside = (x - p.old.tip[0]) * way[0] + (y - p.old.tip[1]) * way[1], (x - p.old.tip[0]) * way[1] - (y - p.old.tip[1]) * way[0]
        soft = cv2.GaussianBlur(now, (0, 0), 1.5).min(2)
        light = cv2.morphologyEx(soft, cv2.MORPH_TOPHAT, _ellipse(25)) > 9
        bristles |= light & (np.abs(beside) < 11) & (along > -4) & (along < p.old.long + 25) & (y > p.out[1] + 3)
    hole = cv2.dilate(bristles.astype(np.uint8), np.ones((3, 3), np.uint8))
    filled = cv2.inpaint(rgb, hole, 4, cv2.INPAINT_TELEA).astype(np.float32)
    much = cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 0.8)[..., None]
    return now * (1 - much) + filled * much


def _colours(layer: np.ndarray, found: Line, begin: float, end: float) -> tuple[np.ndarray, np.ndarray]:
    """The lit and the shaded side of a whole stylus, seen between `begin` and `end` from its tip."""
    way = _way(found.angle)
    at = found.tip + np.linspace(begin, end, 30)[:, None] * way
    across = np.array([way[1], -way[0]])
    points = [np.clip(at + s * across, 0, len(layer) - 1).round().astype(int) for s in np.arange(-2.5, 3, 0.5)]
    sides = [np.median(layer[q[:, 1], q[:, 0], :3], axis=0) for q in points]
    lit = int(np.argmax([c.sum() for c in sides[:7]]))
    return sides[lit], sides[min(lit + 6, len(sides) - 1)]  # the light comes from the left: the shaded side is 3 pixels further


def _blurred(picture: np.ndarray, way: np.ndarray) -> np.ndarray:
    long = float(np.linalg.norm(way))
    if long < 1:
        return picture
    kernel, dot = np.zeros((25, 25), np.float32), np.zeros((25, 25), np.float32)
    dot[12, 12] = 1
    for s in np.linspace(-0.5, 0.5, 41):
        kernel += cv2.warpAffine(dot, np.float32([[1, 0, way[0] * s], [0, 1, way[1] * s]]), (25, 25))
    return cv2.filter2D(picture, -1, kernel / kernel.sum())


def _draw(layer: np.ndarray, p: Place, long: float, half: float, lit: np.ndarray, shade: np.ndarray, moves: np.ndarray) -> np.ndarray:
    rgb = _without_rests(layer[..., :3].copy(), p)
    along, beside = _beside(p, len(layer))
    rest = long - along
    wide = half * np.interp(along, [0, 3, 14], [0.35, 0.6, 1]).astype(np.float32)
    wide = np.where(rest < half, np.sqrt(np.clip(half ** 2 - np.clip(half - rest, 0, half) ** 2, 0, None)), wide)
    there = np.clip((wide - np.abs(beside)) / 1.3 + 0.5, 0, 1) * np.clip(along + 0.5, 0, 1) * np.clip(rest + 0.5, 0, 1)
    skin = cv2.GaussianBlur(rgb, (0, 0), 1)
    seen = np.clip((p.above + 4 - along) / 2, 0, 1) * (1 - np.clip((skin[..., 0] - skin[..., 2] - 8) / 30, 0, 1))
    if p.front:
        under = p.above + COVERED
        body = np.clip((along - under) / 2 + 0.5, 0, 1)
        if p.front < 1:
            body *= np.clip((under + p.front * (long - under) - along) / 16 + 0.5, 0, 1)  # there the hand still lies over it, without a hard edge
        seen = np.maximum(seen, body)
    dark = np.clip((beside / half / 2 + 0.15) / 0.65, 0, 1)[..., None] ** 1.3
    much = (there * seen).astype(np.float32)[..., None]
    colour = _blurred((lit * (1 - dark) + shade * dark).astype(np.float32) * much, moves)
    much = _blurred(much[..., 0], moves)[..., None]
    out = layer.copy()
    out[..., :3] = np.clip(rgb * (1 - much) + colour, 0, 255).round()
    out[..., 3] = np.maximum(layer[..., 3], (255 * much[..., 0]).round())
    return out


def put_back(layers: np.ndarray, middle: int) -> tuple[np.ndarray, list[int]]:
    """The clip with the stylus in every picture, and the pictures in which it had to be drawn. Raises Lost if its place is not sure."""
    side = layers.shape[1]
    if side != 640:
        raise Lost("only for pictures of 640 x 640")
    found, first, last = places(layers, middle)
    if not found:
        return layers, []
    begin, end = min(found) - 1, max(found) + 1
    grips = _colours(layers[begin], first, 8, 0.6 * found[begin + 1].above), _colours(layers[middle], last, 0.35 * last.long, 0.8 * last.long)
    outs = {i: p.out for i, p in found.items()}
    layers = layers.copy()
    for i, p in found.items():
        part = np.clip((i - begin) / 7, 0, 1)  # he turns it in his fingers: it gets its other light and size in these pictures
        lit, shade = (a * (1 - part) + b * part for a, b in zip(*grips))
        moves = (outs.get(i + 1, p.out) - outs.get(i - 1, p.out)) / max(1, (i + 1 in outs) + (i - 1 in outs)) * SHUTTER
        layers[i] = _draw(layers[i], p, last.long, 3.4 + (1 - part), lit, shade, moves)
    return layers, sorted(found)
