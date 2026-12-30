"""late_face_server.py with pictures that lie over the photo like the real ones, for frontend/scripts/verify-seams.mjs: do the live face and the still photo fit together?

    FACE=<portrait.png> python -m tests.seam_face_server <port> <dist> <seconds of a call>

A stand-in, no model: every picture is the portrait itself (512 x 512, private, never in git), changed on purpose as a face server and a line may change it: FACE_RED (1.06 = 6 % more red),
FACE_LIGHT (0.94 = darker), FACE_SOFT (blur, sigma in pixels). FACE_MOVES=1 moves the head a few pixels while he speaks and opens a dark mouth, to see whose picture is shown:
only for a made-up person. Without it all pictures are the same.
"""
from __future__ import annotations

import io
import os

import numpy as np

from . import late_face_server as late


def changed(moves: float = 0.0, k: int = 0) -> bytes:
    import cv2
    from PIL import Image
    a = np.asarray(Image.open(os.environ["FACE"]).convert("RGB").resize((512, 512)), np.float32)
    if moves:
        y, x = np.mgrid[0:512, 0:512].astype(np.float32)
        near = np.exp(-(((x - 256) / 130) ** 2 + ((y - 170) / 190) ** 2) ** 2).astype(np.float32)
        a = cv2.remap(a, (x - near * 4 * np.sin(k / 9.5)).astype(np.float32), (y - near * 3 * np.sin(k / 6.1)).astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mouth = np.clip(1.4 - np.hypot((x - 256 - 4 * np.sin(k / 9.5)) / 24, (y - 244 - 3 * np.sin(k / 6.1)) / (3 + 7 * abs(np.sin(k / 2.3)))), 0, 1)[..., None]
        a = a * (1 - mouth) + np.array((70, 25, 25), np.float32) * mouth
    a = a * float(os.environ.get("FACE_LIGHT", "0.94")) * np.array((float(os.environ.get("FACE_RED", "1.06")), 1, 1), np.float32)
    soft = float(os.environ.get("FACE_SOFT", "0.7"))
    if soft:
        a = cv2.GaussianBlur(a, (0, 0), soft)
    out = io.BytesIO()
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(out, "JPEG", quality=92)
    return out.getvalue()


class Speaks:
    """Picture k of every answer, made once."""

    def __init__(self, moves: float):
        self.made = [changed(moves, k) for k in range(120 if moves else 1)]

    def __getitem__(self, k: int) -> bytes:
        return self.made[k % len(self.made)]


if __name__ == "__main__":
    late.LISTENS, late.SPEAKS = changed(), Speaks(float(os.environ.get("FACE_MOVES", "0")))
    late.main()
