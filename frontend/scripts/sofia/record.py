"""Records Sofia's lines with the free voice model Kokoro (voice af_heart), on the CPU, offline.

    python scripts/sofia/record.py hi what        (from the frontend folder: records only these lines)
    python scripts/sofia/record.py --new          (every line that has no recording yet)

Needs: pip install "kokoro-onnx" "soundfile>=0.12" numpy, and the two model files that the backend already uses
(KOKORO_MODEL and KOKORO_VOICES, see backend/.env.example), or pass --model and --voices.
Writes the MP3 for the website and a WAV beside this file, from which lips.mjs measures the lips.
"""
import argparse, json, os, re
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1] / "public/assets/sofia/v1"
MODELS = Path.home() / ".cache/uavatar-live/models/kokoro"  # where backend/start-nancy-sales.ps1 expects them
ap = argparse.ArgumentParser()
ap.add_argument("ids", nargs="*")
ap.add_argument("--new", action="store_true")
ap.add_argument("--model", default=os.environ.get("KOKORO_MODEL") or str(MODELS / "kokoro-v1.0.onnx"))
ap.add_argument("--voices", default=os.environ.get("KOKORO_VOICES") or str(MODELS / "voices-v1.0.bin"))
a = ap.parse_args()
lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
ids = a.ids or [i for i in lines if a.new and not (SITE / f"v/{i}.mp3").exists()]
unknown = [i for i in ids if i not in lines]
if unknown or not ids or not Path(a.model).is_file() or not Path(a.voices).is_file():
    raise SystemExit(f"Nothing recorded. Unknown lines: {unknown}. Lines to record: {ids}. Model files: {a.model}, {a.voices}")
voice = Kokoro(a.model, a.voices)
(HERE / "wav").mkdir(exist_ok=True)
for i in ids:
    text = re.sub(r"\s+", " ", re.sub(r"\[\w+\] ?", "", lines[i])).strip().replace("UAvatar", "You Avatar").replace("Eitan", "Aitahn").replace("AI ", "A.I. ")  # lips.mjs reads the line in the same way
    x, rate = voice.create(text, voice="af_heart", speed=1.03, lang="en-us")
    x = np.asarray(x, np.float32)
    loud = np.sqrt(np.mean(x[np.abs(x) > 0.02] ** 2) + 1e-9)
    x = np.clip(x * min(0.187 / loud, 0.84 / (np.abs(x).max() + 1e-9)), -0.9, 0.9)  # as loud as the other lines
    sf.write(HERE / f"wav/{i}.wav", x, rate, subtype="PCM_16")
    sf.write(SITE / f"v/{i}.mp3", x, rate, format="MP3")
    print(f"{i}: {len(x) / rate:.1f} s")
print("Now run: node scripts/sofia/lips.mjs")
