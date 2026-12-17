"""v2 pose controls (1024x576, 16 fps): per motion set two linked clips
  A (81 frames): hold 0.3 s -> slow head-led 3/4 turn to the board (1.9 s) -> write 2.9 s
  B (49 frames, starts from A's last frame): write 0.6 s -> lower the arm down along the board (0.5 s,
     never across the face) -> slow turn back to the class (1.6 s) -> hold.
Writing micro-motion: approved clip 006_12 (6.0-9.5 s), normalised by shoulders, laid on a sweep along the row.
Outputs build/animate2/sets/<name>/{poseA.mp4,poseB.mp4,plan.json,check.jpg}."""
import json, math, os, subprocess
import cv2, numpy as np
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
A2 = f"{E}/build/animate2"; sc = json.load(open(f"{A2}/scene.json"))
W, H, FPS = sc["W"], sc["H"], 16
S, NC, C0, WN = sc["S"], np.array(sc["NC"]), np.array(sc["C0"]), sc["WN"]
ROWS, X0 = sc["rows"], sc["x0"]; SWEEP = 340
P = lambda p: C0 + (np.array(p[:2]) - NC) * S
nan = json.load(open(f"{E}/motion/pose_nancy.json"))["frames"][0]
drv = json.load(open(f"{E}/motion/pose_drv006_12.json"))
def body(k):
    g = lambda i: np.array(k[i], float)
    return {"nose": g(0), "leye": g(1), "reye": g(2), "lear": g(3), "rear": g(4), "lsho": g(5), "rsho": g(6), "lelb": g(7), "relb": g(8), "lwri": g(9), "rwri": g(10)}
front = {k: np.r_[P(v), 1.0] for k, v in body(nan).items()}
for k in ["lwri", "rwri"]: front[k][2] = 0
front_face = [np.r_[P(p), 1.0] for p in nan[23:91]]
dfr = lambda t: drv["frames"][max(0, min(len(drv["frames"]) - 1, int(round((t - 2.5) * FPS))))]
k0 = body(dfr(6.0)); wD0 = np.linalg.norm(k0["lsho"][:2] - k0["rsho"][:2]); sD = WN / wD0
sm = lambda x: (lambda u: u * u * (3 - 2 * u))(min(1, max(0, x)))
smoother = lambda x: (lambda u: u * u * u * (u * (6 * u - 15) + 10))(min(1, max(0, x)))
TH = 0.82 * math.pi                       # three-quarter turn, like the reference lecture
UPPER = 0.59 * WN

def shoulders(c, th):
    half = 0.5 * WN * (1 - 0.10 * math.sin(th))
    return np.r_[c[0] - half * math.cos(th), c[1], 1.0], np.r_[c[0] + half * math.cos(th), c[1], 1.0]

def arm_to(rs, tgt):
    reach = np.linalg.norm(tgt - rs[:2]); mid = 0.5 * (rs[:2] + tgt)
    sag = max(0.0, UPPER ** 2 - (reach / 2) ** 2) ** 0.5
    d = (tgt - rs[:2]) / max(reach, 1e-3); perp = np.array([-d[1], d[0]]); perp = perp if perp[1] > 0 else -perp
    return np.r_[mid + perp * min(sag, 0.22 * WN), 1.0]

def head(c, look_y, ah):
    """ears/eyes/nose for a head turned by ah (0 = facing class, 1 = facing board)."""
    o = {}
    fr = {n: front[n][:2] - C0 + c for n in ["nose", "leye", "reye", "lear", "rear"]}
    back_r = c + np.array([0.24, -0.53]) * WN + np.array([0, look_y]); back_l = c + np.array([-0.10, -0.55]) * WN + np.array([0, look_y])
    o["rear"] = np.r_[(1 - ah) * fr["rear"] + ah * back_r, 1.0]; o["lear"] = np.r_[(1 - ah) * fr["lear"] + ah * back_l, 1.0]
    for n in ["nose", "leye", "reye"]: o[n] = np.r_[fr[n] + np.array([ah * 0.28 * WN, 0]), 1.0 if ah < 0.5 else 0.0]
    return o

def write_frame(u, row, t0=6.0):
    """u in [0,1] = progress along the whole line (A covers 0..0.82, B the rest)."""
    k = dfr(t0 + u * 3.5); b = body(k); cD = (b["lsho"][:2] + b["rsho"][:2]) / 2
    c = np.array([C0[0] + 70 + u * SWEEP * 0.40, C0[1]])                 # small steps along the board
    rs, ls = shoulders(c, TH)
    bm = body(dfr(t0 + 1.75)); cm = (bm["lsho"][:2] + bm["rsho"][:2]) / 2
    wob = (b["rwri"][:2] - cD) * sD - (bm["rwri"][:2] - cm) * sD
    tgt = np.array([X0 + 10 + u * SWEEP, ROWS[row] - 16]) + 0.22 * wob
    o = {"rsho": rs, "lsho": ls, "rwri": np.r_[tgt, 1.0], "relb": arm_to(rs, tgt)}
    o["lelb"] = np.r_[ls[:2] + np.array([-0.04, 0.42]) * WN, 1.0]; o["lwri"] = np.r_[ls[:2] + np.array([-0.02, 0.85]) * WN, 0.0]
    o.update(head(c, np.clip((tgt[1] - (c[1] - 0.55 * WN)) * 0.15, -20, 20), 1.0))
    hand = np.array(k[112:133], float)
    o["_hand"] = [np.r_[(h[:2] - b["rwri"][:2]) * sD * 0.9 + tgt, h[2]] for h in hand] if hand[:, 2].mean() > 0.45 else None
    o["_face"] = None
    return o

def front_frame(t=0.0):
    o = {k: v.copy() for k, v in front.items()}; sway = math.sin(t * 2 * math.pi * 0.22) * 1.5
    for n in o: o[n][1] += sway * 0.4
    o["_face"] = [p + np.array([0, sway * 0.4, 0]) for p in front_face]; o["_hand"] = None
    return o

def blend_turn(u, tgt, back=False):
    """turn between front (u=0) and the writing pose tgt (u=1); head leads, arm lags (or leads when going back)."""
    if not back: ah, ab, aa = sm(u * 1.3), smoother(u), sm((u - 0.25) / 0.75)
    else:        ah, ab, aa = 1 - sm(u * 1.3), 1 - smoother(u), 1 - smoother(u)
    c = (1 - ab) * C0 + ab * (tgt["lsho"][:2] + tgt["rsho"][:2]) / 2 + np.array([0, 3.0 * math.sin(math.pi * u)])
    rs, ls = shoulders(c, ab * TH); o = {"rsho": rs, "lsho": ls}
    o["rwri"] = np.r_[(1 - aa) * front["rwri"][:2] + aa * tgt["rwri"][:2], 1.0 if aa > 0.3 else 0.0]
    o["relb"] = arm_to(rs, o["rwri"][:2]) if aa > 0.3 else np.r_[(1 - aa) * front["relb"][:2] + aa * tgt["relb"][:2], 1.0]
    for n in ["lelb", "lwri"]: o[n] = np.r_[(1 - ab) * front[n][:2] + ab * tgt[n][:2], 1.0 if n != "lwri" else 0.0]
    o.update(head(c, 0, ah)); o["_face"] = front_face if ah < 0.15 else None; o["_hand"] = None
    return o

def seq_A(row, point=False, t0=6.0):
    fr = []
    for f in range(81):
        if f < 5: fr.append(front_frame(f / FPS))
        elif f < 35: fr.append(blend_turn((f - 5) / 30, write_frame(0, row, t0)))
        else:
            u = (f - 35) / 46 * 0.82
            if point:
                o = write_frame(0.3, row); o["_hand"] = None
                o["rwri"][:2] = np.array([X0 + 10 + sm((f - 35) / 18) * SWEEP * 0.6, ROWS[row] - 8]); o["relb"] = arm_to(o["rsho"], o["rwri"][:2])
            else: o = write_frame(u, row, t0)
            fr.append(o)
    return fr

def seq_B(row, last_A, point=False, t0=6.0):
    fr = []
    end_w = last_A
    for f in range(49):
        if f < 10:
            if point: o = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in last_A.items()}
            else: o = write_frame(0.82 + 0.18 * f / 9, row, t0)
            end_w = o; fr.append(o)
        elif f < 18:   # lower the arm down along the board, outside her body
            a = smoother((f - 10) / 8); o = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in end_w.items()}
            low = end_w["rsho"][:2] + np.array([0.30 * WN, 0.95 * WN])
            o["rwri"] = np.r_[(1 - a) * end_w["rwri"][:2] + a * low, 1.0]; o["relb"] = arm_to(o["rsho"], o["rwri"][:2]); o["_hand"] = None
            fr.append(o)
        elif f < 44:
            low_pose = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in fr[17].items()}
            fr.append(blend_turn((f - 18) / 26, low_pose, back=True))
        else: fr.append(front_frame(f / FPS))
    return fr

ORDER = ["nose", None, "rsho", "relb", "rwri", "lsho", "lelb", "lwri", None, None, None, None, None, None, "reye", "leye", "rear", "lear"]
LIMBS = [[2, 3], [2, 6], [3, 4], [4, 5], [6, 7], [7, 8], [2, 9], [9, 10], [10, 11], [2, 12], [12, 13], [13, 14], [2, 1], [1, 15], [15, 17], [1, 16], [16, 18]]
COL = [[255, 0, 0], [255, 85, 0], [255, 170, 0], [255, 255, 0], [170, 255, 0], [85, 255, 0], [0, 255, 0], [0, 255, 85], [0, 255, 170], [0, 255, 255],
       [0, 170, 255], [0, 85, 255], [0, 0, 255], [85, 0, 255], [170, 0, 255], [255, 0, 255], [255, 0, 170], [255, 0, 85]]
HANDL = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [0, 9], [9, 10], [10, 11], [11, 12], [0, 13], [13, 14], [14, 15], [15, 16], [0, 17], [17, 18], [18, 19], [19, 20]]
def render(o):
    pts = [None] * 18
    for i, n in enumerate(ORDER):
        if n and o[n][2] > 0.3: pts[i] = o[n][:2]
    if o["lsho"][2] > 0.3 and o["rsho"][2] > 0.3: pts[1] = (o["lsho"][:2] + o["rsho"][:2]) / 2
    can = np.zeros((H, W, 3), np.uint8); sw = 5
    for li, (a, b) in enumerate(LIMBS):
        p, q = pts[a - 1], pts[b - 1]
        if p is None or q is None: continue
        cur = can.copy(); mx, my = (p + q) / 2; L = np.linalg.norm(p - q); ang = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        cv2.fillConvexPoly(cur, cv2.ellipse2Poly((int(mx), int(my)), (int(L / 2), sw), int(ang), 0, 360, 1), COL[li][::-1]); can = cv2.addWeighted(can, 0.4, cur, 0.6, 0)
    for i, p in enumerate(pts):
        if p is not None: cv2.circle(can, (int(p[0]), int(p[1])), 5, COL[i][::-1], -1)
    if o.get("_hand"):
        hp = o["_hand"]
        for ei, (a, b) in enumerate(HANDL):
            if hp[a][2] > 0.3 and hp[b][2] > 0.3:
                c = cv2.cvtColor(np.uint8([[[int(ei / len(HANDL) * 179), 255, 255]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
                cv2.line(can, tuple(map(int, hp[a][:2])), tuple(map(int, hp[b][:2])), c, 2)
        for p in hp:
            if p[2] > 0.3: cv2.circle(can, (int(p[0]), int(p[1])), 3, (0, 0, 255), -1)
    if o.get("_face"):
        for p in o["_face"]: cv2.circle(can, (int(p[0]), int(p[1])), 2, (255, 255, 255), -1)
    return can

def write_video(frames, path):
    d = path + "_frames"; os.makedirs(d, exist_ok=True)
    for i, o in enumerate(frames): cv2.imwrite(f"{d}/{i:03d}.png", render(o))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{d}/%03d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", path], check=True)

st = cv2.imread(f"{A2}/start.png")
sets = {f"row{r}": (r, False, 6.0) for r in range(6)}; sets.update({f"row{r}b": (r, False, 9.5) for r in range(4)})
sets.update({"point_top": (1, True, 6.0), "point_low": (4, True, 6.0)})
for name, (row, point, t0) in sets.items():
    d = f"{A2}/sets/{name}"; os.makedirs(d, exist_ok=True)
    fa = seq_A(row, point, t0); fb = seq_B(row, fa[-1], point, t0)
    write_video(fa, f"{d}/poseA.mp4"); write_video(fb, f"{d}/poseB.mp4")
    json.dump({"fps": FPS, "row": row, "point": point, "x0": X0, "rows": ROWS,
               "A": {"frames": 81, "write": [35, 81]}, "B": {"frames": 49, "write": [0, 10]}}, open(f"{d}/plan.json", "w"), indent=1)
    picks = [fa[i] for i in (12, 22, 34, 60)] + [fb[i] for i in (14, 26, 36, 46)]
    tiles = [cv2.resize(cv2.addWeighted(st, 0.55, render(o), 0.95, 0), (W // 2, H // 2)) for o in picks]
    cv2.imwrite(f"{d}/check.jpg", np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])]))
    print(name, "ok", flush=True)
