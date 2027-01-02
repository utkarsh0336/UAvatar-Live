"""Which models the service really uses, for the page "AI Configuration". Every one that is `used` stands in the code at the place named here (tests/test_um.py looks);
`later` are those of docs/avatar-trainer/MODELS.md that are planned and not built: the page says so. No measurement stands here."""
from __future__ import annotations

import os
import re
from typing import Literal, NamedTuple

from pydantic import BaseModel

from school.settings import REPO
from trainer import languages as tongues
from trainer.lists import load


class Used(NamedTuple):
    name: str  # empty: no model at all, our own search in the books
    licence: str
    where: Literal["service", "pc", "gpu", "device"]  # in this service; on the PC of the Avatar Trainer; on a rented graphics card; in the browser of the classroom
    file: str
    mark: str  # what stands in that file


ENGINES: dict[str, tuple[list[Used], list[tuple[str, str]]]] = {
    "mind": ([Used("", "", "service", "school/modules/knowledge/find.py", "SPEAKER: Speaker = Extract()"),
              Used("Qwen3.5-4B", "Apache 2.0", "pc", "trainer/live/knowledge.py", "qwen3.5:4b")], []),
    "ears": ([Used("Whisper base.en, small.en", "MIT", "pc", "trainer/voice_models.py", '"whisper-small.en/model.bin"')],
             [("Whisper large-v3-turbo", "MIT"), ("ivrit-ai whisper-large-v3-turbo", "Apache 2.0")]),
    "voice": ([Used("VoxCPM2", "Apache 2.0", "pc", "trainer/live/speech.py", "VoxCPM2"), Used("Kokoro", "Apache 2.0", "pc", "trainer/voice_models.py", "kokoro-v1.0.onnx")],
              [("Chatterbox Multilingual", "MIT")]),
    "picture": ([Used("SoulX-FlashHead", "Apache 2.0", "gpu", "trainer/live/face.py", "SoulX-FlashHead Model_Pro"), Used("SoulX-FlashTalk-14B", "Apache 2.0", "gpu", "trainer/gpu/speaking.py", "SoulX-FlashTalk-14B")],
                []),
    "camera": ([Used("NanoDet-Plus-m", "Apache 2.0", "device", "school/modules/camera/models.py", "NanoDet-Plus-m"), Used("MediaPipe BlazePose", "Apache 2.0", "device", "school/modules/camera/models.py", "BlazePose")], []),
}


class Model(BaseModel):
    name: str
    licence: str
    where: str = ""


class Engine(BaseModel):
    key: str
    used: list[Model]
    later: list[Model]


def engines() -> list[Engine]:
    return [Engine(key=key, used=[Model(name=u.name, licence=u.licence, where=u.where) for u in used], later=[Model(name=n, licence=lic) for n, lic in later]) for key, (used, later) in ENGINES.items()]


NONE = "none"


def chosen() -> dict[str, str]:
    """Which models this service would use now, as its settings and the lists of trainer/data say: {"answers": "qwen3.5:4b", "ear he": "none", ...}. "none": nothing is set, and it is done
    without a model (the search in the books answers; the program draws the drawings of a lesson from their numbers; the class reads and types). Only names: no key and no address.
    Who gets a rented card for the live face is a rule of the machines (module 15), not a setting, and has its own lines in the log."""
    from school.modules.camera import models as camera
    from school.modules.knowledge import meaning, mind
    listed = {m["id"]: m["name"] for m in load("models")["models"]}
    voices = {"own": listed["voice"], "kokoro": listed["voice-practice"], "windows": "the voice of Windows"}
    face = listed["live-face"] if os.environ.get("TRAINER_FACE", "").strip() else "the drawn stand-in" if os.environ.get("CLASSROOM_FACE") == "practice" else NONE
    looks = [camera.MODELS[name].file.removesuffix(".onnx") for name in ("people", "arms", "heads") if camera.good(name)] if camera.ready() else []
    return {"answers": _name(mind.mind()), "search": _name(meaning.chosen()), **{f"ear {c}": _ear(c) for c in tongues.CODES}, **{f"voice {c}": ", ".join(voices.get(v, v) for v in tongues.voices(c)) or NONE for c in tongues.CODES},
            "face": face, "pictures": listed["pictures"], "drawings": NONE, "camera": ", ".join(looks) or NONE}


def _name(model: object | None) -> str:
    """The name is typed by hand into a setting: one that looks like an address, or holds a key, is not repeated."""
    name = str(getattr(model, "name", "")) if model else NONE
    return name if re.fullmatch(r"[\w.-]+(/[\w.-]+)?(:[\w.-]+)?", name) and len(name) <= 80 else "a model whose name is not shown"


def _ear(language: str) -> str:
    """The ears in the order in which they are asked. One that nobody has loaded yet hears nothing, and that is said too."""
    named = ", ".join(e.folder for e in tongues.ears(language)) or NONE
    return f"{named}, not on this computer" if tongues.missing_ear(language) else named


def missing() -> list[str]:
    """What this file says and the code does not: for the test."""
    return [f"{key}: {u.mark} is not in {u.file}" for key, (used, _) in ENGINES.items() for u in used if u.mark not in (REPO / u.file).read_text("utf-8")]
