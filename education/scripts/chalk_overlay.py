"""Make the generated clip show Nancy writing real maths with her own hand.
  1. Track her writing hand in the generated video (rtmlib DWPose, CPU).
  2. Person mask per frame (rembg BiRefNet-portrait) so chalk sits on the board BEHIND her.
  3. Reveal chalk text so its right edge follows the chalk tip (monotonic), on a baseline at hand height.
  4. Add the Kokoro line audio after the turn; upscale to 1280x720.
usage: chalk_overlay.py IN.mp4 OUT.mp4 "TEXT" AUDIO.wav AUDIO_START_S
"""
import json, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
inp, outp, text, wav, a0 = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
plan = json.load(open(f"{E}/build/animate/plan.json"))
bx0, by0, bx1, by1 = plan["board_inner"]
cap = cv2.VideoCapture(inp); fps = cap.get(cv2.CAP_PROP_FPS) or 16
frames = []
while True:
    ok, f = cap.read()
    if not ok: break
    frames.append(f)
H, W = frames[0].shape[:2]
print(len(frames), "frames", W, "x", H, "fps", fps)

# ---- 1. hand track ----
from rtmlib import Wholebody
wb = Wholebody(mode="balanced", backend="onnxruntime", device="cpu")
tips = []
for f in frames:
    k, s = wb(f)
    if len(k) == 0: tips.append(None); continue
    i = int(np.argmax(s[:, :17].mean(1))); k, s = k[i], s[i]
    best = None
    for wrist, hand in ((10, slice(112, 133)), (9, slice(91, 112))):       # right, then left
        hs = s[hand]; hk = k[hand]
        if s[wrist] < 0.3: continue
        # chalk tip = the hand keypoint furthest from the wrist among confident ones (fingertips), else the wrist
        good = hk[hs > 0.3]
        tip = good[np.argmax(np.linalg.norm(good - k[wrist], axis=1))] if len(good) else k[wrist]
        cand = (tip[1], tip)                                               # the raised (higher) hand writes
        if best is None or cand[0] < best[0]: best = cand
    tips.append(None if best is None else best[1].tolist())
json.dump(tips, open(outp + ".tips.json", "w"))

# ---- 2. person masks ----
from rembg import new_session, remove
sess = new_session("birefnet-portrait")
masks = []
for f in frames:
    m = remove(Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), session=sess, only_mask=True)
    m = m.filter(ImageFilter.MaxFilter(7))            # keep hand edges and the chalk stick
    masks.append(np.asarray(m.filter(ImageFilter.GaussianBlur(2.0)), np.float32) / 255)

# ---- 2b. erase the model's own (illegible) chalk: board behind her = clean board from frame 0 ----
plate = frames[0].astype(np.float32)
bm = np.zeros((H, W), np.float32); bm[by0 + 2:by1 - 2, bx0 + 2:bx1 - 2] = 1
bm = cv2.GaussianBlur(bm, (0, 0), 1.5)
for i in range(len(frames)):
    keep = 1 - bm * (1 - masks[i])                    # replace only board pixels not covered by Nancy
    frames[i] = np.clip(frames[i].astype(np.float32) * keep[..., None] + plate * (1 - keep[..., None]), 0, 255).astype(np.uint8)

# ---- 3. chalk text ----
w0, w1 = plan["phases"]["writing"]
on_board = [i for i, t in enumerate(tips) if t and i >= w0 - 2 and bx0 < t[0] < bx1 and by0 < t[1] < by1]
if not on_board: sys.exit("hand never reached the board")
ys = np.array([tips[i][1] for i in on_board]); xs = np.array([tips[i][0] for i in on_board])
base_y = float(np.median(ys)) + 10            # chalk baseline just under the fingertips
x_start = float(np.percentile(xs, 5)) - 6
font = ImageFont.truetype("/mnt/c/Windows/Fonts/segoepr.ttf", 34)
SS = 3                                         # supersample
tw = int(font.getlength(text)) + 20
glyph = Image.new("L", (tw * SS, 70 * SS), 0)
ImageDraw.Draw(glyph).text((10 * SS, 8 * SS), text, font=ImageFont.truetype("/mnt/c/Windows/Fonts/segoepr.ttf", 34 * SS), fill=255)
g = np.asarray(glyph, np.float32) / 255
rng = np.random.default_rng(5)
grain = rng.random(g.shape) ** 0.6                                # chalk breaks up on the slate grain
g = g * (0.55 + 0.45 * grain)
g = cv2.resize(g, (tw, 70), interpolation=cv2.INTER_AREA)
g = cv2.GaussianBlur(g, (0, 0), 0.6) * 0.92
gy0 = int(base_y - 46)                         # glyph box top in frame coords
reach = -1e9; out_frames = []
span = max(1.0, float(np.percentile(xs, 95)) - x_start)
text_w = tw - 20
for i, f in enumerate(frames):
    t = tips[i]
    if t and i >= w0 - 2 and by0 < t[1] < by1:
        # map hand progress across its writing span onto the text width, never going backwards
        reach = max(reach, (t[0] - x_start) / span * text_w + 10)
    vis = int(np.clip(reach, 0, tw))
    o = f.astype(np.float32)
    if vis > 0:
        a = np.zeros((H, W), np.float32)
        y0, y1 = max(0, gy0), min(H, gy0 + 70); x0 = int(x_start); x1 = min(W, x0 + vis)
        a[y0:y1, x0:x1] = g[y0 - gy0:y1 - gy0, :x1 - x0]
        a *= (1 - masks[i])                     # behind Nancy
        a[:by0, :] = 0; a[by1:, :] = 0; a[:, :bx0] = 0; a[:, bx1:] = 0
        chalk = np.array([236, 240, 238], np.float32)   # BGR, slightly cool white
        o = o * (1 - a[..., None]) + chalk * a[..., None]
    out_frames.append(np.clip(o, 0, 255).astype(np.uint8))

# ---- 4. encode 1280x720 + audio ----
tmp = outp + ".noaudio.mp4"
vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
for f in out_frames: vw.write(f)
vw.release()
dur = len(frames) / fps
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-itsoffset", str(a0), "-i", wav,
                "-filter_complex", f"[0:v]scale=1280:720:flags=lanczos,format=yuv420p[v];[1:a]apad,atrim=0:{dur}[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", outp], check=True)
os.remove(tmp)
print("written", outp, "hand on board in", len(on_board), "frames; baseline y", round(base_y), "x from", round(x_start))
