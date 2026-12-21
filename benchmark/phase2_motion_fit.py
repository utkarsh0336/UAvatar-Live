"""Fit a motion-only style profile. Keep actor footage, faces, voices and landmarks out of outputs."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np


HOLDOUT = frozenset(("1005", "1006"))
CHANNELS = {"smile": ("mouthSmileLeft", "mouthSmileRight"), "brow": ("browInnerUp", "browOuterUpLeft", "browOuterUpRight"),
            "blink": ("eyeBlinkLeft", "eyeBlinkRight")}
STYLES = {"NEU": "neutral", "HAP": "warm", "SAD": "subdued"}
PHASES = 24


def extract(path, task):
    vision = mp.tasks.vision
    opts = vision.FaceLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(task)),
        running_mode=vision.RunningMode.VIDEO, output_face_blendshapes=True, num_faces=1)
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        cap.release()
        raise ValueError("invalid clip frame rate")
    points, t = [], []
    seen = 0
    try:
        with vision.FaceLandmarker.create_from_options(opts) as detector:
            while True:
                ret, img = cap.read()
                if not ret:
                    break
                seen += 1
                if seen % 2 == 0:
                    continue
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                hit = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), round((seen-1)*1000/fps))
                if not hit.face_blendshapes:
                    continue
                d = {s.category_name: s.score for s in hit.face_blendshapes[0]}
                points.append([np.mean([d[k] for k in ks]) for ks in CHANNELS.values()])
                t.append(seen-1)
    finally:
        cap.release()
    if seen < 15 or len(points) / ((seen+1)//2) < 0.85:
        raise ValueError("not enough usable motion in clip")
    return np.stack([np.interp(np.linspace(0, seen-1, PHASES), t, col) for col in np.asarray(points).T], axis=1)


def actor_balanced_profile(rows, style=None):
    groups = sorted({g for g,l,_ in rows if style is None or l==style})
    return np.median([np.median([x for gg,l,x in rows if gg==g and (style is None or style==l)], axis=0)
                      for g in groups], axis=0)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clip_folder", type=Path)
    p.add_argument("face_task", type=Path)
    p.add_argument("--owner-consent-ref", required=True, help="explicit owner go-ahead for local motion-only fit on this subset")
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    if not a.owner_consent_ref.startswith("Sentinel_"):
        raise ValueError("owner motion-training consent reference missing")
    source = a.clip_folder.resolve()
    manifest = json.loads((source / "manifest.json").read_text())
    if len(manifest) != 24 or len({r["clip"] for r in manifest}) != 24:
        raise ValueError("only the documented 24-clip motion subset is scoped by this script")
    rows = []
    for m in manifest:
        path = (source/m["clip"]).resolve()
        if not path.is_relative_to(source) or path.suffix != ".mp4" or not path.name.endswith("_silent.mp4"):
            raise ValueError("not a scoped silent-motion clip")
        if hashlib.sha256(path.read_bytes()).hexdigest() != m["sha256"]:
            raise ValueError("motion asset hash mismatch")
        style = STYLES[m["source_condition"].split("_")[0]]
        track = extract(path, a.face_task)
        # Clip-relative neutralize static morphology; no landmarks or per-actor templates are saved.
        dynamic = track - np.median(track[:4], axis=0)
        rows.append((m["actor_group"], style, dynamic))
    train = [r for r in rows if r[0] not in HOLDOUT]
    test = [r for r in rows if r[0] in HOLDOUT]
    if len({g for g,_,_ in train}) != 4 or len({g for g,_,_ in test}) != 2 or any(
            {l for _,l,_ in r} != set(STYLES.values()) for r in (train,test)):
        raise ValueError("actor-disjoint, style-complete split required")
    base = actor_balanced_profile(train)
    model = {l: actor_balanced_profile(train,l) for l in STYLES.values()}
    err = lambda x, y: float(np.abs(x-y).mean())
    prev = np.mean([err(x,base) for _,_,x in test])
    after = np.mean([err(x,model[l]) for _,l,x in test])
    by_actor = [(np.mean([err(x,base) for gg,_,x in test if g==gg]),
                 np.mean([err(x,model[l]) for gg,l,x in test if g==gg])) for g in sorted(HOLDOUT)]
    passed = bool(prev > 0 and after <= .90*prev and all(y <= x for x,y in by_actor))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out/"aggregate_motion_candidate.json").write_text(json.dumps({"channels": list(CHANNELS),
        "styles": {l: np.round(v,5).tolist() for l,v in model.items()}, "status": "offline_only_not_integrated"}, indent=2))
    report = {"training_clips": len(train), "heldout_clips": len(test), "actor_split": [4,2],
              "heldout_baseline_mean_motion_error": round(float(prev),6),
              "heldout_style_conditioned_mean_motion_error": round(float(after),6), "technical_gate_pass": passed,
              "required": "at least 10% relative error reduction and no held-out-actor regression",
              "scope": "silent acted expression motion only; no identity, voice, listening/interrupt timing or photoreal renderer fitting",
              "release": "experimental, no deployment; Phase 2 remains open"}
    (a.out/"motion_report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
