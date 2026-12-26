"""Listens and speaks, in the Python that has faster-whisper and Kokoro (envs/speech), never in the service. One JSON line in, one out:

    {"speak": "Good question.", "speed": 1.0}     → {"wav": base64, "seconds": 1.2, "words": [["Good", 0.0, 0.3], ...]}
    {"hear": base64 of 16 bit, 16,000 a second, "hint": "words of the lesson"}   → {"text": "What does three x mean?"}

Nothing is written to a disk: the speech of students is not stored. Taken over from backend/uav_backend/speech.py: English, int8, a second and larger
model hears again what the first is unsure of, and the hint is only used for longer questions.
"""
from __future__ import annotations

import base64
import io
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np

RATE = 24000
UNSURE, HOPELESS = -0.4, -1.0


def main(models: Path, voice: str) -> None:
    from faster_whisper import WhisperModel
    from kokoro_onnx import Kokoro
    small = WhisperModel(str(models / "whisper-base.en"), device="cpu", compute_type="int8", cpu_threads=8)
    larger = WhisperModel(str(models / "whisper-small.en"), device="cpu", compute_type="int8", cpu_threads=8) if (models / "whisper-small.en/model.bin").is_file() else None
    kokoro = Kokoro(str(models / "kokoro/kokoro-v1.0.onnx"), str(models / "kokoro/voices-v1.0.bin"))

    def heard(model, sound: np.ndarray, hint: str) -> tuple[str, float]:
        parts, _ = model.transcribe(sound, language="en", beam_size=5, vad_filter=True, condition_on_previous_text=False, without_timestamps=True, temperature=0.0,
                                    initial_prompt=hint if hint and len(sound) > 1.6 * 16000 else None)
        parts = [p for p in parts if p.no_speech_prob < 0.8 and p.compression_ratio < 2.4]
        if not parts:
            return "", -9.0
        many = [max(1, len(p.tokens)) for p in parts]
        return " ".join(p.text.strip() for p in parts), sum(p.avg_logprob * n for p, n in zip(parts, many)) / sum(many)

    def hear(data: bytes, hint: str) -> dict:
        sound = np.frombuffer(data[:len(data) // 2 * 2], "<i2").astype(np.float32) / 32768
        text, sure = heard(small, sound, hint)
        if text and sure < UNSURE and larger is not None:
            text, sure = max((text, sure), heard(larger, sound, hint), key=lambda t: t[1])
        return {"text": text if sure > HOPELESS else ""}

    def speak(text: str, speed: float) -> dict:
        sound, rate = kokoro.create(text, voice=voice, speed=speed, lang="en-us")
        loud = np.flatnonzero(np.abs(sound) > 0.01)
        if len(loud):  # without the silence before and after
            sound = sound[max(0, loud[0] - rate // 50):loud[-1] + rate // 10]
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
            w.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
        seconds = len(sound) / rate
        # Kokoro does not tell the time of a word: each gets its share by its length, a little more at the end of a clause.
        words = text.split()
        share = [len(re.sub(r"\W", "", w)) + 1.5 + 3 * bool(re.search(r"[,.;:?!]$", w)) for w in words]
        at, times = 0.0, []
        for w, s in zip(words, share):
            long = seconds * s / sum(share)
            times.append([w, round(at, 3), round(long, 3)])
            at += long
        return {"wav": base64.b64encode(out.getvalue()).decode(), "seconds": round(seconds, 3), "words": times}

    speak("Hello.", 1.0), hear(np.zeros(16000, "<i2").tobytes(), "")
    print("ready", flush=True)
    for line in sys.stdin:
        try:
            m = json.loads(line)
            out = speak(m["speak"], float(m.get("speed", 1))) if "speak" in m else hear(base64.b64decode(m["hear"]), m.get("hint", ""))
        except Exception as e:  # one bad line must not end the lesson
            out = {"problem": type(e).__name__}
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    main(Path(sys.argv[1]), sys.argv[2])
