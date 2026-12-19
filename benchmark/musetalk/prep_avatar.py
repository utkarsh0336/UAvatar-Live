"""Prepare a MuseTalk 1.5 avatar (base loop) locally, exactly as scripts/realtime_inference.py Avatar.prepare_material
does for v15 (DWPose + S3FD face box, extra_margin 10, face-parsing 'jaw' mask, VAE latents, ping-pong cycle), and
write it in the layout mt_stream_server.py loads.

Run from the pinned MuseTalk source dir in the local prep venv:
  python prep_avatar.py <video.mp4 | image.png> <out_dir> [--bbox-shift 0] [--size 896x448]
"""
import argparse
import json
import os
import pickle
import shutil
import sys
import tempfile
from pathlib import Path

import cv2
import torch

sys.path.insert(0, os.getcwd())
from musetalk.utils.face_parsing import FaceParsing  # noqa: E402
from musetalk.utils.blending import get_image_prepare_material  # noqa: E402
from musetalk.utils.utils import load_all_model  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("out", type=Path)
ap.add_argument("--bbox-shift", type=int, default=0)
ap.add_argument("--extra-margin", type=int, default=10)
ap.add_argument("--parsing-mode", default="jaw")
ap.add_argument("--coords-only", type=Path, help="write face boxes (JSON) and stop: the mmpose step, run where mmpose is installed")
ap.add_argument("--coords", type=Path, help="use face boxes from --coords-only (skips mmpose)")
ap.add_argument("--device", default="cpu", help="cpu | cuda (VAE latents)")
ap.add_argument("--size", default="896x448", help="resize stills to this; videos are used as-is")
a = ap.parse_args()

tmp = Path(tempfile.mkdtemp())
src = Path(a.src)
if src.suffix.lower() in (".png", ".jpg", ".jpeg"):
    w, h = map(int, a.size.split("x"))
    img = cv2.imread(str(src))
    ih, iw = img.shape[:2]
    s = max(w / iw, h / ih)  # cover, then centre-crop (no stretch)
    img = cv2.resize(img, (round(iw * s), round(ih * s)), interpolation=cv2.INTER_AREA)
    y0, x0 = (img.shape[0] - h) // 2, (img.shape[1] - w) // 2
    cv2.imwrite(str(tmp / "00000000.png"), img[y0:y0 + h, x0:x0 + w])
else:
    cap = cv2.VideoCapture(str(src))
    i = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        cv2.imwrite(str(tmp / f"{i:08d}.png"), f)
        i += 1
imgs = sorted(str(p) for p in tmp.glob("*.png"))
print("frames", len(imgs))

if a.coords:
    coords = [tuple(c) for c in json.load(open(a.coords))]
    frames = [cv2.imread(p) for p in imgs]
    assert len(coords) == len(frames), (len(coords), len(frames))
else:
    from musetalk.utils.preprocessing import get_landmark_and_bbox  # needs mmpose
    coords, frames = get_landmark_and_bbox(imgs, a.bbox_shift)
if a.coords_only:
    json.dump([[int(v) for v in c] for c in coords], open(a.coords_only, "w"))
    raise SystemExit(f"COORDS_OK {len(coords)}")
vae, unet, pe = load_all_model(device=torch.device(a.device))
fp = FaceParsing(left_cheek_width=90, right_cheek_width=90)
latents = []
placeholder = (0.0, 0.0, 0.0, 0.0)
for i, (bbox, frame) in enumerate(zip(coords, frames)):
    if bbox == placeholder:
        raise SystemExit(f"no face in frame {i}")
    x1, y1, x2, y2 = bbox
    y2 = min(y2 + a.extra_margin, frame.shape[0])
    coords[i] = [x1, y1, x2, y2]
    crop = cv2.resize(frame[y1:y2, x1:x2], (256, 256), interpolation=cv2.INTER_LANCZOS4)
    latents.append(vae.get_latents_for_unet(crop))

frames_c = frames + frames[::-1]
coords_c = coords + coords[::-1]
lat_c = latents + latents[::-1]
out = a.out
if out.exists():
    shutil.rmtree(out)
(out / "frames").mkdir(parents=True)
(out / "masks").mkdir()
half = []
for i, fr in enumerate(frames):  # ping-pong: the second half's masks are the first half's, reversed
    half.append(get_image_prepare_material(fr, coords[i], fp=fp, mode=a.parsing_mode))
mats = half + half[::-1]
mask_coords = []
for i, fr in enumerate(frames_c):
    cv2.imwrite(str(out / "frames" / f"{i:08d}.png"), fr)
    cv2.imwrite(str(out / "masks" / f"{i:08d}.png"), mats[i][0])
    mask_coords.append(mats[i][1])
pickle.dump(coords_c, open(out / "coords.pkl", "wb"))
pickle.dump(mask_coords, open(out / "mask_coords.pkl", "wb"))
torch.save(lat_c, out / "latents.pt")
json.dump({"frames": len(frames_c), "source": src.name, "bbox_shift": a.bbox_shift, "extra_margin": a.extra_margin,
           "parsing_mode": a.parsing_mode, "version": "v15", "cycle": "ping-pong",
           "face_box_first": [int(v) for v in coords[0]]}, open(out / "avatar.json", "w"), indent=1)
shutil.rmtree(tmp)
print("AVATAR_OK", out, len(frames_c), "face box", coords[0])
