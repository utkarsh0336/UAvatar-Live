"""Native InfiniteTalk clip vs its 3840x2160 delivery: objective checks + review media.

usage: python -I compare_upscale.py NATIVE.mp4 UHD.mp4 OUT_DIR [--mouth x0,y0,x1,y1] [--label NAME]

- Resolution / fps / frame counts are read from the files (no claims from settings).
- Duplicate frames: consecutive frames that are (near) identical are counted; they never count
  as generated frames.
- Fidelity: each UHD frame (padding removed) is downscaled back to the native size with area
  averaging and compared with the native frame (PSNR, SSIM), for the whole frame and the mouth box.
  An upscaler that alters lip shapes or invents structure loses fidelity here, most visibly in the
  mouth box.
- Added flicker: temporal change of the high-frequency band (UHD downscaled vs native). A ratio
  above 1.0 means the upscale adds frame-to-frame shimmer.
- Identity drift needs a face-embedding model, which is not available locally: it is left to
  visual review (side-by-side and mouth close-up files written to OUT_DIR).
Writes OUT_DIR/metrics.json, side_by_side.mp4 (native upscaled with nearest-neighbour for
display | delivered UHD, both at 1920 px wide each), mouth_closeup.mp4 and mouth_sheet.png.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np


def probe(path: str) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                          "stream=width,height,r_frame_rate,nb_read_frames,codec_name,pix_fmt",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"width": s["width"], "height": s["height"], "fps": float(num) / float(den),
            "frames": int(s["nb_read_frames"]), "codec": s["codec_name"], "pix_fmt": s["pix_fmt"]}


def frames(path: str, w: int, h: int):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def content_box(uhd_w: int, uhd_h: int, nat_w: int, nat_h: int) -> tuple[int, int, int, int]:
    """Region of the UHD frame holding the scaled native picture (padding excluded)."""
    s = min(uhd_w / nat_w, uhd_h / nat_h)
    sw, sh = round(nat_w * s), round(nat_h * s)
    sw -= sw % 2
    sh -= sh % 2
    x0, y0 = (uhd_w - sw) // 2, (uhd_h - sh) // 2
    return x0, y0, x0 + sw, y0 + sh


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a.astype(np.float64), b.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    g = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)
    ma, mb = g(a), g(b)
    va, vb, cov = g(a * a) - ma * ma, g(b * b) - mb * mb, g(a * b) - ma * mb
    m = ((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma * ma + mb * mb + c1) * (va + vb + c2))
    return float(m.mean())


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return float("inf") if mse == 0 else float(10 * np.log10(255 ** 2 / mse))


def hf(gray: np.ndarray) -> np.ndarray:
    g = gray.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), 1.5)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("native")
    ap.add_argument("uhd")
    ap.add_argument("out")
    ap.add_argument("--mouth", help="mouth box in native pixels x0,y0,x1,y1")
    ap.add_argument("--label", default="upscaled")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pn, pu = probe(a.native), probe(a.uhd)
    nw, nh, uw, uh = pn["width"], pn["height"], pu["width"], pu["height"]
    bx = content_box(uw, uh, nw, nh)
    mouth = tuple(int(v) for v in a.mouth.split(",")) if a.mouth else None

    rows, dup_n, dup_u = [], 0, 0
    prev_n = prev_u = prev_hn = prev_hu = None
    flick_n, flick_u = [], []
    side = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "3840x1080",
                             "-r", str(pn["fps"]), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                             str(out / "side_by_side.mp4")], stdin=subprocess.PIPE)
    mw, mh = 640, 400
    close = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{mw * 2 + 8}x{mh}",
                              "-r", str(pn["fps"]), "-i", "-", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p",
                              str(out / "mouth_closeup.mp4")], stdin=subprocess.PIPE) if mouth else None
    sheet = []
    for i, (fn, fu) in enumerate(zip(frames(a.native, nw, nh), frames(a.uhd, uw, uh))):
        cu = fu[bx[1]:bx[3], bx[0]:bx[2]]
        back = cv2.resize(cu, (nw, nh), interpolation=cv2.INTER_AREA)
        gn, gb = cv2.cvtColor(fn, cv2.COLOR_RGB2GRAY), cv2.cvtColor(back, cv2.COLOR_RGB2GRAY)
        r = {"i": i, "psnr": psnr(fn, back), "ssim": ssim(gn, gb)}
        if mouth:
            x0, y0, x1, y1 = mouth
            r["mouth_psnr"] = psnr(fn[y0:y1, x0:x1], back[y0:y1, x0:x1])
            r["mouth_ssim"] = ssim(gn[y0:y1, x0:x1], gb[y0:y1, x0:x1])
        rows.append(r)
        hn, hb = hf(gn), hf(gb)
        if prev_n is not None:
            dup_n += int(np.abs(fn.astype(np.int16) - prev_n).mean() < 0.25)
            dup_u += int(np.abs(fu.astype(np.int16) - prev_u).mean() < 0.25)
            flick_n.append(float(np.abs(hn - prev_hn).mean()))
            flick_u.append(float(np.abs(hb - prev_hu).mean()))
        prev_n, prev_u, prev_hn, prev_hu = fn.astype(np.int16), fu.astype(np.int16), hn, hb
        left = cv2.resize(fn, (1920, round(1920 * nh / nw)), interpolation=cv2.INTER_NEAREST)
        right = cv2.resize(fu, (1920, round(1920 * uh / uw)), interpolation=cv2.INTER_AREA)
        canvas = np.zeros((1080, 3840, 3), np.uint8)
        for k, im in enumerate((left, right)):
            y = (1080 - im.shape[0]) // 2
            canvas[y:y + im.shape[0], k * 1920:k * 1920 + 1920] = im[:1080]
        cv2.putText(canvas, "native %dx%d (nearest, display only)" % (nw, nh), (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 0), 2)
        cv2.putText(canvas, "%s %dx%d" % (a.label, uw, uh), (1940, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 0), 2)
        side.stdin.write(canvas.tobytes())
        if mouth:
            x0, y0, x1, y1 = mouth
            sx, sy = (bx[2] - bx[0]) / nw, (bx[3] - bx[1]) / nh
            mn = cv2.resize(fn[y0:y1, x0:x1], (mw, mh), interpolation=cv2.INTER_NEAREST)
            mu = cv2.resize(cu[round(y0 * sy):round(y1 * sy), round(x0 * sx):round(x1 * sx)], (mw, mh), interpolation=cv2.INTER_AREA)
            tile = np.hstack([mn, np.full((mh, 8, 3), 30, np.uint8), mu])
            cv2.putText(tile, f"f{i}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
            close.stdin.write(tile.tobytes())
            if i % 25 == 0 and len(sheet) < 8:
                sheet.append(tile)
    side.stdin.close(); side.wait()
    if close:
        close.stdin.close(); close.wait()
        if sheet:
            cv2.imwrite(str(out / "mouth_sheet.png"), cv2.cvtColor(np.vstack(sheet), cv2.COLOR_RGB2BGR))

    def stats(key):
        v = np.array([r[key] for r in rows if key in r and np.isfinite(r[key])])
        return {"mean": round(float(v.mean()), 4), "min": round(float(v.min()), 4)} if len(v) else None

    res = {
        "label": a.label,
        "native": pn, "uhd": pu, "uhd_content_box": bx,
        "padding_px": {"left": bx[0], "top": bx[1], "right": uw - bx[2], "bottom": uh - bx[3]},
        "frames_compared": len(rows),
        "duplicate_frames": {"native": dup_n, "uhd": dup_u},
        "fidelity_full": {"psnr": stats("psnr"), "ssim": stats("ssim")},
        "fidelity_mouth": {"psnr": stats("mouth_psnr"), "ssim": stats("mouth_ssim")} if mouth else None,
        "hf_flicker": {"native": round(float(np.mean(flick_n)), 4), "uhd_downscaled": round(float(np.mean(flick_u)), 4),
                       "ratio": round(float(np.mean(flick_u) / max(np.mean(flick_n), 1e-9)), 3)},
        "identity_drift": "not measured locally (no face-embedding model); judge from side_by_side.mp4",
    }
    (out / "metrics.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
