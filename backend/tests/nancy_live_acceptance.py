"""Check REAL Nancy Sales live-video evidence. Never accepts a rehearsal.
Input contains measurements and review outcomes only, not recordings or identity assets.
"""
from argparse import ArgumentParser
import json
import math
from pathlib import Path
from statistics import median

SCENARIOS = {"listening", "price_objection", "clear_refusal", "interruption_resume"}
NUMBER_KEYS = ("first_audio_ms", "stop_ms", "fps", "abs_av_ms")


def seq(row, name, minimum):
    values = row.get(name)
    if (not isinstance(values, list) or len(values) < minimum
            or any(type(x) not in (int,float) or not math.isfinite(x) or x < 0 for x in values)):
        return None
    return values


def p95(values):
    return sorted(values)[math.ceil(len(values)*0.95)-1]


def review(evidence):
    blockers, metrics = [], {}
    if evidence.get("mode") != "real_live_video" or evidence.get("fixture") is not False:
        blockers.append("real live video required; transport rehearsal is not evidence")
    if evidence.get("motion_profile") != "nancy-sales-face-v1":
        blockers.append("verify the configured open-source face worker")
    if not all(evidence.get(k) is True for k in ("source_rights_verified", "fixed_nancy_identity",
        "verified_heldout_face_expression", "identity_review_pass", "gesture_review_pass", "natural_lips_review_pass",
        "speaking_style_review_pass", "natural_hands_torso_review_pass")):
        blockers.append("rights, held-out face expressions, speaking style, lip-sync and natural hands/torso must pass review")
    scenarios = evidence.get("scenarios")
    if not isinstance(scenarios, dict) or not all(scenarios.get(k) is True for k in SCENARIOS):
        blockers.append("all four live scenarios must pass")
    first = seq(evidence, "first_audio_ms", 20)
    stops = seq(evidence, "stop_ms", 10)
    fps = seq(evidence, "fps", 4)
    av = seq(evidence, "abs_av_ms", 20)
    if first is None or stops is None or fps is None or av is None:
        blockers.append("insufficient valid observations: 20 reply starts, 10 interruptions, 4 FPS windows, 20 A/V observations")
    if first:
        metrics.update(first_audio_median_ms=median(first), first_audio_p95_ms=p95(first))
        if median(first) > 1000 or p95(first) > 1500:
            blockers.append("first reply audio exceeded target")
    if stops:
        metrics["worst_stop_ms"] = max(stops)
        if max(stops) > 250:
            blockers.append("interruption stop exceeded 250 ms")
    if fps:
        metrics["min_fps"] = min(fps)
        if min(fps) < 25:
            blockers.append("one or more video windows delivered fewer than 25 fps")
    if av:
        metrics["av_p95_abs_ms"] = p95(av)
        if p95(av) > 100:
            blockers.append("p95 audio/video offset exceeded 100 ms")
    return {"motion_acceptance_pass": not blockers, "blockers": blockers, "measured": metrics}


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("evidence",type=Path)
    a=p.parse_args()
    if a.evidence.stat().st_size > 250_000:
        p.error("Evidence should be a small JSON measurement summary, not media.")
    result=review(json.loads(a.evidence.read_bytes()))
    print(json.dumps(result,indent=2))
    return int(not result["motion_acceptance_pass"])


if __name__=="__main__":
    raise SystemExit(main())

