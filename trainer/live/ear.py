"""The ear of the two programs that speak: what faster-whisper understands in a sentence that was just made, and when each word is spoken. On the processor."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np

from ..checks.voice import missing, understood
from .sound import slower_rate, times, without_pauses

RATE = 16000


class Ear:
    def __init__(self, models: Path) -> None:
        from faster_whisper import WhisperModel
        # The second and larger one hears again where the first misses a word: often the ear is wrong, not the voice.
        self.models = [WhisperModel(str(models / name), device="cpu", compute_type="int8", cpu_threads=8) for name in ("whisper-base.en", "whisper-small.en")
                       if (models / name / "model.bin").is_file()]

    def words(self, model, sound: np.ndarray) -> list[tuple[str, float, float]]:
        parts, _ = model.transcribe(sound, language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False, word_timestamps=True, temperature=0.0)
        out: list[tuple[str, float, float]] = []
        for w in (w for p in parts for w in p.words or ()):
            if out and not w.word.startswith(" "):  # “3” and “.7” are one word
                out[-1] = (out[-1][0] + w.word, out[-1][1], float(w.end))
            else:
                out.append((w.word.strip(), float(w.start), float(w.end)))
        return out

    def compare(self, sound: np.ndarray, rate: int, text: str, names: Iterable[str] = ()) -> dict:
        """`text` as the page writes it, with its signs. "words": when each of its words begins, and how long it lasts."""
        seconds, small, best = len(sound) / rate, slower_rate(sound, rate, RATE), None
        for model in self.models:
            heard = self.words(model, small)
            said = " ".join(w for w, _, _ in heard)
            share = understood(text, said, names)
            if best is None or share > best["understood"]:
                best = {"heard": said, "understood": round(share, 4), "missing": missing(text, said, names), "words": without_pauses(times(text, heard, seconds), sound, rate)}
            if share == 1:
                break
        return best or {"heard": "", "understood": 0.0, "missing": [], "words": []}
