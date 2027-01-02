"""The small sounds of listening ("hmm", "mm", "haan", "achha") for Jarvis and Nancy, in the voice that each has in the call today (Kokoro, processor). Nobody's voice is copied.

    python -m benchmark.voices.small_sounds <private folder>      <voice>/<avatar>-<sound>.wav and list.json: text, seconds, loudness, and when it may be used

Kokoro was made for sentences, not for sounds like these: of several ways to write and pace each one, the numbers choose the one that is short, voiced, and soft at both ends. Whether it
sounds like a person who listens only an ear can say. They are 8 dB softer than his speech (-20 LUFS), because they lie under the words of the other person.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from .sound import RATE, level, melody, save

SOFT = -28.0  # dB of the loudest tenth of a second. LUFS needs 0.4 s and is no good measure for a sound of 0.3 s
SHORT, LONG, WANTED = .25, .5, .38
# text, for which language, ways to write it in the sounds of Kokoro
SOUNDS = {
    "hmm": ("hmm", "any", ("hmːː.", "həmː.", "hˈəmː,", "hˈʌmː.", "hˈmː.")),
    "mm": ("mm", "any", ("mːː.", "ˈmː.", "mˈmː,", "ˈəmː.", "mˌmː.")),
    "haan": ("haan", "hi", ("hˈãː.", "hˈã.", "hˈaː̃,", "hˈãː,")),
    "achha": ("achha", "hi", ("ˈʌcʰːaː.", "ˈʌcʰcʰaː.", "ˈʌʧʰaː.", "ˈʌʧʰaː,")),
}
PACES = (.8, .95, 1.1, 1.3)
AVATARS = {"jarvis": "eitan", "nancy": "nancy"}


def cut(sound: np.ndarray) -> np.ndarray:
    """Without the silence around it, faded in over 15 ms and out over 60 ms, as soft as wanted."""
    loud = level(sound, RATE)
    if not len(loud) or loud.max() <= 0:
        return np.empty(0, np.float32)
    speech = np.flatnonzero(loud > .05 * loud.max())
    x = np.array(sound[speech[0] * RATE // 100:(speech[-1] + 1) * RATE // 100], np.float32)
    a, b = min(len(x), int(.015 * RATE)), min(len(x), int(.06 * RATE))
    x[:a] *= np.linspace(0, 1, a)
    x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b))
    return (x * 10 ** ((SOFT - loudest(x)) / 20)).astype(np.float32)


def loudest(x: np.ndarray) -> float:
    step = RATE // 10
    power = [float(np.mean(x[a:a + step] ** 2)) for a in range(0, max(1, len(x) - step + 1), step // 4)]
    return float(10 * np.log10(max(max(power), 1e-12)))


def faults(x: np.ndarray, usual_hertz: float) -> float:
    """0 is best. Too long or too short counts most, then a sound without a tone, then a height far from his own."""
    seconds, tone = len(x) / RATE, melody(x, RATE)
    tone = tone[tone > 0]
    off = max(0.0, SHORT - seconds, seconds - LONG) * 100
    if not len(tone):
        return off + 50
    return off + abs(seconds - WANTED) * 4 + abs(12 * np.log2(float(np.median(tone)) / usual_hertz)) * .5


def main(where: Path) -> None:
    from uav_backend.speech import KokoroTTS
    from uav_backend.voice_choice import BEST, warmer

    from .kokoro_voices import MODEL
    profiles = Path(__file__).resolve().parents[2] / "frontend/src/profiles"
    tts = KokoroTTS(str(MODEL / "kokoro-v1.0.onnx"), str(MODEL / "voices-v1.0.bin"))
    out = []
    for who, avatar in AVATARS.items():
        own = json.loads((profiles / f"{avatar}.json").read_text("utf-8"))["voice"]
        for voice, style in {"kokoro": tts.k.get_voice_style(own), "kokoro-best": sum(tts.k.get_voice_style(n) * s for n, s in BEST[avatar].items()).astype(np.float32)}.items():
            usual = melody(tts.k.create("The door is open, and the train leaves at ten.", voice=style, lang="en-us")[0], RATE)
            usual = float(np.median(usual[usual > 0]))
            for name, (text, language, ways) in SOUNDS.items():
                tries = []
                for way in ways:
                    for pace in PACES:
                        made = tts.k.create(way, voice=style, speed=pace, is_phonemes=True)[0]
                        x = cut(warmer(np.asarray(made, np.float32)) if voice == "kokoro-best" else np.asarray(made, np.float32))
                        if len(x):
                            tries.append((faults(x, usual), way, pace, x))
                bad, way, pace, x = min(tries, key=lambda t: t[0])
                tone = melody(x, RATE)
                file = f"{voice}/{who}-{name}.wav"
                save(where / file, x, RATE)
                out.append({"file": file, "avatar": who, "voice": voice, "text": text, "language": language, "seconds": round(len(x) / RATE, 3), "db": round(loudest(x), 1), "peak": round(float(np.abs(x).max()), 3),
                            "hertz": round(float(np.median(tone[tone > 0])), 1) if (tone > 0).any() else 0, "usual_hertz": round(usual, 1), "faults": round(bad, 2), "written": way, "pace": pace, "rate": RATE})
                print(out[-1], flush=True)
    (where / "list.json").write_text(json.dumps({"about": "Made with Kokoro (Apache 2.0) in the voices of the call; no person was copied. No person has listened yet. 'language': 'hi' only when the caller speaks Hindi or Hinglish.", "sounds": out}, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(Path(sys.argv[1]))
