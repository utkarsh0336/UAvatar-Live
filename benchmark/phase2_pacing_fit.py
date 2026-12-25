"""Fit relative speaking duration on paired, consented acted phrases; never fit a voiceprint."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
from statistics import median, mean

import numpy as np


HOLDOUT = {"1005", "1006"}
PAIRS = {"DFA": ("NEU_XX", "HAP_XX"), "IEO": ("HAP_LO", "SAD_LO")}


def phrase_duration(asset):
    samples = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(asset), "-vn", "-ac", "1",
        "-ar", "16000", "-f", "f32le", "-"], timeout=20), dtype="<f4")
    n = 320
    frames = samples[:len(samples)//n*n].reshape(-1,n)
    envelope = np.sqrt(np.mean(frames**2,axis=1))
    if len(envelope)<20 or np.max(envelope) < .005:
        raise ValueError("invalid phrase audio")
    mask = envelope > max(.003, np.percentile(envelope,90)*.12)
    stable = np.convolve(mask.astype(float), np.ones(5), mode="same")>=3
    ix = np.flatnonzero(stable)
    if len(ix)<8:
        raise ValueError("not enough speech")
    return (int(ix[-1])-int(ix[0])+1)*.02


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("local_original_audio", type=Path)
    p.add_argument("--owner-consent-ref", required=True)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    if not a.owner_consent_ref.startswith("Sentinel_"):
        raise ValueError("owner consent reference missing")
    m = json.loads(a.manifest.read_text())
    original = a.local_original_audio.resolve()
    if len(m)!=24 or len({r["clip"] for r in m})!=24:
        raise ValueError("expected the consent-scoped 24-clip subset")
    cells = defaultdict(dict)
    for row in m:
        name = row["clip"].removesuffix("_silent.mp4")
        if Path(name).name != name or row["source"].rsplit("/",1)[-1] != name+".flv":
            raise ValueError("unverified original-media mapping")
        actor, phrase, condition = name.split("_",2)
        if actor != row["actor_group"] or phrase not in PAIRS or condition not in PAIRS[phrase]:
            raise ValueError("ambiguous phrase/condition pairing")
        asset = (original / (name+".flv")).resolve()
        if not asset.is_relative_to(original):
            raise ValueError("out-of-scope media")
        cells[actor,phrase][condition] = phrase_duration(asset)
    rows = defaultdict(list)
    for (actor, phrase), durations in cells.items():
        base, changed = PAIRS[phrase]
        rows[phrase].append((actor, durations[changed]/durations[base]))
    styles = {}
    for phrase, pairs in rows.items():
        train = [x for g,x in pairs if g not in HOLDOUT]
        test = [x for g,x in pairs if g in HOLDOUT]
        if len(train)!=4 or len(test)!=2:
            raise ValueError("actor-disjoint split incomplete")
        rate = median(train)
        base = mean(abs(t-1) for t in test)
        fitted = mean(abs(t-rate) for t in test)
        styles[phrase] = {"conditions": PAIRS[phrase], "fittedDurationRatio": round(rate,4),
                          "heldoutErrorFixedPace": round(base,4), "heldoutErrorFittedPace": round(fitted,4),
                          "experimentPass": fitted < base and all(abs(t-rate) <= abs(t-1) for t in test)}
    out = {"trainAudioClips": 16, "heldoutAudioClips": 8, "styleProfiles": styles,
           "scope": "offline duration only; no voice transfer, no speech generation or live conversation",
           "release": "not integrated; read speech does not establish real Sales prosody"}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out/"pacing_report.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))


if __name__ == "__main__":
    main()
