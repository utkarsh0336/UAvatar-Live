"""Probe: render the anchor with single controls and save face close-ups + full frames for visual review."""
import json
import sys
import time

import cv2
import numpy as np

from lp_face import NancyLP, Pose

anchor, avatar_json, out = sys.argv[1], sys.argv[2], sys.argv[3]
frame = cv2.imread(anchor)
box = json.load(open(avatar_json))["face_box_first"]
t0 = time.time()
lp = NancyLP(frame, box)
print(f"setup {time.time() - t0:.1f}s  eye_ratio {lp.eye_ratio_s:.3f} lip_ratio {lp.lip_ratio_s:.3f}")
cases = [("anchor", None), ("recon", Pose()), ("yaw+3", Pose(yaw=3)), ("yaw-3", Pose(yaw=-3)),
         ("pitch+2", Pose(pitch=2)), ("pitch-2", Pose(pitch=-2)), ("roll+2.5", Pose(roll=2.5)),
         ("ty-.01", Pose(ty=-0.01)), ("gazeX+8", Pose(gaze_x=8)), ("gazeX-8", Pose(gaze_x=-8)),
         ("gazeY+6", Pose(gaze_y=6)), ("smile.4", Pose(smile=0.4)), ("smile.8", Pose(smile=0.8)),
         ("brow+6", Pose(brow=6)), ("brow-6", Pose(brow=-6)), ("eye.5", Pose(eye_open=0.5)),
         ("eye0", Pose(eye_open=0.0))]
x1, y1, x2, y2 = box
cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
tiles = []
times = []
for name, p in cases:
    t = time.time()
    img = frame.copy() if p is None else lp.render(p)
    times.append(time.time() - t)
    cv2.imwrite(f"{out}/full_{name}.png", img)
    c = img[max(0, cy - 110):cy + 110, max(0, cx - 100):cx + 100]
    c = cv2.resize(c, (400, 440), interpolation=cv2.INTER_CUBIC)
    cv2.putText(c, name, (6, 26), 0, 0.8, (0, 255, 255), 2)
    tiles.append(c)
while len(tiles) % 6:
    tiles.append(np.zeros_like(tiles[0]))
rows = [np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]
cv2.imwrite(f"{out}/probe_sheet.jpg", np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
d = cv2.absdiff(cv2.imread(f"{out}/full_recon.png"), frame)
print("recon vs anchor: mean abs diff %.2f, max %d; outside-mask max %d" % (
    d.mean(), d.max(), int((d * (lp.mask < 0.01)).max())))
print("render ms per frame (after warmup): median %.1f" % (1000 * float(np.median(times[3:]))))
