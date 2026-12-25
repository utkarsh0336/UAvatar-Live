"""The check of a voice: which of the words of a sentence are understood, with faster-whisper.

The setup is that of backend/uav_backend/speech.py: English, on the processor, int8. faster-whisper is not one of the packages of the service: it runs
where the voice is made (prompt 11). Where it cannot run, the check says so. On the laptop Windows blocks its library ctranslate2 (Smart App Control).
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from difflib import SequenceMatcher
from functools import cache
from pathlib import Path

from ..contract import Check
from ..settings import big
from . import limit, result

MODEL = "whisper-base.en"  # a CTranslate2 folder in the private folder of models, as https://huggingface.co/Systran/faster-whisper-base.en gives it
NUMBERS = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten"}


def words(text: str) -> list[str]:
    """Small letters, without signs; a single figure becomes its word, as the hearing writes either."""
    return [NUMBERS.get(w, w) for w in re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))]


def understood(said: str, heard: str) -> float:
    """The share of the words of `said` that come back in `heard`, in the same order. 1.0: all of them."""
    mine, back = words(said), words(heard)
    if not mine:
        return 1.0
    return sum(block.size for block in SequenceMatcher(None, mine, back, autojunk=False).get_matching_blocks()) / len(mine)


def missing(said: str, heard: str) -> list[str]:
    """The words that did not come back. A live sentence with one of them is made again before it is played (prompt 11)."""
    mine, back = words(said), words(heard)
    found = {i for block in SequenceMatcher(None, mine, back, autojunk=False).get_matching_blocks() for i in range(block.a, block.a + block.size)}
    return [w for i, w in enumerate(mine) if i not in found]


@cache
def _model():
    """faster-whisper with the model of this device, or None. Loaded once."""
    folder = big("models") / MODEL
    if not (folder / "model.bin").is_file():
        return None
    try:
        from faster_whisper import WhisperModel
        return WhisperModel(str(folder), device="cpu", compute_type="int8")
    except (ImportError, OSError):  # not installed, or its library is blocked
        return None


def hear(sound: Path) -> str | None:
    """What faster-whisper understands in a sound file. None: it cannot run on this device."""
    model = _model()
    if model is None:
        return None
    segments, _ = model.transcribe(str(sound), language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False, without_timestamps=True)
    return " ".join(s.text for s in segments).strip()


def check(sentences: Iterable[tuple[Path, str]], hearing: Callable[[Path], str | None] = hear) -> Check:
    """The test sentences of a voice: (sound, the words that it should say). All words of all sentences count together."""
    total = heard_right = 0.0
    worst = ("", 1.0)
    for sound, said in sentences:
        back = hearing(sound)
        if back is None:
            return result("voice", "understood words", None, None, "Not checked: faster-whisper cannot run on this device")
        share, count = understood(said, back), len(words(said))
        total, heard_right = total + count, heard_right + share * count
        worst = min(worst, (said, share), key=lambda w: w[1])
    if not total:
        return result("voice", "understood words", None, None, "Not checked: there are no test sentences")
    share, least = heard_right / total, limit("voice", "understood words").min
    return result("voice", "understood words", share >= least, share,
                  "" if share >= least else f"Only {share:.0%} of the words are understood; the worst sentence: “{worst[0]}”")
