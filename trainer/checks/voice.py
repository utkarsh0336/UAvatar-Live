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
from ..lists import load
from ..live.spoken import written_out
from ..settings import big
from . import limit, result

MODEL = "whisper-base.en"  # a CTranslate2 folder in the private folder of models, as https://huggingface.co/Systran/faster-whisper-base.en gives it


def words(text: str, years: bool = True) -> list[str]:
    """Small letters, without signs of a sentence; figures, signs and units become words as the voice speaks them. “meters” is the same word as “metres”, “I'm” as “I am”."""
    same = load("spoken")["same_word"]
    text = re.sub(r"[a-z]+(?:'[a-z]+)?", lambda m: same.get(m[0], m[0]), written_out(text, years).lower())
    return re.findall(r"[a-z0-9']+", text)


def missing(said: str, heard: str, names: Iterable[str] = ()) -> list[str]:
    """The words that did not come back in the same order. A live sentence with one of them is made again before it is played (prompt 11).
    A name (`names`) may be written in another way, but something has to be heard in its place. “1500” may be a year or a number, “8.15” a time or a number: what fits counts."""
    mine, names = words(said), {n.lower() for n in names}
    as_time = re.sub(r"\b(\d{1,2})\.([0-5]\d)\b", r"\1:\2", heard)
    return min((_gone(mine, words(*way), names) for way in ((heard, True), (heard, False), (as_time, True))), key=len)


def _gone(mine: list[str], back: list[str], names: set[str]) -> list[str]:
    out = []
    for what, a, b, c, d in SequenceMatcher(None, mine, back, autojunk=False).get_opcodes():
        if what in ("replace", "delete"):
            gone = mine[a:b]
            out += [w for w in gone if not (w in names and d - c >= len(gone))]
    return out


def understood(said: str, heard: str, names: Iterable[str] = ()) -> float:
    """The share of the words of `said` that come back in `heard`. 1.0: all of them."""
    return 1 - len(missing(said, heard, names)) / max(1, len(words(said)))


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


def check(sentences: Iterable[tuple[Path, str]], hearing: Callable[[Path], str | None] = hear, names: Iterable[str] = ()) -> Check:
    """The test sentences of a voice: (sound, the words that it should say). All words of all sentences count together."""
    total = heard_right = 0.0
    worst = ("", 1.0)
    for sound, said in sentences:
        back = hearing(sound)
        if back is None:
            return result("voice", "understood words", None, None, "Not checked: faster-whisper cannot run on this device")
        share, count = understood(said, back, names), len(words(said))
        total, heard_right = total + count, heard_right + share * count
        worst = min(worst, (said, share), key=lambda w: w[1])
    if not total:
        return result("voice", "understood words", None, None, "Not checked: there are no test sentences")
    share, least = heard_right / total, limit("voice", "understood words").min
    return result("voice", "understood words", share >= least, share,
                  "" if share >= least else f"Only {share:.0%} of the words are understood; the worst sentence: “{worst[0]}”")
