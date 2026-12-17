"""Synthesize every lesson line with local Kokoro (af_heart, kokoro-onnx, CPU).

Output: build/tts/<id>.wav (24 kHz mono, 0.15 s lead-in / 0.30 s tail silence)
        build/tts/manifest.json with durations and the spoken (respelled) text.
Captions keep the original text; only the audio uses respellings so the
algebra variable "a" is not read as the article "uh".
"""
import json, os, re, sys, time
import numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
M = "/mnt/c/Users/USER/.cache/uavatar-live/models/kokoro"
out = f"{E}/build/tts"; os.makedirs(out, exist_ok=True)
lines = json.load(open(f"{E}/build/lesson_lines.json"))
extra = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else []  # optional extra lines [{id, say}]

RESPELL = [
    (r"\ba x squared\b", "ay x squared"), (r"\bfour a c\b", "four ay see"), (r"\btwo a\b", "two ay"),
    (r"\ba, b and c\b", "ay, b, and c"), (r"\band a must\b", "and ay must"), (r"\bIf a were\b", "If ay were"),
    (r"\bHere a is\b", "Here ay is"), (r"\bminus b\b", "minus bee"), (r"\bb squared\b", "bee squared"),
    (r"\bb is\b", "bee is"), (r"\bb x\b", "bee x"), (r"\bD\b", "dee"),
]
def spoken(t):
    for a, b in RESPELL: t = re.sub(a, b, t)
    return t

k = Kokoro(f"{M}/kokoro-v1.0.onnx", f"{M}/voices-v1.0.bin")
man = []
t0 = time.time()
for L in lines + extra:
    txt = spoken(L["say"])
    t = time.perf_counter()
    audio, sr = k.create(txt, voice="af_heart", speed=1.0, lang="en-us")
    syn = time.perf_counter() - t
    audio = np.concatenate([np.zeros(int(0.15 * sr), np.float32), audio.astype(np.float32), np.zeros(int(0.30 * sr), np.float32)])
    sf.write(f"{out}/{L['id']}.wav", audio, sr)
    d = len(audio) / sr
    man.append({"id": L["id"], "say": L["say"], "spoken": txt, "dur": round(d, 3), "synth_s": round(syn, 2)})
    print(f"{L['id']:8s} {d:5.2f}s synth {syn:4.2f}s  {txt[:70]}")
json.dump(man, open(f"{out}/manifest.json", "w"), indent=1)
print(f"total audio {sum(m['dur'] for m in man):.1f}s, wall {time.time()-t0:.1f}s")
