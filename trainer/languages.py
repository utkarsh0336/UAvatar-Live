"""The languages of the AI teacher, and who hears and speaks each of them (trainer/data/languages.json): one list for the avatar's service and for the service of the school.

An ear is a folder with a model for faster-whisper, a voice one of "own", "kokoro", "windows". Both are chosen by the language, in the file or for one device:
    TRAINER_EAR_HE=whisper-he        another folder, several with a comma, or off
    TRAINER_VOICE_HE=windows         another order of the voices, or off
    TRAINER_EAR_ON=card              the ears work on the graphics card. auto: in a lesson, when it has room (live/on_card.py). Without it: on the processor
A model that is not on this device is never loaded by itself: `missing_ear` says which one it is, how large, under which licence, and that it needs the owner's yes.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from .lists import load
from .settings import big


@dataclass(frozen=True)
class EarModel:
    folder: str
    source: str
    gb: float
    licence: str
    yes: bool  # the owner has said yes to loading it


@dataclass(frozen=True)
class Tongue:
    code: str
    name: str  # in the language itself
    called: str  # in English
    dir: str
    ears: tuple[EarModel, ...]
    voices: tuple[str, ...]
    voice_heard: bool  # somebody has listened to the own voice in this language


@cache
def all_() -> tuple[Tongue, ...]:
    return tuple(Tongue(row["code"], row["name"], row["called"], row["dir"], tuple(EarModel(e["folder"], e["from"], e["gb"], e["licence"], e["yes"]) for e in row["ears"]), tuple(row["voices"]), row["voice_heard"])
                 for row in load("languages")["languages"])


CODES: tuple[str, ...] = tuple(t.code for t in all_())


def of(code: str) -> Tongue:
    """One that we do not know is treated as English."""
    return next((t for t in all_() if t.code == code), all_()[0])


def _chosen(what: str, code: str) -> list[str] | None:
    said = os.environ.get(f"TRAINER_{what}_{code.upper()}", "").strip()
    return None if not said else [] if said == "off" else [s.strip() for s in said.split(",") if s.strip()]


def ears(code: str) -> tuple[EarModel, ...]:
    """The ears that are chosen for this language, whether they are here or not."""
    if code not in CODES:
        return ()
    chosen = _chosen("EAR", code)
    known = {e.folder: e for t in all_() for e in t.ears}
    return of(code).ears if chosen is None else tuple(known.get(f) or EarModel(f, "", 0, "", True) for f in chosen)


def ear_folders(code: str, models: Path | None = None) -> list[Path]:
    """Those that lie on this device."""
    models = models or big("models")
    return [models / e.folder for e in ears(code) if (models / e.folder / "model.bin").is_file()]


def missing_ear(code: str, models: Path | None = None) -> EarModel | None:
    """The ear that somebody has to load before this language is understood here. None: one is there, or it was switched off."""
    return None if ear_folders(code, models) else next(iter(ears(code)), None)


def only_talk(code: str) -> dict:
    """Of Hindi and Spanish, which a student can only talk in: {"voices", "kokoro", "reads"}. Empty for every other."""
    return load("languages")["talk"].get(code, {}) if code != "about" else {}


def voices(code: str) -> tuple[str, ...]:
    if code not in CODES and not only_talk(code):
        return ()
    chosen = _chosen("VOICE", code)
    if chosen is None and code not in CODES:
        return tuple(only_talk(code)["voices"])
    return of(code).voices if chosen is None else tuple(chosen)


def ear_device() -> dict[str, str]:
    """How faster-whisper is loaded."""
    return {"device": "cuda", "compute_type": "int8_float16"} if os.environ.get("TRAINER_EAR_ON", "") == "card" else {"device": "cpu", "compute_type": "int8"}
