"""Pose-control sequences for the full lesson (832x480, 16 fps, 81 frames each), one per board row,
plus pointing clips. Each: front hold -> turn to board -> write across the row (recorded stroke
micro-motion of approved clip 006_12 on top of a left-to-right sweep) -> turn back to the class.
Reuses start.png from make_control.py (same scene, same first frame for every clip).
Outputs build/animate/rows/<name>/pose.mp4 and plan.json (wrist path, phases, row baseline)."""
import json, math, os, subprocess, sys
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
OUT = f"{E}/build/animate/rows"; os.makedirs(OUT, exist_ok=True)
W, H, FPS, N = 832, 480, 16, 81
base = json.load(open(f"{E}/build/animate/plan.json"))
bx0, by0, bx1, by1 = base["board_inner"]
ROWS = [by0 + 34 + r * 48 for r in range(6)]            # chalk baselines, 6 rows
nan = json.load(open(f"{E}/motion/pose_nancy.json"))["frames"][0]
drv = json.load(open(f"{E}/motion/pose_drv006_12.json"))
S, NC, C0 = 0.385, np.array([846.0, 674.0]), np.array([300.0, 377.0]); WN = 675 * S
P = lambda p: C0 + (np.array(p[:2]) - NC) * S
def body(k):
    g = lambda i: np.array(k[i], float)
    return {"nose": g(0), "leye": g(1), "reye": g(2), "lear": g(3), "rear": g(4), "lsho": g(5), "rsho": g(6), "lelb": g(7), "relb": g(8), "lwri": g(9), "rwri": g(10)}
front = {k: np.r_[P(v), 1.0] for k, v in body(nan).items()}
for k in ["lwri", "rwri"]: front[k][2] = 0
front_face = [np.r_[P(p), 1.0] for p in nan[23:91]]
dfr = lambda t: drv["frames"][max(0, min(len(drv["frames"]) - 1, int(round((t - 2.5) * FPS))))]
k0 = body(dfr(6.0)); cD0 = (k0["lsho"][:2] + k0["rsho"][:2]) / 2; wD0 = np.linalg.norm(k0["lsho"][:2] - k0["rsho"][:2]); sD = WN / wD0
sm = lambda x: (lambda u: u * u * (3 - 2 * u))(min(1, max(0, x)))

def writing_pose(t_rel, row_y, sweep):
    """t_rel in [0,1] across the writing phase. Driver stroke motion relative to its own wrist path,
    added onto a sweep from x_start to x_start+sweep along the row."""
    k = dfr(6.0 + t_rel * 3.5); b = body(k); cD = (b["lsho"][:2] + b["rsho"][:2]) / 2
    rel = lambda p: (p[:2] - cD) * sD                     # driver pose relative to its shoulders, Nancy scale
    sh_c = np.array([C0[0] + 60 + t_rel * sweep * 0.25, C0[1]])      # small step along the board while writing
    o = {"lsho": np.r_[sh_c + rel(b["lsho"]), 1.0], "rsho": np.r_[sh_c + rel(b["rsho"]), 1.0]}
    wr = sh_c + rel(b["rwri"]); el = sh_c + rel(b["relb"])
    # target wrist: row height, x sweeping; keep the driver's small stroke wobble around its mean path
    wob = rel(b["rwri"]) - rel(body(dfr(6.0 + 1.75))["rwri"])
    tgt = np.array([bx0 + 30 + t_rel * sweep, row_y - 14]) + 0.25 * wob
    shift = tgt - wr
    o["rwri"] = np.r_[tgt, 1.0]
    rs = o["rsho"][:2]; mid = 0.5 * (rs + tgt)
    reach = np.linalg.norm(tgt - rs); sag = max(0.0, (1.18 * WN) ** 2 / 4 - (reach / 2) ** 2) ** 0.5   # two-segment arm, upper/fore ~0.59 WN each
    dvec = (tgt - rs) / max(reach, 1e-3); perp = np.array([-dvec[1], dvec[0]])
    if perp[1] < 0: perp = -perp                                                                      # elbow on the lower side
    o["relb"] = np.r_[mid + perp * min(sag, 0.22 * WN), 1.0]          # the rest of the bend goes into depth
    o["lelb"] = np.r_[o["lsho"][:2] + np.array([-0.04, 0.42]) * WN, 1.0]; o["lwri"] = np.r_[o["lsho"][:2] + np.array([-0.02, 0.85]) * WN, 0.0]
    c = (o["lsho"][:2] + o["rsho"][:2]) / 2
    look = np.clip((tgt[1] - (c[1] - 0.55 * WN)) / WN, -0.3, 0.3)    # head tilts toward the row
    o["rear"] = np.r_[c + np.array([0.24, -0.53 + look * 0.2]) * WN, 1.0]; o["lear"] = np.r_[c + np.array([-0.12, -0.55 + look * 0.2]) * WN, 1.0]
    for n in ["nose", "leye", "reye"]: o[n] = np.r_[c, 0.0]
    hand = np.array(k[112:133], float)
    o["_hand"] = [np.r_[(h[:2] - b["rwri"][:2]) * sD + tgt, h[2]] for h in hand] if hand[:, 2].mean() > 0.45 else None
    return o

smoother = lambda x: (lambda u: u * u * u * (u * (6 * u - 15) + 10))(min(1, max(0, x)))   # minimum-jerk-like
def turn_pose(u, tgt, back=False):
    """u: 0..1 progress of the turn. Head leads, shoulders follow with a minimum-jerk curve, the writing arm
    lags on the way in (and leads on the way out). back=True runs board -> class."""
    if not back:
        ah, ab, aa = sm(u * 1.25), smoother(u), sm((u - 0.18) / 0.82)
    else:
        ah, ab, aa = 1 - sm(u * 1.25), 1 - smoother(u), 1 - sm(u * 1.4)
    th = ab * math.pi; o = {}
    c = (1 - ab) * C0 + ab * (tgt["lsho"][:2] + tgt["rsho"][:2]) / 2
    c = c + np.array([0.0, 3.0 * math.sin(math.pi * u)])                 # slight dip as the weight shifts
    half = 0.5 * WN * (1 - 0.12 * math.sin(th))
    o["rsho"] = np.r_[c[0] - half * math.cos(th), c[1], 1.0]; o["lsho"] = np.r_[c[0] + half * math.cos(th), c[1], 1.0]
    for n in ["relb", "rwri"]:
        o[n] = np.r_[(1 - aa) * front[n][:2] + aa * tgt[n][:2], 1.0]
    for n in ["lelb", "lwri"]:
        o[n] = np.r_[(1 - ab) * front[n][:2] + ab * tgt[n][:2], 1.0 if n != "lwri" else 0.0]
    for n in ["rear", "lear"]:
        o[n] = np.r_[(1 - ah) * front[n][:2] + ah * tgt[n][:2], 1.0]
    o["rwri"][2] = 1.0 if aa > 0.3 else 0.0
    for n in ["nose", "leye", "reye"]: o[n] = np.r_[front[n][:2] + np.array([ah * 0.25 * WN, 0]), 1.0 if ah < 0.5 else 0.0]
    o["_face"] = front_face if ah < 0.15 else None; o["_hand"] = None
    return o

def sequence(row_y, sweep, point=False):
    F_HOLD, F_TURN, F_BACK0, F_BACK1 = 4, 22, 61, 78      # turn 1.1 s, write 2.4 s, turn back 1.05 s
    fr = []
    for f in range(N):
        if f < F_HOLD or f >= F_BACK1:
            o = {k: v.copy() for k, v in front.items()}; o["_face"] = front_face; o["_hand"] = None
        elif f < F_TURN:
            o = turn_pose((f - F_HOLD) / (F_TURN - F_HOLD), writing_pose(0, row_y, sweep))
        elif f < F_BACK0:
            u = (f - F_TURN) / (F_BACK0 - F_TURN)
            if point:   # pointing: reach once along the row and hold, no strokes
                o = writing_pose(0.5, row_y, sweep); o["_hand"] = None
                o["rwri"][:2] = np.array([bx0 + 30 + sm(u * 2.5) * sweep, row_y - 6])
            else:
                o = writing_pose(u, row_y, sweep)
            o["_face"] = None
        else:
            o = turn_pose((f - F_BACK0) / (F_BACK1 - F_BACK0), writing_pose(1, row_y, sweep), back=True)
        fr.append(o)
    return fr, {"front_hold": [0, F_HOLD], "turn": [F_HOLD, F_TURN], "writing": [F_TURN, F_BACK0], "turn_back": [F_BACK0, F_BACK1]}

import make_control as mc   # reuse its renderer (it rebuilds start.png identically on import)
jobs = {f"row{r}": (ROWS[r], 300, False) for r in range(6)}
jobs.update({"point_top": (ROWS[1], 260, True), "point_low": (ROWS[4], 260, True)})
for name, (row_y, sweep, point) in jobs.items():
    d = f"{OUT}/{name}"; os.makedirs(f"{d}/frames", exist_ok=True)
    fr, phases = sequence(row_y, sweep, point)
    for i, o in enumerate(fr): cv2.imwrite(f"{d}/frames/{i:03d}.png", mc.render(o))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", f"{d}/frames/%03d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", f"{d}/pose.mp4"], check=True)
    json.dump({"fps": FPS, "frames": N, "board_inner": base["board_inner"], "row_y": row_y, "sweep": sweep, "point": point, "phases": phases,
               "wrist_path": [[round(float(o["rwri"][0]), 1), round(float(o["rwri"][1]), 1)] for o in fr]}, open(f"{d}/plan.json", "w"), indent=1)
    st = cv2.imread(f"{E}/build/animate/start.png")
    cv2.imwrite(f"{d}/check.jpg", np.hstack([cv2.addWeighted(st, 0.6, mc.render(fr[i]), 0.9, 0) for i in (8, 13, 18, 40, 66, 72)]))
    print(name, "ok")
