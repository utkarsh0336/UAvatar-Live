"""The small models that look in the browser, and where they lie on this PC. They are never in git: `python -m school.modules.camera fetch` loads them once
(school/setup does it too), and every byte is checked against its SHA-256. The pages get them from this service, never from the internet.

- people: NanoDet-Plus-m 1.5x (416), finds the people in a picture. OpenCV Zoo; code and weights Apache-2.0 (from RangiLyu/nanodet, Apache-2.0).
- arms: the pose network of MediaPipe (BlazePose), finds shoulders, elbows and wrists of one person at a time. OpenCV Zoo; code and weights Apache-2.0 (Google).
  Module 1 checks photos with the same file.
- heads: YuNet, finds a face and five points of it (eyes, tip of the nose, corners of the mouth): from them comes where a head is turned to (attention.py), and nothing else.
  It knows nobody, and no print of a face is made. Only loaded where that is allowed. OpenCV Zoo; code and weights MIT (Shiqi Yu). Counting works without it.

They run in the browser with onnxruntime-web (MIT). Not with @mediapipe/tasks-vision: version 1.5.0 reports its use to a server of Google every minute
(https://odml.pa.googleapis.com/v1/log in vision_bundle.mjs), and we found no switch for that. Here nothing goes to another company.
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


ZOO, CARD = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/", "https://github.com/opencv/opencv_zoo/tree/main/models/"
MODELS = {
    "people": Model("people", "object_detection_nanodet_2022nov.onnx", ZOO + "object_detection_nanodet/object_detection_nanodet_2022nov.onnx",
                    "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186", 3800954, "Apache-2.0", CARD + "object_detection_nanodet"),
    "arms": Model("arms", "pose_estimation_mediapipe_2023mar.onnx", ZOO + "pose_estimation_mediapipe/pose_estimation_mediapipe_2023mar.onnx",
                  "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f", 5557238, "Apache-2.0", CARD + "pose_estimation_mediapipe"),
    "heads": Model("heads", "face_detection_yunet_2023mar.onnx", ZOO + "face_detection_yunet/face_detection_yunet_2023mar.onnx",
                   "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", 232589, "MIT", CARD + "face_detection_yunet"),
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
    """What counting needs. "heads" is only for who looks at the lesson."""
    return good("people") and good("arms")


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
