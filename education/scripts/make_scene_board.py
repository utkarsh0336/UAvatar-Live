"""v2 scene (1024x576): a chalkboard that fills the whole background, camera close, Nancy head-to-waist
at the left third (like a recorded lecture). Outputs build/animate2/start.png, alpha.png (her matte in
frame coordinates), scene.json (geometry)."""
import json, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
OUT = f"{E}/build/animate2"; os.makedirs(OUT, exist_ok=True)
W, H = 1024, 576
src = Image.open("/mnt/c/Users/USER/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png").convert("RGB")
full_a = np.asarray(Image.open(f"{E}/build/scene/alpha.png").convert("L"))
lay = json.load(open(f"{E}/build/scene/layout.json")); s0, (ox0, oy0) = lay["nancy_scale"], lay["nancy_offset"]
pa = Image.fromarray(full_a).crop((ox0, oy0, ox0 + int(1672 * s0), oy0 + int(941 * s0))).resize(src.size, Image.LANCZOS)

# ---- board everywhere: slate green, grain, soft light, erased-chalk haze, board edge at far left ----
rng = np.random.default_rng(11)
yy, xx = np.mgrid[0:H, 0:W]
b = np.zeros((H, W, 3), np.float32); b[:] = (40, 74, 60)                      # RGB slate green
b += rng.normal(0, 3.2, (H, W))[..., None]
b += (16 * np.exp(-(((xx - W * 0.55) / (W * 0.7)) ** 2 + ((yy - H * 0.35) / (H * 0.9)) ** 2)))[..., None]   # key light
b *= (1 - 0.18 * (((xx - W / 2) / (W / 2)) ** 2 * 0.6 + ((yy - H / 2) / (H / 2)) ** 2 * 0.4))[..., None]
haze = Image.new("L", (W, H), 0); hd = ImageDraw.Draw(haze)
for _ in range(40):                                                          # wiped chalk streaks
    x0, y0 = rng.integers(0, W), rng.integers(0, H); w = rng.integers(120, 380); h = rng.integers(14, 46)
    hd.ellipse((x0, y0, x0 + w, y0 + h), fill=int(rng.integers(6, 16)))
b += np.asarray(haze.filter(ImageFilter.GaussianBlur(16)), np.float32)[..., None] * np.array([1.0, 1.05, 1.0])
b[:, :14] = (170, 168, 160)                                                  # aluminium board edge at far left
b[:, 14:18] *= 0.55
scene = Image.fromarray(np.clip(b, 0, 255).astype(np.uint8))
scene.save(f"{OUT}/board_only.png")

# ---- Nancy, head-to-waist, left third ----
S = 0.533; NC = np.array([846.0, 674.0]); C0 = np.array([270.0, 434.0])
nw, nh = int(src.width * S), int(src.height * S)
off = (int(round(C0[0] - NC[0] * S)), int(round(C0[1] - NC[1] * S)))
fg = src.resize((nw, nh), Image.LANCZOS); am = pa.resize((nw, nh), Image.LANCZOS)
f = np.asarray(fg, np.float32) / 255
f = 0.02 + f * 0.95; f *= np.array([0.99, 1.0, 0.985])                      # tiny grade toward the room light
fg = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
shadow = Image.new("L", (W, H), 0); shadow.paste(am, (off[0] + 18, off[1] + 10))
scene = Image.composite(Image.new("RGB", (W, H), (18, 34, 27)), scene, shadow.filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.35)))
layer = Image.new("RGB", (W, H)); layer.paste(fg, off); la = Image.new("L", (W, H), 0); la.paste(am, off)
scene = Image.composite(layer, scene, la)
scene.save(f"{OUT}/start.png"); la.save(f"{OUT}/alpha.png")
rows = [92 + r * 56 for r in range(6)]                                       # chalk baselines
json.dump({"W": W, "H": H, "S": S, "NC": NC.tolist(), "C0": C0.tolist(), "WN": 675 * S,
           "rows": rows, "x0": 548, "x1": 1000, "board_inner": [18, 0, W, H]}, open(f"{OUT}/scene.json", "w"), indent=1)
print("ok", off, nw, nh)
