"""late_face_server.py with pictures that lie over the photo like the real ones, for frontend/scripts/verify-seams.mjs: do the live face and the still photo fit together?

    FACE=<portrait.png> python -m tests.seam_face_server <port> <dist> <seconds of a call>

A stand-in, no model: every picture is the portrait itself (512 x 512, private, never in git), changed on purpose as a face server and a line may change it: FACE_RED (1.06 = 6 % more red),
FACE_LIGHT (0.94 = darker), FACE_SOFT (blur, sigma in pixels). FACE_MOVES=1 moves the head a few pixels while he speaks and opens a dark mouth, to see whose picture is shown:
only for a made-up person. Without it all pictures are the same. FACE_FILM=<private folder with 00000.jpg ...>: recorded pictures of the real model instead, unchanged; every answer
shows the same ones, so the lips do not fit the words.
"""
from __future__ import annotations

import io
import os
from pathlib import Path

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


class Film:
    """Recorded pictures there and back again, the first six mixed with the portrait as the real server does it."""

    def __init__(self, folder: Path):
        from PIL import Image
        files = [f.read_bytes() for f in sorted(folder.glob("*.jpg"))]
        self.all = files + files[-2:0:-1]
        self.portrait = Image.open(os.environ["FACE"]).convert("RGB").resize((512, 512), Image.LANCZOS)
        self.listens = self.jpeg(self.portrait)
        self.first = [self.jpeg(Image.blend(Image.open(io.BytesIO(files[k])).convert("RGB"), self.portrait, (6 - k) / 7)) for k in range(6)]

    @staticmethod
    def jpeg(picture) -> bytes:
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=95)
        return out.getvalue()

    def __getitem__(self, k: int) -> bytes:
        return self.first[k] if k < 6 else self.all[k % len(self.all)]


if __name__ == "__main__":
    if film := os.environ.get("FACE_FILM"):
        late.SPEAKS = Film(Path(film))
        late.LISTENS = late.SPEAKS.listens
    else:
        late.LISTENS, late.SPEAKS = changed(), Speaks(float(os.environ.get("FACE_MOVES", "0")))
    late.main()
