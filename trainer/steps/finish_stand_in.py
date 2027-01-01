"""Stands for the three networks that finish a clip (finish_program.py), where there is no card: TRAINER_CLIPS_STAND_IN=1. The same questions and the same kind of answers, made
with plain sums on the processor, in seconds instead of half an hour. So a practice of the clip way comes to its end.

It sees the person by the colour of the wall, a little too large and without fine edges, as a network does; it does not find movements between two pictures but mixes them; and
it follows what is white. Practice only: it proves the way, and nothing that it makes is a clip for a class.
"""
from __future__ import annotations

import json
import os
import sys
import time

import cv2
import numpy as np


def masks(m: dict) -> np.ndarray:
    def one(picture: np.ndarray) -> np.ndarray:
        rgb = picture.astype(np.int16)
        solid = (rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2]) < 50).astype(np.uint8) * 255
        solid = cv2.dilate(cv2.morphologyEx(solid, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)), np.ones((3, 3), np.uint8))
        return cv2.GaussianBlur(solid, (0, 0), 2)
    return np.stack([one(p) for p in np.load(m["pictures"], mmap_mode="r")])


def between(m: dict) -> np.ndarray:
    layers, out = np.load(m["layers"], mmap_mode="r"), []
    for t in m["times"]:
        a = min(int(t), len(layers) - 1)
        part = t - a if a + 1 < len(layers) else 0.0
        out.append(layers[a].copy() if part < 1e-3 else (layers[a].astype(np.float32) * (1 - part) + layers[a + 1].astype(np.float32) * part).round().astype(np.uint8))
    return np.stack(out)


def follow(m: dict) -> np.ndarray:
    def one(picture: np.ndarray) -> np.ndarray:
        rgb = picture.astype(np.int16)
        return ((rgb.min(-1) > 195) & (np.ptp(rgb, axis=-1) < 25)).astype(np.uint8) * 255
    return np.stack([one(p) for p in np.load(m["pictures"], mmap_mode="r")])


DO = {"masks": masks, "between": between, "follow": follow}


def answer(m: dict) -> dict:
    began = time.monotonic()
    np.save(m["to"], DO[m["do"]](m))
    return {"seconds": round(time.monotonic() - began, 1), "memory_gb": 0.0}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers

    def say(said: dict) -> None:
        to_caller.write(json.dumps(said) + "\n")
        to_caller.flush()

    say({"ready": True, "gpu": "stand-in on the processor"})
    for line in sys.stdin:
        try:
            out = answer(json.loads(line))
        except Exception as e:  # noqa: BLE001 - one bad clip must not end the program
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
        say(out)


if __name__ == "__main__":
    main()
