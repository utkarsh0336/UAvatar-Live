"""Lip-sync offset proxy v2: correlate the audio RMS envelope with mouth-region contrast
(std of luminance inside the mouth box rises when the lips part, whether teeth or the dark
gap show). Lag > 0 means the mouth moves after the sound. Writes results/lipsync.json and
inspect/mouthbox.png (box drawn on a speaking frame, for checking placement)."""
import json, os, subprocess
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
RAW = os.path.expanduser("~/edu-render/raw")
PH, PW = 900, 800
BOX = (354, 410, 430, 452)
def frames(p):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, PH, PW, 3)
jobs = [j for j in json.load(open(f"{E}/build/jobs_all.json")) if not j.get("silent")]
res = {}
for n, j in enumerate(jobs):
    f = frames(f"{RAW}/{j['id']}.mp4")
    if n == 3:
        im = Image.fromarray(f[len(f) // 2]); ImageDraw.Draw(im).rectangle(BOX, outline=(255, 0, 0), width=2)
        im.crop((250, 330, 530, 560)).resize((560, 460)).save(f"{E}/inspect/mouthbox.png")
    x0, y0, x1, y1 = BOX
    lum = f[:, y0:y1, x0:x1].astype(np.float32).mean(3)
    mouth = lum.reshape(len(f), -1).std(1)
    a, sr = sf.read(j["wav"], dtype="float32")
    if a.ndim > 1: a = a.mean(1)
    hop = sr // 25
    env = np.array([np.sqrt((a[i * hop:(i + 1) * hop] ** 2).mean() + 1e-12) for i in range(len(f))])
    mz = (mouth - mouth.mean()) / (mouth.std() + 1e-6); ez = (env - env.mean()) / (env.std() + 1e-6)
    cs = {}
    for lag in range(-8, 9):
        cs[lag] = float(np.mean(mz[lag:] * ez[:len(ez) - lag]) if lag >= 0 else np.mean(mz[:lag] * ez[-lag:]))
    bl = max(cs, key=cs.get)
    res[j["id"]] = {"lag_ms": bl * 40, "corr": round(cs[bl], 3), "corr_at_0": round(cs[0], 3)}
lags = sorted(v["lag_ms"] for v in res.values()); cr = sorted(v["corr"] for v in res.values())
summ = {"n": len(res), "lag_median_ms": lags[len(lags) // 2], "lag_min_ms": lags[0], "lag_max_ms": lags[-1],
        "corr_median": cr[len(cr) // 2], "corr_min": cr[0], "within_1_frame": sum(abs(v["lag_ms"]) <= 40 for v in res.values())}
json.dump({"summary": summ, "clips": res}, open(f"{E}/results/lipsync.json", "w"), indent=1)
print(json.dumps(summ))
