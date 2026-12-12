"""Side-by-side review clips of Nancy's silent behaviour: current (still hold) vs improved (cached library).

usage: idle_review.py IDLE_CACHE_DIR AVATAR_JSON LIBRARY_DIR OUT_DIR
Writes (25 fps, real time, no audio):
  A_idle_60s_current_vs_improved.mp4        both players in "idle" for 60 s, full frame side by side
  A_idle_60s_face_closeup.mp4               the same, face crops (2x) side by side
  B_listening_30s_current_vs_improved.mp4   "listening" for 30 s
  timeline.json                             which segment played when (for the review notes)
Both players run their real code (still_idle.StillIdleState and lib_idle.LibraryIdleState).
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pod"))
from lib_idle import IdleLibrary, LibraryIdleState  # noqa: E402
from still_idle import FPS, StillIdle, StillIdleState  # noqa: E402

cache, avatar_json, lib_dir, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
frames = [cv2.imread(str(cache / f"{i:05d}.jpg")) for i in range(149)]
box = json.load(open(avatar_json))["face_box_first"]


def encode(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def decode(j):
    return cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR)


si = StillIdle(frames, 6, [124, 125, 126, 127], box, encode)
lib = IdleLibrary(lib_dir, encode)


def label(img, text):
    img = img.copy()
    cv2.putText(img, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
    cv2.putText(img, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return img


def face(img):
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    c = img[max(0, cy - 120):cy + 130, max(0, cx - 110):cx + 110]
    return cv2.resize(c, (440, 500), interpolation=cv2.INTER_CUBIC)


def ffw(path, w, h):
    return subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo",
                             "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                             "-crf", "16", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)


def run(state, seconds, name, closeup=None):
    cur, new = StillIdleState(si, seed=7), LibraryIdleState(si, lib, seed=7)
    new.set_presence(state)
    H, W = frames[0].shape[:2]
    p = ffw(out / name, 2 * W, H)
    q = ffw(out / closeup, 880, 500) if closeup else None
    tl, last = [], None
    for i in range(int(seconds * FPS)):
        a, b = decode(cur.next()[0]), decode(new.next()[0])
        seg = lib.segments[new.seg]["file"]
        if seg != last:
            tl.append({"t": round(i / FPS, 2), "segment": seg})
            last = seg
        p.stdin.write(np.hstack([label(a, "current: still hold"), label(b, "improved: alive idle")]).tobytes())
        if q:
            q.stdin.write(np.hstack([face(a), face(b)]).tobytes())
    for x in (p, q):
        if x:
            x.stdin.close()
            x.wait()
    return tl


timeline = {"A_idle": run("idle", 60, "A_idle_60s_current_vs_improved.mp4", "A_idle_60s_face_closeup.mp4"),
            "B_listening": run("listening", 30, "B_listening_30s_current_vs_improved.mp4")}
(out / "timeline.json").write_text(json.dumps(timeline, indent=1))
print("written", sorted(x.name for x in out.iterdir()))
