"""Extract simple 2D motion tracks from the masked teaching clips (silhouette on black).

Per sampled frame (12 fps): largest silhouette component -> torso box (rows where the body is
wide), shoulder line, and the raised-hand extremity (topmost silhouette point outside the torso).
All coordinates are normalised to torso width W with the origin at the torso's top-centre.
Output: one JSON with a track per clip. Licence-clean: OpenCV only, no model weights.
"""
import json, sys, cv2, numpy as np

FPS = 12

def track(path):
    cap = cv2.VideoCapture(path)
    src = cap.get(cv2.CAP_PROP_FPS) or 24
    step = max(1, round(src / FPS))
    out, i = [], 0
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    while True:
        ok, f = cap.read()
        if not ok: break
        if i % step: i += 1; continue
        i += 1
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        m = (g > 22).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        if n < 2: out.append(None); continue
        big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[big, cv2.CC_STAT_AREA] < 4000: out.append(None); continue
        mm = (lab == big)
        # also keep components touching the body region from above (raised forearm/hand)
        for c in range(1, n):
            if c != big and st[c, cv2.CC_STAT_AREA] > 300:
                mm |= (lab == c)
        rows = mm.sum(1)
        W = rows.max()
        torso_rows = np.where(rows > 0.6 * W)[0]
        top = int(torso_rows[0])
        cols = np.where(mm[top:top + 30].any(0))[0]
        cx = float(cols.mean()); tw = float(W)
        ys, xs = np.where(mm[:top])
        hand = None
        if len(ys) > 80:
            j = int(np.argmin(ys))
            hand = [round((xs[j] - cx) / tw, 3), round((ys[j] - top) / tw, 3)]
        out.append({"w": round(tw / f.shape[1], 3), "hand": hand, "cx": round(cx / f.shape[1], 3)})
    return out

if __name__ == "__main__":
    root, outp = sys.argv[1], sys.argv[2]
    man = json.load(open(root + "/manifest.json"))
    want = {"board_writing", "writing_and_explaining", "turning_towards_board", "right_hand_pointing", "left_hand_pointing", "teaching_gestures"}
    res = {}
    for x in man:
        if not x["status"].startswith("APPROVED") or x["gesture_id"] not in want: continue
        t = track(root + "/" + x["relative_path"])
        good = sum(1 for v in t if v)
        hands = sum(1 for v in t if v and v["hand"])
        res[x["clip_id"]] = {"gesture": x["gesture_id"], "fps": FPS, "frames": t, "q": x["quality_score"]}
        print(x["clip_id"], len(t), "body", good, "hand", hands, flush=True)
    json.dump(res, open(outp, "w"))
