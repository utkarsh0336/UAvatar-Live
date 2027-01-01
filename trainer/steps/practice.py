"""Practice mode: stand-ins instead of real work, nothing is trained. Eitan has the pictures, cut-outs and sounds of the kit, another avatar its own photos."""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import shutil
import wave
import zipfile
from collections.abc import Iterator
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from ..checks import clips, photos, problem
from ..checks.clips import GREEN
from ..contract import Check, Job, Lesson
from ..lists import load
from ..names import LESSON, MAYBE_NO_FACE
from ..settings import data
from ..video import cv2, write_clip

BAD_CLIP = "to_board_1"  # its first try is not clean, to show what happens then
STAGE, SIDE = 960, int(os.environ.get("TRAINER_PRACTICE_SIDE", 480))  # pixels: the frame of a pose and of a clip. The tests draw smaller clips
DRAWN: dict[tuple, tuple[bytes, list[Check]]] = {}  # many movements look the same here: each is drawn once in a run


def mishaps() -> bool:
    """Whether one clip fails its check and one machine drops out. The tests can switch it off."""
    return os.environ.get("TRAINER_PRACTICE_MISHAPS", "1") != "0"


def make(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    kinds = {"picture.make": _picture, "voice.make": _voice, "voice.prove": _voice, "pose.make": _pose, "clip.make": _clip, "face.film": _clip, "lesson.make": _lesson}
    return kinds.get(job.kind, _note)(job, given, out)


def _picture(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """My own photo from the nearest side stands for the missing one, turned round if it is the other side."""
    turned, faces = _turned(job.item), [p for p in job.inputs if p not in MAYBE_NO_FACE or job.item in MAYBE_NO_FACE]
    front = _front(given / job.inputs["head_front"]) if job.inputs.get("head_front") else None
    for place in (*sorted(faces, key=lambda p: abs(abs(_turned(p)) - abs(turned))), "head_front"):  # the last one is good: without it the check does not start
        picture, shows = photos.open_photo(given / job.inputs[place]), place
        if _turned(place) * turned < 0:
            picture, shows = ImageOps.mirror(picture), _mirrored(place)
        if not problem(found := photos.check(picture, shows, front)):  # every check for real, for what the stand-in really shows
            break
    picture.save(out / "picture.jpg", quality=90)
    return {"picture": "picture.jpg"}, found


def _mirrored(place: str) -> str:
    return place.replace("_left", "_LEFT").replace("_right", "_left").replace("_LEFT", "_right")


def _front(file: Path):
    """The face of the front photo, for the check "same face"."""
    picture = photos.open_photo(file) if file.is_file() else None
    return photos.face_print(picture) if picture else None


def _turned(place: str) -> int:
    """Degrees to the right. From behind it is 180."""
    angle = next((int(word) for word in place.split("_") if word.isdigit()), 180 if place.endswith("back") else 0)
    return -angle if place.endswith("left") else angle


def _voice(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    names = [v["id"] for v in load("voice")["voices"]]
    number = names.index(job.item) + 1 if job.item in names else 1
    sound = data() / f"avatars/eitan/voices/eitan-voice-{number}.mp3"
    if sound.is_file():
        (out / "voice.mp3").write_bytes(sound.read_bytes())
        return {"voice": "voice.mp3"}, []
    _tone(out / "voice.wav", 180 + 40 * number)
    return {"voice": "voice.wav"}, []


def _tone(file: Path, hertz: float) -> None:
    """Without the kit: half a second of a soft tone."""
    t = np.arange(8000) / 16000
    with wave.open(str(file), "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        w.writeframes((np.sin(2 * np.pi * hertz * t) * np.hanning(8000) * 6000).astype("<i2").tobytes())


def _pose(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    """A cut-out of the kit. Another avatar has none: its photo stands there as a card."""
    name = next(iter(job.inputs.values()))
    picture, stage = Image.open(given / name), Image.new("RGBA", (STAGE, STAGE))
    if "ready_made" in job.inputs and "A" in picture.getbands():
        stage.paste(picture.convert("RGBA"), (0, 40))  # the frame of a clip covers the stage from 0, -40 to 960, 920
    elif job.item == "face":
        stage = ImageOps.fit(picture.convert("RGBA"), (STAGE, STAGE), centering=(0.5, 0.3))
    else:
        mask = Image.new("L", (520, 760))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 519, 900), radius=60, fill=255)
        stage.paste(ImageOps.fit(picture.convert("RGB"), mask.size, centering=(0.5, 0.2)), (40, 200), mask)
    stage.save(out / "pose.png", compress_level=1)
    return {"pose": "pose.png"}, []


def _clip(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    first, last = ((given / (job.inputs.get(name) or job.inputs["first"])).read_bytes() for name in ("first", "last"))
    frames, rate, bad = job.settings["frames"], job.settings["frames_per_second"], mishaps() and job.item == BAD_CLIP and job.attempt == 1
    front = given / job.inputs["front"] if job.inputs.get("front") else None
    key, film = (hashlib.sha256(first).digest(), hashlib.sha256(last).digest(), frames, bad, front and hashlib.sha256(front.read_bytes()).digest()), out / "clip.mp4"
    if drawn := DRAWN.get(key):
        film.write_bytes(drawn[0])
    else:
        begin, end = _stage(first), _stage(last)
        write_clip(film, _pictures(begin, end, frames, rate, bad), (SIDE, 2 * SIDE), rate)
        drawn = DRAWN[key] = film.read_bytes(), clips.check(film, begin[..., :3], end[..., :3], _front(front) if front else None, people=max(1, frames - 1), faces=max(1, frames - 1))
        # every check that needs no GPU. Faces and hands only in the first and the last picture: a drawn clip fades one pose into the other,
        # and halfway two faces lie over each other, which the face check rightly takes for another person. A real clip has no such picture.
    small = Image.open(io.BytesIO(last)).convert("RGBA").resize((240, 240), Image.LANCZOS)
    small.save(out / "clip.webp", quality=85)
    if job.place != "practice":  # a real place is tried with stand-ins: the same turn backwards takes this file of the turn
        (out / "raw.mkv").write_bytes(drawn[0])
    return {"clip": "clip.mp4", "preview": "clip.webp"}, drawn[1]


def _stage(png: bytes) -> np.ndarray:
    """The pose on the green wall, and its mask as the fourth colour: so both can be mixed and moved together. Its soft edge keeps the own colour, without green."""
    picture = np.array(Image.open(io.BytesIO(png)).convert("RGBA").resize((SIDE, SIDE), Image.LANCZOS))
    picture[picture[..., 3] == 0, :3] = GREEN
    return picture


def _pictures(first: np.ndarray, last: np.ndarray, frames: int, rate: int, bad: bool) -> Iterator[np.ndarray]:
    """He breathes and sways a little, the hips stand still. One pose fades into the other. The first and the last picture are exactly the two poses."""
    both, still = np.empty((2 * SIDE, SIDE, 3), np.uint8), 0.3 if frames > 33 else 0.05  # colour above, mask below. A short clip fades all the time, or its few steps are a jump
    for i in range(frames):
        t = i / (frames - 1)
        calm, mix = math.sin(math.pi * t) ** 2, min(1.0, max(0.0, (t - still) / (1 - 2 * still)))
        sway, breath = 0.015 * SIDE * calm * math.sin(1.7 * i / rate), 0.006 * calm * math.sin(2.6 * i / rate)
        now = cv2.warpAffine(cv2.addWeighted(first, 1 - mix, last, mix, 0), np.float32([[1, -sway / SIDE, sway], [0, 1 + breath, -breath * SIDE]]), (SIDE, SIDE),
                             borderMode=cv2.BORDER_REPLICATE)
        both[:SIDE], both[SIDE:] = now[..., :3], now[..., 3:]
        if bad and 0.3 < t < 0.7:  # as if the video model had painted something into the green
            cv2.ellipse(both, (SIDE * 5 // 6, SIDE // 7), (SIDE // 7, SIDE // 10), 0, 0, 360, (150, 140, 130), -1)
        yield both


def _lesson(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    lesson(out)
    return {"lesson": LESSON}, []


def lesson(out: Path) -> None:
    """The sample lesson of the kit, with the voice of the kit."""
    sample = Lesson(**load("sample_lesson"))
    (out / LESSON).write_text(sample.model_dump_json(indent=1), "utf-8")
    for sound in sample.sounds():
        (out / sound).parent.mkdir(exist_ok=True)
        shutil.copyfile(data() / "practice" / sound, out / sound)


def _note(job: Job, given: Path, out: Path) -> tuple[dict[str, str], list[Check]]:
    (out / "practice.json").write_text(json.dumps({"practice": True, "about": f"Stands for: {job.name}. Nothing was trained."}, indent=1), "utf-8")
    if job.kind == "voice.read":  # the next job takes it under this name (steps/voice.py READING)
        with zipfile.ZipFile(out / "reading.zip", "w") as z:
            z.write(out / "practice.json", "practice.json")
        return {"sound": "reading.zip", "note": "practice.json"}, []
    return {"note": "practice.json"}, []
