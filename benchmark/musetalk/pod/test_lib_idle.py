"""Mechanics test for lib_idle.py with a mock library (labelled solid frames; no LivePortrait needed).

usage: python test_lib_idle.py IDLE_CACHE_DIR AVATAR_JSON
"""
import json
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

from lib_idle import MAX_WAIT, XFADE, IdleLibrary, LibraryIdleState
from still_idle import StillIdle

cache, avatar_json = Path(sys.argv[1]), sys.argv[2]
frames = [cv2.imread(str(cache / f"{i:05d}.jpg")) for i in range(149)]
box = json.load(open(avatar_json))["face_box_first"]


def encode(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


si = StillIdle(frames, 6, [124, 125, 126, 127], box, encode)
H, W = frames[0].shape[:2]
tmp = Path(tempfile.mkdtemp())
segs, colour = [], {"idle": 60, "listening": 140, "thinking": 220}
for state, n_seg, n_fr in (("idle", 6, 40), ("listening", 5, 30), ("thinking", 3, 20)):
    for k in range(n_seg):
        name = f"{state}_{k:03d}.avi"
        w = cv2.VideoWriter(str(tmp / name), cv2.VideoWriter_fourcc(*"MJPG"), 25, (W, H))
        for f in range(n_fr):
            img = np.full((H, W, 3), colour[state], np.uint8)
            img[:20, :] = k * 30  # segment id stripe
            w.write(img)
        w.release()
        segs.append({"file": name, "state": state, "frames": n_fr, "near": [[0, 3], [n_fr // 2, n_fr // 2 + 2]]})
(tmp / "index.json").write_text(json.dumps({"segments": segs}))
lib = IdleLibrary(tmp, encode)
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("ok  " if cond else "FAIL") + f" {name} {detail}")


st = LibraryIdleState(si, lib, seed=3)


def state_of(jpeg):
    v = int(cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)[200, 400])
    return min(colour, key=lambda s: abs(colour[s] - v)), v


# 1. idle chains segments, never repeats one of the last 4
seq = []
for _ in range(400):
    j, b, _img = st.next()
    seq.append(st.seg)
    check_state = state_of(j)[0]
    if check_state != "idle":
        check("idle frames only while idle", False, check_state)
        break
starts = [s for i, s in enumerate(seq) if i == 0 or s != seq[i - 1]]
rep = any(starts[i] in starts[max(0, i - 4):i] for i in range(1, len(starts)))
check("idle chains segments", len(starts) >= 8, f"{len(starts)} segment starts")
check("no segment repeats within the last 4", not rep, str(starts[:12]))
check("speech base is the anchor while holding", b == 6, str(b))

# 2. state change: switches within MAX_WAIT + XFADE frames, with a crossfade
st.set_presence("listening")
n = 0
while state_of(st.next()[0])[0] != "listening" or st.xf is not None:
    n += 1
    if n > 60:
        break
check("switch to listening in time", n <= MAX_WAIT + XFADE, f"{n} frames")
mid = []
st.set_presence("thinking")
for _ in range(MAX_WAIT + XFADE + 2):
    mid.append(state_of(st.next()[0])[1])
check("crossfade frames are blends (no hard cut)", any(70 < v < 210 and v not in (140, 220) for v in mid), str(mid[:16]))

# 3. after a reply: a short walk (shorter direction) over the cached frames, then a crossfade lands on the library
st.set_presence("idle")
st.settle_from(40)
modes, lib_after = [], False
for _ in range(60):
    j, b, img = st.next()
    modes.append(st.mode)
    if st.mode == "hold":
        lib_after = state_of(j)[0] in colour
n_walk = modes.count("settle")
check("reply end -> short walk -> fade -> hold", n_walk <= 30 and modes.count("fade") == st.FADE - 1
      and modes[-1] == "hold", f"walk {n_walk} frames, step {st.step}")
check("hold after a reply plays the library", lib_after)
print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
