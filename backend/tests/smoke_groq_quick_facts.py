"""On-device FAQ speed check using fresh synthetic phone calls."""
import json
import time
from pathlib import Path

import numpy as np

from tests.fixture_call import Caller
from uav_backend.speech import KokoroTTS


def main():
    b = Path.home() / ".cache/uavatar-live/models/kokoro"
    t = KokoroTTS(str(b / "kokoro-v1.0.onnx"), str(b / "voices-v1.0.bin"), voice="am_michael")
    phrases = ("What does UCXO do?", "How do approvals work in UCXO?", "What does UCXO do?")
    # Generate inputs first so local synthesis is not competing while timing a call.
    lines = []
    for phrase in phrases:
        audio = t.synthesize(phrase)
        lines.append((0.8*np.interp(np.arange(round(len(audio)*16000/t.sample_rate))*t.sample_rate/16000,
                                   np.arange(len(audio)), audio)).astype("float32"))
    cases = []
    for phrase, line in zip(phrases, lines):
        c = Caller("127.0.0.1", 8787)
        try:
            c.start()
            c.wait_for(lambda: any(e["type"] == "ready" for e in c.events), 10, "ready")
            c.say("faq", line)
            c.wait_for(lambda: bool(c.metrics) or bool(c.errors), 30, "FAQ timing")
            m = next(iter(c.metrics.values()), {})
            source = next((e.get("source") for e in c.events if e.get("source")), {})
            cases.append({
                "phrase": phrase,
                "captions": c.captions,
                "passed": (m.get("model") == "local-ucxo-fact" and m.get("llm_first_token_ms") is None
                           and source.get("id") == "UCXO-OVERVIEW-01" and m.get("chunks_sent") == 1
                           and not c.errors),
                "stt_ms": m.get("stt_ms"),
                "first_tts_ms": m.get("first_tts_ms"),
                "eos_to_first_audible_ms": m.get("eos_to_first_audible_ms"),
            })
        finally:
            c.close()
        time.sleep(0.3)
    print(json.dumps({"playout": "synthetic", "cases": cases}, indent=2))
    return 0 if all(row["passed"] for row in cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
