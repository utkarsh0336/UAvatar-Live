"""Stands for the video model in the tests of the whole way of a clip: the same question and answer as steps/clips_program.py, and the clip is the first picture going over into
the last. Nothing is loaded. Never a clip for a class."""
from __future__ import annotations

import json
import os
import sys

import numpy as np
from PIL import Image


def picture(file: str, size: int) -> np.ndarray:
    with Image.open(file) as p:
        cut = p.convert("RGBA")
    wall = Image.new("RGBA", cut.size, (0, 177, 64, 255))
    wall.alpha_composite(cut)
    return np.asarray(wall.convert("RGB").resize((size, size), Image.BICUBIC), np.float32)


if __name__ == "__main__":
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    out.write('{"ready": true, "gpu": "drawn"}\n')
    out.flush()
    for line in sys.stdin:
        m = json.loads(line)
        first, last = picture(m["first"], m["size"]), picture(m.get("last") or m["first"], m["size"])
        np.save(m["to"], np.stack([(first * (1 - t) + last * t).round().astype(np.uint8) for t in np.linspace(0, 1, m["frames"])]))
        out.write(json.dumps({"seconds": 0.1, "memory_gb": 0.0}) + "\n")
        out.flush()
