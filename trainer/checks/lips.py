"""How far are the lips from the voice? Measured on a recording: the opening of the mouth in each picture against the loudness of the sound.

    python -m trainer lips <recording> [--only 0-12.5,40-61] [--crop left,top,width,height]

It prints one line, for example {"seconds": 0.02, "match": 0.83, "seen": 41.2}. More than 0: the lips come after the voice. `match` is 1 when both go up and down together;
below 0.3 the number says nothing. `seen`: so many seconds with a face in the picture. `--only`: only these seconds of the recording count, for example those of one view.
This measures the stand-in, whose mouth follows the loudness. A real mouth does not: on the first film of the real face `match` was only 0.2. For that one (prompt 14)
the moments of m, b and p have to be compared, at which the lips are closed.
The loudness is measured here on its own and not with the code of the stand-in, so that a mistake there is seen here.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..video import cv2

RATE, FINE = 16000, 100  # of the sound; so many values a second are compared
MOST = 0.5  # seconds: further apart they are not looked for
NOSE = 1  # its tip, in the face mesh
QUIET = -40.0  # decibels below the loudest moment: silence


def loud(sound: np.ndarray) -> np.ndarray:
    """The loudness, each value over 40 ms around its moment. 0 is silence, 1 the loudest."""
    total = np.concatenate([[0.0], np.cumsum((sound.astype(np.float64) / 32768) ** 2)])
    at, half = np.arange(0, len(sound), RATE // FINE), RATE // 50
    a, b = np.clip(at - half, 0, len(sound)), np.clip(at + half, 0, len(sound))
    level = np.sqrt((total[b] - total[a]) / (b - a))
    return 1 - np.maximum(20 * np.log10(np.maximum(level, 1e-9) / max(level.max(initial=0), 1e-9)), QUIET) / QUIET


def _quick(x: np.ndarray, sure: np.ndarray) -> np.ndarray:
    """Only what changes with the syllables: without the slow part of the last 0.6 seconds, which pauses and cuts bring in."""
    window = np.ones(int(0.6 * FINE) | 1)
    slow = np.convolve(np.where(sure, x, 0), window, "same") / np.maximum(np.convolve(sure.astype(float), window, "same"), 1)
    return np.where(sure, x - slow, 0)


def distance(mouth: np.ndarray, voice: np.ndarray) -> tuple[float, float]:
    """Both 100 times a second, `mouth` nan where no face is seen. (Seconds that the lips come after the voice, how well both fit there.)"""
    n = min(len(mouth), len(voice))
    sure = ~np.isnan(mouth[:n])
    if sure.sum() < 2 * FINE:
        return 0.0, 0.0
    m, v = _quick(np.nan_to_num(mouth[:n]), sure), _quick(voice[:n], np.ones(n, bool))
    most, fits = int(MOST * FINE), []
    for late in range(-most, most + 1):
        a, b, ok = m[max(0, late): n + min(0, late)], v[max(0, -late): n - max(0, late)], sure[max(0, late): n + min(0, late)]
        a, b = a[ok], b[ok]
        size = float(np.sqrt((a**2).sum() * (b**2).sum()))
        fits.append(float((a * b).sum()) / size if size else 0.0)
    best = int(np.argmax(fits))
    if 0 < best < len(fits) - 1:  # between the steps of 10 ms: the top of the curve through three points
        l, c, r = fits[best - 1: best + 2]
        between = (l - r) / (2 * (l - 2 * c + r)) if l - 2 * c + r else 0.0
    else:
        between = 0.0
    return round((best - most + between) / FINE, 3), round(fits[best], 3)


def _ffmpeg(*words: str) -> bytes:
    return subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", *words, "-"], stdin=subprocess.DEVNULL, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def _sound(file: Path) -> np.ndarray:
    # It begins with the recording: where the sound comes in later there is silence before it.
    return np.frombuffer(_ffmpeg("-i", str(file), "-vn", "-af", f"aresample={RATE}:async=1:first_pts=0", "-ac", "1", "-f", "s16le"), "<i2")


def _begins(file: Path) -> float:
    """The second of the recording at which its first picture comes: a browser begins with the sound."""
    said = _ffmpeg("-i", str(file), "-map", "0:v:0", "-c", "copy", "-frames:v", "1", "-f", "framecrc").decode()
    unit, first = re.search(r"#tb 0: (\d+)/(\d+)", said), re.search(r"^0, *-?\d+, *(-?\d+)", said, re.M)
    return int(first[1]) * int(unit[1]) / int(unit[2]) if unit and first else 0.0


def pictures(file: Path, only: list[tuple[float, float]] | None = None, crop: str = "") -> Iterator[tuple[float, np.ndarray | None]]:
    """When each picture comes, and the picture itself, if its second is wanted. One after the other: three minutes of a page are more than the main memory of a PC."""
    left, top, wide, high = map(int, crop.split(",")) if crop else (0, 0, 1 << 16, 1 << 16)
    begins, film = _begins(file), cv2.VideoCapture(str(file))
    try:
        while film.grab():
            at = begins + film.get(cv2.CAP_PROP_POS_MSEC) / 1000
            wanted = only is None or any(a <= at < b for a, b in only)
            yield at, np.ascontiguousarray(film.retrieve()[1][top: top + high, left: left + wide, ::-1]) if wanted else None
    finally:
        film.release()


def openings(film: Iterator[tuple[float, np.ndarray | None]]) -> tuple[np.ndarray, np.ndarray]:
    """When each picture comes, and how far the mouth is open in it, as a share of the face. nan: nobody looks this way, or this second is not wanted."""
    from ..live import head  # needs the small models

    times, out, near, size = [], [], None, 0.0
    for at, rgb in film:
        times.append(at)
        out.append(np.nan)
        if rgb is None:
            near = None
            continue
        picture = Image.fromarray(rgb)
        found = head.points_of(picture, near) if near is not None else None
        # A cut between two views: the face is somewhere else now, so it is searched for again.
        if found is None or size and abs(np.ptp(found[0][:, 1]) / size - 1) > 0.25:
            found = head.points_of(picture)
        near = found[1] if found else None
        if found and head.of_points(found[0], picture.width):
            p = found[0][:, :2]
            size = float(np.ptp(p[:, 1]))
            out[-1] = float(np.linalg.norm(p[head.UPPER_LIP] - p[head.LOWER_LIP]) / np.linalg.norm(p[head.FOREHEAD] - p[NOSE]))  # not the chin: it moves with the mouth
    return np.array(times), np.array(out)


def check(file: Path, only: list[tuple[float, float]] | None = None, crop: str = "") -> dict:
    voice, (times, mouth) = loud(_sound(file)), openings(pictures(file, only, crop))
    if not len(mouth) or not len(voice):
        return {"seconds": 0.0, "match": 0.0, "seen": 0.0}
    # A picture stands on the screen until the next one comes; the last one half a second at most.
    at = np.arange(len(voice)) / FINE
    seen = np.where((at >= times[0]) & (at < times[-1] + 0.5), mouth[np.clip(np.searchsorted(times, at + 1e-6, "right") - 1, 0, None)], np.nan)
    seconds, match = distance(seen, voice)
    return {"seconds": seconds, "match": match, "seen": round(float((~np.isnan(seen)).sum()) / FINE, 1)}


def main() -> None:
    a = argparse.ArgumentParser(description="The distance between the lips and the voice on a recording.")
    a.add_argument("recording", type=Path)
    a.add_argument("--only", type=lambda text: [tuple(map(float, part.split("-"))) for part in text.split(",") if part])
    a.add_argument("--crop", default="")
    v = a.parse_args()
    print(json.dumps(check(v.recording, v.only, v.crop)))


if __name__ == "__main__":
    main()
