"""Loopback UCXO rehearsal with real CPU speech and synthetic mic/playout; no network services."""
from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

import numpy as np

from tests.fixture_call import Caller
from uav_backend.config import Settings
from uav_backend.sales_pilot import OVERVIEW
from uav_backend.server import App, serve


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--whisper", type=Path, required=True)
    p.add_argument("--kokoro", type=Path, required=True)
    p.add_argument("--voices", type=Path, required=True)
    p.add_argument("--no-prewarm", action="store_true", help="measure uncached first audio for comparison")
    args = p.parse_args()
    if not (args.whisper / "model.bin").is_file() or not args.kokoro.is_file() or not args.voices.is_file():
        p.error("existing local model files are required; nothing is downloaded by this test")
    s = Settings(llm_provider="sales-pilot-local", sales_nancy=True, whisper_model_dir=str(args.whisper),
                 kokoro_model=str(args.kokoro), kokoro_voices=str(args.voices), port=0,
                 sales_pilot_prewarm=not args.no_prewarm)
    app = App(s)
    words = ("What does U C X O do for approvals?", "Does it integrate with SAP, and how much does it cost?",
             "I am interested in exploring the approval workflow.", "Wait. No meeting, thanks.")
    lines = []
    for text in words:
        base_tts = getattr(app.tts, "tts", app.tts)
        samples, sr = base_tts.k.create(text, voice="am_michael", lang="en-us")
        idx = np.arange(round(len(samples) * 16000 / sr)) * sr / 16000
        lines.append((np.interp(idx, np.arange(len(samples)), samples) * .8).astype("float32"))
    srv = serve(s, app)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    caller = None
    try:
        caller = Caller(s.host, srv.server_address[1])
        caller.start()
        caller.wait_for(lambda: any(e["type"] == "ready" for e in caller.events), 10, "ready")
        ids = []
        for i, line in enumerate(lines, start=1):
            if i == 4:
                time.sleep(1.6)  # later than the app's short continuation/merge window
            caller.say(str(i), line)
            # Speculative drafts consume IDs, so committed turns are not necessarily consecutive.
            def next_spoken_id():
                return next((tid for who, tid, _ in caller.captions if who == "user" and tid not in ids), None)
            caller.wait_for(lambda: next_spoken_id() is not None, 30, f"buyer caption {i}")
            ids.append(next_spoken_id())
            if i == 3:
                caller.wait_for(lambda: ids[-1] in caller.playback_started, 30, "offer audio to start")
            else:
                caller.wait_for(lambda: ids[-1] in caller.metrics, 30, f"reply {i} to finish")
        caller.wait_for(lambda: ids[2] in caller.metrics, 10, "interrupted turn metrics")
        answers = {i: t for speaker, i, t in caller.captions if speaker == "avatar"}
        cited = [e for e in caller.events if e.get("type") == "caption" and e.get("source")]
        checks = {
            "overview_source": len(cited) == 1 and cited[0]["turn_id"] == ids[0] and cited[0]["source"]["id"] == OVERVIEW.id,
            "no_unverified_price_or_integration": "can't confirm pricing" in answers.get(ids[1], ""),
            "synthetic_barge_in": bool(caller.metrics[ids[2]].get("interrupted")),
            "refusal_no_pitch": "won't bring up a meeting" in answers.get(ids[3], "") and "?" not in answers[ids[3]],
            "no_server_errors": not caller.errors,
        }
        print(json.dumps({"checks": checks, "prewarmed": s.sales_pilot_prewarm, "captions": caller.captions,
                          "simulated_playout_metrics": caller.metrics, "errors": caller.errors}, indent=2))
        return 0 if all(checks.values()) else 1
    finally:
        if caller is not None:
            caller.close()
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
