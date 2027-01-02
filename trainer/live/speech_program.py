"""Listens and speaks, in the Python that has faster-whisper and Kokoro (envs/speech), never in the service. One JSON line in, one out:

    {"speak": "Three x plus five.", "speed": 1.0, "shown": "3x + 5."}     → {"wav": base64, "seconds": 1.2, "words": [["3x", 0.0, 0.3], ...]}     "voice": another one of Kokoro, "reads": "es" or "hi"
    {"hear": base64 of 16 bit, 16,000 a second, "hint": "words of the lesson", "language": "en"}   → {"text": "What does three x mean?"}

    {"guess": base64 of what a student has said so far}    → {"text": ...}     a program of its own ("guess" and the number of threads behind the other arguments): only the small
                                                                         English ear, one quick look, never the last word (listening.py)

    {"mixed": base64}    → {"language": "hi", "text": ...}     a program of its own too ("mixed", the number of threads and the folder of an ear for many languages): English, Hindi, Hebrew or
                                                          Spanish, nothing else, and no words for English (two_ears.py). {"guess": ..., "language": "hi"} asks the same ear for the face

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
from trainer.live import on_card  # noqa: E402
from trainer.live.ear import Ear, whisper  # noqa: E402
from trainer.live.sound import even, times, wav, without_pauses  # noqa: E402
from trainer.live.speakable import for_kokoro  # noqa: E402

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
        return {"text": text if sure > HOPELESS else "", "trusts": round(sure, 2)}

    def speak(text: str, speed: float, shown: str, who: str = "", reads: str = "en-us") -> dict:
        text, how = for_kokoro(text, kokoro) if reads == "hi" else (text, {})
        sound, rate = kokoro.create(text, voice=who or voice, speed=speed, lang="en-us" if how else reads, **how)
        sound = even(np.asarray(sound, np.float32).reshape(-1), rate)
        seconds = len(sound) / rate
        return {"wav": base64.b64encode(wav(sound, rate)).decode(), "seconds": round(seconds, 3), "words": without_pauses(times(shown or text, [], seconds), sound, rate)}

    speak("Hello.", 1.0, ""), hear(np.zeros(16000, "<i2").tobytes(), "")
    ready(ear.models)
    for line in sys.stdin:
        try:
            m = json.loads(line)
            out = speak(m["speak"], float(m.get("speed", 1)), m.get("shown", ""), m.get("voice", ""), m.get("reads", "en-us")) if "speak" in m else hear(base64.b64decode(m["hear"]), m.get("hint", ""), m.get("language", "en"))
        except Exception as e:  # one bad line must not end the lesson
            out = {"problem": type(e).__name__}
        answers(out)


def ready(models: list) -> None:
    """Where the ears work, for the log of the service."""
    there = all(m.on_card for m in models) and bool(models)
    print("ready", "card" if there else "processor", *on_card.NEWS, flush=True)
    on_card.NEWS.clear()


def answers(out: dict) -> None:
    if on_card.NEWS:
        out = out | {"news": on_card.NEWS[:]}
        on_card.NEWS.clear()
    print(json.dumps(out), flush=True)


def many(folder: str, threads: int):  # noqa: ANN201 - which language of the four, and its words
    from trainer.live.two_ears import among, fits, written
    ear = whisper(Path(folder), threads)

    def hear(sound: np.ndarray, code: str = "") -> dict:
        code = code or among(dict(ear.detect_language(sound)[2]))
        if code in ("en", ""):
            return {"language": code, "text": ""}
        # A word in these letters has many tokens. The limit is there because this ear can repeat one word without an end
        parts, _ = ear.transcribe(sound, language=code, beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=True, temperature=0.0,
                                  max_new_tokens=min(220, 24 + int(28 * len(sound) / 16000)))
        text = written(" ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.8 and p.compression_ratio < 2.4), code)
        return {"language": code, "text": text} if fits(text, code) else {"language": "", "text": ""}
    hear.ear = ear
    return hear


def mixed(folder: str, threads: int) -> None:
    hear = many(folder, threads)
    hear(np.zeros(16000, np.float32), "hi")
    ready([hear.ear])
    for line in sys.stdin:
        try:
            data = base64.b64decode(json.loads(line)["mixed"])
            out = hear(np.frombuffer(data[:len(data) // 2 * 2], "<i2").astype(np.float32) / 32768)
        except Exception as e:  # one bad line must not end the lesson
            out = {"problem": type(e).__name__}
        answers(out)


def guesses(models: Path, threads: int, folder: str = "") -> None:
    from trainer import languages
    small, other = whisper(languages.ear_folders("en", models)[0], threads), None

    def guess(data: bytes, language: str = "en") -> str:
        nonlocal other
        sound = np.frombuffer(data[:len(data) // 2 * 2], "<i2").astype(np.float32) / 32768
        if language != "en" and folder:
            other = other or many(folder, threads)
            return other(sound, language)["text"]
        parts, _ = small.transcribe(sound, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False, without_timestamps=True, temperature=0.0, max_new_tokens=64)
        return " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.6 and p.compression_ratio < 2.4 and p.avg_logprob > HOPELESS)

    guess(bytes(16000))
    ready([small])
    for line in sys.stdin:
        try:
            m = json.loads(line)
            out = {"text": guess(base64.b64decode(m["guess"]), m.get("language", "en"))}
        except Exception as e:  # one bad line must not end the lesson
            out = {"problem": type(e).__name__}
        answers(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    if sys.argv[3:4] == ["guess"]:
        guesses(Path(sys.argv[1]), int(sys.argv[4]), *sys.argv[5:6])
    elif sys.argv[3:4] == ["mixed"]:
        mixed(sys.argv[5], int(sys.argv[4]))
    else:
        main(Path(sys.argv[1]), sys.argv[2])
