"""Compose the chalkboard lesson: one mp4 per lesson line (832x480, 16 fps for cloud clips -> output 25 fps).
Writing/pointing lines: cloud clip of the row (model's own chalk erased), rows written earlier drawn behind
Nancy, the new row revealed exactly at her chalk tip; first audio part. If the line is longer, a lip-synced
Ditto clip (same scene) continues with the rest of the audio, joined by a 0.2 s cross-fade.
Face lines: Ditto clip with the current board drawn on. Writes build/chalk/web/media/<id>.mp4 + manifest."""
import json, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
A = f"{E}/build/animate2"; C = f"{E}/build/chalk2"; WEB = f"{C}/web/media"; CACHE = f"{C}/cache"
for d in (WEB, CACHE): os.makedirs(d, exist_ok=True)
DIT = os.path.expanduser("~/edu-render/chalk2")
plan = json.load(open(f"{C}/plan.json"))
SC = json.load(open(f"{A}/scene.json"))
bx0, by0, bx1, by1 = 18, 0, SC["W"], SC["H"]
ROWS = SC["rows"]
X0 = SC["x0"]                                   # chalk lines start where the pose sweep starts
ERASE_X = X0 - 22                               # model scribbles are removed right of this line
FONT = "/mnt/c/Windows/Fonts/segoepr.ttf"
W, H = SC["W"], SC["H"]
only = set(sys.argv[1:])

def read(path):
    cap = cv2.VideoCapture(path); fr = []
    while True:
        ok, f = cap.read()
        if not ok: break
        fr.append(cv2.resize(f, (W, H)) if f.shape[1] != W else f)
    return fr, cap.get(cv2.CAP_PROP_FPS) or 25

_glyph = {}
def glyph(text):
    """Chalk alpha for one board line, width-fitted to the board."""
    if text in _glyph: return _glyph[text]
    size = 36
    while size > 18 and ImageFont.truetype(FONT, size).getlength(text) > 1000 - X0 - 12: size -= 1
    SS = 3; f = ImageFont.truetype(FONT, size * SS)
    tw = int(f.getlength(text) / SS) + 12
    im = Image.new("L", (tw * SS, 60 * SS), 0); ImageDraw.Draw(im).text((2 * SS, 4 * SS), text, font=f, fill=255)
    g = np.asarray(im, np.float32) / 255
    rng = np.random.default_rng(abs(hash(text)) % 2**32)
    g = g * (0.55 + 0.45 * rng.random(g.shape) ** 0.6)
    g = cv2.GaussianBlur(cv2.resize(g, (tw, 60), interpolation=cv2.INTER_AREA), (0, 0), 0.6) * 0.92
    _glyph[text] = (g, size); return _glyph[text]

def stamp(alpha, text, row, upto=None):
    g, _ = glyph(text); y0 = ROWS[row] - 44; w = g.shape[1] if upto is None else int(np.clip(upto, 0, g.shape[1]))
    if w <= 0: return
    ys, ye = max(0, y0), min(H, y0 + g.shape[0]); xe = min(W, X0 + w)
    alpha[ys:ye, X0:xe] = np.maximum(alpha[ys:ye, X0:xe], g[ys - y0:ye - y0, :xe - X0])

def apply(frame, alpha, mask=None):
    a = alpha if mask is None else alpha * (1 - mask)
    a = a.copy(); a[:by0] = 0; a[by1:] = 0; a[:, :bx0] = 0; a[:, bx1:] = 0
    o = frame.astype(np.float32) * (1 - a[..., None]) + np.array([236, 240, 238], np.float32) * a[..., None]
    return np.clip(o, 0, 255).astype(np.uint8)

_tracked = {}
def tracked(clip):
    """Per cloud clip (cached): hand tips + person masks, and frames with the model's chalk erased."""
    if clip in _tracked: return _tracked[clip]
    fa, fps = read(f"{A}/wan_raw/{clip}_A.mp4"); fb, _ = read(f"{A}/wan_raw/{clip}_B.mp4")
    fr = fa + fb[1:]                              # B starts from A's last frame
    cp = f"{CACHE}/{clip}.npz"
    if os.path.exists(cp):
        z = np.load(cp, allow_pickle=True); tips, masks = list(z["tips"]), z["masks"].astype(np.float32) / 255
    else:
        from rtmlib import Wholebody
        from rembg import new_session, remove
        wb = Wholebody(mode="balanced", backend="onnxruntime", device="cpu"); sess = new_session("u2net_human_seg")
        tips, masks = [], []
        for f in fr:
            k, s = wb(f); tip = None
            if len(k):
                i = int(np.argmax(s[:, :17].mean(1))); k, s = k[i], s[i]; best = None
                for wr, hs in ((10, slice(112, 133)), (9, slice(91, 112))):
                    if s[wr] < 0.3: continue
                    good = k[hs][s[hs] > 0.3]
                    t = good[np.argmax(np.linalg.norm(good - k[wr], axis=1))] if len(good) else k[wr]
                    if best is None or t[1] < best[1]: best = t
                tip = None if best is None else [float(best[0]), float(best[1])]
            tips.append(tip)
            m = remove(Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), session=sess, only_mask=True).filter(ImageFilter.MaxFilter(9))
            masks.append(np.asarray(m.filter(ImageFilter.GaussianBlur(2.0)), np.float32) / 255)
        masks = np.stack(masks)
        np.savez_compressed(cp, tips=np.array(tips, dtype=object), masks=(masks * 255).astype(np.uint8))
    plate = fr[0].astype(np.float32)
    bo = cv2.imread(f"{A}/board_only.png").astype(np.float32)
    ref = (slice(380, 570), slice(620, 1010))                        # pure board in both images
    gain = plate[ref].reshape(-1, 3).mean(0) / np.maximum(bo[ref].reshape(-1, 3).mean(0), 1)
    sa = cv2.GaussianBlur(cv2.imread(f"{A}/alpha.png", 0).astype(np.float32) / 255, (0, 0), 3)
    sa = np.clip(cv2.dilate(sa, np.ones((9, 9), np.uint8)) * 1.5, 0, 1)
    plate = plate * (1 - sa[..., None]) + np.clip(bo * gain, 0, 255) * sa[..., None]
    bm = np.ones((H, W), np.float32); bm[:, :20] = 0; bm = cv2.GaussianBlur(bm, (0, 0), 3.0)
    clean = []
    for i, f in enumerate(fr):
        keep = 1 - bm * (1 - masks[i])
        clean.append(np.clip(f.astype(np.float32) * keep[..., None] + plate * (1 - keep[..., None]), 0, 255).astype(np.uint8))
    _tracked[clip] = (clean, fps, tips, masks); return _tracked[clip]

def encode(frames, fps, wav_parts, out):
    """frames at fps -> 25 fps H.264 + AAC (audio parts: list of (wav, start_s, dur_s or None, at_s))."""
    tmp = out + ".v.mp4"
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for f in frames: vw.write(f)
    vw.release()
    dur = len(frames) / fps
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", tmp]; flt = []; labels = []
    for n, (wav, ss, d, at) in enumerate(wav_parts):
        cmd += ["-i", wav]
        trim = f"atrim={ss}" + (f":{ss + d}" if d else "")
        flt.append(f"[{n + 1}:a]{trim},asetpts=PTS-STARTPTS,adelay={int(at * 1000)}|{int(at * 1000)}[a{n}]"); labels.append(f"[a{n}]")
    flt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad,atrim=0:{dur:.3f}[a]")
    flt.append("[0:v]fps=25,format=yuv420p[v]")
    cmd += ["-filter_complex", ";".join(flt), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True); os.remove(tmp)

def talk_frames(tid, rows_done, board):
    fr, fps = read(f"{DIT}/{tid}.mp4")
    a = np.zeros((H, W), np.float32)
    for r in rows_done: stamp(a, board[r], r)
    return [apply(f, a) for f in fr], fps

START_FRAME = cv2.imread(f"{A}/start.png")
def board_after(p):
    a = np.zeros((H, W), np.float32)
    for r in sorted(set(p["rows_before"] + ([p["target"]] if p["kind"] == "write" else []))): stamp(a, p["board"][r], r)
    return a
# board rows at the measured chalk height: median fingertip y of each row clip while writing, +30 px
for r in range(6):
    try:
        _, _, tps, _ = tracked(f"row{r}")
        ys = [t[1] for i, t in enumerate(tps) if t is not None and 35 <= i < 91 and t[0] > X0 - 30]
        if ys: ROWS[r] = int(min(max(np.median(ys) + 30, 36), H - 60))
    except Exception as e:
        print("row", r, "measure failed:", e)
print("rows at chalk height:", ROWS)
manifest = {"W": W, "H": H, "rows": ROWS, "x0": X0, "board_inner": [bx0, by0, bx1, by1], "font": "Segoe Print", "lines": {}}
for p in plan:
    if only and p["id"] not in only: continue
    out = f"{WEB}/{p['id']}.mp4"; board = p["board"]; before = p["rows_before"]
    if p["kind"] in ("write", "point"):
        clean, fps, tips, masks = tracked(p["clip"])
        base = np.zeros((H, W), np.float32)
        for r in before: stamp(base, board[r], r)
        frames = []; reach = -1e9; row = p["target"]
        for i, f in enumerate(clean):
            a = base.copy()
            if p["kind"] == "write":
                t = tips[i]
                if t is not None and t[0] > X0 - 30 and abs(t[1] - (ROWS[row] - 30)) < 70 and (35 <= i < 81 + 10):
                    reach = max(reach, t[0] - X0 + 4)
                stamp(a, board[row], row, upto=reach)
            frames.append(apply(f, a, masks[i]))
        if p["kind"] == "write":   # make sure the full line is on the board once she has turned away
            last = np.zeros((H, W), np.float32)
            for r in before + [row]: stamp(last, board[r], r)
            for i in range(81 + 10, len(frames)): frames[i] = apply(clean[i], last, masks[i])
        wav = f"{E}/build/tts/{p['id']}.wav"
        if p.get("talk"):
            done_rows = before + ([row] if p["kind"] == "write" else [])
            tf, tfps = talk_frames(p["talk"], done_rows, board)
            # resample cloud frames (16 fps) to 25 fps by nearest frame, then cross-fade 5 frames into Ditto
            n25 = int(round(len(frames) / fps * 25)); f25 = [frames[min(len(frames) - 1, int(k * fps / 25))] for k in range(n25)]
            X = 10
            for k in range(X):
                w = (k + 1) / (X + 1); f25[-X + k] = cv2.addWeighted(f25[-X + k], 1 - w, tf[k], w, 0)
            allf = f25 + tf[X:]
            encode(allf, 25, [(wav, 0, p["split"], 0.0), (f"{C}/wav/{p['talk']}.wav", 0, None, len(f25) / 25 - X / 25)], out)
        else:
            # dissolve the last 0.4 s into the exact start frame (real Nancy), where the idle loop begins
            n25 = int(round(len(frames) / fps * 25)); f25 = [frames[min(len(frames) - 1, int(k * fps / 25))] for k in range(n25)]
            home = apply(START_FRAME, board_after(p))
            X = 10
            for k in range(X):
                w = (k + 1) / X; f25[-X + k] = cv2.addWeighted(f25[-X + k], 1 - w, home, w, 0)
            encode(f25, 25, [(wav, 0, None, 0.0)], out)
    else:
        done_rows = before
        tf, tfps = talk_frames(p["talk"], done_rows, board)
        encode(tf, tfps, [(f"{E}/build/tts/{p['id']}.wav", 0, None, 0.0)], out)
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout)
    manifest["lines"][p["id"]] = {"file": f"media/{p['id']}.mp4", "dur": round(d, 2), "kind": p["kind"], "clip": p.get("clip"),
                                  "rows_after": sorted(set(before + ([p["target"]] if p["kind"] == "write" else [])))}
    print(p["id"], p["kind"], p.get("clip", "-"), round(d, 2), "s", flush=True)
# loops and phrases (no board baked; the page draws the current board over these)
for x in ["idle", "listen", "yes_go", "think", "back"]:
    if only and x not in only: continue
    src = f"{DIT}/{x}.mp4"; out = f"{WEB}/{x}.mp4"
    vf = "split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,format=yuv420p" if x in ("idle", "listen") else "format=yuv420p"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-movflags", "+faststart"]
    cmd += ["-an"] if x in ("idle", "listen") else ["-c:a", "aac", "-b:a", "96k"]
    subprocess.run(cmd + [out], check=True); manifest["lines"][x] = {"file": f"media/{x}.mp4"}
    print(x, "ok", flush=True)
# chalk row images for the page overlay (identical pixels to the baked chalk)
os.makedirs(f"{C}/web/board", exist_ok=True); manifest["png"] = {}
for si in sorted(set(p["si"] for p in plan)):
    bd = next(p["board"] for p in plan if p["si"] == si); manifest["png"][si] = {}
    for r, text in enumerate(bd):
        g, size = glyph(text)
        rgba = np.zeros((g.shape[0], g.shape[1], 4), np.uint8); rgba[..., :3] = (238, 240, 236); rgba[..., 3] = (g * 255).astype(np.uint8)
        fn = f"board/s{si}_r{r}.png"; Image.fromarray(rgba, "RGBA").save(f"{C}/web/{fn}")
        manifest["png"][si][r] = {"file": fn, "w": int(g.shape[1]), "size": size}
mp = f"{C}/web/chalk_manifest.json"
if os.path.exists(mp) and only:
    old = json.load(open(mp)); old["lines"].update(manifest["lines"]); manifest = old
json.dump(manifest, open(mp, "w"), indent=1)
print("manifest lines:", len(manifest["lines"]))
