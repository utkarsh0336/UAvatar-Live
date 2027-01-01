"""Step 4: a movement or an expression, made by Wan2.2 from its first and its last pose picture and one sentence (clips_program.py), then finished (finish.py).

One job is one try, and the number of the try is the seed. The service begins the next one until a clip passes every check; the first check that failed says why this
one did not. What the video model gave is kept beside the finished clip without any loss: so it can be finished again without making it again.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image

from ..checks import result
from ..checks.clips import EDGE
from ..contract import Check, Job
from ..lists import load
from ..tools import HAND
from ..video import cv2
from . import lead, look_back
from .finish import finish

RAW = "raw.mkv"
SMALLER, ASIDE = 0.96, 0.031  # so the video model gets him when his sleeve is close to the left edge: a little smaller, and 20 of 640 pixels further right
ROOM, BESIDE = 0.05, {"talk": 0.22, "ask": 1, "point": 1, "swipe": 1}  # so much stays free around him, and to the right of him for his arm (else 0.13), as shares of the side
TIP = 0.03  # of the side of the picture: what is not higher at its edge is a fingertip

TOGETHER = "The {person} brings both hands together in front of the belly, close to the body. The right hand holds the white stylus. The feet stay. "


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    if (given / RAW).is_file():  # it was made before, and is only finished again
        shutil.copyfile(given / RAW, out / RAW)
        frames = read_raw(out / RAW)
    else:
        if "turn" in job.inputs:  # another movement that was made already, played backwards
            frames = read_raw(given / job.inputs["turn"])[::-1].copy()
        else:
            raw = out / "raw.npy"
            film(job, given, raw)
            frames = np.load(raw)
            raw.unlink()
        keep_raw(out / RAW, frames, float(job.settings["frames_per_second"]))
    files, found = finish(with_round_tips(frames), job, given, out)
    if (much := cut_off(frames)) > EDGE:
        found = [result("clip", c.name, False, much, "the teacher leaves the frame: a part of him is cut off") if c.name == "inside the frame" else c for c in found]
    return files, found


def cut_off(frames: np.ndarray) -> float:
    """How much of him ends at the window of the video model, measured like the check "inside the frame". Outside the window each column only repeats the one beside it
    (clips_program.py). Fingers go on there as stripes, and in most pictures the cut-out leaves them away: then they end in a straight cut, and nothing touches the edge."""
    most = 0
    for way in (frames, frames[:, :, ::-1], frames.transpose(0, 2, 1, 3)):  # from the left, from the right and from above
        ends = int((way[:, :, 1:] != way[:, :, :-1]).any((0, 1, 3)).argmax())
        if ends:  # else the window goes to the edge of the picture
            most = max(most, int(_him(way[:, :, ends]).sum(1).max()))
    return most / (3 * frames.shape[2])


def _him(colours: np.ndarray) -> np.ndarray:
    """Where something else than the green wall is."""
    colours = colours.astype(np.int16)
    return colours[..., 1] - np.maximum(colours[..., 0], colours[..., 2]) < 40


def with_round_tips(frames: np.ndarray) -> np.ndarray:
    """A finger that reaches a little over the left or the right edge of the picture gets a round end just before it. A hand or a sleeve there stays as it is, and the check
    "inside the frame" says no. So does what ends at the window of the video model: beyond that nothing is painted."""
    side, out = frames.shape[2], frames.copy()
    for way in (out, out[:, :, ::-1]):  # the left edge is the right one in the mirror
        if np.array_equal(way[:, :, -1], way[:, :, -2]):
            continue
        many, parts = cv2.connectedComponents(_him(way[:, :, -1]).astype(np.uint8))  # number x height: each finger over the time
        for part in range(1, many):
            rows = {i: np.flatnonzero(line == part) for i, line in enumerate(parts) if (line == part).any()}
            high = [int(r[-1] - r[0]) + 1 for r in rows.values()]
            if max(high) > TIP * side:
                continue
            long = max(4, round(0.8 * float(np.median(high))))  # so far before the edge the round end begins
            own = np.float32([(h, r.mean(), *_piece(_him(way[i][:, -1 - long]), r.mean())) for h, (i, r) in zip(high, rows.items())])
            if own[:, 2].max() > 2 * TIP * side:
                continue  # it gets much higher soon: a sleeve that only just touches the edge
            y, x = np.mgrid[:side, 1 - 4 * long:1].astype(np.float32)  # 0 is the last column
            to, end = np.clip(x / long + 1, 0, 1), np.clip((x + long) / (long - 0.5), 0, 1)
            for n, i in enumerate(rows):
                h, c, h_in, c_in = np.clip(np.median(own[max(0, n - 2):n + 3], axis=0), own[n] - 1, own[n] + 1)  # calm from picture to picture
                off = np.abs(y - c_in - (c - c_in) * to)
                keep = np.clip((((h_in + (h - h_in) * to) / 2 + 0.6) * np.sqrt(1 - end ** 2.4) - off) / 1.6 + 0.5, 0, 1)
                keep[(x <= -long) | (off > 3 * h)] = 1
                strip = way[i][:, -4 * long:]
                wall = np.median(strip[(off < 3 * h) & ~_him(strip)], axis=0)
                strip[:] = (strip * keep[..., None] + wall * (1 - keep[..., None])).round()
    return out


def _piece(column: np.ndarray, near: float) -> tuple[float, float]:
    """Of the pieces of him in one column the one next to this height: how high it is, and its middle."""
    ends = np.flatnonzero(np.diff(np.r_[False, column, False]))
    if not len(ends):
        return 0, near
    high, middle = ends[1::2] - ends[::2], (ends[1::2] + ends[::2] - 1) / 2
    n = int(np.abs(middle - near).argmin())
    return float(high[n]), float(middle[n])


def film(job: Job, given: Path, to: Path, steps: Path | None = None) -> dict:
    """The video model makes the clip, 16 pictures a second in front of the green wall. `steps`: a file in which it keeps every finished step.

    Setting "there_and_back": a clip that begins and ends in the same pose and shows something in the middle that the model has never seen, his face or a hand that points. It
    would invent another one. So it gets a picture of the middle (look_back.py), makes only the way there, and the way back is the same pictures backwards."""
    if job.settings.get("lead"):
        try:
            return _led(job, given, to)
        except lead.Unfit as no:  # his joints are not found in one of the poses: then the clip is made as without a film
            print(f"{job.item}: {no}", file=sys.stderr, flush=True)
    if job.settings.get("half_way"):
        return _two_halves(job, given, to)
    s, there = job.settings, bool(job.settings.get("there_and_back"))
    files = [given / job.inputs[name] for name in (("first",) if there else ("first", "last"))]
    if there:
        files.append(given / job.inputs["middle"] if "middle" in job.inputs else
                     look_back.make(files[0], *(given / job.inputs[n] if n in job.inputs else None for n in ("looking", "half")), given / job.inputs["front"], str(s.get("person", "person")), s["seed"], to.parent,
                                    s.get("point", 0)))
        last, back = given / job.inputs.get("last", job.inputs["first"]), s.get("back_text", "")  # the same pose at both ends
        if "low" in job.inputs:  # straight up from the hanging arm his hand flies out of the picture. So both hands come together in front of the belly first
            files.insert(1, given / job.inputs["low"])
            if s.get("both_ways"):  # down again through the same place, made and not played backwards
                return _through([*files, files[1], last], (s["frames"] + 3) // 4, job, to, TOGETHER.format(person=s.get("person", "person")) + load("movements")["add_to_every_text"], back)
            said = _through(files, (s["frames"] + 3) // 4, job, to, TOGETHER.format(person=s.get("person", "person")) + load("movements")["add_to_every_text"])
            way = np.load(to)
            np.save(to, np.concatenate([way, way[-2::-1]]))
            return said
        if s.get("both_ways"):  # the way back is made too, not the way there backwards: the judges of b saw back_2 play forward and then exactly backwards
            return _through([*files, last], (s["frames"] + 1) // 2, job, to, end=back)
    if s.get("through_middle") and "middle" in job.inputs:  # a chosen place on the way between two poses: first -> middle -> last
        return _through([files[0], given / job.inputs["middle"], files[1]], (s["frames"] + 1) // 2, job, to)
    frames = (s["frames"] + 1) // 2 if there else s["frames"]
    HAND.small.put_down()  # the finishing of the clip before: this one needs nearly the whole card
    said = HAND.ask("clips", {"text": s["text"], "first": str(files[0]), "last": str(files[1]), "frames": frames, "size": s["size"], "seed": s["seed"], "to": str(to),
                              "window": window(files, s["size"], job.item, s.get("wrong", ""))} | ({"steps": str(steps)} if steps else {}))
    if there:
        way = np.load(to)
        np.save(to, np.concatenate([way, way[-2::-1]]))
    return said


def _led(job: Job, given: Path, to: Path) -> dict:
    """The movement that a real adult has shown (lead.py), made by another model. The whole way in one piece, also there and back: the film shows its middle, nobody has to invent it."""
    s = job.settings
    first, last = given / job.inputs["first"], given / job.inputs.get("last", job.inputs["first"])
    shown, poses = lead.sticks(s["lead"], first, last, s["frames"], s["size"]), to.with_name("poses.npy")
    np.save(poses, shown)
    box, reach, room = window([first, last], s["size"], job.item, s.get("wrong", "")), lead.reaches(shown), round(ROOM * s["size"])
    box = [max(0, min(box[0], (reach[0] - room) // 16 * 16)), max(0, min(box[1], (reach[1] - room) // 16 * 16)), min(s["size"], max(box[2], -(-(reach[2] + room) // 16) * 16)), box[3]]
    HAND.small.put_down()
    try:
        return HAND.ask("clips-led", {"text": s["text"], "first": str(first), "last": str(last), "frames": s["frames"], "size": s["size"], "seed": s["seed"], "to": str(to), "window": box, "poses": str(poses)})
    finally:
        poses.unlink(missing_ok=True)


def middle_first(job: Job, given: Path) -> bool:
    """The picture of the middle that a clip needs, made before any clip: then the picture model is loaded once for all of them and the video model once after it
    (step b of prompt 14: one run, the model loaded only once). It becomes an input of the job, "middle", as film() and _two_halves() take it."""
    s = job.settings
    if "middle" in job.inputs or "turn" in job.inputs or s.get("lead") or not (s.get("half_way") or s.get("there_and_back")):
        return False
    files, room = {name: given / file for name, file in job.inputs.items() if file}, given.parent / "middle"
    room.mkdir(exist_ok=True)
    if s.get("half_way"):
        ready = files["last" if "backwards" in next(m for m in load("movements")["movements"] if m["id"] == job.item) else "first"]
        made = look_back.make_half(ready, files["writing"], files["half"], files["front"], str(s.get("person", "person")), s["seed"], room)
    else:
        made = look_back.make(files["first"], files.get("looking"), files.get("half"), files["front"], str(s.get("person", "person")), s["seed"], room, s.get("point", 0))
    shutil.copyfile(made, given / "middle.png")
    job.inputs["middle"] = "middle.png"
    return True


def _two_halves(job: Job, given: Path, to: Path) -> dict:
    """A turn between the front and the back: the video model makes it in two halves, and both know a picture of the person half turned (look_back.py). The hand and the stylus are
    whole in it, so they stay whole on the way."""
    s, files = job.settings, {name: given / file for name, file in job.inputs.items()}
    ready = files["last" if "backwards" in next(m for m in load("movements")["movements"] if m["id"] == job.item) else "first"]
    middle = files.get("middle") or look_back.make_half(ready, files["writing"], files["half"], files["front"], str(s.get("person", "person")), s["seed"], to.parent)
    return _through([files["first"], middle, files["last"]], (s["frames"] + 1) // 2, job, to)


def _through(files: list[Path], frames: int, job: Job, to: Path, begin: str = "", end: str = "") -> dict:
    """From picture to picture, so many pictures for each part. `begin`: another sentence for the first part, `end`: for the last one (the way back)."""
    HAND.small.put_down()
    s, parts, said = job.settings, [], {}
    pairs = [(a, b, tight(a, b)) for a, b in zip(files, files[1:])]
    pairs = [(with_room(a, to.with_name(f"room-{n}-a.png")), with_room(b, to.with_name(f"room-{n}-b.png")), True) if yes else (a, b, False) for n, (a, b, yes) in enumerate(pairs)]
    box = window([*files, *(file for a, b, _ in pairs for file in (a, b))], s["size"], job.item, s.get("wrong", ""))
    for n, (a, b, small) in enumerate(pairs):
        part = to.with_name(f"half-{n + 1}.npy")
        one = HAND.ask("clips", {"text": begin if begin and n == 0 else end if end and n == len(pairs) - 1 else s["text"], "first": str(a), "last": str(b), "frames": frames, "size": s["size"], "seed": s["seed"], "to": str(part), "window": box})
        said = {"seconds": said.get("seconds", 0) + one["seconds"], "memory_gb": max(said.get("memory_gb", 0), one["memory_gb"])} \
            | ({"made_at": min(said.get("made_at", one["made_at"]), one["made_at"])} if "made_at" in one else {})  # the size inside the model, if one part had to be smaller
        parts.append(back_to_his_place(np.load(part)) if small else np.load(part))
        part.unlink()
    np.save(to, np.concatenate([parts[0], *(p[1:] for p in parts[1:])]))
    return said


def tight(a: Path, b: Path) -> bool:
    """Is a sleeve close to the left edge? On the way the elbow goes out further than in the pictures, and there it would be cut off."""
    boxes = []
    for file in (a, b):
        with Image.open(file) as p:
            box = p.convert("RGBA").getchannel("A").point(lambda x: 255 * (x > 60)).getbbox()
            boxes.append(box[0] / p.width if box else 1)
    return min(boxes) < 0.075


def with_room(file: Path, to: Path) -> Path:
    """The same picture with room on both sides. He stands on the lower edge as before."""
    with Image.open(file) as p:
        pixels, side = np.asarray(p.convert("RGBA")).astype(np.float32), p.width
    pixels[..., :3] *= pixels[..., 3:] / 255  # so no colour from behind his edge comes in
    pixels = np.clip(cv2.warpAffine(pixels, np.float32([[SMALLER, 0, ASIDE * side], [0, SMALLER, (1 - SMALLER) * side]]), (side, side), flags=cv2.INTER_AREA), 0, 255)
    pixels[..., :3] = np.clip(pixels[..., :3] * 255 / np.maximum(pixels[..., 3:], 1), 0, 255)
    Image.fromarray(pixels.round().astype(np.uint8)).save(to)
    return to


def back_to_his_place(frames: np.ndarray) -> np.ndarray:
    """The pictures of a way that was made from pictures `with_room`: he gets his size and his place again. Where his elbow would go out of the picture on the way, he sways softly to
    the right, only as far as it needs. What the video model itself cut off lies at the edge afterwards too, so that the check sees it."""
    side, soft = frames.shape[2], lambda x: (lambda t: t * t * (3 - 2 * t))(np.clip(x, 0, 1))
    him = _him(frames).sum(1) >= 3  # number x width
    left = (np.where(him.any(1), him.argmax(1), side) - ASIDE * side) / SMALLER
    at = np.linspace(0, 1, len(frames))
    way = soft(at / 0.31) - soft((at - 0.56) / 0.44)
    sway = float(np.clip(((4 - left) / np.maximum(way, 0.05))[1:-1].max(initial=0), 0, ASIDE * side))  # 4 pixels stay free
    out = []
    for picture, w in zip(frames, way):
        there = np.float32([[1 / SMALLER, 0, sway * w - ASIDE * side / SMALLER], [0, 1 / SMALLER, side - side / SMALLER]])
        out.append(cv2.warpAffine(picture, there, (side, side), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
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
