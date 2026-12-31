"""Face keys: what frontend/src/visit/facePainter.ts needs to move a still portrait like a face (offline, on a local GPU, never in a call).

usage: face_keys.py PORTRAIT FACE OUT.bin [--look DIR]      FACE is a name in FACES below

LivePortrait (KwaiVGI, MIT) renders the portrait at the end of each movement: head down, eyes closed, a soft smile, ... Kept is not the picture but the way to it:
where each point comes from (`flow`, pixels of the portrait) and the colour that is missing after that (`rest`). So the page draws the portrait itself, with its own
sharpness, at any point between, and a movement can begin at any moment. The mouth stays closed in every key.

OUT.bin is private like the portrait it was made from. gzip of: length of the head (4 bytes), head (JSON), then the blocks in the order of the head.
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

from lp_face import NancyLP, Pose


def shut(much: float) -> dict:
    """A wider smile parts the lips: this holds them together."""
    return {(19, 1): -0.02 * much, (17, 1): -0.01 * much}


# name: (steps of the movement; at each the weight in the page and the pose). The page goes straight from step to step:
# with one large step instead of two small ones, halfway there was a second, pale outline beside the head (measured against renders of the halfway pose: 1.70 to 0.73 of 255).
HEAD = {
    "down": [(2.5, Pose(pitch=2.5)), (5, Pose(pitch=5)), (8.5, Pose(pitch=8.5))],
    "up": [(3, Pose(pitch=-3))],
    "left": [(2, Pose(yaw=2)), (4.5, Pose(yaw=4.5))],
    "right": [(2, Pose(yaw=-2)), (4.5, Pose(yaw=-4.5))],
    "tiltLeft": [(1.5, Pose(roll=-1.5)), (3.5, Pose(roll=-3.5))],
    "tiltRight": [(1.5, Pose(roll=1.5)), (3.5, Pose(roll=3.5))],
}
FACE = {
    "lids": [(0.3, Pose(eye_open=0.7)), (0.55, Pose(eye_open=0.45)), (0.78, Pose(eye_open=0.22)), (0.9, Pose(eye_open=0.1)), (1, Pose(eye_open=0.0))],
}
# The eyes look in two directions at once: a net of small steps, for half an eye here and half an eye there would be two eyes over each other.
GAZE = [(x, y) for y in (-0.9, -0.45, 0, 0.4, 0.8) for x in (-1, -0.6, -0.3, 0, 0.3, 0.6, 1) if x or y]
# Where the face is, and how far its feelings go: as strong as they must be to be seen in a small window, and no further than the person stays the same.
FACES = {
    "jarvis": {"box": [680, 95, 875, 390], "glad": Pose(smile=0.8, extra=shut(0.8)), "serious": Pose(smile=-0.6, brow=-7), "brows": Pose(brow=10, eye_open=1.2)},
    "nancy": {"box": [715, 140, 970, 500], "glad": Pose(smile=0.5, extra=shut(0.55)), "serious": Pose(smile=-0.4, brow=-5), "brows": Pose(brow=6, eye_open=1.1)},
}


def gaze(x: float, y: float) -> Pose:
    return Pose(gaze_x=9 * x, gaze_y=(8 if y > 0 else 7) * y, eye_open=1 - 0.2 * y if y > 0 else 1 - 0.25 * y)


def between(p: Pose, q: Pose, u: float) -> Pose:
    mix = {k: getattr(p, k) + (getattr(q, k) - getattr(p, k)) * u for k in ("pitch", "yaw", "roll", "eye_open", "gaze_x", "gaze_y", "smile", "brow")}
    return Pose(**mix, extra={k: p.extra.get(k, 0) + (q.extra.get(k, 0) - p.extra.get(k, 0)) * u for k in {*p.extra, *q.extra}})


def person(photo: np.ndarray, box: list[int]) -> np.ndarray:
    """How far each point is from the person."""
    h, w = photo.shape[:2]
    x1, y1, x2, y2 = box
    fw, fh, cx = x2 - x1, y2 - y1, (x1 + x2) // 2
    m = np.full((h, w), cv2.GC_BGD, np.uint8)
    cv2.rectangle(m, (int(cx - 0.95 * fw), 0), (int(cx + 0.95 * fw), y2), cv2.GC_PR_BGD, -1)
    cv2.rectangle(m, (max(0, int(cx - 2.7 * fw)), y2), (min(w, int(cx + 2.7 * fw)), h), cv2.GC_PR_BGD, -1)
    cv2.ellipse(m, (cx, (y1 + y2) // 2 - int(0.08 * fh)), (int(0.68 * fw), int(0.68 * fh)), 0, 0, 360, cv2.GC_PR_FGD, -1)
    cv2.fillPoly(m, [np.array([[cx - int(0.45 * fw), y2], [cx + int(0.45 * fw), y2], [int(cx + 1.7 * fw), int(y2 + 0.7 * fh)], [int(cx + 1.9 * fw), h], [int(cx - 1.9 * fw), h], [int(cx - 1.7 * fw), int(y2 + 0.7 * fh)]], np.int32)], cv2.GC_PR_FGD)
    cv2.ellipse(m, (cx, (y1 + y2) // 2), (int(0.45 * fw), int(0.5 * fh)), 0, 0, 360, cv2.GC_FGD, -1)
    cv2.rectangle(m, (int(cx - 0.8 * fw), int(y2 + 0.6 * fh)), (int(cx + 0.8 * fw), h), cv2.GC_FGD, -1)
    cv2.grabCut(photo, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)
    on = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    on = cv2.morphologyEx(cv2.morphologyEx(on, cv2.MORPH_OPEN, np.ones((7, 7))), cv2.MORPH_CLOSE, np.ones((15, 15)))
    n, parts, stats, _ = cv2.connectedComponentsWithStats(on)
    on = (parts == 1 + int(np.argmax(stats[1:, 4]))).astype(np.uint8)
    return cv2.distanceTransform(1 - on, cv2.DIST_L2, 5)


def soft(away: np.ndarray, reach: float) -> np.ndarray:
    """1 on the person, falling to 0 at `reach` pixels beside him: the room does not move with him."""
    u = np.clip((away - 3) / reach, 0, 1)
    return (1 - u * u * (3 - 2 * u)).astype(np.float32)


class Keys:
    def __init__(self, photo: np.ndarray, box: list[int]):
        self.photo, self.lp = photo.astype(np.float32), NancyLP(photo, box)
        away = person(photo, box)
        self.on, self.body = soft(away, 26), soft(away, 70)
        self.mask = np.asarray(self.lp.mask, np.float32)
        self.mask = (self.mask if self.mask.ndim == 2 else self.mask[..., 0]) * self.on
        self.rest0 = self.render(Pose())
        self.dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.dis.setFinestScale(0)
        self.eyes = np.zeros(photo.shape[:2], np.float32)
        for a in (0, 24):  # LivePortrait's own landmarks: 24 around each eye
            cv2.fillConvexPoly(self.eyes, cv2.convexHull(self.lp.lmk[a:a + 24].astype(np.int32)), 1.0)
        self.eyes = np.clip(cv2.GaussianBlur(cv2.dilate(self.eyes, np.ones((11, 11))), (0, 0), 2.5), 0, 1)
        self.jaw = np.zeros_like(self.eyes)
        cv2.polylines(self.jaw, [self.lp.lmk[108:145].astype(np.int32)], False, 1.0, 17)  # the outline of the face, from ear to ear
        # The pixels right at the edge of a photo are hard. When the head moves they would lie as a row of dots inside the new edge: there the render is the portrait.
        self.clean = (self.rest0 - self.photo) * (cv2.GaussianBlur(self.jaw, (0, 0), 3) * self.mask)[..., None]
        self.photo += self.clean

    def render(self, p: Pose) -> np.ndarray:
        """All of the rendered crop in the place of the portrait, without the soft edge (that comes at the end, once)."""
        with torch.no_grad():
            lp = self.lp
            crop = lp.w.parse_output(lp.w.warp_decode(lp.f_s, lp.x_s, lp.keypoints(p))["out"])[0]
        h, w = self.photo.shape[:2]
        return cv2.cvtColor(cv2.warpAffine(crop, lp.M_c2o[:2], (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), cv2.COLOR_RGB2BGR).astype(np.float32)

    def flow(self, frames: list[np.ndarray], r: tuple[slice, slice]) -> np.ndarray:
        """For each point of the last frame: how far away it was in the first. Followed from step to step, twice as large, so that small eyes are followed too."""
        big = [cv2.resize(cv2.cvtColor(np.clip(f[r], 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC) for f in frames]
        h, w = big[0].shape
        x, y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        total = np.zeros((h, w, 2), np.float32)
        for a, b in zip(big, big[1:]):
            f = self.dis.calc(b, a, None)
            total = f + cv2.remap(total, x + f[..., 0], y + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return cv2.resize(total, (w // 2, h // 2), interpolation=cv2.INTER_AREA) / 2

    def make(self, moves: dict[str, list] | list, area: list[int], fine: int, coarse: int, soft: float, eyes: bool) -> tuple[dict, np.ndarray, np.ndarray]:
        x, y, w, h = area
        r = (slice(y, y + h), slice(x, x + w))
        edge = np.zeros((h, w), np.float32)
        cv2.rectangle(edge, (14, 14 if y else -99), (w - 15, h - 15), 1.0, -1)
        keep = cv2.GaussianBlur(edge, (0, 0), 5) * self.mask[r] if eyes else self.mask[r]
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        flows, rests, names = [], [], []
        for name, steps in moves.items() if isinstance(moves, dict) else moves:
            frames, before = [self.rest0], Pose()
            for i, (weight, pose) in enumerate(steps):
                frames += [self.render(between(before, pose, u)) for u in (0.25, 0.5, 0.75, 1)]
                before = pose
                f = cv2.GaussianBlur(self.flow(frames, r), (0, 0), soft)
                for _ in range(2 if name in HEAD else 0):  # what is still beside its place after that
                    more = cv2.GaussianBlur(self.flow([cv2.remap(self.rest0[r], gx + f[..., 0], gy + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), frames[-1][r]], (slice(None), slice(None))), (0, 0), soft)
                    f = more + cv2.remap(f, gx + more[..., 0], gy + more[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                f = f * keep[..., None]
                small = np.round(cv2.resize(f, (w // coarse, h // coarse), interpolation=cv2.INTER_AREA) * 32) / 32
                f = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)  # as the page will read it: what it loses goes into `rest`
                back = lambda a: cv2.remap(a[r], gx + f[..., 0], gy + f[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                a = (self.eyes[r] * (1.0 if name == "lids" else 0.35 if name == "gaze" else 0.6 if eyes else 0.0))[..., None]  # a lid drawn out of a few pixels has streaks: there the render itself
                rest = (frames[-1][r] - back(self.rest0) * (1 - a) - back(self.photo) * a) * keep[..., None]
                rest = np.where(np.abs(rest).max(-1, keepdims=True) < 1.5, 0, rest)
                flows.append(small)
                rests.append(cv2.resize(rest, (w // fine, h // fine), interpolation=cv2.INTER_AREA))
                names.append({"move": name, "at": weight})
                print(f"{name:10s} {weight!s:12} moves up to {np.linalg.norm(small, axis=-1).max():5.1f} px, colour left: mean {np.abs(rest).mean():.2f}, most {np.abs(rest).max():.0f}")
        if "lids" in moves:  # a last layer that is always there and moves with the face
            names.append({"move": "clean", "at": 0})
            flows.append(np.zeros_like(flows[0]))
            rests.append(self.clean[r])
        return {"area": area, "flow": [w // coarse, h // coarse], "rest": [w // fine, h // fine], "keys": names}, np.stack(flows), np.stack(rests)


def main() -> None:
    portrait, who, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    free = torch.cuda.mem_get_info()[0] / 1e9
    assert free > 2.2, f"only {free:.1f} GB of the graphics card are free"
    photo = cv2.imread(portrait)
    h, w = photo.shape[:2]
    k = Keys(photo, FACES[who]["box"])
    m = np.argwhere(k.mask > 0.004)
    even = lambda a, b, n, end: (max(0, min(a // 16 * 16, end - n)), n)  # noqa: E731
    (y0, x0), (y1, x1) = m.min(0), m.max(0)
    ww, hh = (int(-(-(b - a + 17) // 16) * 16) for a, b in ((x0, x1), (y0, y1)))
    head = [int(even(x0, x1, ww, w)[0]), int(even(y0, y1, hh, h)[0]), ww, hh]
    lx, ly = k.lp.lmk[:, 0], k.lp.lmk[:, 1]
    bx, by = int(lx.min() - 24) // 8 * 8, int(ly.min() - 30) // 8 * 8
    face = [bx, by, int(-(-(lx.max() + 24 - bx) // 8) * 8), int(-(-(ly.max() + 24 - by) // 8) * 8)]
    feelings = {name: [(1, FACES[who][name])] for name in ("glad", "serious", "brows")}
    a, af, ar = k.make(HEAD, head, 1, 4, 2.2, False)
    ar = np.stack([cv2.blur(r, (3, 3)) for r in ar])  # several head keys add up, and with them their grain: bright specks above the brows and in the hair
    b, bf, br = k.make({**FACE, **feelings}, face, 1, 2, 1.0, True)
    e = k.lp.lmk[:48]
    ex, ey = int(e[:, 0].min() - 22) // 8 * 8, int(e[:, 1].min() - 22) // 8 * 8
    c, cf, cr = k.make([("gaze", [((x, y), gaze(x, y))]) for x, y in GAZE], [ex, ey, int(-(-(e[:, 0].max() + 22 - ex) // 8) * 8), int(-(-(e[:, 1].max() + 20 - ey) // 8) * 8)], 1, 2, 0.8, True)
    body = cv2.resize(k.body, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    eyes = []
    for i in (0, 24):
        (ex, ey), (ew, eh) = k.lp.lmk[i:i + 24].min(0), np.ptp(k.lp.lmk[i:i + 24], 0)
        eyes.append([round(float(v), 1) for v in (ex + ew / 2, ey + eh / 2, ew / 2 + 6, eh / 2 + 5)])
    info = {"size": [w, h], "eyes": eyes, "head": a, "face": b, "gaze": c, "body": [w // 4, h // 4]}
    text = json.dumps(info).encode()
    text += b" " * (-len(text) % 4)
    colour = lambda x: np.clip(np.round(x[..., ::-1] * 0.5) + 128, 0, 255).astype(np.uint8).tobytes()  # noqa: E731
    blocks = [af.astype(np.float16).tobytes(), bf.astype(np.float16).tobytes(), cf.astype(np.float16).tobytes(), colour(ar), colour(br), colour(cr), np.round(body * 255).astype(np.uint8).tobytes()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(gzip.compress(len(text).to_bytes(4, "little") + text + b"".join(blocks), 9, mtime=0))
    print(json.dumps(info["head"]["area"]), json.dumps(info["face"]["area"]), f"{out.name}: {out.stat().st_size / 1e6:.2f} MB, card {torch.cuda.max_memory_reserved() / 1e9:.1f} GB")
    if "--look" in sys.argv:
        look = Path(sys.argv[sys.argv.index("--look") + 1])
        look.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(look / "body.jpg"), photo * (0.25 + 0.75 * k.body[..., None]))
        cv2.imwrite(str(look / "render0.png"), k.rest0)
        for moves in (HEAD, FACE, feelings):
            for name, steps in moves.items():
                cv2.imwrite(str(look / f"render_{name}.png"), k.render(steps[-1][1]))


if __name__ == "__main__":
    main()
