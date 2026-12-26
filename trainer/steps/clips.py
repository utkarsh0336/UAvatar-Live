"""Step 4: a movement or an expression, made by Wan2.2 from its first and its last pose picture and one sentence (clips_program.py), then finished (finish.py).

One job is one try, and the number of the try is the seed. The service begins the next one until a clip passes every check; the first check that failed says why this
one did not. What the video model gave is kept beside the finished clip without any loss: so it can be finished again without making it again.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..contract import Check, Job
from ..lists import load
from ..tools import HAND
from ..video import cv2
from . import look_back
from .finish import finish

RAW = "raw.mkv"
MOVE = 0.0375  # so far to the right he stands for the video model when his sleeve is close to the left edge (24 of 640 pixels)
ROOM, BESIDE = 0.05, {"talk": 0.22, "ask": 0.22, "point": 1, "swipe": 1}  # so much stays free around him, and to the right of him for his arm (else 0.13), as shares of the side

TOGETHER = "The {person} brings both hands together in front of the belly, close to the body. The right hand holds the white stylus. The feet stay. "


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    if (given / RAW).is_file():  # it was made before, and is only finished again
        shutil.copyfile(given / RAW, out / RAW)
        return finish(read_raw(out / RAW), job, given, out)
    if "turn" in job.inputs:  # another movement that was made already, played backwards
        frames = read_raw(given / job.inputs["turn"])[::-1].copy()
        keep_raw(out / RAW, frames, float(job.settings["frames_per_second"]))
        return finish(frames, job, given, out)
    raw = out / "raw.npy"
    film(job, given, raw)
    frames = np.load(raw)
    raw.unlink()
    keep_raw(out / RAW, frames, float(job.settings["frames_per_second"]))
    return finish(frames, job, given, out)


def film(job: Job, given: Path, to: Path, steps: Path | None = None) -> dict:
    """The video model makes the clip, 16 pictures a second in front of the green wall. `steps`: a file in which it keeps every finished step.

    Setting "there_and_back": a clip that begins and ends in the same pose and shows something in the middle that the model has never seen, his face or a hand that points. It
    would invent another one. So it gets a picture of the middle (look_back.py), makes only the way there, and the way back is the same pictures backwards."""
    if job.settings.get("half_way"):
        return _two_halves(job, given, to)
    s, there = job.settings, bool(job.settings.get("there_and_back"))
    files = [given / job.inputs[name] for name in (("first",) if there else ("first", "last"))]
    if there:
        files.append(given / job.inputs["middle"] if "middle" in job.inputs else
                     look_back.make(files[0], *(given / job.inputs[n] if n in job.inputs else None for n in ("looking", "half")), given / job.inputs["front"], str(s.get("person", "person")), s["seed"], to.parent,
                                    s.get("point", 0)))
        if "low" in job.inputs:  # straight up from the hanging arm his hand flies out of the picture. So both hands come together in front of the belly first
            files.insert(1, given / job.inputs["low"])
            said = _through(files, (s["frames"] + 3) // 4, job, to, TOGETHER.format(person=s.get("person", "person")) + load("movements")["add_to_every_text"])
            way = np.load(to)
            np.save(to, np.concatenate([way, way[-2::-1]]))
            return said
    frames = (s["frames"] + 1) // 2 if there else s["frames"]
    HAND.small.put_down()  # the finishing of the clip before: this one needs nearly the whole card
    said = HAND.ask("clips", {"text": s["text"], "first": str(files[0]), "last": str(files[1]), "frames": frames, "size": s["size"], "seed": s["seed"], "to": str(to),
                              "window": window(files, s["size"], job.item, s.get("wrong", ""))} | ({"steps": str(steps)} if steps else {}))
    if there:
        way = np.load(to)
        np.save(to, np.concatenate([way, way[-2::-1]]))
    return said


def _two_halves(job: Job, given: Path, to: Path) -> dict:
    """A turn between the front and the back: the video model makes it in two halves, and both know a picture of the person half turned (look_back.py). The hand and the stylus are
    whole in it, so they stay whole on the way."""
    s, files = job.settings, {name: given / file for name, file in job.inputs.items()}
    ready = files["last" if "backwards" in next(m for m in load("movements")["movements"] if m["id"] == job.item) else "first"]
    middle = files.get("middle") or look_back.make_half(ready, files["writing"], files["half"], files["front"], str(s.get("person", "person")), s["seed"], to.parent)
    return _through([files["first"], middle, files["last"]], (s["frames"] + 1) // 2, job, to)


def _through(files: list[Path], frames: int, job: Job, to: Path, begin: str = "") -> dict:
    """From picture to picture, so many pictures for each part. `begin`: another sentence for the first part."""
    HAND.small.put_down()
    s, parts, said = job.settings, [], {}
    pairs = [(a, b, room(a, b)) for a, b in zip(files, files[1:])]
    pairs = [(moved(a, by, to.with_name(f"moved-{n}-a.png")), moved(b, by, to.with_name(f"moved-{n}-b.png")), by) if by else (a, b, 0) for n, (a, b, by) in enumerate(pairs)]
    box = window([*files, *(file for a, b, _ in pairs for file in (a, b))], s["size"], job.item, s.get("wrong", ""))
    for n, (a, b, by) in enumerate(pairs):
        part = to.with_name(f"half-{n + 1}.npy")
        one = HAND.ask("clips", {"text": begin if begin and n == 0 else s["text"], "first": str(a), "last": str(b), "frames": frames, "size": s["size"], "seed": s["seed"], "to": str(part), "window": box})
        said = {"seconds": said.get("seconds", 0) + one["seconds"], "memory_gb": max(said.get("memory_gb", 0), one["memory_gb"])}
        parts.append(back_to_his_place(np.load(part), by * s["size"]))
        part.unlink()
    np.save(to, np.concatenate([parts[0], *(p[1:] for p in parts[1:])]))
    return said


def room(a: Path, b: Path) -> float:
    """How far to the right both pictures go before the video model gets them, as a share of the side: on the way the elbow goes out further than in the pictures, and at the left
    edge it would be cut off. 0 when there is room enough on the left, or none on the right."""
    boxes = []
    for file in (a, b):
        with Image.open(file) as p:
            box = p.convert("RGBA").getchannel("A").point(lambda x: 255 * (x > 60)).getbbox()
            boxes.append((box[0] / p.width, 1 - box[2] / p.width) if box else (1, 0))
    left, right = min(x[0] for x in boxes), min(x[1] for x in boxes)
    return MOVE if left < 2 * MOVE and right > MOVE + 0.005 else 0


def moved(file: Path, by: float, to: Path) -> Path:
    with Image.open(file) as p:
        p = p.convert("RGBA")
        new = Image.new("RGBA", p.size)
        new.paste(p, (round(by * p.width), 0))
        new.save(to)
    return to


def back_to_his_place(frames: np.ndarray, by: float) -> np.ndarray:
    """The pictures of a way on which he stood `by` pixels too far to the right. The first and the last one go back by all of it. In between he stays only as far to the right as
    his elbow needs: a small, soft sway."""
    if not by:
        return frames
    colours, soft = frames.astype(np.int16), lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))
    him = ((colours[..., 1] - np.maximum(colours[..., 0], colours[..., 2])) < 40).sum(1) >= 3  # number x width: columns in which something else than the green wall is
    left = np.where(him.any(1), him.argmax(1), frames.shape[2])
    at = np.linspace(0, 1, len(frames))
    sway = soft(at / 0.31) - soft((at - 0.56) / 0.44)
    needs = (by + 4 - left)[1:-1] / (by * np.maximum(sway[1:-1], 0.05))  # 4 pixels stay free
    share = float(np.clip(needs.max(initial=0), 0, 1))
    out = [cv2.warpAffine(p, np.float32([[1, 0, -by * (1 - share * w)], [0, 1, 0]]), p.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) for p, w in zip(frames, sway)]
    return np.stack(out)


def window(files: list[Path], size: int, item: str, wrong: str = "") -> list[int]:
    """Where in the picture this clip happens: left, top, right, bottom, in steps of 16. The rest is green wall. Without it a clip takes a good part less time, and nothing
    else changes. When his arm had no room the last time, he gets the whole picture."""
    boxes = []
    for file in files:
        with Image.open(file) as p:
            box, side = p.convert("RGBA").getchannel("A").point(lambda a: 255 * (a > 60)).getbbox(), p.width
        boxes.append([edge / side for edge in box] if box else [0, 0, 1, 1])
    if "frame" in wrong:
        return [0, 0, size, size]
    group = next((m["group"] for m in load("movements")["movements"] if m["id"] == item), "")
    left, top, right = min(b[0] for b in boxes) - ROOM, min(b[1] for b in boxes) - ROOM, max(b[2] for b in boxes) + BESIDE.get(group, 0.13)
    low, high = (lambda x: 16 * math.floor(size * max(0, x) / 16)), (lambda x: 16 * math.ceil(size * min(1, x) / 16))
    return [low(left), low(top), high(right), size]


def keep_raw(file: Path, frames: np.ndarray, rate: float) -> None:
    """Every colour stays exactly as it is (FFV1): about a tenth of the plain numbers."""
    size = f"{frames.shape[2]}x{frames.shape[1]}"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", size, "-r", str(rate), "-i", "-", "-c:v", "ffv1", "-pix_fmt", "gbrp", str(file)],
                   input=frames.tobytes(), check=True, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def read_raw(file: Path) -> np.ndarray:
    """The pictures as the video model made them: number x height x width x 3, RGB."""
    from ..video import cv2

    film = cv2.VideoCapture(str(file))
    size = int(film.get(cv2.CAP_PROP_FRAME_HEIGHT)), int(film.get(cv2.CAP_PROP_FRAME_WIDTH)), 3
    film.release()
    said = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(file), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return np.frombuffer(said, np.uint8).reshape(-1, *size)
