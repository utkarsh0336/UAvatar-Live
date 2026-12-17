"""Post-process Ditto renders for the web page and measure them.

1. Common crop box = union over all clips/frames of pixels that differ from the source
   panel (+margin, multiples of 16) -> every clip overlays the static scene at one place.
2. Encode cropped H.264 (+AAC) clips to build/web/media/, plus scene.jpg.
3. Measurements (results/media_metrics.json):
   - container A/V start offset (ffprobe start_time, video vs audio)
   - lip-sync proxy: lag (ms) maximising correlation between the audio RMS envelope and
     mouth opening (darkness inside the mouth box), per clip
   - transition jump: mean abs pixel difference of first/last frame vs the source panel
"""
import json, os, subprocess, sys
import numpy as np, soundfile as sf
from PIL import Image

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
RAW = os.path.expanduser("~/edu-render/raw")
WEB = f"{E}/build/web"; MED = f"{WEB}/media"; os.makedirs(MED, exist_ok=True)
jobs = json.load(open(f"{E}/build/jobs_all.json"))
timing = json.load(open(f"{E}/build/timing.json"))
src = np.asarray(Image.open(f"{E}/build/scene/nancy_src.png").convert("RGB"), np.int16)
PH, PW = src.shape[:2]

def frames(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return np.frombuffer(p.stdout, np.uint8).reshape(-1, PH, PW, 3)

# ---- pass 1: changed region + per-clip measurements ----
MOUTH = (350, 428, 432, 470)   # x0,y0,x1,y1 in panel px (checked on scene_zoom)
union = np.zeros((PH, PW), bool)
metrics = {}
for j in jobs:
    f = frames(f"{RAW}/{j['id']}.mp4")
    diff = np.abs(f.astype(np.int16) - src[None]).max(3)            # n,H,W
    union |= (diff > 18).any(0)
    m = {"frames": int(len(f))}
    m["jump_first"] = round(float(np.abs(f[0].astype(np.int16) - src).mean()), 2)
    m["jump_last"] = round(float(np.abs(f[-1].astype(np.int16) - src).mean()), 2)
    if not j.get("silent"):
        x0, y0, x1, y1 = MOUTH
        mouth = -f[:, y0:y1, x0:x1].astype(np.float32).mean((1, 2, 3))
        a, sr = sf.read(j["wav"], dtype="float32")
        if a.ndim > 1: a = a.mean(1)
        hop = sr // 25
        env = np.array([np.sqrt((a[i * hop:(i + 1) * hop] ** 2).mean() + 1e-12) for i in range(len(f))])
        mz, ez = (mouth - mouth.mean()) / (mouth.std() + 1e-6), (env - env.mean()) / (env.std() + 1e-6)
        best, bl = -9, 0
        for lag in range(-8, 9):    # positive lag: mouth moves AFTER the sound
            if lag >= 0: c = np.mean(mz[lag:] * ez[:len(ez) - lag])
            else: c = np.mean(mz[:lag] * ez[-lag:])
            if c > best: best, bl = c, lag
        m["lipsync_lag_ms"] = bl * 40; m["lipsync_corr"] = round(float(best), 3)
    metrics[j["id"]] = m
    print(j["id"], m, flush=True)

ys, xs = np.where(union)
M = 20
x0 = max(0, (xs.min() - M) // 16 * 16); y0 = max(0, (ys.min() - M) // 16 * 16)
x1 = min(PW, -(-(xs.max() + M) // 16) * 16); y1 = min(PH, -(-(ys.max() + M) // 16) * 16)
box = [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]
print("crop box", box)

# ---- pass 2: encode ----
total = 0
for j in jobs:
    out = f"{MED}/{j['id']}.mp4"
    vf = f"crop={box[2]}:{box[3]}:{box[0]}:{box[1]},format=yuv420p"
    if j.get("silent"):   # loops: forward + reversed -> seamless loop point
        vf = f"crop={box[2]}:{box[3]}:{box[0]}:{box[1]},split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", f"{RAW}/{j['id']}.mp4", "-vf", vf, "-c:v", "libx264", "-preset", "slow",
           "-crf", "20", "-g", "25", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart"]
    cmd += ["-an"] if j.get("silent") else ["-c:a", "aac", "-b:a", "96k"]
    subprocess.run(cmd + [out], check=True)
    pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time,duration",
                                    "-of", "json", out], capture_output=True, text=True).stdout)
    st = {s["codec_type"]: float(s.get("start_time", 0)) for s in pr["streams"]}
    if "audio" in st: metrics[j["id"]]["container_av_offset_ms"] = round((st["audio"] - st["video"]) * 1000, 1)
    sz = os.path.getsize(out); total += sz; metrics[j["id"]]["bytes"] = sz

Image.open(f"{E}/build/scene/scene_full.png").convert("RGB").save(f"{WEB}/scene.jpg", quality=92, subsampling=0)
render = {}
if os.path.exists(f"{E}/results/render_all.jsonl"):
    for ln in open(f"{E}/results/render_all.jsonl"):
        r = json.loads(ln); render[r["id"]] = r
manifest = {"scene": {"W": 1600, "H": 900}, "box": box, "layout": json.load(open(f"{E}/build/scene/layout.json")),
            "clips": {k: {**timing[k], "file": f"media/{k}.mp4"} for k in timing}}
json.dump(manifest, open(f"{WEB}/media_manifest.json", "w"), indent=1)
json.dump({"box": box, "total_bytes": total, "clips": metrics, "render": render}, open(f"{E}/results/media_metrics.json", "w"), indent=1)
lags = [m["lipsync_lag_ms"] for m in metrics.values() if "lipsync_lag_ms" in m]
print(f"total media {total/1e6:.1f} MB; lip-sync lag median {np.median(lags)} ms, range {min(lags)}..{max(lags)}")
