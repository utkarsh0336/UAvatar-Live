"""Instrumented Ditto benchmark (online or offline cfg).

Measures, per run:
  - model load time, avatar registration (setup) time
  - time from first audio chunk fed -> first finished frame
  - steady-state generation fps (frames after the first / time span)
  - real-time factor (generation time / audio duration)
  - per-stage mean ms/frame (motion, warp, decode, putback, writer)
VRAM peak is sampled separately by the shell wrapper (nvidia-smi).

Usage (from WSL, with LD_LIBRARY_PATH set for cudnn8):
  python bench_ditto.py --cfg online|offline --source IMG --audio WAV --out OUT.mp4|none
                        [--realtime] [--json result.json]
--realtime feeds audio chunks at wall-clock speed (as a live mic/TTS stream would);
otherwise all audio is pushed as fast as the pipeline accepts it (TTS already finished).
"""
import argparse, json, math, os, sys, time
DITTO = os.path.expanduser("~/uavatar-ditto-trt/ditto-talkinghead")
sys.path.insert(0, DITTO)
os.chdir(DITTO)

import numpy as np, librosa

ap = argparse.ArgumentParser()
ap.add_argument("--cfg", default="online")
ap.add_argument("--source", required=True)
ap.add_argument("--audio", required=True)
ap.add_argument("--out", default="none")
ap.add_argument("--realtime", action="store_true")
ap.add_argument("--json", default="")
ap.add_argument("--steps", type=int, default=0, help="override sampling_timesteps")
a = ap.parse_args()

cfg = {"online": "./checkpoints/ditto_cfg/v0.4_hubert_cfg_trt_online.pkl",
       "offline": "./checkpoints/ditto_cfg/v0.4_hubert_cfg_trt.pkl"}[a.cfg]
if a.cfg == "online":
    from stream_pipeline_online import StreamSDK
else:
    from stream_pipeline_offline import StreamSDK

T = {}
t = time.perf_counter()
SDK = StreamSDK(cfg, "./checkpoints/ditto_trt_Ampere_Plus")
T["load_s"] = time.perf_counter() - t

# ---- per-stage timing wrappers ----
stage_ms = {k: [] for k in ["motion_stitch", "warp_f3d", "decode_f3d", "putback", "writer"]}
def wrap(obj, name):
    f = obj.__call__
    class W:
        def __init__(s, inner): s.inner = inner
        def __call__(s, *aa, **kk):
            t0 = time.perf_counter(); r = f(*aa, **kk); stage_ms[name].append((time.perf_counter() - t0) * 1000); return r
        def __getattr__(s, k): return getattr(s.inner, k)
    return W(obj)
SDK.motion_stitch = wrap(SDK.motion_stitch, "motion_stitch")
SDK.warp_f3d = wrap(SDK.warp_f3d, "warp_f3d")
SDK.decode_f3d = wrap(SDK.decode_f3d, "decode_f3d")
SDK.putback = wrap(SDK.putback, "putback")

frame_t = []
out = a.out if a.out != "none" else "/tmp/_bench_null.mp4"

more = {}
setup_kwargs = {}
if a.steps: setup_kwargs["sampling_timesteps"] = a.steps
t = time.perf_counter()
SDK.setup(a.source, out, **setup_kwargs)
T["setup_s"] = time.perf_counter() - t

# replace writer (after setup created it) with a timestamping wrapper / no-op
real_writer = SDK.writer
class TW:
    def __call__(s, img, fmt="rgb"):
        t0 = time.perf_counter()
        if a.out != "none": real_writer(img, fmt=fmt)
        stage_ms["writer"].append((time.perf_counter() - t0) * 1000)
        frame_t.append(time.perf_counter())
    def close(s):
        if a.out != "none": real_writer.close()
SDK.writer = TW()

audio, sr = librosa.core.load(a.audio, sr=16000)
dur = len(audio) / 16000
num_f = math.ceil(dur * 25)
SDK.setup_Nd(N_d=num_f, fade_in=-1, fade_out=-1, ctrl_info={})

t_feed = time.perf_counter()
if SDK.online_mode:
    cs = (3, 5, 2)
    audio_p = np.concatenate([np.zeros((cs[0] * 640,), dtype=np.float32), audio], 0)
    split_len = int(sum(cs) * 0.04 * 16000) + 80
    step = cs[1] * 640
    for n, i in enumerate(range(0, len(audio_p), step)):
        if a.realtime:  # chunk i covers audio up to (i+split_len) samples: wait until that much has "arrived"
            due = t_feed + (i + split_len) / 16000
            d = due - time.perf_counter()
            if d > 0: time.sleep(d)
        ch = audio_p[i:i + split_len]
        if len(ch) < split_len: ch = np.pad(ch, (0, split_len - len(ch)))
        SDK.run_chunk(ch, cs)
else:
    feat = SDK.wav2feat.wav2feat(audio)
    SDK.audio2motion_queue.put(feat)
t_fed = time.perf_counter()
SDK.close()
t_end = time.perf_counter()

if a.out != "none":
    os.system(f'ffmpeg -loglevel error -y -i "{SDK.tmp_output_path}" -i "{a.audio}" -map 0:v -map 1:a -c:v copy -c:a aac "{a.out}"')

n = len(frame_t)
res = {
    "cfg": a.cfg, "source": os.path.basename(a.source), "audio_s": round(dur, 2), "frames": n,
    "expected_frames": num_f, "realtime_feed": a.realtime, "writer": a.out != "none",
    "load_s": round(T["load_s"], 2), "setup_s": round(T["setup_s"], 2),
    "first_frame_s": round(frame_t[0] - t_feed, 3) if n else None,
    "gen_total_s": round(t_end - t_feed, 2),
    "fps_overall": round(n / (t_end - t_feed), 2),
    "fps_steady": round((n - 1) / (frame_t[-1] - frame_t[0]), 2) if n > 1 else None,
    "rtf": round((t_end - t_feed) / dur, 2),
    # lag of each frame vs when it would be due if playback started at t_feed
    "max_lag_vs_realtime_s": round(max(ft - (t_feed + i / 25) for i, ft in enumerate(frame_t)), 2) if n else None,
    "stage_ms_mean": {k: round(float(np.mean(v[5:] or v)), 1) for k, v in stage_ms.items() if v},
}
print("RESULT " + json.dumps(res))
if a.json:
    with open(a.json, "w") as f: json.dump(res, f, indent=1)
