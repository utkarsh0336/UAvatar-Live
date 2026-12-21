"""Render Nancy's cached alive-idle library on a LOCAL GPU (no cloud, no paid API).

usage: build_idle_library.py ANCHOR_JPG AVATAR_JSON OUT_DIR [--quick]

Writes OUT_DIR/<state>_NNN.mp4 (H.264, CRF 12, 896x448 @ 25 fps) and OUT_DIR/index.json, the format
benchmark/musetalk/pod/lib_idle.py loads. Every segment starts and ends at the anchor pose.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

from idle_behaviour import FPS, generate, stats
from lp_face import NancyLP

PLAN = {  # state: (count, min s, max s)
    "idle": (16, 14.0, 26.0),
    "listening": (12, 10.0, 18.0),
    "thinking": (8, 2.0, 3.2),
}
QUICK = {"idle": (2, 30.0, 30.0), "listening": (1, 20.0, 20.0), "thinking": (2, 2.4, 2.4)}
MEDIUM = {"idle": (5, 12.0, 20.0), "listening": (6, 8.0, 14.0)}  # FlashHead live idle (512x512), 14 Dec
FACE = {"idle": (4, 2.8, 4.0), "listening": (4, 2.8, 4.0), "thinking": (3, 2.2, 3.1)}


def ranges(mask: np.ndarray) -> list[list[int]]:
    out, i = [], 0
    while i < len(mask):
        if mask[i]:
            j = i
            while j < len(mask) and mask[j]:
                j += 1
            out.append([int(i), int(j)])
            i = j
        else:
            i += 1
    return out


def writer(path: Path, w: int, h: int) -> subprocess.Popen:
    return subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo",
                             "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                             "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)


def main():
    anchor, avatar_json, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    face = "--sales-face" in sys.argv
    plan = FACE if face else (QUICK if "--quick" in sys.argv else (MEDIUM if "--medium" in sys.argv else PLAN))
    out.mkdir(parents=True, exist_ok=True)
    frame = cv2.imread(anchor)
    lp = NancyLP(frame, json.load(open(avatar_json))["face_box_first"])
    rng = np.random.default_rng(20261212)
    index = {"fps": FPS, "anchor_file": Path(anchor).name, "renderer": "LivePortrait (KwaiVGI, MIT) offline",
             "segments": []}
    if face:
        index["face_profile"] = "nancy-sales-face-v1"
        index["anchor_sha256"] = hashlib.sha256(Path(anchor).read_bytes()).hexdigest()
    t_all, nfr = time.time(), 0
    for state, (count, lo, hi) in plan.items():
        for k in range(count):
            secs = float(rng.uniform(lo, hi))
            seed = int(rng.integers(1, 2**31))
            T = generate(state, secs, seed)
            name = f"{state}_{k:03d}.mp4"
            p = writer(out / name, frame.shape[1], frame.shape[0])
            t0 = time.time()
            for pose in T.poses():
                p.stdin.write(lp.render(pose).tobytes())
            p.stdin.close()
            if p.wait() != 0:
                raise RuntimeError(f"idle encode failed: {name}")
            nfr += T.n
            index["segments"].append({"file": name, "state": state, "frames": T.n, "seed": seed,
                                      "near": ranges(T.neutral_frames(0.6)), "stats": stats(T)})
            print(f"{name}: {T.n} frames in {time.time() - t0:.1f}s", flush=True)
    (out / "index.json").write_text(json.dumps(index, indent=1))
    print(f"library: {nfr} frames ({nfr / FPS:.0f} s) in {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main()
