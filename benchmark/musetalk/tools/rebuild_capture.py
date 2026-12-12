"""Rebuild a browser test call (verify-conversation.mjs CAPTURE=1) into an MP4 with sound, plus idle-stream metrics.

    python rebuild_capture.py <capture_dir> <out.mp4> [--from S --to S]

Approximation of the browser player: a reply's audio starts when both its first audio chunk and first frame have
arrived; frame k of a reply is shown k*40 ms after that; an interruption cuts audio and frames at its arrival;
between replies the latest idle frame is shown. Caller audio is not in the capture (Nancy's side only).
"""
import json, subprocess, sys, wave
from pathlib import Path
import cv2, numpy as np

cap, out = Path(sys.argv[1]), Path(sys.argv[2])
a0 = float(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 0.0
a1 = float(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else 1e9
ev = [json.loads(l) for l in open(cap / "index.jsonl", encoding="utf-8")]
idle = [(e["t"] / 1000, e["file"]) for e in ev if e["type"] == "frame" and e["kind"] == 0]
turns = {}
for e in ev:
    if e["type"] == "frame" and e["kind"] == 1:
        turns.setdefault(e["turn"], {"frames": {}, "audio": [], "cut": None})["frames"].setdefault(e["k"], (e["t"] / 1000, e["file"]))
    elif e["type"] == "audio":
        turns.setdefault(e["turn"], {"frames": {}, "audio": [], "cut": None})["audio"].append((e["t"] / 1000, e["file"]))
    elif e["type"] == "interrupt" and e.get("turn") in turns:
        turns[e["turn"]]["cut"] = e["t"] / 1000
SR = 24000
end_t = max([t for t, _ in idle] + [1]) + 2
audio = np.zeros(int(end_t * SR) + SR * 30, np.float32)
spans = []
for tid, T in sorted(turns.items()):
    if not T["audio"]:
        continue
    first_frame = min((t for t, _ in T["frames"].values()), default=T["audio"][0][0])
    start = max(T["audio"][0][0], first_frame)
    pos = start
    for t, f in T["audio"]:
        pcm = np.frombuffer((cap / f).read_bytes(), "<i2").astype(np.float32) / 32768
        pos = max(pos, t)
        i = int(pos * SR)
        audio[i:i + len(pcm)] += pcm
        pos += len(pcm) / SR
    stop = min(pos, T["cut"]) if T["cut"] else pos
    if T["cut"]:
        audio[int(T["cut"] * SR):int(pos * SR)] = 0
    spans.append((start, stop, T))
# idle metrics
it = np.array([t for t, _ in idle])
iv = np.diff(it) * 1000
print(json.dumps({"idle_frames": len(idle), "idle_interval_ms_median": round(float(np.median(iv)), 1),
                  "idle_interval_ms_p95": round(float(np.percentile(iv, 95)), 1), "idle_interval_ms_max": round(float(iv.max()), 1),
                  "idle_fps": round(len(idle) / (it[-1] - it[0]), 2), "replies": len(spans)}))
vw = cv2.VideoWriter(str(out.with_suffix(".noaudio.mp4")), cv2.VideoWriter_fourcc(*"mp4v"), 25, (896, 448))
ii, last = 0, None
t = max(a0, it[0])
while t < min(a1, end_t):
    while ii < len(idle) and idle[ii][0] <= t:
        ii += 1
    img = None
    for s, e, T in spans:
        if s <= t < e:
            k = int((t - s) / 0.04)
            ks = [kk for kk in T["frames"] if kk <= k and T["frames"][kk][0] <= t + 0.2]
            if ks:
                img = cv2.imread(str(cap / T["frames"][max(ks)][1]))
            break
    if img is None and ii:
        img = cv2.imread(str(cap / idle[ii - 1][1]))
    last = img if img is not None else last
    if last is not None:
        vw.write(cv2.resize(last, (896, 448)))
    t += 0.04
vw.release()
seg = audio[int(max(a0, it[0]) * SR):int(min(a1, end_t) * SR)]
with wave.open(str(out.with_suffix(".wav")), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out.with_suffix(".noaudio.mp4")), "-i", str(out.with_suffix(".wav")),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-shortest", str(out)], check=True)
out.with_suffix(".noaudio.mp4").unlink(); out.with_suffix(".wav").unlink()
print("wrote", out)
