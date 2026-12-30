"""What is spoken, by whom and how, for every model of the listening page. The sentences lie in the private folder, because some are from the cards:
VOICES_FOLDER (a folder with sentences.json); all sound goes there too. VOICES_MODELS holds the models that were loaded for this, TRAINER_DATA is the folder of the trainer.

    <folder>/raw/<voice>/<avatar>/<line>-<try>.wav   as the model made it          <folder>/raw/<voice>/made.json   how long it took
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

FOLDER = Path(os.environ.get("VOICES_FOLDER") or "voices-folder-is-not-set")
AVATARS = {"eitan": "Jarvis", "nancy": "Nancy"}  # the ids of the profiles
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

# The feeling of each line, in words that a model follows. Small ones: a call is not a stage.
FEELING = {
    "question": "friendly and curious, asking a question",
    "joy": "truly happy, smiling, warm",
    "regret": "soft, sincere and a little sorry, slower",
    "number": "clear and calm",
    "code": "clear and slow, with a short pause between the letters and numbers",
    "names": "friendly and confident",
    "calm": "calm and patient, explaining, relaxed pace",
    "goodbye": "warm and smiling, saying goodbye",
}


REPAIRS = [(r"\bSPM\b", "S P M"),  # as one word the P follows the S and sounds like a B: "SBM Medicare"
           (r"\b([Pp])refilled\b", r"\1re-filled"),  # "profiled syringes"
           (r"\bVein\b", "Vane"),  # sounds the same; with "Vein" VoxCPM2 said "Easy Vine" in 7 of 8 tries and Qwen in 3 of 3, with "Vane" VoxCPM2 in none of 7
           (r"\bWIN\b", "Win")]  # in capitals they spell it, "double-u I N"


def lines(folder: Path = FOLDER) -> list[dict]:
    return json.loads((folder / "sentences.json").read_text("utf-8"))["lines"]


def said(sentence: str, repaired: bool = True) -> str:
    """As the call gives it to the voice (brain.spoken). `repaired`: what the ear heard wrong on 30 December 2026."""
    from uav_backend.brain import spoken
    from uav_backend.speech import clean_for_speech, speech_pronunciation
    out = clean_for_speech(spoken(sentence))
    if not repaired:
        return out
    for wrong, right in REPAIRS:
        out = re.sub(wrong, right, out)
    return speech_pronunciation(out)


def note(voice: str, made: dict, folder: Path = FOLDER) -> None:
    """Adds to made.json of this voice: {"eitan/1-1": {...}, "about": {...}}."""
    file = folder / "raw" / voice / "made.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    file.write_text(json.dumps(old | made, indent=1, ensure_ascii=False), "utf-8")


def room(gb: float) -> None:
    """Loading a large model takes main memory too, and a PC without any left goes down with everything on it. So it is not even begun."""
    if os.name != "nt":
        return
    import ctypes
    names = ("length", "load", "whole", "free", "page_whole", "page_free", "own_whole", "own_free", "more")
    state = type("State", (ctypes.Structure,), {"_fields_": [(n, ctypes.c_ulong if n in names[:2] else ctypes.c_ulonglong) for n in names]})()
    state.length = ctypes.sizeof(state)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state))
    free = min(state.free, state.page_free) / 2**30
    if free < gb:
        raise SystemExit(f"Only {free:.1f} GB of the main memory are free, {gb} are wanted: not started")


def tell(voice: str, avatar: str, speak, tries: int, about: dict) -> None:
    """Every line some times, because these models never say it twice in the same way; page.py takes the best one. `speak(text, line, seed)` -> sound, rate, {"took", "first", ...}"""
    from .sound import save
    for line in lines():
        text = " ".join(said(s) for s in line["says"])
        for n in range(1, tries + 1):
            sound, rate, m = speak(text, line, n)
            save(FOLDER / f"raw/{voice}/{avatar}/{line['id']}-{n}.wav", sound, rate)
            note(voice, {f"{avatar}/{line['id']}-{n}": {"seconds": round(len(sound) / rate, 3)} | m, "about": about})
            print(f"{voice} {avatar} {line['id']}-{n}: {len(sound) / rate:.1f} s in {m['took']} s, first {m.get('first')}", flush=True)
