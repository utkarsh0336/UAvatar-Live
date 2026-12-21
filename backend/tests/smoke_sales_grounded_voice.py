"""Synthetic localhost calls only; no real visitor audio or dataset excerpts."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
from tests.fixture_call import Caller
from uav_backend.speech import KokoroTTS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", action="store_true")
    args = ap.parse_args()
    b = Path.home() / ".cache/uavatar-live/models/kokoro"
    t = KokoroTTS(str(b / "kokoro-v1.0.onnx"), str(b / "voices-v1.0.bin"), voice="am_michael")
    cases = (
        ("What are UCXO digital forms?", "UCXO-FORMS-01"),
        ("What is U Avatar AI?", "UAVATAR-OVERVIEW-01"),
        ("Can UCXO connect to SAP and what does it cost?", None),
    )
    lines = []
    for phrase, _ in cases:
        pcm = t.synthesize(phrase)
        lines.append((.8 * np.interp(np.arange(round(len(pcm)*16000/t.sample_rate))*t.sample_rate/16000,
                                    np.arange(len(pcm)), pcm)).astype("float32"))
    rows = []
    for (phrase, expected), line in zip(cases, lines):
        c = Caller("127.0.0.1", 8787)
        try:
            c.start()
            c.wait_for(lambda: any(e["type"] == "ready" for e in c.events), 10, "ready")
            c.say("grounding", line)
            c.wait_for(lambda: bool(c.metrics) or bool(c.errors), 35, "measured turn")
            m = next(iter(c.metrics.values()), {})
            sid = next((e["source"]["id"] for e in c.events if e.get("source")), None)
            captions = c.captions
            answer = next((v for who, _, v in reversed(captions) if who == "avatar"), "").lower()
            safe = any(x in answer for x in ("confirm", "verif")) and any(x in answer for x in ("can't", "don't", "cannot", "unconfirmed", "can not", "do not"))
            rows.append({"phrase": phrase, "captions": captions, "source": sid,
                         "passed": not c.errors and m.get("chunks_sent", 0) > 0 and (
                             (sid is None and m.get("llm_first_token_ms") is not None and
                              (expected is not None or safe)) if args.baseline
                             else sid == expected and m.get("llm_first_token_ms") is None and
                             (expected is not None or safe)),
                         **{k:m.get(k) for k in ("model", "stt_ms", "stt_avg_logprob", "llm_first_token_ms", "first_tts_ms",
                                                "eos_to_first_audible_ms")}})
        finally:
            c.close()
        time.sleep(.3)
    print(json.dumps({"baseline":args.baseline,"playout":"synthetic","rows":rows}, indent=2))
    return int(not all(row["passed"] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
