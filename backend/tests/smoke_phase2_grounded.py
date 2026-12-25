"""Phase 2 acceptance on the active loopback server using synthetic caller audio."""
import json
import statistics
import time
from pathlib import Path

import numpy as np
from tests.fixture_call import Caller
from uav_backend.speech import KokoroTTS


def main():
    b = Path.home() / ".cache/uavatar-live/models/kokoro"
    tts = KokoroTTS(str(b / "kokoro-v1.0.onnx"), str(b / "voices-v1.0.bin"), voice="am_michael")
    flow = [
        ("What does UCXO do?", "UCXO-OVERVIEW-01", "approval"),
        ("Explain how UCXO handles document control and give one simple example.", "UCXO-RECORDS-01", "safety procedure"),
        ("Does UCXO connect to SAP and what does it cost?", None, "can't confirm pricing or a live integration"),
        ("We already use another platform.", None, "workflow"),
        ("I'd like to speak with your sales team.", None, "can't book"),
        ("No meeting thanks.", None, "no meeting"),
        ("Why do teams need to set priorities?", None, "priorit"),
    ]
    data = []
    for text, _, _ in flow:
        pcm = tts.synthesize(text)
        data.append((.8 * np.interp(np.arange(round(len(pcm)*16000/tts.sample_rate))*tts.sample_rate/16000,
                                    np.arange(len(pcm)), pcm)).astype("float32"))
    c = Caller("127.0.0.1", 8787)
    rows = []
    try:
        c.start()
        c.wait_for(lambda: any(e["type"] == "ready" for e in c.events), 10, "ready")
        for idx, ((q, source, phrase), line) in enumerate(zip(flow, data)):
            before = max(c.metrics, default=0)
            c.say(str(idx), line)
            c.wait_for(lambda: bool(c.errors) or any(
                i > before and m.get("chunks_sent") for i,m in c.metrics.items()), 35, q)
            i, m = max(c.metrics.items())
            caption = next((text for who, j, text in c.captions if who == "avatar" and i == j), "")
            said = next((text for who, j, text in c.captions if who == "user" and i == j), "")
            sid = next((e["source"]["id"] for e in c.events if e.get("source") and i == e.get("turn_id")), None)
            needs_model = idx == len(flow) - 1
            rows.append({"heard": said, "reply": caption, "source": sid, "first_audio_ms": m.get("eos_to_first_audible_ms"),
                         "passed": not c.errors and phrase in caption.lower() and source == sid
                         and (m.get("llm_first_token_ms") is not None) == needs_model})
            if c.errors:
                break
            time.sleep(.35)
    finally:
        c.close()
    timings = [r["first_audio_ms"] for r in rows[:-1] if r["first_audio_ms"] is not None]
    print(json.dumps({"rows": rows, "local_median_ms": statistics.median(timings) if timings else None,
                      "gaps_ms": c.gaps_ms, "errors": c.errors}, indent=2))
    return int(len(rows) != len(flow) or not all(r["passed"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
