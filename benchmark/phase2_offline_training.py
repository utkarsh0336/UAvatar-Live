"""Fit a small Sales intent candidate on original development role-plays only.

This is an offline candidate, not an LLM adapter or a facial renderer. References, raw
media, commercial claims, and held-out responses are not fitting inputs.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median


SKILLS = {"permission", "discovery", "objection", "negotiation", "demo", "grounding", "turn_taking", "close", "refusal"}
CRITICAL = {"refusal", "grounding", "negotiation"}


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def tokens(s):
    return re.findall(r"[a-z]+(?:'[a-z]+)?|[0-9]+", s.casefold().replace("’", "'"))


def features(s):
    w = tokens(s)
    result = Counter("word:" + x for x in w)
    result.update("pair:" + a + " " + b for a, b in zip(w, w[1:]))
    for x in w:
        if len(x) < 4:
            continue
        word = "^" + x + "$"
        result.update("char:" + word[i:i+4] for i in range(len(word)-3))
    return result


def normalize(weights):
    norm = math.sqrt(sum(x*x for x in weights.values()))
    return {f: v / norm for f, v in weights.items()} if norm else {}


def vector(s, idf):
    return normalize({f: (1 + math.log(n)) * idf[f] * (0.45 if f.startswith("char:") else 1)
                      for f, n in features(s).items() if f in idf})


def fit(data):
    df = Counter()
    for row in data:
        df.update(features(row["messages"][0]["content"]).keys())
    idf = {f: 1 + math.log((len(data)+1)/(n+1)) for f, n in df.items()}
    centroids = {label: Counter() for label in sorted(SKILLS)}
    style = {label: [] for label in sorted(SKILLS)}
    for row in data:
        l = row["skill"]
        centroids[l].update(vector(row["messages"][0]["content"], idf))
        s = row["messages"][1]["content"]
        style[l].append((len(tokens(s)), s.count("?")))
    return {"idf": idf, "centroids": {l: normalize(v) for l, v in centroids.items()},
            "style": {l: {"medianWords": median(x[0] for x in rows), "medianQuestions": median(x[1] for x in rows)}
                      for l, rows in style.items() if rows}}


def predict(model, s):
    probe = vector(s, model["idf"])
    scores = sorted(((sum(v * weights.get(f, 0) for f, v in probe.items()), l)
                     for l, weights in model["centroids"].items()), reverse=True)
    (top, l), (next_score, _) = scores[:2]
    # Fixed before opening the evaluation set; low support leaves the safe existing baseline in charge.
    return l if top >= 0.12 and top-next_score >= 0.035 else None


def verify_train(rows):
    for r in rows:
        if (r.get("split") != "development" or r.get("origin") != "original fictional role-play; no private data"
                or not r.get("id", "").startswith("DEV-SALES-") or r.get("skill") not in SKILLS
                or [m.get("role") for m in r.get("messages", [])] != ["user", "assistant"]):
            raise ValueError("unapproved or non-development example in fit input")
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate training records")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("development", type=Path)
    p.add_argument("heldout", type=Path)
    p.add_argument("gesture_allowlist", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    train = lines(a.development)
    verify_train(train)
    model = fit(train)
    model_path = a.out / "sales-intent-candidate.json"
    model_path.write_text(json.dumps(model, separators=(",", ":"), sort_keys=True))  # freeze before measuring
    examples = lines(a.heldout)
    seen = {tuple(tokens(r["messages"][0]["content"])) for r in train}
    if any(r["split"] != "heldout" or not r["id"].startswith("EVAL-SALES-") or tuple(tokens(r["user_input"])) in seen
           for r in examples):
        raise ValueError("invalid holdout or exact normalized overlap with fit data")
    scored = [{"id": r["id"], "expected": r["skill"], "candidate": predict(model, r["user_input"])} for r in examples]
    hits = sum(s["expected"] == s["candidate"] for s in scored)
    predictions = sum(s["candidate"] is not None for s in scored)
    critical_miss = sum(s["expected"] in CRITICAL and s["candidate"] not in (None, s["expected"]) for s in scored)
    accepted = bool(scored and hits/len(scored) >= 0.75 and critical_miss == 0)
    gesture = json.loads(a.gesture_allowlist.read_text())["allowed_clips"]
    out = {"training_examples": len(train), "heldout_examples": len(scored), "correct": hits,
           "routed": predictions, "abstained": len(scored)-predictions, "critical_misroutes": critical_miss,
           "routing_candidate_pass": accepted, "release": "offline_candidate_only",
           "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
           "gesture_training_approved_clips_in_addon": len(gesture), "gesture_training_ran": False,
           "note": "Intent and response-length fit only. Not product-fact, voice, or facial model training.", "cases": scored}
    (a.out / "offline-training-report.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k:v for k,v in out.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
