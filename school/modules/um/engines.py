"""Which models the service really uses, for the page "AI Configuration". Every one that is `used` stands in the code at the place named here (tests/test_um.py looks);
`later` are those of docs/avatar-trainer/MODELS.md that are planned and not built: the page says so. No measurement stands here."""
from __future__ import annotations

from typing import Literal, NamedTuple

from pydantic import BaseModel

from school.settings import REPO


class Used(NamedTuple):
    name: str  # empty: no model at all, our own search in the books
    licence: str
    where: Literal["service", "pc", "gpu", "device"]  # in this service; on the PC of the Avatar Trainer; on a rented graphics card; in the browser of the classroom
    file: str
    mark: str  # what stands in that file


ENGINES: dict[str, tuple[list[Used], list[tuple[str, str]]]] = {
    "mind": ([Used("", "", "service", "school/modules/knowledge/find.py", "SPEAKER: Speaker = Extract()"),
              Used("Qwen3.5-4B", "Apache 2.0", "pc", "trainer/live/knowledge.py", "qwen3.5:4b")], []),
    "ears": ([Used("Whisper base.en, small.en", "MIT", "pc", "trainer/live/ear.py", '"whisper-base.en", "whisper-small.en"')],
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


def missing() -> list[str]:
    """What this file says and the code does not: for the test."""
    return [f"{key}: {u.mark} is not in {u.file}" for key, (used, _) in ENGINES.items() for u in used if u.mark not in (REPO / u.file).read_text("utf-8")]
