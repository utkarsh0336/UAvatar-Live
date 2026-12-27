"""The cut-out of his speaking films: the arithmetic of steps/finish.py (_cut, calm, both), only where there is a question. A film has 300 pictures and more, and four fifths of each are
him or the wall without any doubt. `band` finds the rest, a strip around his edge; there the numbers are the same as in finish.py, but for the wall behind him, which is
measured in a picture of a quarter of the size. tests/test_speaking_lesson.py compares the two."""
from __future__ import annotations

import numpy as np

from ..video import cv2
from . import finish

OUTSIDE, INSIDE = 16, 28  # pixels on both sides of his edge. Farther out nothing is his, farther in nothing is transparent and no green light of the wall is left
WALL_SEEN = 0.25  # of the green of the wall: a pixel of him that has so much more green than red and blue is looked at too
SMALL = 4
ROW = 4096  # cv2.remap wants places in rows


def more(rgb: np.ndarray) -> np.ndarray:
    """So much greener than anything on a person."""
    r, g, b = cv2.split(rgb)
    return cv2.subtract(g, cv2.max(r, b), dtype=cv2.CV_32F)


def band(person: np.ndarray, more: np.ndarray, strong: float) -> np.ndarray:
    """Where it is not clear without arithmetic whether a pixel is his."""
    surely = ((person > 0.9) & (more < WALL_SEEN * strong)).astype(np.uint8)
    maybe = (person > 0.1).astype(np.uint8)
    deep = cv2.distanceTransform(cv2.copyMakeBorder(surely, 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1]
    return (deep < INSIDE) & (cv2.distanceTransform(1 - maybe, cv2.DIST_L2, 5) < OUTSIDE)


def _pick(picture: np.ndarray, there: np.ndarray) -> np.ndarray:
    """The pixels with these numbers."""
    return np.take(picture.reshape(-1, *picture.shape[2:]), there, axis=0)


def _most(colour: np.ndarray) -> np.ndarray:
    return np.maximum(np.maximum(colour[:, 0], colour[:, 1]), colour[:, 2])


def _dot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.einsum("ij,ij->i", a, b)


def _wall(rgb: np.ndarray, clear: np.ndarray, whole: np.ndarray, there: np.ndarray) -> np.ndarray:
    """The wall at these places, also behind him: it is not the same everywhere."""
    small = cv2.GaussianBlur(_small(rgb, clear, SMALL), (0, 0), 12 / SMALL)
    much = small[..., 3:] / 255
    k = np.clip(much * 20, 0, 1)
    return _at((small[..., :3] / np.maximum(much, 1e-6) * k + whole * (1 - k)).astype(np.float32), _places(there, rgb.shape, small.shape))


def _small(rgb: np.ndarray, core: np.ndarray, by: int) -> np.ndarray:
    """The colours of `core` in a picture that is so many times smaller, and as the fourth one how much of it there is, 0 to 255."""
    of = cv2.copyTo(cv2.merge([*cv2.split(rgb), np.full(core.shape, 255, np.uint8)]), core.astype(np.uint8)).astype(np.float32)
    return of if by == 1 else cv2.resize(of, (max(1, core.shape[1] // by), max(1, core.shape[0] // by)), interpolation=cv2.INTER_AREA)


def _places(there: np.ndarray, large: tuple[int, ...], small: tuple[int, ...]) -> np.ndarray:
    """Where the pixels with these numbers lie in the smaller picture."""
    y, x = np.divmod(there, large[1])
    return np.column_stack([(x + 0.5) * (small[1] / large[1]) - 0.5, (y + 0.5) * (small[0] / large[0]) - 0.5]).astype(np.float32)


def _at(picture: np.ndarray, places: np.ndarray) -> np.ndarray:
    """The picture at these places, between its pixels."""
    many = len(places)
    rows = np.zeros((-(-many // ROW) * ROW, 2), np.float32)
    rows[:many] = places
    got = cv2.remap(picture, rows.reshape(-1, ROW, 2), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return got.reshape(-1, *picture.shape[2:])[:many]


def _near(rgb: np.ndarray, core: np.ndarray, far: float, there: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """finish.near, at these places. What is as soft as three pixels is measured in a picture of half the size."""
    if far < 2:
        soft = _pick(cv2.GaussianBlur(_small(rgb, core, 1), (0, 0), far), there)
    else:
        small = cv2.GaussianBlur(_small(rgb, core, 2), (0, 0), (far**2 - 0.5) ** 0.5 / 2)
        soft = _at(small, _places(there, rgb.shape, small.shape))
    much = soft[:, 3] / 255
    return soft[:, :3] / np.maximum(much, 1e-6)[:, None], much


def _his(mask: np.ndarray, person: np.ndarray) -> np.ndarray:
    """finish._his, without the measure of what the model painted into the wall."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((mask > 0.2).astype(np.uint8))
    if count < 2:
        return np.zeros(mask.shape, bool)
    sure = np.zeros(count) if count > 2 else np.array([-1.0, 1.0])
    for n in range(1, count if count > 2 else 0):
        left, top, wide, high = stats[n, :4]
        box = np.s_[top:top + high, left:left + wide]
        sure[n] = np.count_nonzero((names[box] == n) & (person[box] > 0.5))
    sure[0] = -1
    largest = int(np.argmax(sure))
    his = (names == largest).astype(np.uint8)
    if count > 2:
        beside = np.unique(names[(cv2.dilate(his, finish._round(max(3, len(mask) // 128))) > 0) & (mask > 0.2)])
        below = np.flatnonzero((stats[:, cv2.CC_STAT_TOP] + stats[:, cv2.CC_STAT_HEIGHT] == len(mask)) & (sure > 0.5 * stats[:, cv2.CC_STAT_AREA]))
        belongs = np.zeros(count, np.uint8)
        belongs[[i for i in {*beside.tolist(), *below.tolist()} if i]] = 1
        his = belongs[names]
    return cv2.dilate(his, finish._round(2)) > 0


def layer(rgb: np.ndarray, person: np.ndarray) -> np.ndarray:
    """One picture, cut out: his colours and the mask, 0 to 255. `rgb`: 0 to 255; `person`: where he is, 0 to 255."""
    person = person.astype(np.float32) / 255
    greener = more(rgb)
    away = cv2.dilate((person > 0.1).astype(np.uint8), finish._round(6)) == 0
    strong = float(np.median(greener[::2, ::2][away[::2, ::2]])) if np.count_nonzero(away) > 2000 else float(np.percentile(greener, 90))
    clear = (greener > 0.75 * strong) & (cv2.erode((person < 0.5).astype(np.uint8), finish._round(1)) > 0)
    solid = (person > 0.5).astype(np.float32)  # what is clear
    there = np.flatnonzero(band(person, greener, strong))
    if not len(there):
        return cv2.merge([*cv2.split(rgb), (255 * solid).astype(np.uint8)])
    few = clear[::SMALL, ::SMALL]
    whole = np.median(rgb[::SMALL, ::SMALL][few], axis=0).astype(np.float32) if few.any() else finish.WALL
    behind, here, his = _wall(rgb, clear, whole, there), _pick(rgb, there).astype(np.float32), _pick(person, there)

    is_wall = np.clip(_pick(greener, there) / np.maximum(behind[:, 1] - np.maximum(behind[:, 0], behind[:, 2]), 1), 0, 1)
    by_green = 1 - is_wall
    share, apart, inside, much = by_green, np.full(by_green.shape, 1e3, np.float32), here, np.zeros_like(by_green)
    for sure, green, thin, far in ((0.9, 0.8, 4, 3), (0.3, 0.96, 1, 1.5)):  # why it is asked twice stands in finish._cut
        core = (person > sure).astype(np.uint8)
        core.reshape(-1)[there] = (his > sure) & (by_green > green)
        colour, close = _near(rgb, cv2.erode(core, finish._round(thin)), far, there)
        way = colour - behind
        part = np.clip(_dot(here - behind, way) / np.maximum(_dot(way, way), 1), 0, 1)
        wrong = _most(np.abs(here - (behind + part[:, None] * way))) + np.float32(1e3) * (close < 0.004)
        better = wrong < apart - (4 if far < 3 else 0)
        share, apart, much = (np.where(better, new, old) for new, old in ((part, share), (wrong, apart), (close, much)))
        inside = np.where(better[:, None], colour, inside)
    trust = np.exp(-(apart / 22) ** 2)
    mask = np.clip((trust * share + (1 - trust) * by_green - 0.06) / 0.88, 0, 1)
    deep = _pick(cv2.GaussianBlur((cv2.erode((person > 0.8).astype(np.uint8), finish._round(3)) > 0).astype(np.float32), (0, 0), 1.5), there)
    seen = np.clip((is_wall - 0.45) / 0.25, 0, 1) * np.clip((here[:, 1] / np.maximum(behind[:, 1], 1) - 0.45) / 0.2, 0, 1)
    solid.reshape(-1)[there] = np.maximum(mask, deep * (1 - seen))

    solid *= _his(solid, person)
    mask = _pick(solid, there)
    own = np.clip((here - (1 - mask[:, None]) * behind) / np.maximum(mask[:, None], 0.1), 0, 255)
    colour = _without_green(own, solid, mask, inside, np.minimum(much, np.exp(-(apart / 40) ** 2)), there)
    middle = (colour[:, 0] + colour[:, 2]) / 2  # where something crosses a small gap, a few pixels are half wall and half his: what is still as green as the wall goes
    wall = np.clip((colour[:, 1] - middle - GREENER) / (finish.WALL[1] - (finish.WALL[0] + finish.WALL[2]) / 2 - GREENER), 0, 1)
    colour[:, 1] = np.minimum(colour[:, 1], middle + GREENER)
    out = cv2.merge([*cv2.split(rgb), (255 * solid).astype(np.uint8)])
    out.reshape(-1, 4)[there] = (np.column_stack([colour, 255 * mask * (1 - wall)]) + 0.5).astype(np.uint8)
    return out


GREENER = 25.0  # of 255: so much greener than the middle of red and blue nothing on him is, in no light


def _without_green(own: np.ndarray, solid: np.ndarray, mask: np.ndarray, inside: np.ndarray, much: np.ndarray, there: np.ndarray) -> np.ndarray:
    """finish._without_green, at these places."""
    deep = _pick(cv2.distanceTransform(cv2.copyMakeBorder((solid > 0.9).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1].copy(), there)
    third = np.full(3, 1 / 3, np.float32)
    light, near = own @ third, np.maximum(inside @ third, 1)
    alike = np.exp(-((light - near) / 60) ** 2) * (much > 0.004) * np.clip(1 - (deep - 1) / 5, 0, 1)
    colour = own + (inside * np.clip(light / near, 0.6, 1.08)[:, None] - own) * alike[:, None]
    soft = ((1 - mask) * (much > 1e-3))[:, None]
    colour = (colour * (1 - soft) + inside * soft).astype(np.float32)
    colour[:, 1] -= np.maximum(colour[:, 1] - np.maximum(colour[:, 0], colour[:, 2]), 0) * np.clip(1 - (deep - 6) / 10, 0, 1)
    return np.clip(colour, 0, 255)


def calm(layers: list[np.ndarray], frames: list[np.ndarray]) -> list[np.ndarray]:
    """finish.calm: the edge does not flicker. The way from each picture to the next is measured once and used in both directions, and the mask is mixed only where it is not all or
    nothing. Against finish.calm the soft edge is 0.3 of 255 apart on average, one pixel in a hundred 6 of 255."""
    soft = finish._each(lambda f: cv2.GaussianBlur(f, (3, 3), 0), frames)
    grey = finish._each(lambda f: cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), frames)

    def flow(i: int) -> np.ndarray:
        way = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
        way.setFinestScale(1)
        return way.calc(grey[i], grey[i + 1], None)
    ways = finish._each(flow, range(len(frames) - 1))

    def one(i: int) -> np.ndarray:
        his = layers[i][..., 3]
        round_ = np.ones((3, 3), np.uint8)
        open_ = np.max([cv2.morphologyEx(layers[n][..., 3], cv2.MORPH_GRADIENT, round_) for n in (i - 1, i, i + 1)], axis=0) > 0
        y, x = np.nonzero(cv2.dilate(open_.astype(np.uint8), finish._round(MOVES)))
        if not len(y):
            return layers[i]
        here, now = np.column_stack([x, y]).astype(np.float32), soft[i][y, x].astype(np.float32)
        total, sum_ = np.ones(len(y), np.float32), his[y, x].astype(np.float32)
        for other, way in ((i - 1, -ways[i - 1][y, x]), (i + 1, ways[i][y, x])):
            places = here + way
            weight = 0.8 * np.exp(-(np.abs(_at(soft[other], places).astype(np.float32) - now).max(-1) / 14) ** 2)
            total += weight
            sum_ += weight * _at(layers[other][..., 3].astype(np.float32), places)
        out = layers[i].copy()
        out[y, x, 3] = (sum_ / total).round().astype(np.uint8)
        return out

    return [*layers[:1], *finish._each(one, range(1, len(layers) - 1)), *layers[1:][-1:]]


MOVES = 6  # pixels: so far from the edge of one picture the edge of the next one is looked for


def both(one: np.ndarray) -> np.ndarray:
    """finish.both: the colours above, the mask below, green around him but for the few pixels right at the edge."""
    mask = one[..., 3]
    solid = (mask > 200).astype(np.uint8)
    there = np.flatnonzero((mask < 26) & (cv2.dilate((mask > 8).astype(np.uint8), finish._round(3)) > 0))
    out = cv2.cvtColor(one, cv2.COLOR_RGBA2RGB)
    none = (mask < 9).astype(np.uint8)
    out = cv2.copyTo(np.full_like(out, np.uint8(finish.WALL)), none, out)
    if len(there):
        beside, much = _near(cv2.cvtColor(one, cv2.COLOR_RGBA2RGB), solid, 1.8, there)
        use = much > 1e-3
        out.reshape(-1, 3)[there[use]] = (beside[use] + 0.5).astype(np.uint8)
    return np.vstack([out, cv2.merge([mask * (1 - none)] * 3)])
