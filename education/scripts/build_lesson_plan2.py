"""Chalkboard lesson plan: which clip plays each line, chalk text per board row, audio splits,
and the Ditto job list for the talking parts (new chalkboard scene, source = build/animate/start.png)."""
import json, os
import numpy as np, soundfile as sf
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
T = f"{E}/build/tts"; OUT = f"{E}/build/chalk2"; os.makedirs(f"{OUT}/wav", exist_ok=True)
lines = json.load(open(f"{E}/build/lesson_lines.json"))
man = {m["id"]: m for m in json.load(open(f"{T}/manifest.json"))}
BOARD = [  # short chalk versions of each part's board lines (row index = board line index)
    ["Quadratic equations", "ax² + bx + c = 0", "a, b, c real, a ≠ 0", "Degree 2: at most 2 roots"],
    ["x² − 5x + 6 = 0", "−5x = −2x − 3x", "x² − 2x − 3x + 6 = 0", "x(x − 2) − 3(x − 2) = 0", "(x − 2)(x − 3) = 0", "x = 2  or  x = 3"],
    ["x = (−b ± √(b² − 4ac)) / 2a", "2x² + 3x − 2 = 0", "a = 2,  b = 3,  c = −2", "D = 9 + 16 = 25", "x = (−3 ± 5) / 4", "x = 1/2  or  x = −2"],
    ["D = b² − 4ac", "D > 0: two distinct roots", "D = 0: two equal roots", "D < 0: no real roots", "x² + 2x + 5:  D = −16"],
]
ROW_USE = {}
def ROW_CLIP_FOR(r):   # alternate main / variant motion for rows 0-3
    n = ROW_USE.get(r, 0); ROW_USE[r] = n + 1
    return f"row{r}"                       # variants were not rendered (out-of-memory on the pods); main motion for every use
POINT_CLIP = lambda r: "point_top" if r <= 2 else "point_low"
WAN_LEN = (81 + 49) / 16          # clip A + clip B
def split_at(wav, lo=6.5, hi=7.4):
    a, sr = sf.read(wav, dtype="float32")
    if a.ndim > 1: a = a.mean(1)
    if len(a) / sr <= WAN_LEN - 0.1: return None, sr, a
    win = int(0.04 * sr); best, bt = 9, hi
    for t in np.arange(lo, hi, 0.02):
        s = int(t * sr); r = float(np.sqrt((a[s:s + win] ** 2).mean() + 1e-12))
        if r < best: best, bt = r, float(t)
    return round(bt, 2), sr, a
plan, jobs = [], []
for L in lines:
    si, gi, kind, tgt = L["si"], L["gi"], L["kind"], L["target"]
    wav = f"{T}/{L['id']}.wav"; dur = man[L["id"]]["dur"]
    # board rows already written before this line (current line's own row comes from this line)
    seen = set(x["target"] for x in lines if x["si"] == si and x["gi"] < gi and x["kind"] == "write")
    item = {"id": L["id"], "si": si, "gi": gi, "kind": kind, "target": tgt, "say": L["say"], "dur": dur,
            "rows_before": sorted(seen), "board": BOARD[si]}
    if kind in ("write", "point"):
        item["clip"] = ROW_CLIP_FOR(tgt) if kind == "write" else POINT_CLIP(tgt)
        sp, sr, a = split_at(wav)
        item["split"] = sp
        if sp is not None:
            rem = f"{OUT}/wav/{L['id']}_b.wav"; sf.write(rem, a[int(sp * sr):], sr)
            jobs.append({"id": L["id"] + "_b", "wav": rem}); item["talk"] = L["id"] + "_b"
    else:
        jobs.append({"id": L["id"], "wav": wav}); item["talk"] = L["id"]
    plan.append(item)
for x in ["yes_go", "think", "back"]: jobs.append({"id": x, "wav": f"{T}/{x}.wav"})
jobs.append({"id": "idle", "wav": f"{T}/sil12.wav", "silent": True})
jobs.append({"id": "listen", "wav": f"{T}/sil8.wav", "silent": True, "look": [[0.3, 7.6, 0, 0, -5]], "nod": [[2.0, 3], [5.2, 2.5]]})
json.dump(plan, open(f"{OUT}/plan.json", "w"), indent=1)
json.dump(jobs, open(f"{OUT}/ditto_jobs.json", "w"), indent=1)
wl = [p for p in plan if p["kind"] in ("write", "point")]
print(len(plan), "lines;", len(wl), "use cloud clips;", sum(1 for p in wl if p.get("split")), "split;", len(jobs), "Ditto jobs")
print("talk seconds:", round(sum(sf.info(j["wav"]).duration for j in jobs), 1))
