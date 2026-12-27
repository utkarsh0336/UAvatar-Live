"""Step 4, the second half: from the raw pictures of the video model to a finished clip. PLAN.md, section 8.

    a) colours   the video model shifts light and colour: both ends get exactly the pose pictures, and in between it goes over smoothly
    b) cut-out   BiRefNet says where the person is, the green wall says how much of each pixel at the edge
    c) time      from 16 to 25 pictures a second, colour and mask in the same way: what moves fast with RIFE, what is calm with a dense flow
    d) stylus    its tip in every picture, for the movements at the board, with SAM 2.1
    e) head      its place, size and angle, wherever the face can be seen: the live face needs it
    f) files     clip.mp4 (H.264, the colours above, the mask below), clip.webp (a small preview) and clip.json (the tracks)

clip.json: {"rate": 25, "tip": [[x, y] or null, ...], "head": [{"x", "y", "size", "angle"} or null, ...], "skip": [...]}, one entry for each picture. Lengths are shares of
the side of the picture. The head: the middle between forehead and chin, the distance between them with a closed mouth, and how far it leans, in degrees; clockwise is positive.
Skip: where the lesson has less time than the clip is long, the player leaves out n pictures after the picture number skip[n]. There it is seen the least.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from ..checks import clips, limit, photos, result, seeing
from ..checks.clips import GREEN
from ..checks.joins import as_seen
from ..contract import Check, Job
from ..lists import load
from ..names import TRACK
from ..tools import HAND
from ..video import cv2, read_clip, write_clip
from . import held, light

RATE = 25
FADE = 6  # so many pictures the player needs to go over from one place of a clip to a later one (frontend/src/teacher/player/scene.ts)
WITH_TIP = ("write", "stylus", "back", "point")  # the groups of movements.json in which the tip has to lie on a stroke or a line
WALL = np.float32(GREEN)
type Point = tuple[float, float]


def finish(frames: np.ndarray, job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """`frames`: n x h x w x 3, RGB, 16 a second, in front of the green wall. `given`: the folder with the job's inputs first, last and front."""
    side, rate = frames.shape[1], float(job.settings.get("frames_per_second", 16))
    first, last = (pose(given / job.inputs[name], side) for name in ("first", "last"))
    with tempfile.TemporaryDirectory(prefix="finish-") as folder:
        ask = Ask(Path(folder))
        person = ask("masks", pictures=frames)
        if job.settings.get("there_and_back"):
            frames, person = no_flash(frames, person)
        even = colours(frames, first, last, person)
        layers, dirt = cut_out(even, person)
        movement = next((m for m in load("movements")["movements"] if m["id"] == job.item), {})
        group = movement.get("group", "")
        if group in WITH_TIP:
            layers = without_scribbles(layers)
        layers = no_net(same_skin(no_green_light(calm(layers, even), first, last)), first, last)
        layers = even_turn(even_light(layers, first, last), first, last)
        in_two = job.settings.get("half_way") or "turn" in job.inputs
        if in_two:
            layers = no_step(layers, len(layers) // 2)
        beside = max(clips.apart(on_wall(a[None])[0], on_wall(b[None])[0]) for a, b in ((layers[0], first), (layers[-1], last)))
        layers, held_check, drawn = joined(layers, first, last), None, []
        if in_two:
            layers, held_check, drawn = with_stylus(layers, bool(movement.get("backwards")))
        layers = inside(layers)
        times = softly(len(frames), round(len(frames) / rate * RATE))
        if in_two:
            times = without_a_stop(times, layers)
        elif "low" in job.inputs:  # there and back: through that picture twice
            times = without_a_stop(times, layers, 1 / 4, 3 / 4)
        times = only_real(times, too_far(layers))
        more = straight(between(layers, times, ask))
        more[0], more[-1] = first, last  # nothing was in between here
        tip = follow(layers, times, group, ask) if group in WITH_TIP else [None] * len(more)
    track = {"rate": RATE, "tip": tip, "head": heads(more), "skip": skips(more)} | ({"stylus_drawn": drawn} if drawn else {})  # in these pictures of the video model it is not the model's own
    write_clip(out / "clip.mp4", (both(p) for p in more), (side, 2 * side), RATE, quality=16)
    (out / TRACK).write_text(json.dumps(track), "utf-8")
    preview(more).save(out / "clip.webp", quality=85)
    front, turned = ([f for name in names if job.inputs.get(name) and (f := photos.face_print(photos.open_photo(given / job.inputs[name]))) is not None]
                     for names in (("front", "front_body"), ("turned_head", "turned_body")))
    found = checks(out / "clip.mp4", first, last, clips.between(front), beside, dirt, tip, group, turned)
    if group == "stylus":
        found.append(shoulder(more))
    if held_check:
        found.append(held_check)
    found += [face_light(more, track["head"]), clothes_light(more)]
    return {"clip": "clip.mp4", "preview": "clip.webp", "track": TRACK}, found


def _each(work: Callable, *what: Iterable) -> list:
    """The same for every picture, several at a time: half of the processors, the pages and the service go on beside it. TRAINER_AT_ONCE: so many, where a card films beside it."""
    with ThreadPoolExecutor(int(os.environ.get("TRAINER_AT_ONCE", 0)) or max(1, (os.cpu_count() or 2) // 2)) as pool:
        return list(pool.map(work, *what))


class Ask:
    """Asks the small program (finish_program.py). The pictures lie in a folder, only their names travel."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.number = folder, 0

    def __call__(self, do: str, **what) -> np.ndarray:
        self.number += 1
        for name, value in what.items():
            if isinstance(value, np.ndarray):
                file = self.folder / f"{self.number}-{name}.npy"
                np.save(file, value)
                what[name] = str(file)
        to = self.folder / f"{self.number}-answer.npy"
        HAND.ask("finish", {"do": do, "to": str(to)} | what)
        return np.load(to)


# --- layers: red, green, blue and mask, 0 to 255. The colour is the person's own, without the wall, also in half transparent pixels ---
def pose(file: Path, side: int) -> np.ndarray:
    """A pose picture in the size of the clip."""
    with Image.open(file) as p:
        layer = np.asarray(p.convert("RGBA"))
    if layer.shape[0] != side:
        small = cv2.resize(weighted(layer).astype(np.float32), (side, side), interpolation=cv2.INTER_AREA)
        layer = straight(np.clip(small, 0, 255).round().astype(np.uint8)[None])[0]
    return layer


def weighted(layers: np.ndarray) -> np.ndarray:
    """The colour multiplied with the mask: only so it can be moved and mixed."""
    mask = layers[..., 3:].astype(np.uint16)
    return np.concatenate([((layers[..., :3] * mask + 127) // 255).astype(np.uint8), layers[..., 3:]], axis=-1)


def straight(layers: np.ndarray) -> np.ndarray:
    """The way back. What is nearly transparent gets the colour of the person beside it."""
    def one(p: np.ndarray) -> np.ndarray:
        mask = p[..., 3:].astype(np.float32)
        colour = np.clip(p[..., :3] * np.float32(255) / np.maximum(mask, 1), 0, 255)
        beside, much = near(colour, (mask[..., 0] > 230).astype(np.float32), 2.5)
        own = np.clip((mask - 25) / 80, 0, 1)
        return np.dstack([np.where((much > 1e-4)[..., None], colour * own + beside * (1 - own), colour), mask]).round().astype(np.uint8)
    return np.stack(_each(one, layers) if len(layers) > 1 else [one(layers[0])])


def on_wall(layers: np.ndarray) -> np.ndarray:
    """In front of the green wall, as the checks and RIFE see it."""
    def one(p: np.ndarray) -> np.ndarray:
        mask = p[..., 3:].astype(np.float32) / 255
        return (p[..., :3] * mask + WALL * (1 - mask)).round().astype(np.uint8)
    return np.stack(_each(one, layers) if len(layers) > 1 else [one(layers[0])])


def near(colour: np.ndarray, core: np.ndarray, far: float) -> tuple[np.ndarray, np.ndarray]:
    """For every pixel the colour of `core` close to it, and how much of it there is."""
    much = cv2.GaussianBlur(core, (0, 0), far)
    return cv2.GaussianBlur(colour * core[..., None], (0, 0), far) / np.maximum(much, 1e-6)[..., None], much


def skips(more: np.ndarray) -> list[int]:
    """For each number of pictures that are left out: the picture after which this is seen the least. The pictures around both ends count too, so he goes on in the same direction."""
    small, n, beside = np.stack(_each(lambda p: as_seen(p[..., :3], p[..., 3]), more)), len(more), FADE // 2
    out = [n - 1]
    for r in range(1, n):
        apart = np.abs(small[:n - 1 - r] - small[1 + r:]).mean((1, 2, 3)) if r < n - 1 else np.zeros(1)
        around = np.convolve(np.pad(apart, beside, mode="edge"), np.ones(2 * beside + 1), "valid")
        edge = min(beside, (len(around) - 1) // 2)  # the first and the last pictures stay as they are: they are the poses
        out.append(edge + int(np.argmin(around[edge:len(around) - edge])))
    return out


def _round(size: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * size + 1, 2 * size + 1))


# --- a) colours ---
def colours(frames: np.ndarray, first: np.ndarray, last: np.ndarray, person: np.ndarray) -> np.ndarray:
    """One mixture of red, green and blue for the first picture and one for the last, so that the person there has the colours of the pose. In between one goes over
    into the other. The wall shows what the light did in the meantime: it should always be the same."""
    ways = [_mixture(frames[i], p, person[i]) for i, p in ((0, first), (-1, last))]
    n = len(frames)
    wall = np.array([_wall_light(f, m) for f, m in zip(frames, person)])
    wanted = np.linspace(wall[0], wall[-1], n)
    light = np.clip(wanted / np.maximum(wall, 1), 0.85, 1.18)
    light = cv2.GaussianBlur(np.pad(light, 6, mode="edge").astype(np.float32)[None], (0, 0), 1.5)[0, 6:-6]
    def one(i: int) -> np.ndarray:
        t = i / max(1, n - 1)
        way = (1 - t) * ways[0] + t * ways[1]
        return np.clip((frames[i].astype(np.float32) * light[i]) @ way[:3] + way[3], 0, 255).round().astype(np.uint8)
    return np.stack(_each(one, range(n)))


def _wall_light(frame: np.ndarray, person: np.ndarray) -> float:
    wall = person < 5
    return float(np.median(frame[wall][:, 1])) if wall.sum() > 500 else 177.0


def _mixture(frame: np.ndarray, pose: np.ndarray, person: np.ndarray) -> np.ndarray:
    """4 x 3 numbers: how the new red, green and blue come from the old ones, and what is added."""
    same = np.concatenate([np.eye(3), np.zeros((1, 3))]).astype(np.float32)
    core = cv2.erode(((pose[..., 3] > 250) & (person > 250)).astype(np.uint8), _round(4)) > 0
    if core.sum() < 1000:
        return same
    soft = [cv2.GaussianBlur(p[..., :3].astype(np.float32), (0, 0), 2)[core] for p in (frame, pose)]
    now, want = np.column_stack([soft[0] / 255, np.ones(len(soft[0]))]), soft[1] / 255
    use, way = np.ones(len(now), bool), same.astype(np.float64)
    for _ in range(4):
        a, b = now[use], want[use]
        hold = 0.002 * len(a) * np.eye(4)  # it stays close to "no change" where the picture does not say more
        way = np.linalg.solve(a.T @ a + hold, a.T @ b + hold @ same)
        apart = np.abs(now @ way - want).max(axis=1)
        use = apart < max(0.02, 2.5 * float(np.median(apart)))  # not where the pose and the picture show something different
    way[3] *= 255
    return way.astype(np.float32)


# --- b) cut-out ---
def cut_out(frames: np.ndarray, person: np.ndarray) -> tuple[np.ndarray, float]:
    """The layers, and how much of the wall was not clean in the worst picture: 0 to 1."""
    done = _each(lambda f, p: _cut(f.astype(np.float32), p.astype(np.float32) / 255), frames, person)
    return np.stack([layer for layer, _ in done]), max(around for _, around in done)


def without_scribbles(layers: np.ndarray, most: float = 0.0008) -> np.ndarray:
    """Where he writes, the video model sometimes paints small dark signs beside the tip. The writing of the lesson comes from the board, so what lies loose beside him goes,
    if it is small and dark: the end of the white stylus may be loose from the hand too. `most` is a share of the picture."""
    def one(p: np.ndarray) -> np.ndarray:
        _, piece, of, _ = cv2.connectedComponentsWithStats((p[..., 3] > 60).astype(np.uint8), connectivity=8)
        size = of[:, cv2.CC_STAT_AREA]
        loose = [i for i in range(1, len(of)) if size[i] < most * piece.size and i != 1 + int(np.argmax(size[1:])) and p[piece == i][:, :3].mean() < 130]
        if not loose:
            return p
        around = cv2.dilate(np.isin(piece, loose).astype(np.uint8), _round(2)) > 0
        large = cv2.dilate(((piece > 0) & ~np.isin(piece, loose)).astype(np.uint8), _round(1)) > 0  # his own soft edge stays
        p = p.copy()
        p[around & ~large, 3] = 0
        return p
    return np.stack(_each(one, layers))


def _cut(rgb: np.ndarray, person: np.ndarray) -> tuple[np.ndarray, float]:
    """`person`: what BiRefNet sees. It knows hair from wall, but its edge is not exact, and a stylus is too thin for it. Both are exact in the colour of the wall."""
    more = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])  # so much greener than anything on a person
    away = cv2.dilate((person > 0.1).astype(np.uint8), _round(6)) == 0
    strong = float(np.median(more[away])) if away.sum() > 500 else float(np.percentile(more, 90))
    clear = (more > 0.75 * strong) & (cv2.erode((person < 0.5).astype(np.uint8), _round(1)) > 0)
    behind, there = near(rgb, clear.astype(np.float32), 12)  # the wall at each place, also behind the person: it is not the same everywhere
    whole = np.median(rgb[clear], axis=0) if clear.any() else WALL
    k = np.clip(there * 20, 0, 1)[..., None]
    behind = behind * k + whole * (1 - k)

    is_wall = np.clip(more / np.maximum(behind[..., 1] - np.maximum(behind[..., 0], behind[..., 2]), 1), 0, 1)
    by_green = 1 - is_wall
    # Where a pixel is a mixture of the wall and of the person a little further inside, that mixture is exact, for dark hair and for light skin. Inside is asked twice:
    # well inside, and just behind the edge. A stylus beside a hand is so thin that only the second one knows its colour. What explains the pixel better counts
    share, apart, inside, much = by_green, np.full(by_green.shape, 1e3, np.float32), rgb, np.zeros_like(by_green)
    for core, far in (((person > 0.9) & (by_green > 0.8), 3), ((person > 0.3) & (by_green > 0.96), 1.5)):
        core = cv2.erode(core.astype(np.uint8), _round(4 if far == 3 else 1)).astype(np.float32)
        colour, there = near(rgb, core, far)
        way = colour - behind
        part = np.clip(((rgb - behind) * way).sum(-1) / np.maximum((way * way).sum(-1), 1), 0, 1)
        wrong = np.abs(rgb - (behind + part[..., None] * way)).max(-1) + 1e3 * (there < 0.004)
        better = wrong < apart - (4 if far < 3 else 0)
        share, apart, inside, much = (np.where(better if new.ndim == 2 else better[..., None], new, old) for new, old in ((part, share), (wrong, apart), (colour, inside), (there, much)))
    sure = np.exp(-(apart / 22) ** 2)
    mask = np.clip((sure * share + (1 - sure) * by_green - 0.06) / 0.88, 0, 1)
    # Deep inside nothing is transparent, also when dark hair shines green, only where the wall itself can be seen: between the arm and the body
    deep = cv2.GaussianBlur((cv2.erode((person > 0.8).astype(np.uint8), _round(3)) > 0).astype(np.float32), (0, 0), 1.5)
    seen = np.clip((is_wall - 0.45) / 0.25, 0, 1) * np.clip((rgb[..., 1] / np.maximum(behind[..., 1], 1) - 0.45) / 0.2, 0, 1)
    mask = np.maximum(mask, deep * (1 - seen))

    keep, around = _his(mask, person)
    mask = np.where(keep, mask, 0)
    own = np.clip((rgb - (1 - mask[..., None]) * behind) / np.maximum(mask[..., None], 0.1), 0, 255)
    return np.dstack([_without_green(own, mask, inside, np.minimum(much, np.exp(-(apart / 40) ** 2))), 255 * mask]).round().astype(np.uint8), around


def _his(mask: np.ndarray, person: np.ndarray) -> tuple[np.ndarray, float]:
    """What belongs to him: the largest part, what lies right beside it (a stylus behind the fingers), and a hand that comes into the picture from below. Everything else
    was painted into the wall by the video model: how much of the wall that is."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((mask > 0.2).astype(np.uint8))
    if count < 2:
        return np.zeros(mask.shape, bool), 0.0
    sure = np.bincount(names.ravel(), weights=(person > 0.5).ravel(), minlength=count)
    sure[0] = -1
    largest = int(np.argmax(sure))
    beside = np.unique(names[cv2.dilate((names == largest).astype(np.uint8), _round(max(3, len(mask) // 128))) > 0])
    below = np.flatnonzero((stats[:, cv2.CC_STAT_TOP] + stats[:, cv2.CC_STAT_HEIGHT] == len(mask)) & (sure > 0.5 * stats[:, cv2.CC_STAT_AREA]))
    his = np.isin(names, [i for i in {*beside.tolist(), *below.tolist()} if i])
    keep = cv2.dilate(his.astype(np.uint8), _round(2)) > 0
    far = cv2.dilate(keep.astype(np.uint8), _round(4)) == 0
    return keep, float(((mask > 0.2) & far).sum() / max(1, far.sum()))


def _without_green(own: np.ndarray, mask: np.ndarray, inside: np.ndarray, much: np.ndarray) -> np.ndarray:
    """Near the edge the colour comes from the person a little further inside, only its light stays. The green of the wall goes also from the skin and the sleeves beside it."""
    solid = (mask > 0.9).astype(np.uint8)
    deep = cv2.distanceTransform(cv2.copyMakeBorder(solid, 1, 1, 1, 1, cv2.BORDER_REPLICATE), cv2.DIST_L2, 5)[1:-1, 1:-1]
    edge = np.clip(1 - (deep - 1) / 5, 0, 1)[..., None]
    light, there = own.mean(-1, keepdims=True), np.maximum(inside.mean(-1, keepdims=True), 1)
    alike = np.exp(-((light - there) / 60) ** 2) * (much > 0.004)[..., None]  # a stylus beside a hand keeps its own colour
    toned = inside * np.clip(light / there, 0.6, 1.08)
    colour = own + (toned - own) * edge * alike
    soft = (1 - mask[..., None]) * (much > 1e-3)[..., None]  # what is mostly wall says nothing about the person
    colour = colour * (1 - soft) + inside * soft
    limit_ = np.maximum(colour[..., 0], colour[..., 2])
    near_edge = np.clip(1 - (deep - 6) / 10, 0, 1)
    colour[..., 1] -= np.maximum(colour[..., 1] - limit_, 0) * near_edge
    return np.clip(colour, 0, 255)


HUES = 48  # from blue over grey to red


def _hue(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Of each pixel: its place between blue and red as a number of HUES, how much greener it is than the middle of both, and its light."""
    light = rgb.sum(-1) + 40
    return np.clip(((rgb[..., 0] - rgb[..., 2]) / light + 0.4) * HUES / 0.8, 0, HUES - 1.01), (rgb[..., 1] - (rgb[..., 0] + rgb[..., 2]) / 2) / light, light


def no_green_light(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """While he moves, the video model paints the shine of the green wall on his hand and his sleeves. How green he really is, in each hue, his pose pictures show."""
    him = np.concatenate([p[p[..., 3] > 250][::3, :3] for p in (first, last)]).astype(np.float32)
    hue, green, _ = _hue(him)
    known = {i: np.percentile(g, 92) for i in range(HUES) if len(g := green[hue.astype(int) == i]) > 60}
    if not known:
        return layers
    most = cv2.GaussianBlur(np.interp(np.arange(HUES), list(known), list(known.values())).astype(np.float32)[None], (0, 0), 1.2)[0]

    def one(p: np.ndarray) -> np.ndarray:
        rgb = p[..., :3].astype(np.float32)
        hue, green, light = _hue(rgb)
        much = np.maximum(green - np.interp(hue, np.arange(HUES) + 0.5, most), 0) * light
        rgb[..., 1] -= np.minimum(cv2.GaussianBlur(much, (0, 0), 1), much + 3)
        return np.dstack([np.clip(rgb, 0, 255).round().astype(np.uint8), p[..., 3]])
    return np.stack(_each(one, layers))


def _skin(layer: np.ndarray) -> list[tuple[np.ndarray, int, np.ndarray, np.ndarray]]:
    """Each part of skin, a hand or the face: where it is, how large, its middle, and its colour without the light."""
    rgb = layer[..., :3].astype(np.float32)
    skin = (layer[..., 3] > 230) & (rgb[..., 0] - rgb[..., 2] > 0.06 * rgb.sum(-1)) & (rgb.sum(-1) > 200)
    skin = cv2.morphologyEx(skin.astype(np.uint8), cv2.MORPH_OPEN, _round(max(1, len(layer) // 320)))
    count, names, stats, middles = cv2.connectedComponentsWithStats(skin)
    large = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] > skin.size / 1000]
    return [(names == i, int(stats[i, cv2.CC_STAT_AREA]), middles[i], (own := rgb[names == i].mean(0)) / own.sum()) for i in large]


def same_skin(layers: np.ndarray) -> np.ndarray:
    """The video model gives a fast hand another colour for a single picture. What differs from the picture before and from the one after it in the same way goes back to
    the middle of both."""
    parts, out = _each(_skin, layers), layers.copy()
    for i in range(1, len(layers) - 1):
        for where, size, middle, own in parts[i]:
            beside = [min((p for p in parts[k] if 0.5 < p[1] / size < 2), key=lambda p: math.dist(p[2], middle), default=None) for k in (i - 1, i + 1)]
            if None in beside or max(math.dist(p[2], middle) for p in beside) > len(where) / 4:
                continue
            before, after = (own - p[3] for p in beside)
            change = np.where(before * after > 0, np.sign(before) * np.minimum(abs(before), abs(after)), 0)
            if abs(change).max() < 0.012:
                continue
            want = (before + after) / 2 * min(1.0, float(abs(change).max() / 0.02))
            soft = cv2.GaussianBlur(cv2.dilate(where.astype(np.uint8), _round(3)).astype(np.float32), (0, 0), 2)[..., None]
            rgb = out[i, ..., :3].astype(np.float32)
            out[i, ..., :3] = np.clip(rgb * (1 + soft * ((own - want) / own - 1)), 0, 255).round()
    return out


NET = 32  # the pictures are looked at in windows of this size
NET_FOUND = 0.12  # so much of itself a net shows again 6.5 to 11.5 pixels further in two directions that cross; hair in his poses mostly stays below


def _hair(layer: np.ndarray) -> np.ndarray:
    """Hair and beard, 0 to 1: large dark parts of him, without the eyes."""
    light = cv2.GaussianBlur(layer[..., :3].max(-1).astype(np.float32), (0, 0), 2.5)
    dark = np.clip((130 - light) / 25, 0, 1) * cv2.erode((layer[..., 3] > 230).astype(np.float32), np.ones((3, 3)))
    _, names, stats, _ = cv2.connectedComponentsWithStats((dark > 0.3).astype(np.uint8))
    large = stats[:, cv2.CC_STAT_AREA] > dark.size / 340
    large[0] = False
    dark *= cv2.dilate(large[names].astype(np.uint8), np.ones((5, 5)))
    for face in seeing.faces(Image.fromarray(np.ascontiguousarray(layer[..., :3]))) or []:
        for x, y in face.row[4:8].reshape(2, 2):
            cv2.circle(dark, (int(x), int(y)), int(face.height * 0.13), 0, -1)
    return cv2.GaussianBlur(dark, (0, 0), 1)


def _turned(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """0 to 1 for every picture: his face is surely seen, and it is turned further than in both poses. It is the place of the nose between the eyes that says it."""
    def way(layer: np.ndarray) -> float | None:
        face = next(iter(seeing.faces(Image.fromarray(on_wall(layer[None])[0])) or []), None)
        return float((face.row[8] - (face.row[4] + face.row[6]) / 2) / face.height) if face and face.row[14] > 0.75 else None
    poses = [w for p in (first, last) if (w := way(p)) is not None]
    much = [min(abs(w - p) for p in poses) if poses and w is not None else 0.0 for w in _each(way, layers)]
    soft = cv2.GaussianBlur(np.clip((np.float32(much) - 0.02) / 0.03, 0, 1)[None], (0, 0), 1)[0]  # it comes and goes softly
    return np.where(soft < 0.02, 0, soft)


def no_net(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Where he turns, the video model paints a fine regular net into hair and beard. Only there, and where such a net is found, its lines go down to what the hair of the poses has too."""
    size = NET
    window = np.outer(*[np.sqrt(np.hanning(size + 1)[:size])] * 2).astype(np.float32)
    up, along = np.meshgrid(np.fft.fftfreq(size), np.fft.rfftfreq(size), indexing="ij")
    fine = np.hypot(up, along)
    ring = (fine * size).round().astype(int)
    angle = np.degrees(np.arctan2(up, along))
    ways = np.array([(fine > 0.17) & (fine < 0.40) & (np.abs((angle - w + 90) % 180 - 90) <= 11) for w in range(0, 180, 15)], np.float32)
    y, x = (v.ravel() for v in np.meshgrid(*[np.fft.fftfreq(size) * size] * 2, indexing="ij"))
    far = np.hypot(y, x)
    itself = np.fft.irfft2(np.abs(np.fft.rfft2(window)) ** 2, s=(size, size))
    itself = np.maximum(itself / itself[0, 0], 0.15)

    def waves(layer: np.ndarray):
        hair = _hair(layer)
        grey = layer[..., :3].astype(np.float32).mean(-1)
        detail = (grey - cv2.GaussianBlur(grey * hair, (0, 0), 4) / np.maximum(cv2.GaussianBlur(hair, (0, 0), 4), 1e-3)) * hair
        steps = range(0, len(layer) - size + 1, size // 4)
        at = [np.s_[a:a + size, b:b + size] for a in steps for b in steps if hair[a:a + size, b:b + size].mean() > 0.25]
        if not at:
            return hair, at, None, None
        return hair, at, np.fft.rfft2(np.stack([detail[s] * window for s in at])), np.array([((hair[s] * window) ** 2).sum() for s in at])[:, None, None]

    def usual(layer: np.ndarray) -> np.ndarray | None:
        _, at, wave, much = waves(layer)
        if not at:
            return None
        power = (np.abs(wave) ** 2 / much).mean(0)
        return np.array([power[ring == r].mean() for r in range(ring.max() + 1)])[ring]

    def found(wave: np.ndarray, over: np.ndarray) -> np.ndarray:
        """A net is there again some steps further, in two directions that cross, and there it is stronger than his hair; the lines of hair cross only by chance."""
        strong = np.sqrt(np.einsum("nij,wij->nw", over ** 2, ways) / ways.sum((1, 2)))
        beside = np.abs((np.arange(12) - strong.argmax(1)[:, None] + 6) % 12 - 6) >= 3
        strong = np.clip((np.where(beside, strong, 0).max(1) - 1.1) / 0.4, 0, 1)
        again = np.fft.irfft2(np.abs(wave) ** 2 * ((fine > 0.15) & (fine < 0.42)), s=(size, size))
        again = np.where((far >= 6.5) & (far <= 11.5), (again / np.maximum(again[:, :1, :1], 1e-6) / itself).reshape(len(wave), -1), -1)
        one = again.argmax(1)
        cross = np.abs(y[one, None] * y + x[one, None] * x) / np.maximum(far[one, None] * far, 1e-6) < 0.8
        return strong * np.clip((np.where(cross, again, -1).max(1) - NET_FOUND) / 0.1, 0, 1)

    turned = _turned(layers, first, last)
    poses = [u for p in (first, last) if turned.any() and (u := usual(p)) is not None]
    if not poses:
        return layers
    most = np.minimum.reduce(poses)

    def one(layer: np.ndarray, how: float) -> np.ndarray:
        if not how:
            return layer
        hair, at, wave, much = waves(layer)
        if not at:
            return layer
        over = np.abs(wave) / np.maximum(np.sqrt(most * much), 1e-6)

        def together(values: Iterable) -> np.ndarray:
            total, parts = np.zeros(hair.shape, np.float32), np.zeros(hair.shape, np.float32)
            for s, value in zip(at, values):
                total[s] += value
                parts[s] += window ** 2
            return total / np.maximum(parts, 0.5)

        here, q = together(window ** 2 * v for v in found(wave, over)), size // 4  # neighbours decide together: so there is no patchwork
        sure = how * np.clip(np.array([here[s][q:-q, q:-q].mean() for s in at]) * 1.6 - 0.15, 0, 1)[:, None, None]
        less = np.minimum(1, 1 / np.maximum(over, 1e-6)) ** (2 * sure)
        change = together(np.fft.irfft2(wave * np.where((fine > 0.16) & (fine < 0.48), less - 1, 0), s=(size, size)) * window) * hair
        return np.dstack([np.clip(layer[..., :3] + change[..., None], 0, 255).round().astype(np.uint8), layer[..., 3]])

    return np.stack(_each(one, layers, turned))


def _here(high: int, wide: int = 0) -> np.ndarray:
    y, x = np.mgrid[:high, :wide or high].astype(np.float32)
    return np.dstack([x, y])


def _flow(a: np.ndarray, b: np.ndarray, finest: int = 1) -> np.ndarray:
    """From where in `b` each pixel of `a` comes, as places. `finest` 0 is exact to a tenth of a pixel."""
    grey, flow = [cv2.cvtColor(p, cv2.COLOR_RGB2GRAY) for p in (a, b)], cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    flow.setFinestScale(finest)
    return _here(*a.shape[:2]) + flow.calc(*grey, None)


def _from(picture: np.ndarray, places: np.ndarray, how: int = cv2.INTER_LINEAR) -> np.ndarray:
    return cv2.remap(picture, places, None, how, borderMode=cv2.BORDER_REPLICATE)


def calm(layers: np.ndarray, frames: np.ndarray) -> np.ndarray:
    """The edge does not flicker: the mask of each picture is mixed with those before and after it, moved to where the person is now. Only where all three show the same."""
    def one(i: int) -> np.ndarray:
        total, sum_ = np.ones(layers.shape[1:3], np.float32), layers[i, ..., 3].astype(np.float32)
        now = cv2.GaussianBlur(frames[i], (3, 3), 0).astype(np.float32)
        for other in (i - 1, i + 1):
            places = _flow(frames[i], frames[other])
            apart = np.abs(_from(cv2.GaussianBlur(frames[other], (3, 3), 0).astype(np.float32), places) - now).max(-1)
            weight = 0.8 * np.exp(-(apart / 14) ** 2)
            total += weight
            sum_ += weight * _from(layers[other, ..., 3].astype(np.float32), places)
        return (sum_ / total).round().astype(np.uint8)
    out = layers.copy()
    if len(layers) > 2:
        out[1:-1, ..., 3] = np.stack(_each(one, range(1, len(layers) - 1)))
    return out


ENDS = 10  # pictures: so long the last small differences to the pose take to go
BESIDE = 3.0  # 0 to 255: more than this the video model's own first and last picture may not differ from the poses. Measured: 1.0 and 1.4; with poses 4 to 14 pixels beside, 3.9 and 5.1


def joined(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """The first and the last picture are the poses themselves. The video model ends a few pixels beside the pose and a little different: he goes there softly, and what is
    still different after that moves along with him and fades. So nothing jumps and nothing shows double. Where the arm uncovers something, nothing is changed."""
    out, here = layers.copy(), _here(layers.shape[1])
    n, long = len(layers), min(ENDS, (len(layers) - 1) // 2)

    def alike(a: np.ndarray, b: np.ndarray, him: np.ndarray) -> np.ndarray:
        """Where both show the same, on him and close beside him: 0 to 1, soft."""
        apart = cv2.GaussianBlur(np.abs(a.astype(np.float32) - b).max(-1), (0, 0), 1.5)
        close = cv2.dilate((him[..., 3] > 8).astype(np.uint8), _round(5)).astype(np.float32)
        return cv2.GaussianBlur(np.clip(1.8 - apart / 18, 0, 1) * close, (0, 0), 2)[..., None]
    for at, step, want in ((0, 1, first), (n - 1, -1, last)):
        end, goal = on_wall(layers[at][None])[0], on_wall(want[None])[0]
        beside = cv2.GaussianBlur(_flow(goal, end) - here, (0, 0), 2)
        beside *= alike(_from(end, here + beside), goal, want) * (np.linalg.norm(beside, axis=-1, keepdims=True) < 0.02 * len(end))
        rest = weighted(want).astype(np.float32) - _from(weighted(layers[at]).astype(np.float32), here + beside, cv2.INTER_CUBIC)

        def one(k: int) -> np.ndarray:
            i, share = at + k * step, 1 - k / long
            now = on_wall(layers[i][None])[0]
            then = _flow(now, end)
            share = share * share * (3 - 2 * share) * alike(_from(end, then), now, layers[i])
            mixed = _from(weighted(layers[i]).astype(np.float32), here + share * _from(beside, then), cv2.INTER_CUBIC) + share * _from(rest, then)
            mixed = np.clip(mixed, 0, 255)
            mixed[..., :3] = np.minimum(mixed[..., :3], mixed[..., 3:])  # no colour without a mask
            return straight(mixed.round().astype(np.uint8)[None])[0]
        for k, layer in zip(range(1, long), _each(one, range(1, long))):
            out[at + k * step] = layer
        out[at] = want
    return out


# --- c) time ---
CUT = 6  # pixels of 640: when more of a sleeve than this lies outside the picture, it is not made up
FREE = 4  # pixels of 640 that stay free beside the sleeve


def inside(layers: np.ndarray) -> np.ndarray:
    """While he turns, an elbow may touch the left edge for a short time, and the edge cuts it straight. Then he goes a few pixels to the right and back again, evenly over
    the whole clip, and the little piece that was cut off is made round. The first and the last picture stay. Is more missing, the check says so as before."""
    n, side = len(layers), layers.shape[2]
    scale = side / 640
    solid = layers[..., 3] >= 128
    touches = np.flatnonzero(solid[..., :2].any((1, 2)))
    if not len(touches) or touches[0] < 3 or touches[-1] > n - 4 or np.ptp(touches) > n / 3:
        return layers
    curves = {i: _outside(layers[i, ..., 3]) for i in touches}
    if any(c is None or c.min() < -CUT * scale for c in curves.values()):
        return layers
    most = FREE * scale - min(0.0, min(c.min() for c in curves.values()))
    if solid[..., side - 2 * int(np.ceil(most)):].any((1, 2))[touches[0]:touches[-1] + 1].any():
        return layers
    way = np.interp(np.arange(n), [0, touches[0], touches[-1], n - 1], [0, 1, 1, 0])
    way = most * (1 - np.cos(np.pi * way)) / 2

    def one(i: int) -> np.ndarray:
        if way[i] < 1e-3:
            return layers[i]
        wide = int(np.ceil(CUT * scale)) + 2
        p = cv2.copyMakeBorder(layers[i], 0, 0, wide, 0, cv2.BORDER_REPLICATE)
        p[:, :wide, 3] = 0
        if i in curves:
            p[:, :wide, 3] = 255 * np.clip(np.arange(-wide, 0)[None] - curves[i][:, None] + 0.5, 0, 1)
            p[:, wide:wide + 2, 3] = np.maximum(p[:, wide:wide + 2, 3], 255 * np.clip(np.arange(2)[None] - curves[i][:, None] + 0.5, 0, 1))
        moved = cv2.warpAffine(weighted(p).astype(np.float32), np.float32([[1, 0, way[i] - wide], [0, 1, 0]]), (side, layers.shape[1]), flags=cv2.INTER_CUBIC)
        return straight(np.clip(moved, 0, 255).round().astype(np.uint8)[None])[0]
    return np.stack(_each(one, range(n)))


def _outside(mask: np.ndarray) -> np.ndarray | None:
    """For each row where his outline would be if the picture went on to the left: a round line through the outline above and below the cut. None if the cut is no elbow."""
    scale = len(mask) / 640
    rows = np.flatnonzero(mask[:, :2].max(1) >= 128)
    high, low, more = int(rows[0]), int(rows[-1]), round(18 * scale)
    if low - high > 60 * scale or len(rows) < 0.8 * (low - high + 1) or high < more or low + more >= len(mask):
        return None
    beside = np.r_[high - more:high, low + 1:low + 1 + more]
    if not (mask[beside] >= 128).any(1).all():
        return None
    line = np.polyfit(beside - high, (mask[beside] >= 128).argmax(1), 2)
    out = np.full(len(mask), np.inf)
    out[high:low + 1] = np.polyval(line, np.arange(low - high + 1))
    return out if line[0] > 0 and np.isfinite(out[high:low + 1]).all() else None


def no_step(layers: np.ndarray, middle: int, far: int = 6) -> np.ndarray:
    """A clip in two halves: the video model gives each its own light, and at the picture in the middle it jumps. That step, as a soft map, is shared out over the pictures
    around it. In a clip that is played backwards the step lies behind the middle."""
    side = layers.shape[2]
    soft = lambda p: cv2.GaussianBlur(p.astype(np.float32), (0, 0), side / 40)
    solid = layers[..., 3] > 250

    def step(i: int) -> np.ndarray:
        """From picture i - 1 to i, as a logarithm for each colour."""
        both = solid[i] & solid[i - 1]
        there = soft(both)
        light = [soft((layers[k][..., :3] + np.float32(4)) * both[..., None]) for k in (i - 1, i)]
        return np.log((light[1] + 1) / (light[0] + 1)) * np.clip(there * 4, 0, 1)[..., None]
    steps = {i: step(i) for i in (middle, middle + 1)}
    at = max(steps, key=lambda i: float(np.abs(steps[i][solid[i]]).mean()))

    def one(i: int) -> np.ndarray:
        part = 0.5 * max(0.0, 1 - (at - 1 - i) / far) if i < at else -0.5 * max(0.0, 1 - (i - at) / far)
        if not part or i in (0, len(layers) - 1):
            return layers[i]
        p = layers[i].copy()
        p[..., :3] = np.clip(p[..., :3] * np.exp(part * steps[at]), 0, 255).round()
        return p
    return np.stack(_each(one, range(len(layers))))


def with_stylus(layers: np.ndarray, backwards: bool) -> tuple[np.ndarray, Check, list[int]]:
    """The stylus in every picture of a turn, see held.py. The check says whether the clip needs a new try, the list in which pictures it had to be drawn."""
    way = -1 if backwards else 1
    try:
        whole, drawn = held.put_back(layers[::way], len(layers) // 2)
    except held.Lost as problem:
        return layers, result("clip", "stylus", False, None, f"The stylus gets lost while the hand rises: {problem}"), []
    return whole[::way].copy(), result("clip", "stylus", True, 1.0), sorted(len(layers) - 1 - i if backwards else i for i in drawn)


SOFT = 6  # pictures, a quarter of a second
CALM = 3.0  # pixels from picture to picture: so far the dense flow moves him alone, from twice as much on it is RIFE alone


def softly(raw: int, many: int) -> np.ndarray:
    """At which times of the raw pictures the new ones lie. The video model moves him at full speed until its last picture, and there he would stop dead. So he begins and
    stops softly, at both ends within SOFT pictures, and is a little faster in between."""
    long = min(SOFT, (many - 1) // 4)
    pace = np.interp(np.arange(many - 1), [0, long, many - 2 - long, many - 2], [0.2, 1, 1, 0.2])
    times = np.concatenate([[0], np.cumsum(pace)])
    return times * (raw - 1) / times[-1]


def without_a_stop(times: np.ndarray, layers: np.ndarray, *joins: float) -> np.ndarray:
    """A turn is made in two halves, and the video model comes to rest in the picture between them. Around it the time goes as fast as he is slow there, so he turns on without a stop.
    `joins`: where these pictures lie, as shares of the clip; without them in its middle."""
    seen = on_wall(layers).astype(np.int16)
    moved = np.array([np.abs(b - a).mean() for a, b in zip(seen, seen[1:])])
    worth = np.ones(len(moved))
    for join in joins or (1 / 2,):
        k = round(join * len(moved))
        near = np.arange(max(1, k - 5), min(len(moved) - 1, k + 5))
        worth[near] = np.clip(moved[near] / max(float(np.median(moved[near])), 1e-3), 0.35, 1)
    way = np.concatenate([[0], np.cumsum(worth)])
    return np.interp(times / times[-1] * way[-1], way, np.arange(len(way)))


def no_flash(frames: np.ndarray, person: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A clip that goes there and back turns round at the picture of the middle. The video model shows that one a little lighter than all it made on the way: a flash of one picture.
    The pictures before and after it are the same one, so he simply holds still there for a moment."""
    k = len(frames) // 2
    if k < 2:
        return frames, person
    turn, usual = (np.abs(frames[i].astype(np.int16) - frames[i - 1]).mean() for i in (k, k - 1))
    if turn <= max(1.5 * usual, 1):
        return frames, person
    frames, person = frames.copy(), person.copy()
    frames[k], person[k] = frames[k - 1], person[k - 1]
    return frames, person


TOO_FAR = 0.0007  # of the picture: so large is a place that no program can follow from one raw picture to the next. A hand that flies: 0.001 to 0.01, all else less than 0.0006


def too_far(layers: np.ndarray) -> list[tuple[int, int]]:
    """Where he moves so far between two raw pictures that a picture in between would show two hands in one: from which raw picture to which. There the way from the first to the
    second and the way back do not agree, and what is fetched along that way looks different. The pictures next to it belong to it as long as he is still that fast: a finger alone
    is too thin to be found."""
    seen, him, here = on_wall(layers), layers[..., 3] > 127, _here(layers.shape[1])
    side = layers.shape[1]

    def lost(i: int) -> tuple[float, bool]:
        there, back = _flow(seen[i], seen[i + 1]) - here, _flow(seen[i + 1], seen[i]) - here
        most = 0
        for a, b, go, come in ((i, i + 1, there, back), (i + 1, i, back, there)):
            other = np.abs(_from(seen[b], here + go).astype(np.float32) - seen[a]).max(-1)
            bad = (cv2.GaussianBlur(other, (0, 0), 2) > 40) & him[a] & (np.linalg.norm(go + _from(come, here + go), axis=-1) > side / 80)
            most = max(most, int(cv2.erode(bad.astype(np.uint8), _round(max(1, side // 160))).sum()))
        way = np.linalg.norm(there, axis=-1)[him[i]]
        return most / side ** 2, len(way) > 0 and float(np.percentile(way, 99)) > side / 20
    runs: list[tuple[int, int]] = []
    said = _each(lost, range(len(layers) - 1))
    found = [much > TOO_FAR for much, _ in said]
    for order in (range(1, len(said)), range(len(said) - 2, -1, -1)):
        for i in order:
            found[i] = found[i] or said[i][1] and found[i - order.step]
    for i, bad in enumerate(found):
        if bad:
            begins = runs.pop()[0] if runs and i - runs[-1][1] <= 2 else i  # one movement, not two
            runs.append((begins, i + 1))
    return runs


def only_real(times: np.ndarray, runs: list[tuple[int, int]]) -> np.ndarray:
    """In these places every raw picture is shown once, as it is, and nothing in between. The rest of the clip takes the time that is saved, so the clip stays as long as it was."""
    steps, last = len(times) - 1, round(float(times[-1]))
    free = [(a, b) for a, b in zip([0, *(e for _, e in runs)], [*(b for b, _ in runs), last]) if b > a]
    left = steps - sum(e - b for b, e in runs)
    if not runs or left < len(free):
        return times
    number = np.arange(len(times))
    ends = [np.interp(part, times, number) for part in free]  # when each other part began and ended
    long = np.array([b - a for a, b in ends])
    many = np.maximum(1, np.floor(long * left / long.sum())).astype(int)
    many[int(long.argmax())] += left - many.sum()
    parts = [np.interp(np.linspace(a, b, n + 1), number, times) for (a, b), n in zip(ends, many)] + [np.arange(b, e + 1.0) for b, e in runs]
    parts.sort(key=lambda p: p[0])
    new = np.concatenate([[0.0], *(p[1:] for p in parts)])
    return np.where(np.abs(new - new.round()) < 1e-4, new.round(), new)


def _no_shreds(layer: np.ndarray) -> np.ndarray:
    """Where a fast arm was, a picture in between may keep a pale shred on the wall. What is loose from him and hardly to be seen goes; a stylus behind the fingers is strong and stays.
    A shred may also hang on him by a thread: his soft edge is narrow, so what is pale and further from him goes too."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((layer[..., 3] > 2).astype(np.uint8))
    strongest = np.zeros(count, np.uint8)
    np.maximum.at(strongest, names.ravel(), layer[..., 3].ravel())
    pale = strongest < 64
    pale[0] = True  # and what is weaker than that everywhere on the wall
    mask, wide = layer[..., 3].astype(np.float32), len(layer) / 160  # 4 pixels in a clip of 640
    away = cv2.distanceTransform((mask < 128).astype(np.uint8), cv2.DIST_L2, 5)
    keep = np.maximum(np.clip(2 - away / wide, 0, 1), np.clip(mask / 32 - 2, 0, 1)) * ~pale[names]
    return (layer * keep[..., None]).round().astype(np.uint8)


def between(layers: np.ndarray, times: np.ndarray, ask: Ask) -> np.ndarray:
    """The pictures at these times, the colour multiplied with the mask. A way of one pixel RIFE does not see: somebody who only breathes would go in tiny jerks. A dense flow
    is right to a tenth of a pixel, but not where an arm flies or an eye closes."""
    seen, own, here, n = on_wall(layers), weighted(layers), _here(layers.shape[1]), len(layers)
    fast = ask("between", pictures=seen, layers=own, times=times.tolist())

    def way(i: int) -> np.ndarray:
        """How far each place goes from this picture to the next one. The empty wall beside him goes with him, or his outline would stay behind."""
        his = (np.maximum(layers[i, ..., 3], layers[i + 1, ..., 3]) > 127).astype(np.float32)
        return near(_flow(seen[i], seen[i + 1], finest=0) - here, his, 2.5)[0]
    ways = _each(way, range(n - 1))

    def one(time: float, quick: np.ndarray) -> np.ndarray:
        at = min(int(time + 1e-6), n - 2)
        part, far = float(time - at), ways[at]
        if part < 1e-3 or part > 1 - 1e-3:
            return _no_shreds(quick)
        a, b = (_from(own[at + k].astype(np.float32), here + (k - part) * far, cv2.INTER_LANCZOS4) for k in (0, 1))
        apart = cv2.GaussianBlur(np.abs(a - b).max(-1), (0, 0), 1.5)
        long = cv2.dilate(np.linalg.norm(far, axis=-1), _round(4))
        calm_ = cv2.GaussianBlur(np.minimum(np.clip(2 - long / CALM, 0, 1), np.clip(2 - apart / 12, 0, 1)), (0, 0), 2)[..., None]
        mixed = np.clip(calm_ * ((1 - part) * a + part * b) + (1 - calm_) * quick, 0, 255)
        mixed[..., :3] = np.minimum(mixed[..., :3], mixed[..., 3:])  # no colour without a mask
        return _no_shreds(mixed.round().astype(np.uint8))
    return np.stack(_each(one, times, fast))


# --- d) the tip of the stylus ---
def stylus(layer: np.ndarray) -> tuple[Point, Point] | None:
    """Its two ends, the left one first: the longest narrow white strip. In the hand it may be hidden for a part."""
    larger = 960 / layer.shape[0]
    found = _strip(cv2.resize(layer, (960, 960), interpolation=cv2.INTER_CUBIC) if larger > 1 else layer)
    if found is None:
        return None
    ends = np.array(found)
    along = (ends[1] - ends[0]) / np.linalg.norm(ends[1] - ends[0])
    mask = cv2.resize(layer[..., 3], (960, 960), interpolation=cv2.INTER_LINEAR) if larger > 1 else layer[..., 3]
    return tuple(tuple(map(float, _to_the_edge(mask, e, sign * along, 0.035) / max(larger, 1))) for e, sign in zip(ends, (-1, 1)))


def _to_the_edge(mask: np.ndarray, end: np.ndarray, way: np.ndarray, most: float) -> np.ndarray:
    """From near one end of the stylus along it to where the cut-out ends. If there is more of the person behind it, it stays."""
    line = end + np.arange(-most * len(mask), most * len(mask), 0.25)[:, None] * way
    on = cv2.remap(mask, np.float32(line[:, 0])[None], np.float32(line[:, 1])[None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0] >= 128
    begin = np.flatnonzero(on)
    gone = np.flatnonzero(~on[begin[0]:]) if len(begin) else []
    return line[begin[0] + gone[0]] if len(gone) else end


def _white(layer: np.ndarray) -> np.ndarray:
    rgb = layer[..., :3].astype(np.int16)
    return ((rgb.min(-1) > 150) & (np.ptp(rgb, axis=-1) < 42) & (layer[..., 3] > 128)).astype(np.uint8)


def _strip(layer: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    rgb, side, white = layer[..., :3].astype(np.int16), layer.shape[0], _white(layer)
    width = max(3, round(0.03 * side)) | 1
    white &= (cv2.morphologyEx(white, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width))) == 0).astype(np.uint8)
    skin = ((rgb[..., 0] - rgb[..., 2] > 25) & (layer[..., 3] > 200)).astype(np.uint8)
    skin = cv2.dilate(cv2.morphologyEx(skin, cv2.MORPH_OPEN, _round(max(2, side // 160))), _round(side // 40)) > 0
    count, names, stats, _ = cv2.connectedComponentsWithStats(white)
    strips, bits = [], []
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] < 0.00003 * side * side:
            continue
        ys, xs = np.nonzero(names == i)
        points = np.column_stack([xs, ys]).astype(np.float32)
        middle, (_, along) = points.mean(0), _axis(points)
        far, across = (points - middle) @ along, (points - middle) @ np.array([-along[1], along[0]])
        long, thick = float(np.ptp(far)), 4 * float(across.std()) + 1
        bits.append(points)
        if thick < 0.03 * side and long > 2.2 * thick and skin[ys, xs].mean() > 0.15:
            strips.append((long, thick, middle, along, points))
    best = None
    for long, thick, middle, along, points in sorted(strips, key=lambda s: -s[0]):
        line = [points] + [p for l, _, m, a, p in strips if p is not points and abs(a @ along) > 0.95 and abs((m - middle) @ [-along[1], along[0]]) < thick and np.linalg.norm(m - middle) < 0.2 * side]
        far = (np.concatenate(line) - middle) @ along
        long = float(np.ptp(far))
        if 0.05 * side < long < 0.3 * side and long > 5 * thick and (best is None or long > best[0]):
            best = long, *(_point(middle + along * k, sign * along, thick, bits, layer[..., 3]) for sign, k in ((-1, far.min()), (1, far.max())))
    return None if best is None else tuple(sorted(best[1:], key=lambda p: p[0]))


def _point(end: np.ndarray, way: np.ndarray, thick: float, bits: list[np.ndarray], mask: np.ndarray) -> np.ndarray:
    """The point of the stylus often looks out behind the fingers, as a small white bit of its own, not quite in line. It counts if the cut-out ends right behind it."""
    side = len(mask)
    for points in bits:
        far, across = (points - end) @ way, (points - end) @ [-way[1], way[0]]
        if 0 < far.mean() < 0.07 * side and np.ptp(far) < 0.05 * side and abs(across.mean()) < max(thick, 0.01 * side):
            last = points[far > far.max() - 1.5].mean(0)
            x, y = np.clip((last + 0.006 * side * way).round().astype(int), 0, side - 1)
            if mask[y, x] < 128 and (last - end) @ way > 0:
                end = last
    return end


def _axis(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    values, ways = np.linalg.eigh(np.cov((points - points.mean(0)).T) + 1e-6 * np.eye(2))
    return values, ways[:, 1]


def follow(layers: np.ndarray, times: np.ndarray, group: str, ask: Ask) -> list[list[float] | None]:
    """The tip at each of the times. SAM 2 gets the stylus where the program finds it surely, and follows it through all other pictures. When he writes the tip is
    the end nearer to him. When he points it is the tip of his finger, which the outline shows."""
    side, n = layers.shape[1], len(layers)
    if group == "point":
        return _pointing(layers, times)
    starts = {i: ends[0] for i in (0, n - 1) if (ends := stylus(layers[i]))}
    if not starts:
        return [None] * len(times)
    points = {}
    for i, tip in starts.items():
        ends = stylus(layers[i])
        if ends and min(math.dist(tip, e) for e in ends) < 0.05 * side:
            near_, far = sorted(ends, key=lambda e: math.dist(tip, e))
            points[str(i)] = [[near_[0] + k * (far[0] - near_[0]), near_[1] + k * (far[1] - near_[1]), 1] for k in (0.12, 0.85)]
        else:
            points[str(i)] = [[float(tip[0]) - 0.008 * side, float(tip[1]), 1]]
    seen = ask("follow", pictures=on_wall(layers), points=points)
    found: list[Point | None] = [None] * n
    way: list[np.ndarray | None] = [None] * n
    for i in sorted(range(n), key=lambda i: min(abs(i - s) for s in starts)):
        start = min(starts, key=lambda s: abs(i - s))
        step = 0 if i == start else (1 if start < i else -1)
        before = np.array(starts[start]) if not step else found[i - step]
        ends = _ends(seen[i], layers[i])
        if ends is None:
            way[i] = way[i - step] if step else None
            found[i] = None
            continue
        a, b = ends
        along = np.subtract(a, b) / max(1e-6, math.dist(a, b))
        if step and way[i - step] is not None:  # the stylus does not turn round from one picture to the next
            tip = a if along @ way[i - step] >= 0 else b
        else:
            tip = min(ends, key=lambda e: math.dist(e, before)) if before is not None else a
        way[i] = along if tip == a else -along
        found[i] = tip
    tips = _smooth(found, times, side)
    return _as_in_the_poses(tips, layers[0], layers[-1])


def _pointing(layers: np.ndarray, times: np.ndarray) -> list[list[float] | None]:
    """The finger, as long as the arm is stretched. On its way up and down it points at nothing."""
    right = np.array([_reach(p)[0] for p in layers])
    rest, side = max(right[0], right[-1]), layers.shape[1]
    if right.max() <= rest + 0.04 * side:
        return [None] * len(times)
    stretched = right > rest + 0.75 * (right.max() - rest)
    return _smooth([finger(p)[0] if far else None for p, far in zip(layers, stretched)], times, side)


def finger(figure: np.ndarray) -> tuple[Point] | None:
    """The tip of the finger that points to the right and a little up: the outermost place of the person in this direction, not a bent finger below it."""
    ys, xs = np.nonzero(figure[..., 3] > 127)
    far = xs > (xs.max() if len(xs) else 0) - 0.1 * figure.shape[1]
    if not far.any():
        return None
    most = int(np.argmax((xs - 0.6 * ys)[far]))
    return ((float(xs[far][most]), float(ys[far][most])),)


def _as_in_the_poses(tips: list[list[float] | None], first: np.ndarray, last: np.ndarray) -> list[list[float] | None]:
    """The clip begins and ends in its pose pictures, and there the tip is known: the way begins and ends exactly there. If it is far from there, something else was followed."""
    out, long = list(tips), min(ENDS, (len(tips) - 1) // 2)
    for layer, at, step in ((first, 0, 1), (last, len(tips) - 1, -1)):
        if not any(tips) or not (ends := stylus(layer)):
            continue
        want = (np.array(ends[0]) / len(layer)).round(5).tolist()
        out[at] = out[at] or want
        rest = np.subtract(want, out[at])
        if math.hypot(*rest) > 0.03:
            return [None] * len(tips)
        for k in range(long):
            if p := out[at + step * k]:
                out[at + step * k] = (p + rest * (1 - k / long)).round(5).tolist()
    return out


def _reach(layer: np.ndarray) -> np.ndarray:
    """The point of the person that is furthest to the right."""
    ys, xs = np.nonzero(layer[..., 3] > 127)
    if not len(xs):
        return np.zeros(2)
    x = xs.max()
    return np.array([float(x), float(ys[xs > x - 2].mean())])


def _ends(seen: np.ndarray, layer: np.ndarray) -> tuple[Point, Point] | None:
    """Both ends of what SAM 2 marked, each moved along the stylus to where the cut-out really ends."""
    count, names, stats, _ = cv2.connectedComponentsWithStats((seen > 127).astype(np.uint8))
    if count < 2 or stats[1:, cv2.CC_STAT_AREA].max() < 12:
        return None
    parts = np.flatnonzero(stats[:, cv2.CC_STAT_AREA] > 0.15 * stats[1:, cv2.CC_STAT_AREA].max())
    ys, xs = np.nonzero(np.isin(names, parts[parts > 0]))
    points = np.column_stack([xs, ys]).astype(np.float32)
    middle, (_, along) = points.mean(0), _axis(points)
    far, thick = (points - middle) @ along, 4 * float(((points - middle) @ [-along[1], along[0]]).std()) + 1
    count, names, _, _ = cv2.connectedComponentsWithStats(((seen > 127) | (_white(layer) > 0)).astype(np.uint8))
    ends = []
    for sign in (-1, 1):
        way, edge = sign * along, float((sign * far).max())
        body = points[sign * far > edge - 0.3 * np.ptp(far)]  # the middle line close to this end
        end = body.mean(0) + way * (edge - (body.mean(0) - middle) @ way)
        x, y = np.clip((end + 0.035 * len(seen) * way).astype(int), 0, len(seen) - 1)
        r = round(0.06 * len(seen))
        bits = [np.column_stack(np.nonzero(names == i)[::-1]).astype(np.float32) for i in np.unique(names[max(0, y - r):y + r, max(0, x - r):x + r]) if i]
        ends.append(tuple(map(float, _to_the_edge(layer[..., 3], _point(end, way, thick, bits, layer[..., 3]), way, 0.02))))
    return ends[0], ends[1]


def _smooth(found: list[Point | None], times: np.ndarray, side: int) -> list[list[float] | None]:
    """From the pictures of the model to those of the clip. Up to three pictures without a tip are filled, and a tremble of a pixel goes."""
    known = np.array([p is not None for p in found])
    if known.sum() < 2:
        return [None] * len(times)
    at = np.flatnonzero(known)
    places = np.array([found[i] for i in at], np.float64)
    for i in range(1, len(at) - 1):  # one picture that jumps away and back is a mistake
        middle = (places[i - 1] + places[i + 1]) / 2
        if math.dist(places[i], middle) > 0.02 * side + 1.5 * math.dist(places[i - 1], places[i + 1]):
            places[i] = middle
    dense = np.column_stack([np.interp(np.arange(len(found)), at, places[:, k]) for k in (0, 1)])
    soft = cv2.GaussianBlur(np.pad(dense, ((4, 4), (0, 0)), mode="edge"), (1, 9), sigmaX=0, sigmaY=0.7)[4:-4]
    gap = np.array([np.abs(at - i).min() for i in range(len(found))])
    out: list[list[float] | None] = []
    for t in times:
        i = int(round(float(t)))
        out.append(None if gap[i] > 2 else [round(float(np.interp(t, np.arange(len(soft)), soft[:, k])) / side, 5) for k in (0, 1)])
    return out


# --- e) the head ---
def head(picture: np.ndarray) -> list[float] | None:
    """x, y, size and angle of a face that can be seen, as clip.json has them."""
    image, side = Image.fromarray(picture), picture.shape[0]
    found = seeing.faces(image)
    if not found or found[0].height < clips.SMALLEST_FACE * side / 960:
        return None
    at = found[0]
    for _ in range(3):  # the mesh measures more when it gets a larger piece. So the piece comes from its own points, always in the same way
        points = seeing.mesh(image, at)
        if points is None or points[1] < 0.5:
            return None
        low, high = points[0][:, :2].min(axis=0), points[0][:, :2].max(axis=0)
        at = seeing.Face(np.concatenate([low, high - low, at.row[4:]]))
    top, chin, lip, lower = (points[0][i, :2] for i in (10, 152, 13, 14))
    chin = chin - (lower - lip)  # an open mouth makes the face longer
    middle, size = (top + chin) / 2 / side, float(np.linalg.norm(chin - top)) / side
    return [float(middle[0]), float(middle[1]), size, math.degrees(math.atan2(float(top[0] - chin[0]), float(chin[1] - top[1])))]


def heads(layers: np.ndarray) -> list[dict[str, float] | None]:
    found = [head(p) for p in on_wall(layers)]
    out: list[dict[str, float] | None] = []
    for i, now in enumerate(found):
        if now is None:
            out.append(None)
            continue
        some = [(math.exp(-(k / 1.2) ** 2), found[i + k]) for k in range(-3, 4) if 0 <= i + k < len(found) and found[i + k] is not None and None not in found[min(i, i + k):max(i, i + k) + 1]]
        values = sum(w * np.array(v) for w, v in some) / sum(w for w, _ in some)
        out.append(dict(zip(("x", "y", "size", "angle"), (round(float(v), 5) for v in values))))
    return out


def _turn(layer: np.ndarray) -> float:
    """Where the nose is between the eyes: 0 when he looks straight into the camera."""
    face = next(iter(seeing.faces(Image.fromarray(on_wall(layer[None])[0])) or []), None)
    return float((face.row[8] - (face.row[4] + face.row[6]) / 2) / face.height) if face else math.nan


def _place(head: dict[str, float], side: int) -> light.Head:
    return head["x"] * side, head["y"] * side, head["size"] * side


def even_light(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Only where he faces the class all the time: in a turn the light on the face really changes."""
    side, ends = layers.shape[1], [heads(p[None])[0] for p in (first, last)]
    if None in ends or None in (seen := heads(layers)):
        return layers
    turns = _each(_turn, [first, last, *layers])
    if not max(abs(t) for t in turns) < 0.1:  # also when one of them is not known
        return layers
    return np.stack(light.even(layers, [_place(h, side) for h in seen], *((p, _place(h, side)) for p, h in zip((first, last), ends))))


def _to_the_class(pose: np.ndarray) -> dict | None:
    """His head in a pose that faces the class, None in one that is turned to the board."""
    head = heads(pose[None])[0]
    return head if head and abs(_turn(pose)) < 0.1 else None


def even_turn(layers: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Only between a pose that faces the class and one that faces the board: there the video model lets the light wander most."""
    begin, end = _to_the_class(first), _to_the_class(last)
    if (begin is None) == (end is None):
        return layers
    pose, head = (first, begin) if begin else (last, end)
    return np.stack(light.turn(layers, first, last, light.shape(pose, _place(head, len(pose))), begin is not None, _each))


def face_light(layers: np.ndarray, seen: list[dict[str, float] | None]) -> Check:
    """How much the light on the face changes while he looks straight at the class, 0 to 100. What one picture alone shows does not count, and no picture in which he turns his head a
    little more than in the first one: there the cheek gets other light, that is no fault."""
    turns = _each(_turn, layers)
    straight_ = [i for i, h in enumerate(seen) if h and seen[0] and abs(h["angle"] - seen[0]["angle"]) < 8 and abs(turns[i] - turns[0]) < 0.025]
    if len(straight_) < max(3, len(layers) / 3):
        return result("clip", "light of the face", None, None, "")  # he turns away, or his face is not seen
    found = np.array(_each(lambda i: light.zones(layers[i], _place(seen[i], layers.shape[1]), seen[i]["angle"]), straight_))
    found = found[:, ~np.isnan(found).any(axis=0)]
    if not found.size:
        return result("clip", "light of the face", None, None, "")
    found = found.mean(axis=1)
    found = [float(np.median(found[max(0, i - 2):i + 3])) for i in range(len(found))]
    much = max(found) - min(found)
    ok = much <= limit("clip", "light of the face").max
    return result("clip", "light of the face", ok, much, "" if ok else "The light on the face changes during the clip")


def clothes_light(layers: np.ndarray) -> Check:
    """How far the light of his clothes leaves the even way from the first picture to the last one, 0 to 100. What one picture alone shows does not count. A clip that begins and ends
    at the board is not judged: when he looks back there, one sees another side of his clothes."""
    name = "light of the clothes"
    pose, head = next(((p, h) for p in (layers[0], layers[-1]) if (h := _to_the_class(p))), (None, None))
    if head is None:
        return result("clip", name, None, None, "")
    of = light.shape(pose, _place(head, len(pose)))
    seen = np.array(_each(lambda p: light.clothes(p, of), layers))
    if np.isnan(seen).any():
        return result("clip", name, None, None, "")
    seen = np.array([np.median(seen[max(0, i - 2):i + 3]) for i in range(len(seen))])
    much = float(np.abs(seen - np.linspace(seen[0], seen[-1], len(seen))).max())
    ok = much <= limit("clip", name).max
    return result("clip", name, ok, much, "" if ok else "The clothes get lighter or darker during the clip")


# --- f) the files ---
def both(layer: np.ndarray) -> np.ndarray:
    """The colours above, the mask below. Around him it is green; only the few pixels right at the edge have his colour, so that no green comes into the soft edge."""
    mask = layer[..., 3]
    solid = (mask > 200).astype(np.float32)
    beside, much = near(layer[..., :3].astype(np.float32), solid, 1.8)
    rim = (mask < 26) & (much > 1e-3) & (cv2.dilate((mask > 8).astype(np.uint8), _round(3)) > 0)
    colour = np.where(rim[..., None], beside, np.where((mask < 9)[..., None], WALL, layer[..., :3])).round().astype(np.uint8)
    return np.vstack([colour, np.repeat(np.where(mask < 9, 0, mask)[..., None], 3, axis=2)])


def preview(layers: np.ndarray) -> Image.Image:
    """The picture that is most different from both ends: there the movement can be seen."""
    small = np.array([cv2.resize(weighted(p), (80, 80), interpolation=cv2.INTER_AREA) for p in layers]).astype(np.float32)
    apart = [min(float(np.abs(p - small[0]).mean()), float(np.abs(p - small[-1]).mean())) for p in small]
    return Image.fromarray(layers[int(np.argmax(apart))]).resize((240, 240), Image.LANCZOS)


def shoulder(layers: np.ndarray) -> Check:
    """For a clip in which only the arm goes up or down. Then the outline of the shoulder goes only one way: when it sinks and comes up again at the end, nobody believes it."""
    side = layers.shape[1]
    solid = layers[..., 3] > 127
    ends = [min(np.flatnonzero(p[y])[-1] for p in (solid[0], solid[-1])) for y in range(int(0.93 * side), int(0.97 * side))]
    edge = float(np.median(ends))  # the right side of the body below the arm
    found = []
    for x in np.linspace(edge - 0.09 * side, edge - 0.02 * side, 8).astype(int):  # between the end of the collar and the sleeve
        rows = np.array([np.flatnonzero(~p[:int(0.62 * side), x])[-1] + 1.0 for p in solid])
        rows = cv2.blur(rows.astype(np.float32)[None], (3, 1), borderType=cv2.BORDER_REPLICATE)[0]  # one picture alone is not seen
        up, down = (np.maximum.accumulate(rows) - rows).max(), (rows - np.minimum.accumulate(rows)).max()  # rows count downwards
        found.append(min(up, down) / side * 640)
    back = float(np.median(found))
    ok = back <= limit("clip", "shoulder").max
    return result("clip", "shoulder", ok, back, "" if ok else "The shoulder goes up and down again while the arm moves only one way")


def checks(film: Path, first: np.ndarray, last: np.ndarray, front: np.ndarray | None, beside: float, dirt: float, tip: list, group: str,
           turned: list[np.ndarray] | None = None) -> list[Check]:
    """The finished clip is always clean and always begins and ends in its poses. So for these two counts what the video model made."""
    found = clips.check(film, *on_wall(np.stack([first, last])), front, turned=turned or [])
    made = {}
    if (clean := 1 - dirt) < limit("clip", "background").min:
        made["background"] = result("clip", "background", False, clean, "The video model painted something beside the teacher")
    if beside > BESIDE:
        made["first and last picture"] = result("clip", "first and last picture", False, beside, f"The video model did not begin or end in the pose: {beside:.1f} apart")
    found = [made.get(c.name, c) for c in found]
    if group in ("write", "stylus", "back"):
        there = sum(p is not None for p in tip) / len(tip)
        ok = there >= limit("clip", "stylus").min
        found.append(result("clip", "stylus", ok, there, "" if ok else f"The tip of the stylus is found in only {100 * there:.0f} percent of the pictures"))
    elif group == "point" and not any(tip):
        found.append(result("clip", "stylus", False, 0, "He does not point: the arm never reaches out to the right"))
    return found


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 5:
        sys.exit("python -m trainer.steps.finish <job.json> <folder of its inputs> <raw pictures: .npy or .mp4> <folder for the result>")
    file, into = Path(sys.argv[3]), Path(sys.argv[4])
    into.mkdir(parents=True, exist_ok=True)
    raw = np.load(file) if file.suffix == ".npy" else np.stack(list(read_clip(file)))
    made, said = finish(raw, Job.model_validate_json(Path(sys.argv[1]).read_bytes()), Path(sys.argv[2]), into)
    HAND.put_down()
    print(made, *(f"{'yes' if c.ok else 'no ' if c.ok is False else '-  '} {c.name:24} {c.value} {c.say}" for c in said), sep="\n")
