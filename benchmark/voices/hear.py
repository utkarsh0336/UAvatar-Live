"""Does a voice say every word, name and code? faster-whisper small.en listens on the processor of this PC, without the net and without a hint what will be said.
The names and the code of a line are looked for by themselves: a line with one wrong digit is wrong, however good the rest is."""
from __future__ import annotations

import os
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from .sound import to_rate

MODEL = Path(os.environ.get("VOICES_EAR", Path.home() / ".cache/uavatar-live/models/whisper/small.en"))
_NUMBERS = {w: str(n) for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_NUMBERS |= {w: str(10 * n) for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_SAME = [(r"\bwin(?=\d)", "win "), (r"\b(\d+) ?(?:ml|millilit(?:re|er)s?)\b", r"\1 ml"), (r"\b(\d+) ?(?:mm|millimet(?:re|er)s?)\b", r"\1 mm"), (r"\b(\d+) ?(?:g|gauge|gage)\b", r"\1 gauge"), (r"\b(\d+) ?(?:km|kilomet(?:re|er)s?)\b", r"\1 km"), (r"\bi m\b", "i am"),
         (r"\bthat s\b", "that is"), (r"\bit s\b", "it is"), (r"\bdon t\b", "do not"), (r"\bgood ?bye\b", "goodbye"), (r"\bok\b", "okay"), (r"\banytime\b", "any time"), (r"\bcolou?r\b", "color"),
         (r"\bpre filled\b", "prefilled"), (r"\bvenus\b", "venous"), (r"\bezy ?", "easy ")]  # these sound the same, only the ear writes them so; "Venice" and "vine" do not


def plain(text: str) -> str:
    """Small letters and figures, without signs; numbers and units always written in one way."""
    t = re.sub(r"[^a-z0-9]+", " ", text.lower().replace("’", "'")).strip()
    t = re.sub(r"\b(" + "|".join(_NUMBERS) + r")\b", lambda m: _NUMBERS[m[0]], t)
    t = re.sub(r"\b([2-9])0 ([1-9])\b(?! \d)", r"\1\2", t)  # "thirty-two"
    for a, b in _SAME:
        t = re.sub(a, b, t)
    return t


def _anyhow(name: str) -> str:
    """The same letters and figures in this order, however they are parted: "3 C, J 320" is "3CJ320"."""
    return r"(?<![a-z0-9])" + " ?".join(re.escape(c) for c in re.sub(r"[^a-z0-9]", "", name.lower())) + r"(?![a-z0-9])"


def compare(text: str, heard: str, must: list[list[str]] = ()) -> dict:
    """`must`: for each name or code of the line the ways in which the ear may write it. -> the share of the other words, what is missing, which names are wrong."""
    mine, back, wrong = plain(text), plain(heard), []
    for n, ways in enumerate(must):
        found = [re.search(_anyhow(w), back) for w in ways]
        hit = next((f for f in found if f), None)
        if hit:
            back = f"{back[:hit.start()]} name{n} {back[hit.end():]}"
        else:
            wrong.append(ways[0])
        for w in ways:
            mine = re.sub(_anyhow(w), f" name{n} ", mine)
    a, b = mine.split(), back.split()
    gone = [w for what, i, j, _, _ in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if what in ("replace", "delete") for w in a[i:j] if not re.fullmatch(r"name\d", w)]
    others = [w for w in a if not re.fullmatch(r"name\d", w)]
    return {"heard": heard, "understood": round(1 - len(gone) / max(1, len(others)), 3), "missing": gone, "names_wrong": wrong, "right": not gone and not wrong}


class Ear:
    def __init__(self, folder: Path = MODEL, threads: int = 8) -> None:
        os.environ["HF_HUB_OFFLINE"] = "1"
        from faster_whisper import WhisperModel
        on = os.environ.get("VOICES_EAR_ON", "cpu")  # "cuda": quicker for hundreds of clips, and only when the card is free. Then in envs/voxcpm, whose torch brings what it needs
        if on == "cuda":
            import torch
            os.environ["PATH"] = str(Path(torch.__file__).parent / "lib") + os.pathsep + os.environ["PATH"]
        self.model = WhisperModel(str(folder), device=on, compute_type="int8" if on == "cpu" else "float16", cpu_threads=threads)

    def hear(self, sound: np.ndarray, rate: int) -> str:
        parts, _ = self.model.transcribe(to_rate(sound, rate, 16000), language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False, temperature=0.0)
        return " ".join(p.text.strip() for p in parts)
