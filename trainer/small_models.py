"""The small model files of the checks. The setup loads each once, compares its checksum, and keeps it in the private folder: never in git.

All of them are free for commercial use: YuNet (MIT), SFace (Apache 2.0) and the MediaPipe networks of opencv_zoo (Apache 2.0) and of Google (Apache 2.0).
They run with OpenCV on the processor. 69 MB in all.
"""
from __future__ import annotations

import hashlib
import io
import urllib.request
import zipfile
from functools import cache
from pathlib import Path

from .files import write
from .settings import big

ZOO = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
MESH_BUNDLE = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
# name: checksum, where it comes from, what it does. The face mesh lies in a bundle of Google: the bundle has a checksum of its own.
FILES = {
    "face_detection_yunet_2023mar.onnx": ("8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4", ZOO + "face_detection_yunet/", "finds faces"),
    "face_recognition_sface_2021dec.onnx": ("0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79", ZOO + "face_recognition_sface/", "compares faces"),
    "face_landmarks_detector.tflite": ("c7d54204ce0448474c7f3fa9af494787c0965cbdd6f20fc72867e43046bd43d5", MESH_BUNDLE, "the side of the head"),
    "person_detection_mediapipe_2023mar.onnx": ("47fd5599d6fa17608f03e0eb0ae230baa6e597d7e8a2c8199fe00abea55a701f", ZOO + "person_detection_mediapipe/", "finds the body"),
    "pose_estimation_mediapipe_2023mar.onnx": ("9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f", ZOO + "pose_estimation_mediapipe/", "shoulders, hips, feet"),
    "palm_detection_mediapipe_2023feb.onnx": ("78ff51c38496b7fc8b8ebdb6cc8c1abb02fa6c38427c6848254cdaba57fcce7c", ZOO + "palm_detection_mediapipe/", "finds hands"),
    "handpose_estimation_mediapipe_2023feb.onnx": ("db0898ae717b76b075d9bf563af315b29562e11f8df5027a1ef07b02bef6d81c", ZOO + "handpose_estimation_mediapipe/", "says if it is a hand"),
}
BUNDLE_SHA = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"


def file(name: str) -> Path | None:
    """The file on this device, None if it is missing or not the one that was expected."""
    path = big("models") / name
    return path if path.is_file() and _right(str(path), path.stat().st_size, path.stat().st_mtime_ns, FILES[name][0]) else None


@cache
def _right(path: str, size: int, changed: int, sha: str) -> bool:
    """Its checksum, once for each state of the file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() == sha


def missing() -> list[str]:
    return [name for name in FILES if not file(name)]


def load() -> str:
    """Loads what is missing. A file whose checksum is wrong is not kept."""
    wanted, broken = missing(), []
    for name in wanted:
        sha, address, _ = FILES[name]
        try:
            if address == MESH_BUNDLE:
                bundle = urllib.request.urlopen(address, timeout=60).read()
                if hashlib.sha256(bundle).hexdigest() != BUNDLE_SHA:
                    raise OSError("the bundle is not the one that was expected")
                found = zipfile.ZipFile(io.BytesIO(bundle)).read(name)
            else:
                found = urllib.request.urlopen(address + name, timeout=60).read()
            if hashlib.sha256(found).hexdigest() != sha:
                raise OSError("the file is not the one that was expected")
            write(big("models") / name, found)
        except (OSError, KeyError, zipfile.BadZipFile) as e:
            broken.append(f"{name} ({e})")
    if broken:
        return f"could not all be loaded: {', '.join(broken)}. These checks say “not checked” until the next setup"
    return "are there" if not wanted else f"loaded, {len(wanted)} files"
