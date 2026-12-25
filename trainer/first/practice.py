"""Practice mode: nothing is trained and nothing is charged. The results are still pictures and stand-in voices of the kit.

Its clock moves one step with every look of the runner, so that a whole training takes under a minute; hours and rupees are examples at the price of RunPod.
Two things always go wrong once, to show what happens then: a clip that fails its check, and a GPU that drops out.
"""
from __future__ import annotations

import io
import json
import random
import wave
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from ..lists import load
from ..settings import data
from .gpu import START_SECONDS, Lost, Place, Result, RunPod

GREEN = (0, 0xB1, 0x40)
BAD_CLIP, LOST_GPU = "to_board_1", "write2_1"
LOOKS_A_JOB = 6  # the runner looks twenty times a second, and a training has 110 jobs
# Which still picture of the kit stands for which group of movements, and which photo for an expression.
STILL = {"wait": "listen", "listen": "listen", "talk": "ready", "ask": "ready", "feel": "ready", "turn": "write", "write": "write", "stylus": "write",
         "back": "look_back", "point": "point", "walk": "point", "swipe": "point"}
FACE = {"listening": "head_listening", "waiting": "head_listening", "smile": "head_front", "big_smile": "head_front", "laugh": "head_front",
        "look_left": "head_45_left", "look_right": "head_45_right", "look_back": "head_45_right", "thinking": "head_looking_up"}


class Practice(Place):
    id, name, example = "practice", "Practice mode", True
    note = "Still pictures and stand-in voices of the kit. Time and rupees are examples, nothing is charged."
    usd_per_hour, most_gpus = RunPod.usd_per_hour, 8

    def __init__(self) -> None:
        self.kit = data() / "avatars/eitan"
        self.step = 0.0  # example seconds from one look to the next
        self.now = 0.0  # example seconds since the start
        self.count = 0
        self.asked: dict[str, float] = {}  # when each GPU was asked for
        self.gone: dict[str, float] = {}  # when it dropped out
        self.work: dict[str, tuple[dict, float]] = {}  # its job, and when that ends

    # --- GPUs ---
    def start(self, gpus: int, jobs: list[dict]) -> None:
        self.step = self.step or (START_SECONDS + sum(j["seconds"] for j in jobs) / gpus) / max(60, LOOKS_A_JOB * len(jobs))
        for _ in range(gpus):
            self.count += 1
            self.asked[f"GPU {self.count}"] = self.now

    def gpus(self) -> list[str]:
        self.now += self.step
        return [g for g, t in self.asked.items() if g not in self.gone and self.now >= t + START_SECONDS]

    def used(self) -> tuple[float, float]:
        return self.now, sum(self.gone.get(g, self.now) - t for g, t in self.asked.items())

    def give(self, gpu: str, job: dict, folder: Path) -> None:
        length = job["seconds"] * random.Random(job["id"]).uniform(0.7, 1.3)
        lost = job["item"] == LOST_GPU and len(job["tries"]) == 1
        self.work[gpu] = (job, self.now + length * (0.4 if lost else 1))

    def result(self, gpu: str) -> Result | None:
        job, end = self.work[gpu]
        if self.now < end:
            return None
        del self.work[gpu]
        if job["item"] == LOST_GPU and len(job["tries"]) == 1:
            self.gone[gpu] = self.now
            raise Lost
        return Result(self._make(job))

    # --- results ---
    def _make(self, job: dict) -> dict[str, bytes]:
        kind, item = job["kind"], job["item"]
        if kind == "picture":
            return {".jpg": _jpeg(self._photo(item))}
        if kind == "pose":
            return {".jpg": _jpeg(self._frame({"ready": "ready", "face": "face", "aside": "point"}.get(item.removeprefix("pose_"), "write")))}
        if kind == "clip":
            group = {m["id"]: m["group"] for m in load("movements")["movements"]}.get(item)
            both = self._frame(STILL[group] if group else FACE.get(item, "head_neutral"))
            if item == BAD_CLIP and sum(not t["lost"] for t in job["tries"]) == 1:  # the video model painted something into the green
                ImageDraw.Draw(both).ellipse((330, 20, 460, 120), fill=(150, 140, 130))
            return {".jpg": _jpeg(both)}
        if kind == "voice":
            number = [v["id"] for v in load("voice")["voices"]].index(item.removeprefix("voice_")) + 1
            sound = self.kit / f"voices/eitan-voice-{number}.mp3"
            return {".mp3": sound.read_bytes()} if sound.is_file() else {".wav": _tone(180 + 40 * number)}
        return {".json": json.dumps({"practice": True, "about": f"Stands for: {job['name']}. Nothing was trained."}, indent=1).encode()}

    def _photo(self, name: str) -> Image.Image:
        file = self.kit / f"photos/{name}.png"
        if file.is_file():
            return Image.open(file).convert("RGB")
        plain = Image.new("RGB", (1024, 1024), (222, 222, 218))
        plain.paste(figure := _figure(plain.size), (0, 0), figure)
        return plain

    @cached_property
    def _frames(self) -> dict[str, Image.Image]:
        return {}

    def _frame(self, name: str) -> Image.Image:
        """A teacher on green above, the mask below: the form in which clips are stored. 480 pixels wide."""
        if name not in self._frames:
            cutout, closeup = self.kit / f"cutouts/{name}.png", self.kit / f"photos/{'board_closeup' if name == 'face' else name}.png"
            if cutout.is_file():
                stage = Image.new("RGBA", (960, 960))  # the frame of the final clip covers the stage from 0, -40 to 960, 920
                stage.paste(Image.open(cutout).convert("RGBA"), (0, 40))
            elif closeup.is_file():
                stage = Image.open(closeup).convert("RGBA").resize((960, 960))
            else:
                stage = _figure((960, 960))
            stage = stage.resize((480, 480), Image.LANCZOS)
            both = Image.new("RGB", (480, 960), GREEN)
            both.paste(stage, (0, 0), stage)
            both.paste(stage.getchannel("A").convert("RGB"), (0, 480))
            self._frames[name] = both
        return self._frames[name].copy()


def _figure(size: tuple[int, int]) -> Image.Image:
    """Without the kit, for example in the tests on GitHub: a plain drawn figure."""
    w, h = size
    picture = Image.new("RGBA", size)
    pen = ImageDraw.Draw(picture)
    pen.ellipse((w * 0.36, h * 0.16, w * 0.64, h * 0.5), fill=(205, 170, 150, 255))
    pen.rounded_rectangle((w * 0.22, h * 0.54, w * 0.78, h * 1.2), radius=w // 8, fill=(120, 150, 200, 255))
    return picture


def _jpeg(picture: Image.Image) -> bytes:
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=90, subsampling=0)
    return out.getvalue()


def _tone(hertz: float) -> bytes:
    """Without the kit: half a second of a soft tone instead of a voice."""
    t = np.arange(8000) / 16000
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.sin(2 * np.pi * hertz * t) * np.hanning(8000) * 6000).astype("<i2").tobytes())
    return out.getvalue()
