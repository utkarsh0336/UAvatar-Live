"""Pre-renders the LivePortrait idle library at HD with the SAME DetailHD pass the live server applies to speech,
so idle and speech share one look and the pod spends no CPU on idle. Output per clip: <name>.hd = sequence of
<u32 len><WebP bytes>, one per frame; index.json gains "hd": {size, quality, colour_gain}.
usage: python build_idle_hd.py <idle-lib dir> <hd portrait png> [size] [webp quality]"""
import json
import struct
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "pod"))
from detail_hd import DetailHD  # noqa: E402

d, ref = Path(sys.argv[1]), cv2.imread(sys.argv[2])
size = int(sys.argv[3]) if len(sys.argv) > 3 else 1024
q = int(sys.argv[4]) if len(sys.argv) > 4 else 80
GAIN = np.array([1.035, 1.012, 1.017], np.float32)  # LivePortrait clips -> FlashHead colour (measured 14 Dec)
D = DetailHD(ref, size)
idx = json.loads((d / "index.json").read_text())
t0, n = time.time(), 0
for seg in idx["segments"]:
    cap, fr = cv2.VideoCapture(str(d / seg["file"])), []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        fr.append(np.clip(f.astype(np.float32) * GAIN, 0, 255).astype(np.uint8))
    with open(d / (Path(seg["file"]).stem + ".hd"), "wb") as fh:
        for o in D(fr):
            b = cv2.imencode(".webp", o, [cv2.IMWRITE_WEBP_QUALITY, q])[1].tobytes()
            fh.write(struct.pack("<I", len(b)) + b)
    n += len(fr)
    print(seg["file"], len(fr), f"{time.time() - t0:.0f}s", flush=True)
idx["hd"] = {"size": size, "quality": q, "colour_gain": GAIN.tolist(), "detail": "DetailHD (portrait texture)"}
(d / "index.json").write_text(json.dumps(idx, indent=1))
print("done", n, "frames")
