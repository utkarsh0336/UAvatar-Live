"""Uniform HD output for the live call: every outgoing frame (LivePortrait idle clip or FlashHead speech, both 512)
is enlarged to `size` and given the REAL fine texture of Nancy's high-resolution portrait (840 px native face crop),
warped by optical flow onto the current face and used only where the warped portrait matches the frame (an open
mouth / teeth keep their own pixels). The same function runs on idle and speech, so the whole call has one look.
No generative upscaler: no invented skin. CPU (OpenCV), ~25-35 ms a frame, run on a thread pool."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np


class DetailHD:
    def __init__(self, ref_hd: np.ndarray, size: int = 1024, src: int = 512, sharpen: float = 0.15, threads: int = 8):
        self.size, self.src, self.sh, self.k = size, src, sharpen, size / src
        ref_hd = cv2.resize(ref_hd, (size, size), interpolation=cv2.INTER_LANCZOS4 if ref_hd.shape[0] < size else cv2.INTER_AREA)
        ry = cv2.cvtColor(ref_hd, cv2.COLOR_BGR2YCrCb)[..., 0].astype(np.float32)
        self.sig = 2.0 * self.k  # texture band: everything a 512 frame cannot hold, plus its own finest band
        self.rb = cv2.GaussianBlur(ry, (0, 0), self.sig)
        self.rdet = ry - self.rb
        r_small = cv2.resize(ry, (src, src), interpolation=cv2.INTER_AREA)
        self.g0 = cv2.GaussianBlur(r_small, (0, 0), 2.0).clip(0, 255).astype(np.uint8)
        self.rb_small = cv2.GaussianBlur(r_small, (0, 0), 2.0)
        g = np.arange(size, dtype=np.float32)
        self.gx, self.gy = np.meshgrid(g, g)
        self.pool = ThreadPoolExecutor(threads)

    def one(self, f: np.ndarray) -> np.ndarray:
        if f.shape[0] != self.src:
            f = cv2.resize(f, (self.src, self.src), interpolation=cv2.INTER_AREA)
        dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        fy_s = cv2.cvtColor(f, cv2.COLOR_BGR2YCrCb)[..., 0].astype(np.float32)
        fb_s = cv2.GaussianBlur(fy_s, (0, 0), 2.0)
        flow = dis.calc(fb_s.clip(0, 255).astype(np.uint8), self.g0, None)
        wb_s = cv2.remap(self.rb_small, flow[..., 0] + self.gx[:self.src, :self.src],
                         flow[..., 1] + self.gy[:self.src, :self.src], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        c_s = np.clip(1 - (np.abs(cv2.GaussianBlur(fb_s - wb_s, (0, 0), 2.5)) - 5) / 10, 0, 1)
        S = (self.size, self.size)
        flow = cv2.resize(flow, S, interpolation=cv2.INTER_LINEAR) * self.k
        c = cv2.resize(c_s, S, interpolation=cv2.INTER_LINEAR)
        up = cv2.resize(f, S, interpolation=cv2.INTER_CUBIC)
        y = cv2.cvtColor(up, cv2.COLOR_BGR2YCrCb)
        fy = y[..., 0].astype(np.float32)
        fb = cv2.GaussianBlur(fy, (0, 0), self.sig)
        fdet = fy - fb
        wd = cv2.remap(self.rdet, self.gx + flow[..., 0], self.gy + flow[..., 1], cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_REFLECT)
        det = (1 - c) * fdet * (1 + self.sh) + c * np.where(np.abs(wd) > np.abs(fdet), wd, fdet)
        y[..., 0] = np.clip(fb + det, 0, 255).astype(np.uint8)
        return cv2.cvtColor(y, cv2.COLOR_YCrCb2BGR)

    def __call__(self, frames) -> list:
        return list(self.pool.map(self.one, frames))
