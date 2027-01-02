"""The ear of the two programs that speak: what faster-whisper understands in a sentence that was just made, and when each word is spoken. Which model hears which language
stands in trainer/languages.py. A language without an ear on this device is never given to the English one: then nobody has heard the sentence, and it says so."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

from .. import languages
from ..checks.voice import missing, understood
from . import on_card
from .sound import slower_rate, times, without_pauses
from .spoken import tongue

RATE = 16000


def whisper(folder: Path, threads: int = 8):  # noqa: ANN201 - a model of faster-whisper
    return on_card.Model(str(folder), threads, languages.ear_device()["device"] == "cuda", sound=np.zeros(RATE, np.float32))


class Ear:
    """`load`: what makes a model out of a folder. A test gives a stand-in of the same form: `transcribe(sound, language=…, …)` → (parts, about)."""

    def __init__(self, models: Path, load: Callable[[Path], object] = whisper) -> None:
        self.folder, self.load = models, load
        self._there: dict[str, list] = {}
        self.models = self.of("en")

    def of(self, language: str) -> list:
        """The models for this language, loaded when it is heard for the first time. The second and larger one hears again where the first misses a word: often the ear is
        wrong, not the voice."""
        if language not in self._there:
            self._there[language] = [self.load(folder) for folder in languages.ear_folders(language, self.folder)]
        return self._there[language]

    def words(self, model, sound: np.ndarray, language: str = "en") -> list[tuple[str, float, float]]:
        parts, _ = model.transcribe(sound, language=language, beam_size=5, vad_filter=False, condition_on_previous_text=False, word_timestamps=True, temperature=0.0)
        out: list[tuple[str, float, float]] = []
        for w in (w for p in parts for w in p.words or ()):
            if out and not w.word.startswith(" "):  # “3” and “.7” are one word
                out[-1] = (out[-1][0] + w.word, out[-1][1], float(w.end))
            else:
                out.append((w.word.strip(), float(w.start), float(w.end)))
        return out

    def compare(self, sound: np.ndarray, rate: int, text: str, names: Iterable[str] = ()) -> dict:
        """`text` as the page writes it, with its signs. "words": when each of its words begins, and how long it lasts. "checked" False: there is no ear for this language
        here, the times are estimated and nobody knows whether every word is there."""
        seconds, small, best, language = len(sound) / rate, slower_rate(sound, rate, RATE), None, tongue(text)
        for model in self.of(language):
            heard = self.words(model, small, language)
            said = " ".join(w for w, _, _ in heard)
            share = understood(text, said, names)
            if best is None or share > best["understood"]:
                best = {"heard": said, "understood": round(share, 4), "missing": missing(text, said, names), "words": without_pauses(times(text, heard, seconds), sound, rate), "checked": True}
            if share == 1:
                break
        if best is None and language != "en":
            return {"heard": "", "understood": 0.0, "missing": [], "words": without_pauses(times(text, [], seconds), sound, rate), "checked": False}
        return best or {"heard": "", "understood": 0.0, "missing": [], "words": [], "checked": False}
