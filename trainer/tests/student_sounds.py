"""The sounds of made-up students for frontend/scripts/verify-teacher-interaction.mjs, on the processor of this computer. No person, no recording.

    <envs/speech>/python -m trainer.tests.student_sounds <folder outside the repository>

-> <name>.wav and index.json ({name: {"s": seconds, "text": what is meant, "lang": ...}}). The voices are those of Kokoro. It has none for Hebrew: a Spanish voice says the syllables, so what an ear makes of
them says little about real students. The Hindi, Hebrew and Spanish sentences were written by an AI and read by nobody.
"""
from __future__ import annotations

import json
import sys
import wave
from pathlib import Path

import numpy as np

from ..live.speakable import for_kokoro
from ..settings import big

LANG = {"en": ("bf_emma", "en-us"), "hi": ("hf_alpha", "hi"), "es": ("ef_dora", "es"), "he": ("ef_dora", "es")}
# name: what is meant, what the voice says (None: the same). Two parts with "..." between them are one thought with a pause in the middle
SAID = {
    "en": {"ask": ("What does three x mean?", None), "why": ("Why do we have to do it on both sides?", None), "wait": ("Wait, I have another question.", None), "but": ("But why on both sides?", None),
           "stop": ("Stop, please.", None), "hmm": ("Mm-hmm.", "[mˌmhˈm.]"), "open": ("I want to know why we have to", None), "rest": ("do it on both sides.", None), "goon": ("Go on, please.", None)},
    "hi": {"ask": ("Teen x ka matlab kya hai?", "तीन एक्स का मतलब क्या है?"), "why": ("Dono taraf kyun karte hain?", "दोनों तरफ क्यों करते हैं?"), "wait": ("Ek minute rukiye.", "एक मिनट रुकिए।")},
    "es": {"ask": ("¿Qué significa tres equis?", None), "why": ("¿Por qué lo hacemos en los dos lados?", None), "wait": ("Espera, por favor.", None)},
    "he": {"ask": ("מה זה שלוש איקס?", "¿Ma ze shalosh ix?"), "why": ("למה עושים את זה בשני הצדדים?", "¿Lama osim et ze bishnéi hatsdadim?"), "wait": ("רגע, בבקשה.", "Rega, bevakashá.")},
}


def make(folder: Path) -> None:
    from kokoro_onnx import Kokoro
    kokoro = Kokoro(str(big("models/kokoro") / "kokoro-v1.0.onnx"), str(big("models/kokoro") / "voices-v1.0.bin"))
    folder.mkdir(parents=True, exist_ok=True)
    index = {}
    for lang, lines in SAID.items():
        voice, reads = LANG[lang]
        for name, (text, said) in lines.items():
            said, how = for_kokoro(said or text, kokoro) if lang == "hi" else (said or text, {})
            if said.startswith("["):  # sounds, not letters: this voice reads "Mm-hmm" as "em em hum"
                said, how = said[1:-1], {"is_phonemes": True}
            sound, rate = kokoro.create(said, voice=voice, speed=1.0, lang="en-us" if how else reads, **how)
            sound = np.asarray(sound, np.float32).reshape(-1)
            loud = np.flatnonzero(np.abs(sound) > 0.02 * np.abs(sound).max())
            sound = sound[max(0, loud[0] - 24):loud[-1] + 240]  # its first and its last sample are those of the voice: the walk counts from them
            sound = np.clip(sound / np.sqrt(np.mean(sound ** 2)) * 0.07, -1, 1)
            with wave.open(str(folder / f"{lang}-{name}.wav"), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate), w.writeframes((sound * 32767).astype("<i2").tobytes())
            index[f"{lang}-{name}"] = {"s": round(len(sound) / rate, 3), "text": text, "lang": lang}
    (folder / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    make(Path(sys.argv[1]))
