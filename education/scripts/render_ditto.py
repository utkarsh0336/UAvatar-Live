"""Batch-render Nancy clips with Ditto (offline TensorRT pipeline), one model load.

jobs.json: [{"id": str, "wav": path, "look": [[t0, t1, yaw, pitch, roll], ...] (optional),
             "nod": [[t, amp_deg], ...] (optional), "silent": bool}]
Each job -> build/render/raw/<id>.mp4 (full 800x900 panel, 25 fps, + audio unless silent)
and a timing line in build/render/raw/<id>.json.
"""
import json, math, os, sys, time
DITTO = os.path.expanduser("~/uavatar-ditto-trt/ditto-talkinghead")
sys.path.insert(0, DITTO); os.chdir(DITTO)
import numpy as np, librosa
from stream_pipeline_offline import StreamSDK

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
SRC = os.environ.get("DITTO_SRC", f"{E}/build/scene/nancy_src.png")
OUT = os.path.expanduser(os.environ.get("DITTO_OUT", "~/edu-render/raw")); os.makedirs(OUT, exist_ok=True)   # Linux FS, copied later
jobs = json.load(open(sys.argv[1]))
only = set(sys.argv[2:])

t = time.perf_counter()
SDK = StreamSDK("./checkpoints/ditto_cfg/v0.4_hubert_cfg_trt.pkl", "./checkpoints/ditto_trt_Ampere_Plus")
print(f"load {time.perf_counter()-t:.1f}s", flush=True)

def smooth_step(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)

def ctrl_for(job, n):
    ci = {}
    ramp = 0.45
    for i in range(n):
        ts = i / 25.0
        yaw = pitch = roll = 0.0
        for (t0, t1, y, p, r) in job.get("look", []):
            a = smooth_step((ts - t0) / ramp) * (1 - smooth_step((ts - (t1 - ramp)) / ramp)) if t0 <= ts <= t1 + ramp else 0.0
            yaw += y * a; pitch += p * a; roll += r * a
        for (tn, amp) in job.get("nod", []):
            if tn <= ts <= tn + 0.7:
                pitch += amp * math.sin((ts - tn) / 0.7 * math.pi)
        if yaw or pitch or roll:
            ci[i] = {"delta_yaw": yaw, "delta_pitch": pitch, "delta_roll": roll}
    return ci

for job in jobs:
    if only and job["id"] not in only: continue
    out = f"{OUT}/{job['id']}.mp4"
    t0 = time.perf_counter()
    SDK.setup(SRC, out, fade_type="s", fade_out_keys=("exp",))
    audio, sr = librosa.core.load(job["wav"], sr=16000)
    n = math.ceil(len(audio) / 16000 * 25)
    SDK.setup_Nd(N_d=n, fade_in=6, fade_out=10, ctrl_info=ctrl_for(job, n))
    feat = SDK.wav2feat.wav2feat(audio)
    SDK.audio2motion_queue.put(feat)
    SDK.close()
    gen = time.perf_counter() - t0
    if job.get("silent"):
        os.system(f'ffmpeg -loglevel error -y -i "{SDK.tmp_output_path}" -c:v copy -an "{out}"')
    else:
        os.system(f'ffmpeg -loglevel error -y -i "{SDK.tmp_output_path}" -i "{job["wav"]}" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 96k "{out}"')
    os.remove(SDK.tmp_output_path)
    info = {"id": job["id"], "frames": n, "audio_s": round(len(audio) / 16000, 3), "gen_s": round(gen, 2),
            "fps": round(n / gen, 2), "rtf": round(gen / (len(audio) / 16000), 2)}
    json.dump(info, open(f"{OUT}/{job['id']}.json", "w"))
    print(json.dumps(info), flush=True)
