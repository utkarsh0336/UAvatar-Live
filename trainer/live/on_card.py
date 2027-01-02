"""The ears of a lesson on the graphics card of this device, when that is switched on, one is there and has room; on the processor everywhere else (docs/STRICT_INTERACTION.md, L09 and L11).

Who decides is the service, each time it starts a program that hears (speech.py): `place`. The program loads its models through `Model`: a card that is full, or that fails in the
middle of a talk, costs a second and never the sentence, because the processor hears the same sound again.

    TRAINER_EAR_ON=auto         on the card when it has room and no job works there
    TRAINER_EAR_ON=card         always on the card (still with the processor behind it)
    Without it: on the processor, as before. Not yet tried on one card together with his own voice and the language model, which need their room first.
    TRAINER_CUDA_LIBS=<folder>  where the CUDA libraries lie. Without it: beside the Python from which the environment of the voice was made. Nothing is ever loaded from the network
"""
from __future__ import annotations

import glob
import os
import sys
from collections.abc import Callable
from pathlib import Path

NEEDS = {"hear": 0.9, "mixed": 0.8, "guess": 1.1}  # GB of the card for each program that hears, with some room. Measured on an RTX 3050: 0.55, 0.43 and 0.28, with the second ear of the face 0.7
NEWS: list[str] = []  # what the service has to write into its log: why a model left the card


def place(kind: str, free: Callable[[float], str], busy: Callable[[], bool], keep: float = 0.0) -> str:
    """Why this program works on the processor; "" when it may take the card. `free(GB)` says why there is no room, `busy()` whether a job works there, `keep`: room that his own voice needs."""
    asked = os.environ.get("TRAINER_EAR_ON", "").strip().lower()
    if kind not in NEEDS:
        return "it does not hear"
    if asked == "card":
        return ""
    if asked != "auto":
        return "TRAINER_EAR_ON is not set to auto or card"
    if os.environ.get("CUDA_VISIBLE_DEVICES", "0").strip() in ("", "-1"):
        return "the card is hidden"
    if not libraries():
        return "the CUDA libraries are not on this device"
    if busy():
        return "a job works on the card"
    return free(NEEDS[kind] + keep)


def libraries() -> list[str]:
    """The folders with the CUDA libraries (NVIDIA's free Python packages)."""
    if os.name != "nt":
        return ["the system"]  # there the system finds them, or the first try fails and the processor takes over
    said = os.environ.get("TRAINER_CUDA_LIBS", "").strip()
    places = said.split(os.pathsep) if said else [*sys.path, *(str(Path(p) / "Lib/site-packages") for p in (sys.prefix, sys.base_prefix))]
    return sorted({b for p in places if p for b in (*glob.glob(os.path.join(p, "nvidia", "*", "bin")), *([p] if glob.glob(os.path.join(p, "cublas64_*.dll")) else []))})


def use_libraries() -> None:
    """CTranslate2 looks for them by name when it first needs them: in PATH, and in the folders that are allowed here."""
    if os.name == "nt":
        here = [b for b in libraries() if b not in os.environ.get("PATH", "").split(os.pathsep)]
        os.environ["PATH"] = os.pathsep.join([*here, os.environ.get("PATH", "")])
        for b in here:
            os.add_dll_directory(b)


def _faster_whisper(folder: str, threads: int, device: str, kind: str):  # noqa: ANN202
    from faster_whisper import WhisperModel
    return WhisperModel(folder, cpu_threads=threads, device=device, compute_type=kind)


class Model:
    """One model of faster-whisper, as its `transcribe` and `detect_language`, on the card or on the processor."""

    def __init__(self, folder: str, threads: int, card: bool, load: Callable[[str, int, str, str], object] = _faster_whisper, sound: object = None) -> None:
        self.folder, self.threads, self.load, self.on_card = folder, threads, load, card
        self._model = None
        if card:
            try:
                use_libraries()
                self._model = load(folder, threads, "cuda", "int8_float16")
                if sound is not None:  # the libraries are loaded with the first sound, and the card takes its time for it: before the first student
                    list(self._model.transcribe(sound, language="en", beam_size=5, max_new_tokens=4, condition_on_previous_text=False, temperature=0.0)[0])
            except Exception as e:  # noqa: BLE001 - whatever the card says
                self._leaves(e)
        if self._model is None:
            self._model = load(folder, threads, "cpu", "int8")

    def _leaves(self, why: Exception) -> None:
        self.on_card, self._model = False, None
        NEWS.append(f"{Path(self.folder).name} left the graphics card for the processor ({type(why).__name__}: {str(why)[:120]})")

    def _do(self, work: Callable[[object], object]):  # noqa: ANN202
        if self.on_card:
            try:
                return work(self._model)
            except Exception as e:  # noqa: BLE001 - no room, or the driver was started anew: the same sound goes to the processor
                self._leaves(e)
                self._model = self.load(self.folder, self.threads, "cpu", "int8")
        return work(self._model)

    def transcribe(self, sound, **how):  # noqa: ANN001, ANN003, ANN201
        def whole(model):  # noqa: ANN001, ANN202
            parts, about = model.transcribe(sound, **how)
            return list(parts), about  # faster-whisper works only while the parts are read: here, so that nothing fails outside
        return self._do(whole)

    def detect_language(self, sound):  # noqa: ANN001, ANN201
        return self._do(lambda model: model.detect_language(sound))
