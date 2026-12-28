"""Build the browser's prepared clips with Sofia's selected Supertonic 3 voice (B)."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

import numpy as np
import sherpa_onnx as so
import soundfile as sf

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1] / "public/assets/sofia/v1"


def spoken(text):
    text = re.sub(r"\s+", " ", re.sub(r"\[\w+\] ?", "", text)).strip()
    return text.replace("UAvatar", "You Avatar").replace("Eitan", "Aitahn")


class Voice:
    def __init__(self, folder):
        files = ["duration_predictor.int8.onnx", "text_encoder.int8.onnx",
                 "vector_estimator.int8.onnx", "vocoder.int8.onnx",
                 "tts.json", "unicode_indexer.bin", "voice.bin"]
        model = so.OfflineTtsSupertonicModelConfig(*(str(folder / n) for n in files))
        self.engine = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
            supertonic=model, num_threads=2, provider="cpu")))
        self.settings = so.GenerationConfig()
        self.settings.sid = 2
        self.settings.speed = .93
        self.settings.extra = {"lang": "en"}

    def render(self, text):
        # Leave AI intact. With dots this speaker pronounces the second
        # letter like a Y. Keep quiet fricatives before and after vowels.
        audio = self.engine.generate(text, self.settings)
        x, rate = np.asarray(audio.samples, dtype=np.float32), audio.sample_rate
        active = np.flatnonzero(abs(x) > .003)
        if not active.size:
            raise ValueError(f"Silent voice for {text}")
        start = max(active[0] - round(.075 * rate), 0)
        end = active[-1] + round(.19 * rate)
        pieces = []
        for i in np.flatnonzero(np.diff(active) > .68 * rate):
            pieces.append(x[start:active[i] + round(.29 * rate)])
            start = active[i + 1] - round(.21 * rate)
        pieces.append(x[start:end])
        samples = np.concatenate(pieces)
        # Keep the speaker's pitch while matching the selected listening sample.
        count = len(text.replace("You Avatar", "UAvatar").split())
        tempo = .9294
        if count >= 5:
            wpm = 60 * count * rate / len(samples)
            tempo = float(np.clip(np.clip(tempo, 170 / wpm, 181 / wpm), .84, 1.18))
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                              "-filter_threads", "1", "-f", "f32le", "-ar", str(rate),
                              "-ac", "1", "-i", "-", "-af", f"atempo={tempo:.4f}", "-ar", "24000",
                              "-f", "f32le", "-"], input=samples.astype("<f4").tobytes(),
                             stdout=subprocess.PIPE, check=True).stdout
        x = np.frombuffer(raw, dtype="<f4")
        if not len(x) or not np.isfinite(x).all() or np.max(abs(x)) < .02:
            raise ValueError(f"Bad voice for {text}")
        rms = np.sqrt(np.mean(x[abs(x) > .02] ** 2))
        return x * min(.91 / np.max(abs(x)), .15 / rms), 24000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--new", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--model", default=os.getenv("SOFIA_VOICE_DIR"))
    args = parser.parse_args()
    lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
    ids = args.ids or [k for k in lines if args.all or (args.new and not (SITE / f"v/{k}.mp3").exists())]
    if not ids or not args.model or not set(ids).issubset(lines):
        parser.error("Provide valid line ids, --new or --all, and --model DIRECTORY")
    voice = Voice(Path(args.model))
    (HERE / "wav").mkdir(exist_ok=True)
    for key in ids:
        text = spoken(lines[key])
        x, rate = voice.render(text)
        sf.write(HERE / f"wav/{key}.wav", x, rate, subtype="PCM_16")
        sf.write(SITE / f"v/{key}.mp3", x, rate, format="MP3")
        print(key, round(len(x) / rate, 3), len(text.replace("You Avatar", "UAvatar").split()), flush=True)


if __name__ == "__main__":
    main()
