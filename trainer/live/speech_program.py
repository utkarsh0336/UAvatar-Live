"""Listens and speaks, in the Python that has faster-whisper and Kokoro (envs/speech), never in the service. One JSON line in, one out:

    {"speak": "Three x plus five.", "speed": 1.0, "shown": "3x + 5."}     → {"wav": base64, "seconds": 1.2, "words": [["3x", 0.0, 0.3], ...]}     "voice": another one of Kokoro
    {"hear": base64 of 16 bit, 16,000 a second, "hint": "words of the lesson", "language": "en"}   → {"text": "What does three x mean?"}

Nothing is written to a disk: the speech of students is not stored. Taken over from backend/uav_backend/speech.py: English, int8, a second and larger
model hears again what the first is unsure of, and the hint is only used for longer questions. Kokoro speaks when an answer is waited for, so nobody hears it
first (that was half of the time). The times of its words are estimated: each gets its share by its length.
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import numpy as np

sys.path[0] = str(Path(__file__).resolve().parents[2])  # the folder of the repository instead of the one of this file
from trainer.live.ear import Ear  # noqa: E402
from trainer.live.sound import even, times, wav, without_pauses  # noqa: E402

UNSURE, HOPELESS = -0.4, -1.0


def main(models: Path, voice: str) -> None:
    from kokoro_onnx import Kokoro
    ear = Ear(models)
    kokoro = Kokoro(str(models / "kokoro/kokoro-v1.0.onnx"), str(models / "kokoro/voices-v1.0.bin"))

    def heard(model, sound: np.ndarray, hint: str, language: str) -> tuple[str, float]:
        parts, _ = model.transcribe(sound, language=language, beam_size=5, vad_filter=True, condition_on_previous_text=False, without_timestamps=True, temperature=0.0,
                                    initial_prompt=hint if hint and len(sound) > 1.6 * 16000 else None)
        parts = [p for p in parts if p.no_speech_prob < 0.8 and p.compression_ratio < 2.4]
        if not parts:
            return "", -9.0
        many = [max(1, len(p.tokens)) for p in parts]
        return " ".join(p.text.strip() for p in parts), sum(p.avg_logprob * n for p, n in zip(parts, many)) / sum(many)

    def hear(data: bytes, hint: str, language: str = "en") -> dict:
        models = ear.of(language)  # loaded when this language is heard for the first time
        if not models:
            return {"problem": "no ear for this language"}
        small, larger = models[0], models[1] if len(models) > 1 else None
        sound = np.frombuffer(data[:len(data) // 2 * 2], "<i2").astype(np.float32) / 32768
        text, sure = heard(small, sound, hint, language)
        if text and sure < UNSURE and larger is not None:
            text, sure = max((text, sure), heard(larger, sound, hint, language), key=lambda t: t[1])
        return {"text": text if sure > HOPELESS else ""}

    def speak(text: str, speed: float, shown: str, who: str = "") -> dict:
        sound, rate = kokoro.create(text, voice=who or voice, speed=speed, lang="en-us")
        sound = even(np.asarray(sound, np.float32).reshape(-1), rate)
        seconds = len(sound) / rate
        return {"wav": base64.b64encode(wav(sound, rate)).decode(), "seconds": round(seconds, 3), "words": without_pauses(times(shown or text, [], seconds), sound, rate)}

    speak("Hello.", 1.0, ""), hear(np.zeros(16000, "<i2").tobytes(), "")
    print("ready", flush=True)
    for line in sys.stdin:
        try:
            m = json.loads(line)
            out = speak(m["speak"], float(m.get("speed", 1)), m.get("shown", ""), m.get("voice", "")) if "speak" in m else hear(base64.b64decode(m["hear"]), m.get("hint", ""), m.get("language", "en"))
        except Exception as e:  # one bad line must not end the lesson
            out = {"problem": type(e).__name__}
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    main(Path(sys.argv[1]), sys.argv[2])
