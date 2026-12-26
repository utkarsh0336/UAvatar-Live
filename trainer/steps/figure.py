"""One person on a green wall, as a picture with a mask: cut out, measured, put into the frame of the clips, in the same light, and with the arm in another place.

Everything here is geometry and needs no graphics card. A figure is an array of 960 x 960 with red, green, blue and mask, 0 to 255, in the frame of a clip. The picture
model gets and gives a little more than the frame, 1024 x 1024: nothing is missing at an edge when the person is put into the frame afterwards.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

from ..checks import seeing
from ..checks.clips import GREEN
from ..video import cv2

SIDE = 960
WIDE = 1024  # 32 pixels more at the left and at the right, 64 more below
type Point = tuple[float, float]


class Unclear(Exception):
    """In one sentence, what cannot be found in this picture."""


# --- cut out ---
def cut(picture: Image.Image, flat: bool = True) -> np.ndarray:
    """Green becomes transparent, and its shine goes from the soft edges. `flat`: the wall has one even colour, so that half a hair is half transparent.
    Otherwise only the kind of colour counts, not how bright it is: a shadow on the wall is wall too."""
    rgb = np.asarray(picture.convert("RGB"), np.float32)
    red_blue, green = np.maximum(rgb[..., 0], rgb[..., 2]), rgb[..., 1]
    more = green - red_blue  # so much greener than anything on a person
    wall = more > 0.6 * np.percentile(more, 90)
    if not flat:
        mask = 1 - np.clip((green / (red_blue + 14) - 1.03) / 0.07, 0, 1)
        behind = np.broadcast_to(np.float32(GREEN), rgb.shape)
    else:
        weight = cv2.GaussianBlur(wall.astype(np.float32), (0, 0), 40) + 1e-4
        middle = np.median(rgb[wall], axis=0) if wall.any() else np.float32(GREEN)
        behind = (cv2.GaussianBlur(rgb * wall[..., None], (0, 0), 40) + 1e-4 * middle) / weight[..., None]  # the wall at each place, also behind the person
        mask = 1 - more / np.maximum(behind[..., 1] - np.maximum(behind[..., 0], behind[..., 2]), 1)
        mask = np.clip((mask - 0.08) / 0.84, 0, 1)
    if wall.any():  # dark hair in the green light is green too, but no shadow on the wall is so dark
        mask = np.maximum(mask, np.clip((0.36 - green / np.median(green[wall])) / 0.1, 0, 1))
    own = np.where(mask[..., None] > 0.05, (rgb - (1 - mask[..., None]) * behind) / np.maximum(mask[..., None], 0.05), rgb)
    own[..., 1] = np.minimum(own[..., 1], np.maximum(own[..., 0], own[..., 2]))
    out = np.dstack([np.clip(own, 0, 255), 255 * mask]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return out


def pieces(figure: np.ndarray) -> tuple[np.ndarray, float]:
    """Only the person, and how much lay around beside them: a second stylus, a spot on the wall. As a share of the person."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((figure[..., 3] > 40).astype(np.uint8))
    if count < 2:
        raise Unclear("nobody is in the picture")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    near = cv2.dilate((names == largest).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    clean = figure.copy()
    clean[~near] = 0
    return _closed(clean), float(((figure[..., 3] > 40) & ~near).sum() / stats[largest, cv2.CC_STAT_AREA])


def _closed(figure: np.ndarray, most: int = 150) -> np.ndarray:
    """Without the few bright dots where the wall shines through dark hair. Every other gap stays: between the arm and the body, between the fingers."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((figure[..., 3] < 128).astype(np.uint8), connectivity=4)
    closed, wide, wall = figure.copy(), np.ones((5, 5), np.uint8), (names > 0) & (stats[names, cv2.CC_STAT_AREA] > most)
    for i in range(1, count):
        x, y, w, h, area = stats[i]
        if area > most or not x or not y or x + w == names.shape[1] or y + h == names.shape[0]:
            continue
        part = slice(max(0, y - 6), y + h + 6), slice(max(0, x - 6), x + w + 6)
        hole = cv2.dilate((names[part] == i).astype(np.uint8), wide)
        hair = (hole == 0) & (closed[part][..., 3] > 200)
        around = closed[part][hair & (cv2.dilate(hole, wide) > 0)]
        if len(around) and around[:, :3].mean() < 70:
            place = (hole > 0) & ~wall[part]
            closed[part][place] = np.dstack([_inside(closed[part][..., :3].astype(np.float32), hair, 2.5)[0].round(), np.full(hole.shape, 255)])[place]
    return closed


def soft(figure: np.ndarray, picture: Image.Image) -> np.ndarray:
    """After `clean`: the edge as soft as it is in the picture. Each pixel there is a mixture of the wall at this place and the person a little further inside, and the share
    of the person is the mask. How green it is does not tell that in dark hair: this gives black stairs. A stylus and other thin things stay as they are, single dots go."""
    rgb, solid = np.asarray(picture.convert("RGB"), np.float32), (figure[..., 3] > 127).astype(np.uint8)
    round_ = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    figure, was = figure.copy(), figure[..., 3] > 200
    own, near = _inside(figure[..., :3].astype(np.float32), was, 2.5)
    gaps = (cv2.morphologyEx(cv2.copyMakeBorder(solid, 9, 9, 9, 9, cv2.BORDER_REPLICATE), cv2.MORPH_CLOSE, round_(9))[9:-9, 9:-9] > 0) & ~was & (own.mean(axis=2) < 60) & (near > 0.2)
    figure[gaps] = np.dstack([own, np.full(gaps.shape, 255)]).round().astype(np.uint8)[gaps]  # between dark hair: a light wall would shine through as white dots
    _, names, stats, _ = cv2.connectedComponentsWithStats((figure[..., 3] > 127).astype(np.uint8), connectivity=4)
    solid = ((names > 0) & (stats[names, cv2.CC_STAT_AREA] > 30)).astype(np.uint8)
    core, far = cv2.erode(solid, round_(9), borderValue=1) > 0, cv2.dilate(solid, round_(13)) == 0
    person, much = _inside(rgb, core, 2.5)
    wall, free = _inside(rgb, far, 8)
    way = person - wall
    share = ((rgb - wall) * way).sum(axis=2) / np.maximum((way * way).sum(axis=2), 1)
    thick = cv2.dilate(cv2.morphologyEx(solid, cv2.MORPH_OPEN, round_(19)), round_(7)) > 0
    edge = ~core & ~gaps & (cv2.dilate(solid, round_(7)) > 0) & (much > 0.01) & (free > 0.005) & thick
    out, colour = figure.copy(), _inside(figure[..., :3].astype(np.float32), core, 2.5)[0]
    out[edge] = np.dstack([colour, 255 * np.clip((share - 0.1) / 0.8, 0, 1)]).round().astype(np.uint8)[edge]
    out[(out[..., 3] == 0) | (cv2.dilate(solid, round_(7)) == 0) | ((solid == 0) & ~edge & thick)] = 0
    # An ear with a dark rim is no even mixture and gets dots there: no pixel is clearer than the way from it to the wall. Then a little smoother than the grain of the picture
    mask, whole = out[..., 3].copy(), np.where(out[..., 3], np.uint8(255), np.uint8(0))
    while True:
        less = np.maximum(cv2.erode(whole, cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))), mask)
        if (less == whole).all():
            break
        whole = less
    even = cv2.GaussianBlur(cv2.copyMakeBorder(np.float32(whole), 4, 4, 4, 4, cv2.BORDER_REPLICATE), (0, 0), 1)[4:-4, 4:-4]
    even = np.where(thick, np.clip((even - 30) / 195, 0, 1) * 255, whole).round().astype(np.uint8)
    out[(out[..., 3] == 0) & (even > 0), :3] = colour[(out[..., 3] == 0) & (even > 0)].round()
    out[..., 3] = even
    out[even == 0] = 0
    return out


def calm(figure: np.ndarray) -> np.ndarray:
    """Without the tiny white dots that the model scatters in dark hair. Only for somebody seen from behind: in a face the light in the eyes is such a dot."""
    light, inside = figure[..., :3].mean(axis=2).astype(np.uint8), cv2.erode(np.uint8(figure[..., 3] > 200), np.ones((11, 11), np.uint8)) > 0
    dots = ((light.astype(np.int16) - cv2.medianBlur(light, 7) > 45) & (cv2.medianBlur(light, 7) < 70) & inside).astype(np.uint8)
    _, names, stats, _ = cv2.connectedComponentsWithStats(dots)
    small = cv2.dilate(((names > 0) & (stats[names, cv2.CC_STAT_AREA] <= 14)).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    out = figure.copy()
    out[small, :3] = np.dstack([cv2.medianBlur(figure[..., c].copy(), 9) for c in range(3)])[small]
    return out


def clean(figure: np.ndarray, deep: int = 7) -> np.ndarray:
    """Without the thin light or dark line that a green wall leaves around a person, and that looks cut out in front of every other wall: at the edge the colour comes from a
    little further inside, and nothing near it is lighter than that. What is thin itself stays as it is: a stylus, single hairs."""
    colour, mask = figure[..., :3].astype(np.float32), figure[..., 3]
    solid = (mask > 127).astype(np.uint8)
    thick = cv2.morphologyEx(solid, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * deep + 5, 2 * deep + 5)))
    within = cv2.distanceTransform(cv2.copyMakeBorder(solid, 0, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[:-1, 1:-1]  # the edge of the picture is no edge of the person
    beside, much = _inside(colour, within > 2.5, 2)
    colour = np.where(((within <= 2) & (much > 0.05))[..., None], beside, colour)  # the outermost pixels are half wall: of them nothing stays
    # A stylus is a white strip beside skin, 5 to 20 pixels wide. The light line at the edge is thinner, and a light fold is a little coloured
    white = cv2.morphologyEx(colour.min(axis=2) * (mask / np.float32(255)), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    strip = cv2.morphologyEx(white, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23)))
    skin = cv2.dilate(((colour[..., 0] - colour[..., 2] > 40) & (mask > 200)).astype(np.uint8), np.ones((41, 41), np.uint8)) > 0
    stylus = cv2.dilate(((strip > 35) & (white > 150) & (np.ptp(colour, axis=2) < 32) & skin).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    inside, weight = _inside(colour, (within > deep) & (thick > 0) & ~stylus, 5)
    bright, there = colour.mean(axis=2), np.maximum(inside.mean(axis=2), 1)
    plain = inside * (np.minimum(bright, there) / there)[..., None]
    near = (weight > 0.02) & (cv2.dilate(thick, np.ones((5, 5), np.uint8)) > 0) & ~stylus
    own = np.where(near, _soft((within - 1) / (deep - 1)), 1)[..., None]
    out = np.dstack([colour * own + plain * (1 - own), 255 * np.clip((mask / 255.0 - 0.25) / 0.65, 0, 1)]).round()
    names = cv2.connectedComponents((out[..., 3] > 0).astype(np.uint8))[1]
    if names.any():
        out[names != 1 + int(np.bincount(names[names > 0])[1:].argmax())] = 0  # without the single dots along the edge
    return np.clip(out, 0, 255).astype(np.uint8)


def _inside(colour: np.ndarray, core: np.ndarray, far: float) -> tuple[np.ndarray, np.ndarray]:
    """For every place the colour of `core` close to it, and how much of it there is."""
    weight = cv2.GaussianBlur(core.astype(np.float32), (0, 0), far)
    much = cv2.GaussianBlur(colour * core[..., None], (0, 0), far).reshape(colour.shape)  # OpenCV drops a single channel
    return much / np.maximum(weight, 1e-3)[..., None], weight


def on_green(figure: np.ndarray) -> Image.Image:
    mask = figure[..., 3:].astype(np.float32) / 255
    return Image.fromarray((figure[..., :3] * mask + np.float32(GREEN) * (1 - mask)).round().astype(np.uint8))


# --- measure ---
@dataclass(frozen=True)
class Head:
    x: float  # the middle between forehead and chin
    y: float
    size: float  # from the forehead to the chin, as with a closed mouth
    open: float = 0  # how far the lips are apart, as a share of the size
    tilt: float = 0  # to one shoulder, in degrees


def _mesh(figure: np.ndarray) -> np.ndarray | None:
    """The points of the face mesh of somebody who looks into the camera."""
    picture = on_green(figure)
    if not (found := seeing.faces(picture)):
        return None
    at = found[0]
    for _ in range(4):  # the mesh measures up to 6 percent more when it gets a larger piece. So the piece comes from its own points, always in the same way
        points = seeing.mesh(picture, at)
        if points is None or points[1] < 0.5:
            return None
        low, high = points[0][:, :2].min(axis=0), points[0][:, :2].max(axis=0)
        at = seeing.Face(np.concatenate([low, high - low, at.row[4:]]))
    return points[0][:, :2]


def face(figure: np.ndarray) -> Head | None:
    """Of a face that looks into the camera. It does not change when the head turns a little."""
    if (points := _mesh(figure)) is None:
        return None
    top, chin, lip, lower = (points[i] for i in (10, 152, 13, 14))
    chin = chin - (lower - lip)  # an open mouth makes the face longer
    size = float(np.linalg.norm(chin - top))
    tilt = abs(math.degrees(math.atan2(float(chin[0] - top[0]), float(chin[1] - top[1]))))
    return Head(float(top[0] + chin[0]) / 2, float(top[1] + chin[1]) / 2, size, float(np.linalg.norm(lower - lip)) / size, tilt)


# Points of the mesh, one after the other: around the lower face from one ear to the other, and around the lips
JAW = (454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234)
LIPS = (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185)


def beard(figure: np.ndarray) -> float | None:
    """How light the face is below the nose, without the lips, against the cheeks: near 1 without a beard, about 0.5 with a dark full one."""
    if (points := _mesh(figure)) is None:
        return None
    light, (low, lips) = figure[..., :3].astype(np.float32).mean(axis=2), np.zeros((2, *figure.shape[:2]), np.uint8)
    for part, around in ((low, JAW), (lips, LIPS)):
        cv2.fillPoly(part, [points[list(around)].round().astype(np.int32)], 1)
    wide = max(3, round(0.03 * math.dist(points[10], points[152])))
    low[:int(points[2][1])] = 0  # the lower end of the nose
    there = (low > 0) & (cv2.dilate(lips, np.ones((wide, wide), np.uint8)) == 0) & (figure[..., 3] > 200)
    return float(np.median(light[there]) / max(1, tone(figure, skin=True).mean())) if there.any() else None


@dataclass(frozen=True)
class Outline:
    top: float  # the highest hair
    middle: float  # of the head, from left to right
    wide: float  # the head at its widest
    shoulders: float  # the row in which the head has become the shoulders

    @property
    def size(self) -> float:
        return self.shoulders - self.top


def outline(figure: np.ndarray) -> Outline:
    """Of a head from any side, only from the edge of the person: hair, neck, shoulders. An arm that is raised beside the head does not count."""
    solid = figure[..., 3] > 127
    rows = np.flatnonzero(solid.any(axis=1))
    if not len(rows):
        raise Unclear("nobody is in the picture")
    column, runs = float(np.flatnonzero(solid[rows[-1]]).mean()), []
    for y in range(int(rows[0]), int(rows[-1]) + 1):
        found = _runs(solid[y])
        if not runs:  # the head stands above the body, a raised hand does not
            if not (found := [r for r in found if abs((r[0] + r[1]) / 2 - column) < 0.2 * SIDE]):
                continue
            top = y
        runs.append(max(found, key=lambda r: min(r[1], runs[-1][1]) - max(r[0], runs[-1][0])) if runs and found else max(found, key=lambda r: r[1] - r[0]) if found else runs[-1])
        head = max(b - a for a, b in runs[:1 + int(0.6 * len(runs))])
        if len(runs) > 0.8 * head and len(runs) > 40 and runs[-1][1] - runs[-1][0] > 1.6 * head:
            return Outline(float(top), float(np.mean([a + b for a, b in runs[:1 + int(0.6 * len(runs))]]) / 2), float(head), float(y))
    raise Unclear("the head and the shoulders are not clear")


def _runs(row: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(np.int8), [0]])))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def about(point: Point, far: float) -> np.ndarray:
    """Points all over a circle around this one: a hand that is there, but that the program does not find."""
    x, y = np.meshgrid(*2 * [np.linspace(-far, far, 9)])
    return (np.stack([x, y], axis=-1)[np.hypot(x, y) <= far] + np.asarray(point)).astype(float)


def styluses(picture: Image.Image, hands: list[np.ndarray], size: float) -> int:
    """So many white styluses are held by these hands. A stylus is a narrow light strip between two straight lines; a fold of a shirt is one too, but not at a hand.
    `size`: of the head."""
    rgb = np.asarray(picture.convert("RGB"))
    low = cv2.GaussianBlur(rgb.min(axis=2), (3, 3), 0)
    lines = cv2.createLineSegmentDetector().detect(low)[0]
    lines = np.empty((0, 4)) if lines is None else lines.reshape(-1, 4).astype(float)
    lines = lines[np.hypot(lines[:, 2] - lines[:, 0], lines[:, 3] - lines[:, 1]) > 0.16 * size]
    points, found = [np.asarray(h)[:, :2] for h in hands], []
    for i, (a, b) in enumerate(lines.reshape(-1, 2, 2)):
        long = float(np.hypot(*(b - a)))
        along = (b - a) / long
        across = np.array([-along[1], along[0]])
        for c, d in lines[i + 1:].reshape(-1, 2, 2):
            other, apart = (d - c) / np.hypot(*(d - c)), float(((c - a) + (d - a)) @ across / 2)
            begin, end = sorted((float((c - a) @ along), float((d - a) @ along)))
            both = min(long, end) - max(0.0, begin)
            if abs(along @ [-other[1], other[0]]) > 0.09 or not 0.018 * size < abs(apart) < 0.075 * size or both < 0.6 * min(long, end - begin):
                continue
            row = a + np.linspace(max(0.0, begin), min(long, end), 24)[:, None] * along
            at = lambda beside: np.clip((row + beside * across).round().astype(int), 0, np.array(low.shape[::-1]) - 1)
            middle, beyond = at(apart / 2), 0.1 * apart + np.sign(apart) * 2
            colour, light = np.median(rgb[middle[:, 1], middle[:, 0]], axis=0), low[middle[:, 1], middle[:, 0]].astype(float)
            darker = min(float(np.median(light - low[q[:, 1], q[:, 0]])) for q in (at(-beyond), at(apart + beyond)))
            if colour.min() > 175 and np.ptp(colour) < 40 and darker > 22:  # white, also when the light was matched to the other poses
                found.append((a + min(0.0, begin) * along + across * apart / 2, a + max(long, end) * along + across * apart / 2))
    kept: list[tuple[np.ndarray, np.ndarray]] = []
    for a, b in sorted(found, key=lambda s: -np.hypot(*(s[1] - s[0]))):
        long = np.hypot(*(b - a))
        ends = a - 0.3 * size * (b - a) / long, b + 0.3 * size * (b - a) / long
        if not any(_far_from(h[:, 0], h[:, 1], *ends).min() < 0.08 * size for h in points):
            continue
        for c, d in kept:  # one stylus behind some fingers is still one
            other = (d - c) / np.hypot(*(d - c))
            if abs((b - a) / long @ [-other[1], other[0]]) < 0.14 and abs(((a + b) / 2 - c) @ [-other[1], other[0]]) < 0.06 * size:
                break
        else:
            kept.append((a, b))
    return len(kept)


# --- into the frame ---
def move(figure: np.ndarray, scale: float, right: float, down: float, side: int = SIDE) -> np.ndarray:
    """Larger or smaller, then to the side. Soft edges stay clean, because the colour is weighted with the mask. `side`: WIDE for what the picture model gets."""
    right += (side - SIDE) / 2
    mask = figure[..., 3:].astype(np.float32) / 255
    mixed = np.dstack([figure[..., :3] * mask, 255 * mask])
    if scale < 0.75:
        mixed = cv2.GaussianBlur(mixed, (0, 0), 0.4 / scale)
    done = np.clip(cv2.warpAffine(mixed, np.float32([[scale, 0, right], [0, scale, down]]), (side, side), flags=cv2.INTER_CUBIC), 0, 255)
    colour = np.where(done[..., 3:] > 1, done[..., :3] * 255 / np.maximum(done[..., 3:], 1), 0)
    return np.dstack([np.clip(colour, 0, 255), done[..., 3:]]).round().astype(np.uint8)


def down(figure: np.ndarray, most: float = 1) -> np.ndarray:
    """Clothes that end above the lower edge go on to it, in the colours of their last row. `most`: only when so little is missing, as a share of the height."""
    rows, height = np.flatnonzero((figure[..., 3] > 127).sum(axis=1) > 0.1 * SIDE), len(figure)
    last = int(rows[-1]) - 4 if len(rows) else height
    if (1 - most) * height - 5 < last < height - 5:
        figure = figure.copy()
        figure[last:] = figure[last]
    return figure


def wider(figure: np.ndarray) -> np.ndarray:
    """A finished pose as the picture model gets it: what touches an edge of the frame goes on beyond it."""
    more = (WIDE - SIDE) // 2
    return down(np.pad(figure, ((0, 2 * more), (more, more), (0, 0)), mode="edge"))


def aside(figure: np.ndarray, most: float = 0.05) -> np.ndarray:
    """The same for the shoulders of a close-up: when they end a little before the left or the right edge, they go on to it."""
    columns = np.flatnonzero((figure[..., 3] > 127).sum(axis=0) > 0.03 * SIDE)
    if len(columns):
        left, right, figure = int(columns[0]) + 4, int(columns[-1]) - 4, figure.copy()
        if 4 < left < most * SIDE:
            figure[:, :left] = figure[:, left:left + 1]
        if (1 - most) * SIDE < right < SIDE - 5:
            figure[:, right + 1:] = figure[:, right:right + 1]
    return figure


def cut_off(figure: np.ndarray) -> float:
    """How much of the upper, the left and the right edge of a picture the person touches."""
    solid = figure[..., 3] > 127
    return float(np.concatenate([solid[0], solid[:, 0], solid[:, -1]]).mean())


# --- light ---
def tone(figure: np.ndarray, skin: bool) -> np.ndarray:
    """What must look the same in every pose, the middle colour of all pixels there: the skin between eyes and mouth, or the clothes below the shoulders."""
    if skin:
        if not (head := face(figure)):
            raise Unclear("no face looks into the camera")
        x, y, wide, high = head.x, head.y + 0.03 * head.size, 0.25 * head.size, 0.12 * head.size
    else:
        o = outline(figure)
        x, y, wide, high = o.middle, o.shoulders + 0.3 * o.size, 0.32 * o.size, 0.2 * o.size
    part = figure[max(0, int(y - high)):int(y + high), max(0, int(x - wide)):int(x + wide)]
    solid = part[part[..., 3] > 250][:, :3]
    if len(solid) < 500:
        raise Unclear("the skin or the clothes cannot be seen")
    return np.median(solid, axis=0)


def coloured_like(figure: np.ndarray, before: Image.Image) -> np.ndarray:
    """The picture model lets the green wall shine on the person and changes the colours a little, in some places more than in others. Where the picture before shows the same,
    its colours are the right ones; in between they go over smoothly, so that what is new gets the same light. And nowhere is the person clearly greener than close to it."""
    now, then = figure[..., :3].astype(np.float32), np.asarray(before.convert("RGB"), np.float32)
    inside = cv2.erode((figure[..., 3] > 250).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    around = lambda p: cv2.blur(p, (31, 31))
    a, b = (p - around(p) for p in (cv2.GaussianBlur(p.mean(axis=2), (0, 0), 1.5) for p in (now, then)))
    alike = around(a * b) / np.sqrt(np.maximum(around(a * a) * around(b * b), 1))  # the same folds: a sleeve in front of a wall of nearly its colour has none of them
    same = (inside & (alike > 0.5) & (np.abs(now - then).max(axis=2) < 45))[..., None].astype(np.float32)
    if same.sum() < 0.1 * inside.sum():
        return figure
    many = [cv2.GaussianBlur(p * same, (0, 0), 40) + 0.02 * (p * same).sum(axis=(0, 1)) / same.sum() for p in (then, now)]  # far from every same place the middle of all counts
    colour = now * np.clip(many[0] / np.maximum(many[1], 1e-3), 0.8, 1.25)
    others = (colour[..., 0] + colour[..., 2]) / 2
    close = _inside((colour[..., 1] - others)[..., None], inside, 20)[0][..., 0]  # green clothes stay green, a narrow gap between arm and body does not
    colour[..., 1] = np.minimum(colour[..., 1], others + np.maximum(close, 0) + 8)
    return np.dstack([np.clip(colour, 0, 255).round(), figure[..., 3]]).astype(np.uint8)


def bare(figure: np.ndarray, like: np.ndarray, near: Point) -> np.ndarray | None:
    """The middle colour of the hand that writes, for somebody seen from behind: the largest place near the tip that has nearly the colour `like`."""
    x, y, far = int(near[0]), int(near[1]), int(0.15 * SIDE)
    part = figure[max(0, y - far):y + far, max(0, x - far):x + far]
    colour = part[..., :3].astype(np.float32)
    found = (_apart(colour, like) < 0.25) & (part[..., 3] > 250) & (colour.max(axis=2) > 0.4 * like.max())
    count, names, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(found.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)))
    if count < 2 or stats[1:, cv2.CC_STAT_AREA].max() < 300:
        return None
    return np.median(colour[names == 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())], axis=0)


def as_light_as(colour: np.ndarray, other: np.ndarray) -> np.ndarray:
    """The same colour, as light as the other one."""
    eye = np.float32([0.2126, 0.7152, 0.0722])
    return colour * float((eye @ np.maximum(other, 8) ** 2.2) / (eye @ np.maximum(colour, 8) ** 2.2)) ** (1 / 2.2)


def _apart(colour: np.ndarray, from_: np.ndarray) -> np.ndarray:
    """The angle between two colours: whatever the light, another thing has another colour."""
    length = np.linalg.norm(colour, axis=-1) * np.linalg.norm(from_)
    return np.arccos(np.clip(colour @ from_.astype(np.float32) / np.maximum(length, 1), 0, 1))


def lit_like(figure: np.ndarray, skin: np.ndarray | None = None, clothes: np.ndarray | None = None, most: float = 0.35, hand: Point | None = None) -> np.ndarray:
    """The same light as in another pose: the skin gets the colour that it has there, and so does everything else, by its clothes. Each photo has a light of its own. At most
    35 percent, so that a mistake does no harm. From behind there is no face to measure: then `hand` is the tip of the stylus, and hand, neck and ear get the colour of the
    skin but stay as light as the clothes make them. With the shares of blue clothes alone a hand turns green."""
    colour, shares = figure[..., :3].astype(np.float32), np.ones(3, np.float32)

    def share(like: np.ndarray, now: np.ndarray) -> np.ndarray:
        return np.clip((np.maximum(like, 8) / np.maximum(now, 8)) ** 2.2, 1 - most, 1 + most).astype(np.float32)
    if clothes is not None:
        shares = share(clothes, tone(figure, skin=False))
    if skin is not None:
        mine = tone(figure, skin=True) if hand is None else bare(figure, skin, hand)
        if hand is not None:
            if mine is None:
                raise Unclear("the hand that writes cannot be seen")
            skin = as_light_as(skin, mine * shares ** (1 / 2.2))
        part = cv2.GaussianBlur(_soft((0.2 - _apart(colour, mine)) / 0.08).astype(np.float32), (0, 0), 2)
        if hand is None and (head := face(figure)):  # all of the face gets the same light: a beard or a shine has another colour and would stay behind as a patch
            y, x = np.mgrid[:figure.shape[0], :figure.shape[1]]
            part = np.maximum(part, _soft((1.1 - np.hypot((x - head.x) / (0.4 * head.size), (y - head.y) / (0.54 * head.size))) / 0.25)).astype(np.float32)
        part = part[..., None]
        shares = shares * (1 - part) + share(skin, mine) * part
    return np.dstack([(255 * np.clip((colour / 255) ** 2.2 * shares, 0, 1) ** (1 / 2.2)).round(), figure[..., 3]]).astype(np.uint8)


# --- the arm that writes ---
@dataclass(frozen=True)
class Arm:
    """Of somebody who is seen from behind at an angle and writes at the right."""

    shoulder: Point  # the joint, a little below the top of the shoulder
    elbow: Point
    hand: Point  # its middle
    tip: Point  # of the stylus: it points to the left, back to the writer
    edge: float  # the right side of the body, below the arm
    pit: float  # the armpit


def arm(figure: np.ndarray) -> Arm:
    solid = figure[..., 3] > 127
    low = [max(runs, key=lambda r: r[1] - r[0]) for y in range(SIDE - 110, SIDE - 10) if (runs := _runs(solid[y]))]
    if len(low) < 95:
        raise Unclear("the body does not reach the lower edge")
    edge = float(np.median([b for _, b in low]))
    pit = next((y for y in range(SIDE - 110, 0, -1) if (runs := _runs(solid[y])) and max(b for _, b in runs) > edge + 0.06 * SIDE), 0)
    free = solid.copy()
    free[:, :int(edge) + 8] = False
    free[pit + 1:] = False
    ys, xs = np.nonzero(free)
    if not pit or len(xs) < 4000:
        raise Unclear("the arm does not reach out to the right")
    top, corner = float(np.flatnonzero(solid[:, int(edge)])[0]), int(np.argmax(xs + ys))
    elbow = _deepest(cv2.distanceTransform(solid.astype(np.uint8), cv2.DIST_L2, 5), (xs[corner] - 0.05 * SIDE, ys[corner] - 0.05 * SIDE), 0.035 * SIDE)
    shoulder = edge - 0.04 * SIDE, top + 0.05 * SIDE
    above = solid.copy()
    above[:, :int(edge) + 8] = False
    above[int(top - 0.08 * SIDE):] = False  # the hand: higher than the shoulder, at the right of the body
    tip = tip_near(above)
    if tip is None:
        raise Unclear("the hand with the stylus is not above the shoulder, or its tip is not clear")
    if not 0.1 * SIDE < elbow[0] - shoulder[0] < 0.45 * SIDE:
        raise Unclear("the elbow is not clear")
    ys, xs = np.nonzero(above)
    return Arm(shoulder, elbow, (float(xs.mean()), float(ys.mean())), tip, edge, float(pit))


def _deepest(deep: np.ndarray, near: Point, within: float) -> Point:
    """The place inside of the sleeve near this point that is furthest from its edges."""
    x0, y0, half = int(near[0]), int(near[1]), int(within)
    part = deep[max(0, y0 - half):y0 + half + 1, max(0, x0 - half):x0 + half + 1]
    y, x = np.unravel_index(int(np.argmax(part)), part.shape)
    return float(x + max(0, x0 - half)), float(y + max(0, y0 - half))


def tip_near(solid: np.ndarray, at: Point | None = None, within: float = 60) -> Point | None:
    """The tip of the stylus: the point furthest to the left of what is given, and thin. `at`: only near this point; with a low arm the hand itself lies further to the left,
    so there it may also be the point furthest to the left and up."""
    if not at:
        return _tip(solid, 0)
    y, x = np.mgrid[:SIDE, :SIDE]
    near = solid & (np.hypot(x - at[0], y - at[1]) < within)
    found = [tip for up in (0, 25, 50, 75) if (tip := _tip(near, up))]
    return min(found, key=lambda tip: math.dist(tip, at), default=None)


def _tip(solid: np.ndarray, up: float) -> Point | None:
    """`up`: so many degrees from the left."""
    ys, xs = np.nonzero(solid)
    if len(np.unique(xs)) < 20:
        return None
    c, s = math.cos(math.radians(up)), math.sin(math.radians(up))
    far, across = c * xs + s * ys, c * ys - s * xs
    first = float(far.min())
    middle = float(np.median(across[far < first + 1]))
    behind = np.sort(across[(far >= first + 6) & (far < first + 7)])
    for strip in np.split(behind, np.flatnonzero(np.diff(behind) > 1.6) + 1):
        if len(strip) and strip[0] - 8 <= middle <= strip[-1] + 8:
            return (c * first - s * middle, s * first + c * middle) if strip[-1] - strip[0] < 20 else None
    return None


def _turned(p: Point, centre: Point, degrees: float) -> Point:
    a, x, y = math.radians(degrees), p[0] - centre[0], p[1] - centre[1]
    return centre[0] + x * math.cos(a) - y * math.sin(a), centre[1] + x * math.sin(a) + y * math.cos(a)


def reach(a: Arm, height: float, fold: float) -> tuple[float, float, Point]:
    """How far the upper arm and the forearm turn, in degrees, until the tip of the stylus has this height, and where it lies then. `fold`: how much the forearm
    goes along: 0 stays upright, 0.6 is natural when somebody writes lower. It goes along more when the arm is too short, or the hand would lie on the shoulder."""
    def tip(turn: float, fold: float) -> Point:
        elbow = _turned(a.elbow, a.shoulder, turn)
        x, y = _turned(a.tip, a.elbow, turn * fold if turn > 0 else 0)
        return x + elbow[0] - a.elbow[0], y + elbow[1] - a.elbow[1]
    for more in (0, 0.2, 0.4, 0.6, 0.8):
        low, high = -70.0, 85.0
        if tip(high, fold + more)[1] >= height > tip(low, fold + more)[1]:
            for _ in range(40):
                middle = (low + high) / 2
                low, high = (middle, high) if tip(middle, fold + more)[1] < height else (low, middle)
            if (there := tip(high, fold + more))[0] > a.edge + 0.05 * SIDE:
                return high, high * (fold + more) if high > 0 else 0.0, there
    raise Unclear("the arm does not reach this height")


def bend(figure: np.ndarray, a: Arm, height: float, fold: float = 0.6) -> tuple[np.ndarray, Point]:
    """The same picture with the arm turned until the tip of the stylus lies at this height. The sleeve bends like cloth: what is near a joint turns only half as far.
    It still looks a little wrong there; the picture model makes one real arm of it."""
    turn_upper, turn_fore, tip = reach(a, height, fold)
    bent = turned(figure, a, turn_upper, turn_fore)
    return _round_armpit(bent, a) if turn_upper < 0 else bent, tip


def turned(figure: np.ndarray, a: Arm, turn_upper: float, turn_fore: float) -> np.ndarray:
    """The upper arm and the forearm turned by so many degrees, clockwise."""
    (sx, sy), begins, (y, x) = a.shoulder, a.edge - 0.07 * SIDE, np.mgrid[:SIDE, :SIDE]
    along = np.subtract(a.elbow, a.shoulder) / math.dist(a.elbow, a.shoulder)

    def to(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Where each point of the arm goes."""
        lower = (_far_from(x, y, a.shoulder, a.elbow) - _far_from(x, y, a.elbow, a.hand)) / (0.1 * SIDE) + 0.5  # from 1 on: the lower arm, the hand and the stylus. They never bend
        if turn_upper == 0:  # only the elbow opens: the shirt beside it stays where it is
            lower = np.minimum(lower, (x - a.edge) / (0.1 * SIDE))
        if turn_upper > 0:  # a raised arm pulls the sleeve wide at the armpit. When it hangs down it is narrow there again, else it would lie on the back like a flap
            out, below = (x - sx) * along[0] + (y - sy) * along[1], np.maximum(0, (y - sy) * along[0] - (x - sx) * along[1])
            less = 0.5 * _soft(turn_upper / 50) * (1 - _soft(out / (0.24 * SIDE))) * below
            x, y = x + less * along[1], y - less * along[0]
        from_shoulder = np.maximum(lower, ((x - sx) * along[0] + (y - sy) * along[1]) / (0.13 * SIDE) + 0.25)
        return _turn(*_turn(x, y, a.elbow, _soft(lower) * (turn_fore - turn_upper)), a.shoulder, _soft(from_shoulder) * turn_upper)

    solid = figure[..., 3] > 0
    free = (x > a.edge) & (y <= a.pit + 2) | (x > a.edge + 8) & (y <= a.pit + 0.07 * SIDE)
    joint = np.zeros_like(solid)  # the part of the shoulder that turns with the arm: from its top edge down to the armpit, without the head above it
    for column in range(int(begins) + 1, int(a.edge) + 1):
        above = np.flatnonzero(~solid[:int(sy), column])
        joint[max(int(sy - 0.16 * SIDE), int(above[-1]) + 1 if len(above) else 0):int(a.pit) + 3, column] = True
    is_arm = solid & (free | joint)
    part = np.where(is_arm[..., None], figure, 0)
    fade = _soft((x - begins) / (0.045 * SIDE))  # on the back the sleeve goes over into the shirt without an edge
    if turn_upper > 0:
        fade *= 1 - (1 - _soft((a.pit - y) / (0.1 * SIDE))) * (1 - _soft((x - a.edge) / (0.2 * SIDE)))  # its lower side too: first it is one with the back, then a fold, then an edge
    piece = cv2.remap(np.dstack([_weighted(part), fade * part[..., 3]]).astype(np.float32), *_bent(is_arm, to, begins), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    piece, fade = piece[..., :4], piece[..., 4:] / np.maximum(piece[..., 3:4], 1e-3)
    gone = is_arm & free
    if turn_upper > 0:  # now the arm is the outer line: what is left of the old shoulder would stick out beside it
        gone |= joint & np.maximum.accumulate((x > sx) & (piece[..., 3] < 128), axis=1)
    body = np.where(gone[..., None], 0, figure)
    piece = piece * np.where(body[..., 3:] > 127, fade, 1)  # only where there is a back below it
    over = piece[..., 3:] / 255
    mask = over + (1 - over) * body[..., 3:] / 255
    colour = (piece[..., :3] + (1 - over) * _weighted(body)[..., :3]) / np.maximum(mask, 1e-3)
    bent = np.dstack([np.clip(colour, 0, 255), 255 * mask]).round().astype(np.uint8)
    return bent if turn_upper < 0 else _whole(bent, a)


def _whole(figure: np.ndarray, a: Arm, most: int = 800) -> np.ndarray:
    """Where the sleeve got narrow a small hole can stay beside the armpit: the cloth around it fills it."""
    _, names, stats, _ = cv2.connectedComponentsWithStats((figure[..., 3] < 250).astype(np.uint8), connectivity=4)
    y, x = np.mgrid[:SIDE, :SIDE]
    hole = (names > 0) & (stats[names, cv2.CC_STAT_AREA] <= most) & (abs(x - a.edge) < 0.12 * SIDE) & (y > a.shoulder[1]) & (y < a.pit + 0.1 * SIDE)
    if not hole.any():
        return figure
    hole = cv2.dilate(hole.astype(np.uint8), np.ones((5, 5), np.uint8))
    return np.where(hole[..., None] > 0, np.dstack([cv2.inpaint(figure[..., :3].copy(), hole, 5, cv2.INPAINT_TELEA), np.full_like(hole, 255)]), figure)


def _round_armpit(figure: np.ndarray, a: Arm) -> np.ndarray:
    """Below an arm that went up the shirt goes on to the sleeve in a curve. The colours come from both sides."""
    solid, (y, x) = (figure[..., 3] > 127).astype(np.uint8), np.mgrid[:SIDE, :SIDE]
    from_pit, curve = np.hypot(x - a.edge, y - a.pit), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(0.16 * SIDE), int(0.16 * SIDE)))
    new = (cv2.morphologyEx(solid, cv2.MORPH_CLOSE, curve) > 0) & (from_pit < 0.14 * SIDE)
    gap = cv2.dilate((new & (solid == 0)).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    empty = (cv2.erode(solid, np.ones((5, 5), np.uint8)) == 0) & gap  # with the dark line on both sides of the gap
    mask = np.maximum(figure[..., 3], cv2.GaussianBlur(np.where(new & gap, 255, 0).astype(np.uint8), (0, 0), 0.8))
    colour = cv2.inpaint(figure[..., :3].copy(), empty.astype(np.uint8), 7, cv2.INPAINT_TELEA)
    return np.dstack([np.where((empty & (mask > 0))[..., None], colour, figure[..., :3]), mask])


def _soft(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def _turn(x: np.ndarray, y: np.ndarray, centre: Point, degrees: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    a, dx, dy = np.radians(degrees), x - centre[0], y - centre[1]
    return centre[0] + dx * np.cos(a) - dy * np.sin(a), centre[1] + dx * np.sin(a) + dy * np.cos(a)


def _weighted(figure: np.ndarray) -> np.ndarray:
    """The colour multiplied with the mask: so soft edges do not get dark or green when they are moved."""
    return np.dstack([figure[..., :3] * (figure[..., 3:] / 255.0), figure[..., 3:]]).astype(np.float32)


def _bent(part: np.ndarray, to, begins: float, step: int = 6) -> tuple[np.ndarray, np.ndarray]:
    """For each pixel of the new picture: from where it comes. The old one is cut into small triangles, and those nearer to the hand lie above the others."""
    from_x, from_y = np.full((SIDE, SIDE), -1, np.float32), np.full((SIDE, SIDE), -1, np.float32)
    gy, gx = np.mgrid[0:SIDE + step:step, 0:SIDE + step:step].astype(np.float32)
    nx, ny = to(gx, gy)
    wide = cv2.dilate(part.astype(np.uint8), np.ones((2 * step + 1, 2 * step + 1), np.uint8))
    rows, columns = np.nonzero(wide[np.minimum(gy[:-1, :-1].astype(int) + step // 2, SIDE - 1), np.minimum(gx[:-1, :-1].astype(int) + step // 2, SIDE - 1)])
    for r, c in sorted(zip(rows.tolist(), columns.tolist()), key=lambda rc: (rc[1], -rc[0])):
        if gx[r, c] < begins - step:
            continue
        for corners in (((r, c), (r, c + 1), (r + 1, c)), ((r + 1, c + 1), (r + 1, c), (r, c + 1))):
            new = np.float32([(nx[q], ny[q]) for q in corners])
            old = np.float32([(gx[q], gy[q]) for q in corners])
            x0, y0 = np.maximum(np.floor(new.min(axis=0)).astype(int), 0)
            x1, y1 = np.minimum(np.ceil(new.max(axis=0)).astype(int) + 1, SIDE)
            if x0 >= x1 or y0 >= y1:
                continue
            (ax, ay), (bx, by), (cx, cy) = new
            area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(area) < 1e-3:
                continue
            py, px = np.mgrid[y0:y1, x0:x1]
            v = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / area
            w = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / area
            inside = (v >= -1e-3) & (w >= -1e-3) & (v + w <= 1 + 1e-3)
            sx, sy = old[0, 0] + v * (old[1, 0] - old[0, 0]) + w * (old[2, 0] - old[0, 0]), old[0, 1] + v * (old[1, 1] - old[0, 1]) + w * (old[2, 1] - old[0, 1])
            inside &= part[np.clip(sy.round().astype(int), 0, SIDE - 1), np.clip(sx.round().astype(int), 0, SIDE - 1)]  # an empty corner of a triangle covers nothing
            from_x[y0:y1, x0:x1][inside], from_y[y0:y1, x0:x1][inside] = sx[inside], sy[inside]
    return from_x, from_y


def _far_from(x: np.ndarray, y: np.ndarray, a: Point, b: Point) -> np.ndarray:
    """The distance of each pixel from the line between two points."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    along = np.clip(((x - a[0]) * dx + (y - a[1]) * dy) / max(dx * dx + dy * dy, 1), 0, 1)
    return np.hypot(x - a[0] - along * dx, y - a[1] - along * dy)


def low_shoulder(figure: np.ndarray, a: Arm, height: float, fold: float = 0.6) -> np.ndarray:
    """The shoulder of an arm that hangs down. In the photo of the writing the arm is raised: its sleeve is round and wide at the top, with a seam around it. Turned down, that stays
    there as a lump. Here the outer line falls evenly from the collar into the sleeve, and inside it the seam and the folds are wiped away, so that the picture model has to
    paint this shoulder new. `a`: the arm before it was turned, `height` and `fold` as in bend()."""
    high, width = figure.shape[:2]
    solid = figure[..., 3] > 127
    top = np.where(solid.any(0), solid.argmax(0), 0)
    lump = np.arange(int(a.edge - 0.07 * SIDE), int(a.edge + 0.04 * SIDE))
    peak = int(lump[np.argmin(top[lump])])
    columns = np.arange(int(peak - 0.16 * SIDE), peak)
    cx = int(columns[np.argmax(top[columns])])  # the lowest point between the head and the shoulder: the end of the collar
    cy = int(top[cx])
    elbow = _turned(a.elbow, a.shoulder, reach(a, height, fold)[0])
    if elbow[0] - a.shoulder[0] < 0.6 * (elbow[1] - a.shoulder[1]):  # it hangs: down to the outer side of the upper arm
        jy = cy + int(0.24 * SIDE)
        run = next(((left, right) for left, right in _runs(solid[jy]) if left <= cx <= right), None)
        if run is None:
            raise Unclear("the shoulder is not clear")
        jx, before = float(run[1]), (float(run[1]), jy - 0.7 * (jy - cy))
    else:  # the arm goes on to the right: down to its upper side
        jx = float(cx + 0.22 * SIDE)
        jy = int(top[int(jx)])
        slope = (float(top[int(jx) + 20]) - jy) / 20
        before = jx - 0.4 * (jx - cx), jy - 0.4 * (jx - cx) * slope
    t = np.linspace(0, 1, 60)[:, None]
    line = (1 - t) ** 3 * (cx, cy) + 3 * (1 - t) ** 2 * t * (cx + 0.5 * (jx - cx), cy + 0.27 * (jx - cx)) + 3 * (1 - t) * t ** 2 * np.array(before) + t ** 3 * (jx, jy)
    outside = np.zeros((high, width), np.uint8)  # all between the line and the upper right corner
    cv2.fillPoly(outside, [np.vstack([[(cx, cy - 0.12 * SIDE)], line, [(jx + 0.02 * SIDE, jy - 0.08 * SIDE)], [(jx + 0.02 * SIDE, cy - 0.12 * SIDE)]]).round().astype(np.int32)], 1)
    inner = cv2.distanceTransform((outside == 0).astype(np.uint8), cv2.DIST_L2, 5)
    near = np.zeros((high, width), np.uint8)
    cv2.polylines(near, [line[:36].round().astype(np.int32)], False, 1, int(0.22 * SIDE))
    near = (near > 0) & (outside == 0) & solid
    near[:, :cx - int(0.02 * SIDE)] = False
    near[:, int(jx + 0.03 * SIDE):] = False  # never the lower arm and the hand
    wiped = cv2.GaussianBlur(near.astype(np.float32), (0, 0), 0.012 * SIDE)[..., None]
    weight = cv2.GaussianBlur((solid & (outside == 0)).astype(np.float32), (0, 0), 0.06 * SIDE)[..., None]
    even = cv2.GaussianBlur(figure[..., :3] * (solid & (outside == 0))[..., None].astype(np.float32), (0, 0), 0.06 * SIDE) / np.maximum(weight, 1e-3)
    colour = wiped * even + (1 - wiped) * figure[..., :3]
    mask = np.where(outside > 0, 0, np.minimum(figure[..., 3], np.clip(inner * 128, 0, 255)))
    return np.dstack([np.clip(colour, 0, 255), mask]).round().astype(np.uint8)


FALLS = 0.62  # so many degrees the line of the shoulder turns for each degree of the upper arm. Measured in a clip in which the video model lowered the arm by itself
SLOPE = 22  # degrees: steeper it does not get beside an arm that hangs
SINKS = 0.0235  # of the picture's side: so much lower the end of the collar lies as soon as the arm has come down by 33 degrees


def _top(solid: np.ndarray, x: int, y: int) -> int:
    """The outline above this point of the body, in its column: what lies above a gap, like the chin, does not count."""
    above = np.flatnonzero(~solid[:y, x])
    return int(above[-1]) + 1 if len(above) else 0


def shoulder_line(raised: np.ndarray, a: Arm, height: float, fold: float = 0.6) -> tuple[int, float, float] | None:
    """Where the outline of the shoulder lies when the arm has come down: the end of the collar (x, y) and how steep it falls from there. Nobody's shoulder comes up again while the
    arm goes down. `raised`: the pose with the raised arm, `height` and `fold` as in bend()."""
    if (turn := reach(a, height, fold)[0]) <= 0:
        return None
    solid = raised[..., 3] > 127
    lump = range(int(a.edge - 0.07 * SIDE), int(a.edge + 0.04 * SIDE))
    peak = min(lump, key=lambda x: _top(solid, x, int(a.shoulder[1])))
    top = {x: int(solid[:, x].argmax()) for x in range(int(peak - 0.16 * SIDE), peak)}
    x = max(top, key=top.get)
    at = min(x + round(0.04 * SIDE), peak)
    before = math.degrees(math.atan2(_top(solid, at, int(a.shoulder[1])) - top[x], max(1, at - x)))
    return x, top[x] + SINKS * SIDE * float(_soft(np.float64(turn / 33))), math.tan(math.radians(min(before + FALLS * turn, SLOPE)))


def lowered(figure: np.ndarray, line: tuple[int, float, float]) -> np.ndarray:
    """The shoulder moved down to this line where it lies above it. The cloth below is pressed together a little, down to nothing at the middle of the back; the neck, the head
    and the hand stay where they are."""
    solid, (x0, y0, slope) = figure[..., 3] > 127, line
    high, wide = solid.shape
    inside = min(high - 1, int(y0 + 0.07 * SIDE))
    columns = np.arange(x0 - int(0.1 * SIDE), min(wide, x0 + int(0.25 * SIDE)))
    top = np.array([_top(solid, x, inside + int(max(0, x - x0) * max(slope, 0))) for x in columns])
    free = top > y0 - 0.1 * SIDE  # there is air between the chin and the shoulder
    if not free[columns >= x0][0]:
        raise Unclear("the shoulder is not clear")
    left = next((x for x, ok in zip(columns[::-1], free[::-1]) if x < x0 and not ok), columns[0]) + 1  # here the neck begins
    less = np.maximum(0, y0 + slope * (columns - x0) - top)
    less[columns < x0] = less[columns >= x0][:5].mean()
    less = cv2.GaussianBlur(less.astype(np.float32)[None], (0, 0), 0.012 * SIDE)[0]  # no corner where the line meets the sleeve
    less = np.where(free, less * _soft((columns - left) / max(1, x0 - left)), 0)
    y = np.repeat(np.arange(high, dtype=np.float32)[:, None], wide, axis=1)
    for x, up, down in zip(columns, top, less):
        above = np.flatnonzero(solid[:up, x])
        roof = min(int(above[-1]) + 3 if len(above) else 0, up - 3)  # the chin above the gap stays
        if down > 0.05 and up > 3:
            y[:, x] = np.interp(y[:, x], [0, roof, up - 2 + down, up + 0.24 * SIDE, high], [0, roof, up - 2, up + 0.24 * SIDE, high]) if roof > 0 else \
                np.interp(y[:, x], [0, up - 2 + down, up + 0.24 * SIDE, high], [0, up - 2, up + 0.24 * SIDE, high])
    x = np.repeat(np.arange(wide, dtype=np.float32)[None], high, axis=0)
    moved = cv2.remap(_weighted(figure).astype(np.float32), x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    mask = np.clip(moved[..., 3:], 0, 255)
    made = np.dstack([np.clip(moved[..., :3] * 255 / np.maximum(mask, 1), 0, 255), mask]).round().astype(np.uint8)
    return np.where((y == np.arange(high)[:, None])[..., None], figure, made)
