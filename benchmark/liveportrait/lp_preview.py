"""Phase-1 quality probe: a short Version-D preview (full frame + 2x face close-up) with per-stage timing.

usage: lp_preview.py ANCHOR AVATAR_JSON OUT_DIR [seconds] [state] [seed]
"""
import json
import subprocess
import sys
import time

import cv2
import imageio_ffmpeg
import numpy as np
import torch

from idle_behaviour import FPS, generate, stats
from lp_face import NancyLP, Pose

anchor, avatar_json, out = sys.argv[1], sys.argv[2], sys.argv[3]
secs = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0
state = sys.argv[5] if len(sys.argv) > 5 else "idle"
seed = int(sys.argv[6]) if len(sys.argv) > 6 else 5
frame = cv2.imread(anchor)
box = json.load(open(avatar_json))["face_box_first"]
lp = NancyLP(frame, box)
T = generate(state, secs, seed)
print("tracks", json.dumps(stats(T)))
x1, y1, x2, y2 = box
cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
ff = imageio_ffmpeg.get_ffmpeg_exe()
H, W = frame.shape[:2]
tag = f"{state}_{int(secs)}s_seed{seed}"
pf = subprocess.Popen([ff, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "25",
                       "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", f"{out}/preview_{tag}.mp4"],
                      stdin=subprocess.PIPE)
pc = subprocess.Popen([ff, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "880x500", "-r", "25",
                       "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", f"{out}/preview_{tag}_face.mp4"],
                      stdin=subprocess.PIPE)
tk, tr = [], []
for i, p in enumerate(T.poses()):
    torch.cuda.synchronize()
    t0 = time.time()
    img = lp.render(p)
    torch.cuda.synchronize()
    tr.append(time.time() - t0)
    pf.stdin.write(img.tobytes())
    a = cv2.resize(frame[cy - 120:cy + 130, cx - 110:cx + 110], (440, 500), interpolation=cv2.INTER_CUBIC)
    b = cv2.resize(img[cy - 120:cy + 130, cx - 110:cx + 110], (440, 500), interpolation=cv2.INTER_CUBIC)
    pc.stdin.write(np.hstack([a, b]).tobytes())
    if i in (0, int(secs * FPS) // 2):
        cv2.imwrite(f"{out}/preview_{tag}_f{i:04d}.png", img)
for p in (pf, pc):
    p.stdin.close()
    p.wait()
tr = np.array(tr[3:]) * 1000
def sharp(img):
    g = cv2.cvtColor(img[cy - 60:cy + 70, cx - 55:cx + 55], cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())
print("face sharpness (Laplacian var): anchor %.0f, raw LivePortrait %.0f, with detail transfer %.0f" % (
    sharp(frame), sharp(lp.render(Pose(yaw=1.5, roll=1.0, smile=0.25, gaze_x=2.0), detail=False)),
    sharp(lp.render(Pose(yaw=1.5, roll=1.0, smile=0.25, gaze_x=2.0)))))
print(f"render ms/frame median {np.median(tr):.1f} p95 {np.percentile(tr, 95):.1f}; "
      f"max GPU mem allocated {torch.cuda.max_memory_allocated() / 2**20:.0f} MiB")
