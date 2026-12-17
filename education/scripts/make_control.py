"""Build the two inputs for the pose-controlled video model (832x480, 16 fps, 81 frames):
  build/animate/start.png    Nancy (matted approved portrait) at the left edge of a chalkboard
  build/animate/pose.mp4     OpenPose-style skeleton: front hold -> turn to board -> recorded writing
  build/animate/overlay.jpg  skeleton frames drawn over the start image (alignment check)
  build/animate/plan.json    timing + board geometry for the later chalk overlay
Writing motion = right arm/hand of approved clip 006_12_TURNING_TOWARDS_BOARD (6.0-9.5 s),
normalised by the driver's shoulders and mapped onto Nancy's shoulders."""
import json, math, os, subprocess
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
OUT = f"{E}/build/animate"; os.makedirs(OUT, exist_ok=True)
W, H, FPS, N = 832, 480, 16, 81
nan = json.load(open(f"{E}/motion/pose_nancy.json"))["frames"][0]
drv = json.load(open(f"{E}/motion/pose_drv006_12.json"))
D0 = 2.5  # driver json starts at 2.5 s, 16 fps

# ---------- Nancy placement ----------
S = 0.385                                  # portrait px -> frame px
NC = np.array([846.0, 674.0])              # portrait shoulder centre
C0 = np.array([300.0, 377.0])              # where her shoulder centre sits in the frame
def P(p): return C0 + (np.array(p[:2]) - NC) * S
WN = 675 * S                                # her shoulder width in frame (~260 px)

# ---------- start image ----------
src = Image.open("/mnt/c/Users/USER/Documents/UAvatar-private/fh-pro-smoke-01/presenter.png").convert("RGB")
alpha = Image.open(f"{E}/build/scene/alpha_raw.png").convert("L")
# reuse the cleaned matte from the classroom build if present (same portrait)
full_a = np.asarray(Image.open(f"{E}/build/scene/alpha.png").convert("L"), np.float32) / 255
lay = json.load(open(f"{E}/build/scene/layout.json"))
s0, (ox0, oy0) = lay["nancy_scale"], lay["nancy_offset"]
# invert the classroom placement to get a portrait-space matte
pa = Image.fromarray((full_a * 255).astype(np.uint8)).crop((ox0, oy0, ox0 + int(1672 * s0), oy0 + int(941 * s0))).resize(src.size, Image.LANCZOS)
yy, xx = np.mgrid[0:H, 0:W]
wall = np.zeros((H, W, 3), np.float32)
top, bot = np.array([222, 226, 216.]), np.array([196, 203, 192.])
wall[:] = (top + (bot - top) * (yy / H)[..., None])
wall *= (1 - 0.10 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2))[..., None]
scene = Image.fromarray(np.clip(wall, 0, 255).astype(np.uint8))
d = ImageDraw.Draw(scene)
B = (436, 34, 824, 352)                    # chalkboard outer frame
sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).rectangle((B[0] + 4, B[1] + 8, B[2] + 8, B[3] + 12), fill=110)
scene = Image.composite(Image.new("RGB", (W, H), (110, 116, 106)), scene, sh.filter(ImageFilter.GaussianBlur(10)))
d = ImageDraw.Draw(scene)
d.rectangle(B, fill=(120, 84, 52))
inner = (B[0] + 9, B[1] + 9, B[2] - 9, B[3] - 9)
board = np.zeros((inner[3] - inner[1], inner[2] - inner[0], 3), np.float32)
board[:] = (38, 72, 58)
rng = np.random.default_rng(3)
board += rng.normal(0, 3.0, board.shape[:2])[..., None]                 # slate grain
bh, bw = board.shape[:2]; by, bx = np.mgrid[0:bh, 0:bw]
board += (10 * np.exp(-(((bx - bw * 0.3) / (bw * 0.6)) ** 2 + ((by - bh * 0.3) / (bh * 0.8)) ** 2)))[..., None]   # soft light
smudge = Image.new("L", (bw, bh), 0); sd = ImageDraw.Draw(smudge)
for _ in range(14):                                                    # faint erased-chalk haze
    x0, y0 = rng.integers(0, bw), rng.integers(0, bh); sd.ellipse((x0, y0, x0 + rng.integers(60, 180), y0 + rng.integers(15, 40)), fill=int(rng.integers(8, 18)))
board += np.asarray(smudge.filter(ImageFilter.GaussianBlur(12)), np.float32)[..., None]
scene.paste(Image.fromarray(np.clip(board, 0, 255).astype(np.uint8)), inner[:2])
d = ImageDraw.Draw(scene)
d.rectangle((B[0] + 14, B[3] - 2, B[2] - 14, B[3] + 8), fill=(98, 66, 40))   # chalk tray
for i in range(3): d.rounded_rectangle((B[0] + 40 + i * 26, B[3] - 6, B[0] + 58 + i * 26, B[3] + 1), 2, fill=(236, 234, 226))
nw, nh = int(src.width * S), int(src.height * S)
off = (int(round(C0[0] - NC[0] * S)), int(round(C0[1] - NC[1] * S)))
fg = src.resize((nw, nh), Image.LANCZOS); am = pa.resize((nw, nh), Image.LANCZOS)
f = np.asarray(fg, np.float32) / 255; f = 0.03 + f * 0.95; fg = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
shadow = Image.new("L", (W, H), 0); shadow.paste(am, (off[0] + 12, off[1] + 8))
scene = Image.composite(Image.new("RGB", (W, H), (60, 66, 56)), scene, shadow.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.25)))
layer = Image.new("RGB", (W, H)); layer.paste(fg, off); la = Image.new("L", (W, H), 0); la.paste(am, off)
scene = Image.composite(layer, scene, la)
scene.save(f"{OUT}/start.png")

# ---------- skeleton sequence ----------
def coco_body(k):   # 133-kp list -> dict of named points (x,y,score)
    g = lambda i: np.array(k[i], float)
    return {"nose": g(0), "leye": g(1), "reye": g(2), "lear": g(3), "rear": g(4), "lsho": g(5), "rsho": g(6),
            "lelb": g(7), "relb": g(8), "lwri": g(9), "rwri": g(10)}
nb = coco_body(nan)
front = {k: np.r_[P(v), 1.0] for k, v in nb.items()}
for k in ["lwri", "rwri"]: front[k][2] = 0      # wrists off-frame in the portrait
front_face = [np.r_[P(p), 1.0] for p in nan[23:91]]

def drv_frame(t):
    i = int(round((t - D0) * FPS)); return drv["frames"][max(0, min(len(drv["frames"]) - 1, i))]
T_W0 = 6.0
k0 = coco_body(drv_frame(T_W0)); cD0 = (k0["lsho"][:2] + k0["rsho"][:2]) / 2; wD0 = np.linalg.norm(k0["lsho"][:2] - k0["rsho"][:2])
sD = WN / wD0
def mapD(p, cD):   # driver point -> Nancy frame, keep half the driver's sideways walk
    return C0 + sD * (p[:2] - cD0) - 0.5 * sD * (cD - cD0)
def written(t):
    k = drv_frame(t); b = coco_body(k); cD = (b["lsho"][:2] + b["rsho"][:2]) / 2
    o = {}
    for n in ["lsho", "rsho", "relb", "rwri"]: o[n] = np.r_[mapD(b[n], cD), 1.0]
    c = (o["lsho"][:2] + o["rsho"][:2]) / 2
    o["lelb"] = np.r_[o["lsho"][:2] + np.array([-0.04, 0.42]) * WN, 1.0]     # relaxed left arm (driver's is masked)
    o["lwri"] = np.r_[o["lsho"][:2] + np.array([-0.02, 0.85]) * WN, 0.0]
    o["rear"] = np.r_[c + np.array([0.24, -0.53]) * WN, 1.0]; o["lear"] = np.r_[c + np.array([-0.12, -0.55]) * WN, 1.0]
    for n in ["nose", "leye", "reye"]: o[n] = np.r_[c, 0.0]
    hand = np.array(k[112:133], float)
    o["_hand"] = [np.r_[mapD(h, cD), h[2]] for h in hand] if hand[:, 2].mean() > 0.45 else None
    return o
sm = lambda x: (lambda u: u * u * (3 - 2 * u))(min(1, max(0, x)))
frames, plan = [], {"fps": FPS, "frames": N, "board_inner": list(inner), "phases": {}}
F_HOLD, F_TURN, F_W = 8, 24, 24
for f in range(N):
    if f < F_HOLD:
        o = {k: v.copy() for k, v in front.items()}; o["_face"] = front_face; o["_hand"] = None
        o["lsho"][1] += math.sin(f / 16 * 2 * math.pi * 0.25) * 1.2; o["rsho"][1] = o["lsho"][1]
    elif f < F_TURN:
        a = sm((f - F_HOLD) / (F_TURN - F_HOLD)); tgt = written(T_W0)
        th = a * math.pi; o = {}
        c = (1 - a) * C0 + a * (tgt["lsho"][:2] + tgt["rsho"][:2]) / 2
        half = 0.5 * WN * (1 - 0.12 * math.sin(th))
        o["rsho"] = np.r_[c[0] - half * math.cos(th), c[1], 1.0]; o["lsho"] = np.r_[c[0] + half * math.cos(th), c[1], 1.0]
        for n in ["relb", "rwri", "lelb", "lwri", "rear", "lear"]:
            o[n] = np.r_[(1 - a) * front[n][:2] + a * tgt[n][:2], 1.0 if n != "lwri" else 0.0]
        o["rwri"][2] = 1.0 if a > 0.35 else 0.0
        for n in ["nose", "leye", "reye"]:
            o[n] = np.r_[front[n][:2] + np.array([a * 0.25 * WN, 0]), 1.0 if a < 0.45 else 0.0]
        o["_face"] = front_face if a < 0.2 else None; o["_hand"] = None
    else:
        o = written(T_W0 + (f - F_W) / FPS); o["_face"] = None
    frames.append(o)
plan["phases"] = {"front_hold": [0, F_HOLD], "turn": [F_HOLD, F_TURN], "writing": [F_W, N]}
plan["wrist_path"] = [[round(float(o["rwri"][0]), 1), round(float(o["rwri"][1]), 1)] for o in frames]

# ---------- OpenPose-style rendering (controlnet_aux colours) ----------
ORDER = ["nose", None, "rsho", "relb", "rwri", "lsho", "lelb", "lwri", None, None, None, None, None, None, "reye", "leye", "rear", "lear"]
LIMBS = [[2, 3], [2, 6], [3, 4], [4, 5], [6, 7], [7, 8], [2, 9], [9, 10], [10, 11], [2, 12], [12, 13], [13, 14], [2, 1], [1, 15], [15, 17], [1, 16], [16, 18]]
COL = [[255, 0, 0], [255, 85, 0], [255, 170, 0], [255, 255, 0], [170, 255, 0], [85, 255, 0], [0, 255, 0], [0, 255, 85], [0, 255, 170], [0, 255, 255],
       [0, 170, 255], [0, 85, 255], [0, 0, 255], [85, 0, 255], [170, 0, 255], [255, 0, 255], [255, 0, 170], [255, 0, 85]]
HAND = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [0, 9], [9, 10], [10, 11], [11, 12], [0, 13], [13, 14], [14, 15], [15, 16], [0, 17], [17, 18], [18, 19], [19, 20]]
def render(o):
    pts = [None] * 18
    for i, n in enumerate(ORDER):
        if n and o[n][2] > 0.3: pts[i] = o[n][:2]
    if o["lsho"][2] > 0.3 and o["rsho"][2] > 0.3: pts[1] = (o["lsho"][:2] + o["rsho"][:2]) / 2
    can = np.zeros((H, W, 3), np.uint8)
    for li, (a, b) in enumerate(LIMBS):
        p, q = pts[a - 1], pts[b - 1]
        if p is None or q is None: continue
        cur = can.copy(); mx, my = (p + q) / 2; L = np.linalg.norm(p - q); ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        poly = cv2.ellipse2Poly((int(mx), int(my)), (int(L / 2), 4), int(ang), 0, 360, 1)
        cv2.fillConvexPoly(cur, poly, COL[li][::-1]); can = cv2.addWeighted(can, 0.4, cur, 0.6, 0)
    for i, p in enumerate(pts):
        if p is not None: cv2.circle(can, (int(p[0]), int(p[1])), 4, COL[i][::-1], -1)
    if o.get("_hand"):
        hp = o["_hand"]
        for ei, (a, b) in enumerate(HAND):
            if hp[a][2] > 0.3 and hp[b][2] > 0.3:
                c = cv2.cvtColor(np.uint8([[[int(ei / len(HAND) * 179), 255, 255]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
                cv2.line(can, tuple(map(int, hp[a][:2])), tuple(map(int, hp[b][:2])), c, 2)
        for p in hp:
            if p[2] > 0.3: cv2.circle(can, (int(p[0]), int(p[1])), 3, (0, 0, 255), -1)
    if o.get("_face"):
        for p in o["_face"]: cv2.circle(can, (int(p[0]), int(p[1])), 2, (255, 255, 255), -1)
    return can
tmp = f"{OUT}/pose_frames"; os.makedirs(tmp, exist_ok=True)
st = cv2.imread(f"{OUT}/start.png"); ov = []
for i, o in enumerate(frames):
    im = render(o); cv2.imwrite(f"{tmp}/{i:03d}.png", im)
    if i in (0, 12, 24, 40, 60, 80): ov.append(cv2.addWeighted(st, 0.6, im, 0.9, 0))
cv2.imwrite(f"{OUT}/overlay.jpg", np.vstack([np.hstack(ov[:3]), np.hstack(ov[3:])]))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{tmp}/%03d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", f"{OUT}/pose.mp4"], check=True)
json.dump(plan, open(f"{OUT}/plan.json", "w"), indent=1)
print("ok", os.path.getsize(f"{OUT}/pose.mp4"), "bytes pose.mp4")
