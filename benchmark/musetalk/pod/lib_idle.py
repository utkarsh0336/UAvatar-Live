"""Cached "alive" idle for the live call: plays pre-rendered silent-behaviour segments (idle / listening / thinking).

The segments are rendered OFFLINE (benchmark/liveportrait/build_idle_library.py) from Nancy's calm anchor frame, so a
call costs no extra GPU work: this player only sends cached JPEGs. Every segment starts and ends at the neutral anchor
pose; the player picks the next segment at random (never one of the last few), and when the conversation state changes
it waits for a frame close to neutral (at most MAX_WAIT frames) and crossfades into a segment of the new state.

After a reply, StillIdleState's settle walk and crossfade are reused unchanged; the crossfade now lands on the
library's current frame instead of the static hold. Speech always starts from the anchor pose (speech_base).
"""
from __future__ import annotations

import collections
import json
import random
from pathlib import Path

import cv2
import numpy as np

from still_idle import FPS, StillIdle, StillIdleState

XFADE = 5      # frames of crossfade when switching state mid-segment
MAX_WAIT = 12  # frames to wait for a near-neutral frame before switching anyway (0.48 s)


class IdleLibrary:
    def __init__(self, root: Path, encode, log=print):
        meta = json.loads((root / "index.json").read_text())
        self.segments: list[dict] = []
        for s in meta["segments"]:
            cap = cv2.VideoCapture(str(root / s["file"]))
            jpegs = []
            while True:
                ok, img = cap.read()
                if not ok:
                    break
                jpegs.append(encode(img))
            near = np.zeros(len(jpegs), bool)
            for a, b in s.get("near", []):
                near[a:b] = True
            self.segments.append({"state": s["state"], "jpegs": jpegs, "near": near, "file": s["file"]})
        self.by_state = collections.defaultdict(list)
        for i, s in enumerate(self.segments):
            self.by_state[s["state"]].append(i)
        frames = sum(len(s["jpegs"]) for s in self.segments)
        log(f"idle library: {len(self.segments)} segments, {frames / FPS:.0f} s "
            f"({', '.join(f'{k} {len(v)}' for k, v in self.by_state.items())})")


EYE_OPEN_TOL = 15.0   # mean abs eye-region difference to the anchor (0-255) that still counts as "eyes open"


class LibraryIdleState(StillIdleState):
    def __init__(self, si: StillIdle, lib: IdleLibrary, seed: int | None = None):
        super().__init__(si, seed)
        self.lib = lib
        self.want = "idle"
        self.recent: collections.deque[int] = collections.deque(maxlen=4)
        self.seg = self._pick("idle")
        self.k = 0
        self.wait = 0
        self.xf: tuple[np.ndarray, int] | None = None   # (from image, frames done)
        # Where a post-reply walk may stop: close to the anchor AND eyes open like the anchor's. A stop on a blinking
        # frame makes the crossfade show ghost lids.
        e, m = si.eroi, si.eye_mask[si.eroi]
        a = si.frames[si.anchor].astype(np.float32)[e]
        eye = np.array([float((np.abs(f.astype(np.float32)[e] - a) * m).sum() / m.sum() / 3) for f in si.frames])
        self.stop_ok = (si.D[:, si.anchor] <= si.close_thr) & (eye <= EYE_OPEN_TOL)
        if not self.stop_ok.any():
            self.stop_ok[si.anchor] = True

    FADE = 10  # 400 ms post-reply crossfade

    def settle_from(self, base: int) -> None:
        """A reply ended at forward frame `base`. The cached frames come from speaking footage, so a long walk over
        them shows lip movement; a direct crossfade from a far pose ghosts. Walk toward the nearest near-anchor frame
        in whichever direction is shorter (median 15 frames vs 29 forward-only), then crossfade into the library."""
        super().settle_from(base)
        n = self.si.n
        near = self.stop_ok
        fwd = next((k for k in range(n) if near[(base + k) % n]), n)
        back = next((k for k in range(n) if near[(base - k) % n]), n)
        self.step = 1 if fwd <= back else -1

    def next(self):
        if self.mode == "settle":
            si = self.si
            if self.stop_ok[self.cur] or self.walked >= 30:
                self.walked = 30           # let StillIdleState.next() start the fade from here
                return super().next()
            self.t += 1 / FPS
            self.cur = (self.cur + self.step) % si.n
            self.walked += 1
            return None, self.cur, None
        if self.mode != "hold":
            return super().next()
        self.t += 1 / FPS
        jpeg, img = self._advance()
        return jpeg, self.si.anchor, img

    def set_presence(self, state: str) -> None:
        if state in self.lib.by_state:
            self.want = state
            self.wait = 0

    def _pick(self, state: str) -> int:
        pool = self.lib.by_state.get(state) or self.lib.by_state["idle"]
        fresh = [i for i in pool if i not in self.recent] or pool
        i = self.rng.choice(fresh)
        self.recent.append(i)
        return i

    def _decode(self, jpeg: bytes) -> np.ndarray:
        return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)

    def _advance(self) -> tuple[bytes | None, np.ndarray | None]:
        """One library frame: (jpeg, raw image or None when the jpeg can be sent as is)."""
        seg = self.lib.segments[self.seg]
        if self.k >= len(seg["jpegs"]):                   # segment ended at neutral: chain the next one
            self.seg, self.k = self._pick(self.want), 0
            seg = self.lib.segments[self.seg]
        elif seg["state"] != self.want and self.xf is None:
            self.wait += 1
            if seg["near"][self.k] or self.wait >= MAX_WAIT:  # leave at a near-neutral frame
                self.xf = (self._decode(seg["jpegs"][self.k]).astype(np.float32), 0)
                self.seg, self.k, self.wait = self._pick(self.want), 0, 0
                seg = self.lib.segments[self.seg]
        jpeg = seg["jpegs"][self.k]
        self.k += 1
        if self.xf is not None:
            src, i = self.xf
            i += 1
            a = i / XFADE
            img = np.clip(src * (1 - a) + self._decode(jpeg).astype(np.float32) * a, 0, 255).astype(np.uint8)
            self.xf = None if i >= XFADE else (src, i)
            return self.si.encode(img), img
        return jpeg, None

    def _hold_frame(self) -> np.ndarray:
        # used by the post-reply crossfade: land on the library's current frame
        jpeg, img = self._advance()
        return img if img is not None else self._decode(jpeg)
