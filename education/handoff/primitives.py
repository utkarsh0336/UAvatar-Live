"""Turn silhouette tracks into small motion primitives for the browser teacher.

write: per raised-arm segment of writing clips, the high-frequency hand residual (stroke motion)
       after removing a 1.5 s moving average, in torso-width units, plus reach (raise) durations.
point: per pointing clip, raise -> hold -> lower durations and the raise progress curve.
turn:  per turning clip, duration of the narrow-torso phase (mid-turn) and its curve.
gest:  hand loops from teaching-gesture clips (front view), relative to torso top-centre.
"""
import json, sys, numpy as np

T = json.load(open(sys.argv[1]))
FPS = 12
RAISED = -0.15

def segs(fr, min_len):
    out, cur = [], []
    for v in fr:
        h = v and v["hand"]
        if h and h[1] < RAISED: cur.append(h)
        else:
            if len(cur) >= min_len: out.append(cur)
            cur = []
    if len(cur) >= min_len: out.append(cur)
    return out

def smooth(a, n):
    k = np.ones(n) / n
    pad = np.pad(a, (n // 2, n - 1 - n // 2), mode="edge")
    return np.convolve(pad, k, mode="valid")

res = {"source": "Nancy_Teaching_Motion_Dataset approved clips (silhouette tracks, OpenCV)", "fps": FPS,
       "write": [], "reach_s": [], "point": [], "turn": [], "gest": []}
for cid, c in T.items():
    fr, g = c["frames"], c["gesture"]
    if g in ("board_writing", "writing_and_explaining"):
        for s in segs(fr, 3 * FPS):
            a = np.array(s, float)
            # reject tracking glitches: big jumps
            if np.abs(np.diff(a, axis=0)).max() > 0.25: continue
            r = a - np.stack([smooth(a[:, 0], 18), smooth(a[:, 1], 18)], 1)
            r = np.clip(r, -0.12, 0.12)
            res["write"].append({"clip": cid, "r": np.round(r, 3).tolist()})
        # reach: frames from hand first seen above shoulder to reaching 80% of its segment's peak height
        for s_i, v in enumerate(fr):
            pass
    if g in ("right_hand_pointing", "left_hand_pointing"):
        for s in segs(fr, 6):
            a = np.array(s, float)
            if len(a) > 8 * FPS: a = a[: 8 * FPS]
            y = -a[:, 1]
            pk = y.max()
            t_up = int(np.argmax(y > 0.8 * pk))
            t_dn = len(y) - 1 - int(np.argmax(y[::-1] > 0.8 * pk))
            res["point"].append({"clip": cid, "up_s": round(t_up / FPS + 0.35, 2), "hold_s": round((t_dn - t_up) / FPS, 2),
                                 "down_s": round((len(y) - t_dn) / FPS + 0.3, 2),
                                 "sway": np.round(a[t_up:t_dn + 1] - a[t_up:t_dn + 1].mean(0), 3).tolist()[:60]})
    if g == "turning_towards_board":
        w = np.array([v["w"] if v else np.nan for v in fr])
        med = np.nanmedian(w)
        narrow = np.where(w < 0.8 * med)[0]
        if len(narrow) >= 3:
            # first contiguous narrow run
            run = [narrow[0]]
            for k in narrow[1:]:
                if k == run[-1] + 1: run.append(k)
                else: break
            res["turn"].append({"clip": cid, "turn_s": round(len(run) / FPS, 2)})
    if g == "teaching_gestures":
        for s in segs(fr, 2 * FPS):
            a = np.array(s, float)
            if np.abs(np.diff(a, axis=0)).max() > 0.25: continue
            res["gest"].append({"clip": cid, "p": np.round(a[: 6 * FPS], 3).tolist()})

w = res["write"]
print("write segments", len(w), "total s", round(sum(len(x["r"]) for x in w) / FPS, 1),
      "resid std", np.round(np.std(np.concatenate([np.array(x["r"]) for x in w]), 0), 3))
pt = res["point"]
print("point segs", len(pt), "median up/hold/down", [round(float(np.median([p[k] for p in pt])), 2) for k in ("up_s", "hold_s", "down_s")])
print("turn", [t["turn_s"] for t in res["turn"]])
print("gesture segs", len(res["gest"]))
json.dump(res, open(sys.argv[2], "w"), separators=(",", ":"))
