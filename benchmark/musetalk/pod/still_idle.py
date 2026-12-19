"""Neutral listening idle built from the existing InfiniteTalk base clip (fallback until dedicated neutral footage exists).

Why: the base clip is Nancy SPEAKING. Even with MuseTalk closing the mouth, looping or walking through it shows
speech head bobs, brow raises and jaw motion (owner's review 2026-12-12). This idle instead HOLDS one calm frame
(closed lips, eyes open) and adds only what a still listener does:
  * blinks at irregular times, using Nancy's own closed-eye pixels from a real blink in the clip, aligned (ECC)
    onto the anchor frame and blended with a feathered eye mask;
  * breathing and a very slow head drift: sub-pixel to ~1 px displacement of the person only (the static
    background never moves), driven by slowly varying sines with random phases, so nothing repeats.
No slow motion, no reversed frames, no loop: every frame is produced at native 25 fps from a fresh random state.

After a reply, `settle` walks forward through the closed-mouth listening frames until one is close to the anchor,
then crossfades over a few frames into the hold. Speech starts from the anchor, so there is no pose jump.
"""
from __future__ import annotations

import math
import random

import cv2
import numpy as np

FPS = 25


def _small(img: np.ndarray) -> np.ndarray:
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (112, 56), interpolation=cv2.INTER_AREA).astype(np.float32)


class StillIdle:
    """Shared, read-only assets (built once per avatar). Per-session state lives in StillIdleState."""

    def __init__(self, frames: list[np.ndarray], anchor: int, blink: list[int], face_box: list[int],
                 encode, close_thr: float | None = None):
        self.frames, self.anchor, self.encode = frames, anchor, encode
        self.n = len(frames)
        h, w = frames[0].shape[:2]
        S = np.array([_small(f) for f in frames])
        self.D = np.stack([np.abs(S - S[i]).mean((1, 2)) for i in range(len(S))])  # row by row (memory)
        steps = np.array([self.D[i, i + 1] for i in range(self.n - 1)])
        self.close_thr = close_thr or float(np.percentile(steps, 90)) * 1.4
        A = frames[anchor]
        self.A = A.astype(np.float32)

        # Eye mask from the face box (Nancy's eyes sit at about 24 % / 72 % of its width, 32 % of its height).
        x1, y1, x2, y2 = face_box
        fw, fh = x2 - x1, y2 - y1
        eye_m = np.zeros((h, w), np.float32)
        self.eyes = [(int(x1 + 0.24 * fw), int(y1 + 0.32 * fh)), (int(x1 + 0.72 * fw), int(y1 + 0.32 * fh))]
        for c in self.eyes:
            cv2.ellipse(eye_m, c, (int(0.17 * fw), int(0.085 * fh)), 0, 0, 360, 1.0, -1)
        self.eye_mask = cv2.GaussianBlur(eye_m, (0, 0), 0.03 * fw)[..., None]

        # Blink patches: each blink frame warped onto the anchor (affine ECC on the upper face, eyes excluded).
        roi = (slice(max(0, y1 - 10), int(y1 + 0.62 * fh)), slice(max(0, x1 - 10), min(w, x2 + 10)))
        ga = cv2.cvtColor(A, cv2.COLOR_BGR2GRAY).astype(np.float32)
        tmask = ((eye_m[roi] < 0.05) * 255).astype(np.uint8)
        ring = (cv2.GaussianBlur(eye_m, (0, 0), 0.06 * fw) > 0.05) & (eye_m < 0.05)
        self.blink: list[np.ndarray] = []
        self.blink_align_cc: list[float] = []
        for j in blink:
            gj = cv2.cvtColor(frames[j], cv2.COLOR_BGR2GRAY).astype(np.float32)
            warp = np.eye(2, 3, dtype=np.float32)
            try:
                cc, warp = cv2.findTransformECC(ga[roi], gj[roi], warp, cv2.MOTION_AFFINE,
                                                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), tmask, 5)
            except cv2.error:
                cc = 0.0
            self.blink_align_cc.append(float(cc))
            # warp maps anchor-ROI coordinates to frame-j-ROI coordinates; shift it to full-frame coordinates.
            ox, oy = roi[1].start, roi[0].start
            full = warp.astype(np.float64).copy()
            full[:, 2] += full[:, :2] @ np.array([-ox, -oy]) + np.array([ox, oy])
            wj = cv2.warpAffine(frames[j], full, (w, h), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                                borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
            gain = (A[ring].astype(np.float32).mean(0) + 1) / (wj[ring].mean(0) + 1)  # match skin tone at the seam
            self.blink.append(wj * gain)

        # Person mask for breathing/drift: pixels that move anywhere in the clip, filled and feathered.
        g = np.array([cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in frames[:: max(1, self.n // 50)]], np.float32)
        moving = (g.std(0) > 4).astype(np.uint8)
        moving = cv2.morphologyEx(moving, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
        cnts, _ = cv2.findContours(moving, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        person = np.zeros((h, w), np.uint8)
        if cnts:
            cv2.drawContours(person, [max(cnts, key=cv2.contourArea)], -1, 1, -1)
        cv2.rectangle(person, (x1, y1), (x2, y2), 1, -1)
        self.person = cv2.GaussianBlur(person.astype(np.float32), (0, 0), 12)
        head = np.zeros((h, w), np.float32)
        cv2.ellipse(head, ((x1 + x2) // 2, (y1 + y2) // 2), (int(0.75 * fw), int(0.75 * fh)), 0, 0, 360, 1.0, -1)
        self.head = cv2.GaussianBlur(head, (0, 0), 0.25 * fw) * self.person
        ys, xs = np.where(self.person > 0.01)
        self.roi = (slice(max(0, ys.min() - 4), min(h, ys.max() + 5)), slice(max(0, xs.min() - 4), min(w, xs.max() + 5)))
        ey, ex = np.where(self.eye_mask[..., 0] > 0.002)
        self.eroi = (slice(ey.min(), ey.max() + 1), slice(ex.min(), ex.max() + 1))
        gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
        self.gx, self.gy = gx[self.roi], gy[self.roi]
        self.person_r, self.head_r = self.person[self.roi], self.head[self.roi]
        self.near = [j for j in range(self.n) if self.D[j, anchor] <= self.close_thr]


class StillIdleState:
    BLINK_SEQ = 6  # frames per blink (240 ms): 4 closed/closing source frames, then two reopening frames
    FADE = 6       # frames of the post-reply crossfade into the hold

    def __init__(self, si: StillIdle, seed: int | None = None):
        self.si = si
        self.rng = random.Random(seed)
        self.t = 0.0
        r = self.rng
        self.breath = [r.uniform(3.6, 4.8), r.uniform(0, 2 * math.pi)]
        self.drift = [(r.uniform(0.35, 0.6), r.uniform(7, 13), r.uniform(0, 6.3)),
                      (r.uniform(0.2, 0.4), r.uniform(15, 23), r.uniform(0, 6.3))]
        self.next_blink = self.t + r.uniform(1.5, 3.5)
        self.blink_k = -1
        self.mode, self.cur, self.fade, self.walked = "hold", si.anchor, 0, 0
        self.fade_from: np.ndarray | None = None

    # ---- transitions ----
    def settle_from(self, base: int) -> None:
        """A reply ended at forward frame `base`: walk to a frame near the anchor, then crossfade into the hold."""
        self.mode, self.cur, self.walked = "settle", base % self.si.n, 0

    def speech_base(self) -> int:
        return self.si.anchor if self.mode == "hold" else self.cur

    # ---- per tick ----
    def _blink_alpha_patch(self) -> tuple[float, np.ndarray] | None:
        if self.blink_k < 0:
            if self.t >= self.next_blink:
                self.blink_k = 0
            else:
                return None
        k, B = self.blink_k, self.si.blink
        self.blink_k += 1
        if self.blink_k >= self.BLINK_SEQ:
            self.blink_k = -1
            gap = max(1.2, self.rng.gammavariate(2.5, 4.2 / 2.5))
            self.next_blink = self.t + (0.35 if self.rng.random() < 0.12 else gap)  # occasional double blink
        # Lids close within one frame (as in real blinks), stay closed, then reopen over two frames.
        # No 50 % blend while closing: blending open and closed eyes shows a double iris.
        if k < len(B):
            return 1.0, B[k]
        return (0.6 if k == len(B) else 0.3), B[-1]

    def _hold_frame(self) -> np.ndarray:
        si, t = self.si, self.t
        img = si.A
        bp = self._blink_alpha_patch()
        if bp is not None:
            a, patch = bp
            img = si.A.copy()
            e = si.eroi
            m = si.eye_mask[e] * a
            img[e] = si.A[e] * (1 - m) + patch[e] * m
        period, ph = self.breath
        by = 0.55 * math.sin(2 * math.pi * t / period + ph)          # breathing: chest/shoulders and head rise
        hx = sum(a * math.sin(2 * math.pi * t / p + q) for a, p, q in self.drift)
        hy = 0.5 * sum(a * math.cos(2 * math.pi * t / p + q) for a, p, q in self.drift)
        mx = si.gx - hx * si.head_r
        my = si.gy - by * si.person_r - hy * si.head_r
        out = np.clip(img, 0, 255).astype(np.uint8)  # background stays exactly the anchor's pixels
        out[si.roi] = np.clip(cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, 255)
        return out

    def next(self) -> tuple[bytes | None, int, np.ndarray | None]:
        """Advance one 40 ms tick. Returns (jpeg or None, base index for speech, raw frame or None).
        jpeg None means: send the cached listening frame at `base` (settle walk)."""
        si = self.si
        self.t += 1 / FPS
        if self.mode == "settle":
            if si.D[self.cur, si.anchor] <= si.close_thr or self.walked >= 30:
                self.mode, self.fade = "fade", 0
                self.fade_from = si.frames[self.cur].astype(np.float32)
            else:
                self.cur = (self.cur + 1) % si.n
                self.walked += 1
                return None, self.cur, None
        if self.mode == "fade":
            self.fade += 1
            a = self.fade / self.FADE
            hold = self._hold_frame().astype(np.float32)
            img = np.clip(self.fade_from * (1 - a) + hold * a, 0, 255).astype(np.uint8)
            if self.fade >= self.FADE:
                self.mode = "hold"
            return si.encode(img), self.cur if a < 0.5 else si.anchor, img
        img = self._hold_frame()
        return si.encode(img), si.anchor, img
