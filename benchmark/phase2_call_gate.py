"""Evaluate private Nancy call reports. Missing evidence is never a pass."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def evaluate(reports, observed):
    valid = [r for r in reports if r.get("schema") == "nancy-call-timing/1" and isinstance(r.get("samples"), list)]
    # Saving twice from the same session is not a second call.
    unique = {json.dumps(r["samples"], sort_keys=True): r["samples"] for r in valid if r["samples"]}
    calls = list(unique.values())
    answered = [s for call in calls for s in call if s.get("status") == "answered"]
    delays = sorted(s["audibleReplyMs"] for s in answered if number(s.get("audibleReplyMs")))
    p95 = delays[math.ceil(.95 * len(delays)) - 1] if delays else None
    frames_ok = lambda s: (s.get("videoStartedWithAudio") is True and number(s.get("deliveredFps")) and
                           s["deliveredFps"] >= 25 and number(s.get("framesDrawn")) and
                           number(s.get("expectedFrames")) and s["expectedFrames"] > 0 and
                           s["framesDrawn"] >= .90 * s["expectedFrames"])
    bars = observed.get("audibleStopMs", [])
    bars = bars if isinstance(bars, list) else []
    measured_barges = sum(s.get("interruptedAfterAudio") is True for call in calls for s in call)
    lip = observed.get("maxAbsLipSyncMs")
    gates = {
        "physicalMicTestConfirmed": observed.get("physicalMicConfirmed") is True,
        "enoughAnsweredTurns": len(calls) >= 2 and len(answered) >= 20,
        "replySpeed": bool(delays) and len(delays) == len(answered) and median(delays) <= 1000 and p95 <= 1500,
        "videoDelivery": bool(answered) and all(frames_ok(s) for s in answered),
        "physicalLipSync": number(lip) and lip <= 100,
        "audibleInterruption": measured_barges >= 3 and len(bars) >= 3 and all(number(x) and x <= 250 for x in bars),
        "naturalMotionReviewed": observed.get("naturalMotionApproved") is True,
    }
    return {"pass": all(gates.values()), "gates": gates, "distinctCalls": len(calls), "answerCount": len(answered),
            "audibleBargeEvents": measured_barges, "replyMedianMs": median(delays) if delays else None,
            "replyP95Ms": p95, "trainingScope": "separate; this gate does not certify model training"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reports", nargs="+", type=Path)
    p.add_argument("--observations", type=Path, help="Reviewed physical-mic audio/video cues, separate from browser logs")
    a = p.parse_args()
    reports = [json.loads(path.read_text()) for path in a.reports]
    observed = json.loads(a.observations.read_text()) if a.observations else {}
    out = evaluate(reports, observed)
    print(json.dumps(out, indent=2))
    return int(not out["pass"])


if __name__ == "__main__":
    raise SystemExit(main())
