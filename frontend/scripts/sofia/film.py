"""CPU rehearsal. Fit a small phone-to-mouth network to our own 25 fps video.

The sidecar supplies the stage rectangle and audio start times (milliseconds).
Input can also supply absolute phoneme timings as 'phones'. No identity model,
external service or GPU. All products stay under the ignored local-media tree.
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2 as cv
import mediapipe as mp
import numpy as np

cv.setNumThreads(1)
ROOT = Path(__file__).resolve().parents[2] / "public"
OUT = ROOT / "local-media/sofia"
W, H = 64, 32
FRAMES = 25
SYMBOLS = "SIL AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split()
OFFSETS = [-.12, -.06, 0, .06, .12]


def timing(meta):
    if "phones" in meta:
        return meta["phones"]
    phones = []
    for part in meta["said"]:
        clip = ROOT / "assets/sofia/v1/v" / (part["line"] + ".json")
        track = json.loads(clip.read_text())["track"]
        for phone in track["phones"]:
            off = part["t"] / 1000 - part.get("from", 0)
            phones.append(dict(phone, start=phone["start"] + off, end=phone["end"] + off))
    return phones


def inputs(phones, n):
    ts = np.arange(n)[:, None] / FRAMES + np.array(OFFSETS)
    index = np.zeros(ts.shape, dtype=int)
    for p in phones:
        key = p.get("phone", "SIL").rstrip("012")
        if key in SYMBOLS:
            index[(ts >= p["start"]) & (ts < p["end"])] = SYMBOLS.index(key)
    return np.eye(len(SYMBOLS), dtype="f")[index].reshape(n, -1)


def extract(film, box, task):
    # Keep the original frames and their common time base. No container controls.
    x, y, w, h = (int(box[k]) & ~1 for k in ("x", "y", "width", "height"))
    path = OUT / "base.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-threads", "2", "-filter_threads", "1",
                    "-i", str(film), "-an", "-t", "120", "-vf", f"crop={w}:{h}:{x}:{y},fps=25,scale=-2:576",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                    "-g", "25", "-crf", "16", "-movflags", "faststart", "-y", str(path)], check=True)
    cap = cv.VideoCapture(str(path), cv.CAP_FFMPEG, [cv.CAP_PROP_N_THREADS, 2])
    v = mp.tasks.vision
    options = v.FaceLandmarkerOptions(running_mode=v.RunningMode.VIDEO,
        base_options=mp.tasks.BaseOptions(model_asset_path=str(task),
            delegate=mp.tasks.BaseOptions.Delegate.CPU, cpu_num_threads=2))
    points, patches = [], []
    with v.FaceLandmarker.create_from_options(options) as face:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv.cvtColor(frame, cv.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            found = face.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), len(points)*40)
            if not found.face_landmarks:
                raise ValueError(f"No face at frame {len(points)}")
            lm = found.face_landmarks[0]
            def pt(i):
                return np.array([lm[i].x*w, lm[i].y*h])
            a, b = pt(33), pt(263)
            center = (pt(61) + pt(291)) / 2 + [0, 2]
            size = np.linalg.norm(b-a) * .98
            angle = np.arctan2(*(b-a)[::-1])
            points.append([*center, size, angle])
            cx, cy, size, angle = np.mean(points[-2:], axis=0)
            transform = cv.getRotationMatrix2D((cx, cy), np.rad2deg(angle), W / size)
            transform[:, 2] += [W/2-cx, H/2-cy]
            patches.append(cv.warpAffine(rgb, transform, (W, H), flags=cv.INTER_AREA))
            if len(points) % 500 == 0:
                print(len(points), "frames", flush=True)
    cap.release()
    return np.asarray(points), np.asarray(patches)


def fit(x, rgb):
    # Low rank texture decoder with a learned nonlinear phone encoder.
    # Training and reconstruction use the same pose-normalised coordinates.
    flat = rgb.reshape(len(x), -1).astype("f")
    mu, basis = cv.PCACompute(flat[::max(1, len(flat)//256)].copy(), mean=None, maxComponents=24)
    target = (flat - mu) @ basis.T
    deviation = np.maximum(target.std(0, keepdims=True), 5)
    target /= deviation
    rng = np.random.default_rng(27)
    params = [rng.normal(0, .14, (x.shape[1], 96)).astype("f"), np.zeros(96, "f"),
              rng.normal(0, .10, (96, target.shape[1])).astype("f"), np.zeros(target.shape[1], "f")]
    a, b, c, d = params
    means, squares = [[np.zeros_like(p) for p in params] for _ in range(2)]
    for step in range(1, 2801):
        ix = rng.integers(0, len(x), 128)
        h = np.tanh(x[ix] @ a + b)
        delta = h @ c + d - target[ix]
        dh = (delta @ c.T) * (1-h*h)
        for p, m, s, grad in zip(params, means, squares, [x[ix].T @ dh, dh.sum(0), h.T @ delta, delta.sum(0)]):
            m *= .9
            m += .1*grad
            s *= .999
            s += .001*grad*grad
            p -= (.0015 if step < 2100 else .0004)*m/(np.sqrt(s)+1e-6)
    return [a, b, c, d, basis * deviation.T, mu]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("film", type=Path)
    parser.add_argument("sidecar", type=Path)
    parser.add_argument("landmarker", type=Path)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    meta = json.loads(args.sidecar.read_text())
    coords, rgb = extract(args.film, meta["box"], args.landmarker)
    if len(coords) < 100:
        raise ValueError("Too few frames")
    points = np.column_stack([np.convolve(np.pad(c, 1, mode="edge"), [.2, .6, .2], "valid") for c in coords.T])
    network = fit(inputs(timing(meta), len(rgb)), rgb)
    with (OUT / "mouth.bin").open("wb") as f:
        for item in network:
            f.write(item.astype("<f4").tobytes())
    config = dict(symbols=SYMBOLS, offsets=OFFSETS, fps=FRAMES, width=W, height=H,
                  shapes=[list(t.shape) for t in network], points=points.round(4).tolist())
    (OUT / "mouth.json").write_text(json.dumps(config, separators=(",", ":")))
    print(len(points), "frames ready in", OUT)


if __name__ == "__main__":
    main()
