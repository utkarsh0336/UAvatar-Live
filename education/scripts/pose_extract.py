"""Local (CPU) DWPose keypoints via rtmlib for: Nancy's portrait, and the driver clip's frames.
Writes motion/pose_<name>.json: {"size":[w,h], "fps":f, "frames":[[ [x,y,score] *133 ] per person-0 ]}
usage: pose_extract.py image|video PATH NAME [start_s dur_s fps]
"""
import json, sys
import cv2, numpy as np
from rtmlib import Wholebody
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
kind, path, name = sys.argv[1:4]
wb = Wholebody(mode="balanced", backend="onnxruntime", device="cpu")
def best(img):
    kps, sc = wb(img)
    if len(kps) == 0: return None
    i = int(np.argmax(sc[:, :17].mean(1)))          # most confident body
    return np.concatenate([kps[i], sc[i][:, None]], 1).round(2).tolist()
out = {"frames": []}
if kind == "image":
    img = cv2.imread(path); out["size"] = [img.shape[1], img.shape[0]]; out["frames"].append(best(img))
else:
    s, d, fps = map(float, sys.argv[4:7])
    cap = cv2.VideoCapture(path); src = cap.get(cv2.CAP_PROP_FPS)
    out["fps"] = fps; t = s
    while t < s + d:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, img = cap.read()
        if not ok: break
        out["size"] = [img.shape[1], img.shape[0]]; out["frames"].append(best(img)); t += 1 / fps
json.dump(out, open(f"{E}/motion/pose_{name}.json", "w"))
fr = [f for f in out["frames"] if f]
print(name, len(out["frames"]), "frames,", len(fr), "with a person")
if fr:
    f = np.array(fr[0]); print("first frame body kps (x,y,score):", f[:17].round(0).tolist())
