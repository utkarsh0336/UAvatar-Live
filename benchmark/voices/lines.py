"""What is spoken, by whom and how, for every model of the listening page. The sentences lie in the private folder, because some are from the cards:
VOICES_FOLDER (a folder with sentences.json); all sound goes there too.

    <folder>/raw/<voice>/<avatar>/<line>-<try>.wav   as the model made it          <folder>/raw/<voice>/made.json   how long it took
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

FOLDER = Path(os.environ.get("VOICES_FOLDER") or Path.home() / "Documents/UAvatar-private/live-avatars/films/voices")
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
           (r"\bWIN\b", "Win")]  # in capitals they spell it, "double-u I N"


def lines(folder: Path = FOLDER) -> list[dict]:
    return json.loads((folder / "sentences.json").read_text("utf-8"))["lines"]


def said(sentence: str, repaired: bool = True) -> str:
    """As the call gives it to the voice (brain.spoken). `repaired`: what the ear heard wrong with every voice of Kokoro on 30 December 2026."""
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
