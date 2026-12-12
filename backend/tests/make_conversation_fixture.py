"""Caller lines and noises for the browser conversation test (scripts/verify-conversation.mjs).

    python -m tests.make_conversation_fixture <out_dir>

SYNTHETIC: every line is local Kokoro TTS. The "Indian-accent" lines use Kokoro's Hindi voices
(hf_alpha, hf_beta, hm_omega, hm_psi) reading English text. They approximate an Indian-English accent;
they are not recordings of real people.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

from uav_backend.config import load_settings

INDIAN = {"hf_alpha", "hf_beta", "hm_omega", "hm_psi"}
LINES = [
    ("hello", "am_michael", "Hello Nancy, how are you?"),
    ("seven", "am_michael", "What is seven plus five?"),
    ("double", "am_michael", "Now double that answer."),
    ("q01", "hf_alpha", "What does UAvatar Live do for a small business?"),
    ("q02", "hm_omega", "Can you explain how the onboarding works?"),
    ("q03", "bf_emma", "What is the capital of Japan?"),
    ("q04", "hf_beta", "How many days are there in a leap year?"),
    ("q05", "am_adam", "Can you suggest a good name for a coffee shop?"),
    ("q06", "hm_psi", "What is the boiling point of water in Celsius?"),
    ("q07", "af_bella", "Tell me one tip for a good night's sleep."),
    ("q08", "hf_alpha", "Which planet is closest to the sun?"),
    ("q09", "hm_omega", "What time zone is India in?"),
    ("q10", "bm_george", "Is it better to call or to email a new customer?"),
    ("long", "am_michael", "Please explain in detail the main features of UAvatar Live and how a clinic could use each one."),
    ("int", "am_michael", "Sorry, wait, can you keep it short?"),
    ("after", "hf_alpha", "What is twelve times three?"),
    ("muted", "am_michael", "This sentence is spoken while the microphone is muted."),
    ("unmuted", "hm_omega", "Can you hear me now?"),
    ("okay", "am_michael", "Okay."),
    ("thanks", "hf_beta", "Thank you."),
]
# Question with a natural 1.2 s pause in the middle: longer than the 600 ms endpoint, so it is
# endpointed after the first half (the owner's lost-reply case).
PAUSES = [("pause", "hm_omega", ("Can you tell me", "what the basic plan costs per month?"), 1.2),
          # 0.8 s: the second half starts while the first half is still being transcribed.
          ("pause08", "am_michael", ("I wanted to ask", "how long the free trial lasts?"), 0.8),
          ("pause08b", "hf_alpha", ("So what about", "the price for ten users?"), 0.8)]


def main() -> None:
    from kokoro_onnx import Kokoro

    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    s = load_settings()
    k = Kokoro(s.kokoro_model, s.kokoro_voices)

    def say(text: str, voice: str) -> np.ndarray:
        a, sr = k.create(text, voice=voice, lang="en-us")
        n = int(len(a) * 16000 / sr)
        return (np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a) * 0.8).astype(np.float32)

    meta = {}
    for key, voice, text in LINES:
        sf.write(out / f"{key}.wav", say(text, voice), 16000, subtype="PCM_16")
        meta[key] = {"text": text, "voice": voice, "indian_voice": voice in INDIAN}
    for key, voice, (a, b), gap in PAUSES:
        audio = np.concatenate([say(a, voice), np.zeros(int(gap * 16000), np.float32), say(b, voice)])
        sf.write(out / f"{key}.wav", audio, 16000, subtype="PCM_16")
        meta[key] = {"text": f"{a} {b}", "voice": voice, "indian_voice": voice in INDIAN, "pause_s": gap}

    rng = np.random.default_rng(7)
    sr = 16000
    # Cough-like burst: 250 ms of band-limited noise with a fast attack and decay.
    t = np.arange(int(0.25 * sr)) / sr
    cough = np.convolve(rng.normal(0, 1, len(t)), np.ones(8) / 8, "same") * np.exp(-t * 18) * 0.5
    # Keyboard typing: 12 clicks over 3 s.
    typing = np.zeros(3 * sr)
    for c in rng.uniform(0, 2.9, 12):
        i = int(c * sr)
        typing[i:i + 80] += rng.normal(0, 0.3, 80) * np.exp(-np.arange(80) / 15)
    # Fan / room rumble: 3 s of brown noise at about -30 dBFS.
    fan = np.cumsum(rng.normal(0, 1, 3 * sr))
    fan = fan - np.convolve(fan, np.ones(400) / 400, "same")
    fan = fan / np.sqrt(np.mean(fan ** 2)) * 10 ** (-30 / 20)
    for name, x in (("noise_cough", cough), ("noise_typing", typing), ("noise_fan", fan)):
        sf.write(out / f"{name}.wav", np.clip(x, -1, 1).astype(np.float32), sr, subtype="PCM_16")
        meta[name] = {"text": "", "voice": "synthetic noise", "indian_voice": False}
    (out / "lines.json").write_text(json.dumps(meta, indent=1))
    for key, m in meta.items():
        print(f"{key:13s} {m['voice']:16s} {m['text']}")


if __name__ == "__main__":
    main()
