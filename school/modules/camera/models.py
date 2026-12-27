"""The two small models that count in the browser, and where they lie on this PC. They are never in git: `python -m school.modules.camera fetch` loads them once,
from the official source that Google's MediaPipe pages name, and checks every byte against its SHA-256. The pages get them from this service, never from the internet.

- people: EfficientDet-Lite0 (int8), finds the people in a picture. Apache-2.0.
- arms: Pose Landmarker Lite (BlazePose GHUM), finds shoulders, elbows and wrists of one person. Apache-2.0. Its model card says it is made for one person
  in a picture, so the page gives it one person at a time: the part of the picture that the first model found.
"""
from __future__ import annotations

import hashlib
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from school.settings import home


@dataclass(frozen=True)
class Model:
    name: str
    file: str
    url: str
    sha256: str
    size: int
    licence: str
    card: str


MODELS = {
    "people": Model("people", "efficientdet_lite0_int8.tflite",
                    "https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0/resolve/main/efficientdet_lite0_int8.tflite",
                    "0720bf247bd76e6594ea28fa9c6f7c5242be774818997dbbeffc4da460c723bb", 4602795, "Apache-2.0",
                    "https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0"),
    "arms": Model("arms", "pose_landmarker_lite.task",
                  "https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite/resolve/main/pose_landmarker_lite.task",
                  "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a", 5777746, "Apache-2.0",
                  "https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite"),
}

_checked: dict[str, tuple[float, bool]] = {}


def folder() -> Path:
    """Shared by all sessions of this PC; a server names its own with UAVATAR_CAMERA_MODELS."""
    return Path(os.environ.get("UAVATAR_CAMERA_MODELS") or home() / "camera-models")


def path(name: str) -> Path:
    return folder() / MODELS[name].file


def good(name: str) -> bool:
    """The file is there and is exactly the one of the official source. Checked once for each change of the file."""
    file = path(name)
    try:
        stamp = file.stat().st_mtime
    except OSError:
        return False
    if _checked.get(name, (None, False))[0] != stamp:
        _checked[name] = (stamp, hashlib.sha256(file.read_bytes()).hexdigest() == MODELS[name].sha256)
    return _checked[name][1]


def ready() -> bool:
    return all(good(n) for n in MODELS)


def fetch() -> list[str]:
    """Loads what is missing. A file whose hash is wrong is thrown away and never used."""
    done = []
    folder().mkdir(parents=True, exist_ok=True)
    for name, model in MODELS.items():
        if good(name):
            continue
        part = path(name).with_suffix(".part")
        with urllib.request.urlopen(model.url, timeout=120) as answer, part.open("wb") as out:  # noqa: S310 - a fixed https address
            while chunk := answer.read(1 << 16):
                out.write(chunk)
                if out.tell() > model.size * 2:
                    break
        if hashlib.sha256(part.read_bytes()).hexdigest() != model.sha256:
            part.unlink(missing_ok=True)
            raise RuntimeError(f"{model.file}: the loaded file is not the expected one. It was thrown away.")
        part.replace(path(name))
        done.append(model.file)
    return done
