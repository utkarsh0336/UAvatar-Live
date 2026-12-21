"""Synthetic local voice checks, no microphone or private corpus."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
from tests.fixture_call import Caller
from uav_backend.speech import KokoroTTS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--baseline", action="store_true")
    args = p.parse_args()
    b = Path.home() / ".cache/uavatar-live/models/kokoro"
    t = KokoroTTS(str(b / "kokoro-v1.0.onnx"), str(b / "voices-v1.0.bin"), voice="am_michael")
    lines = {}
    for text in ("What is U Avatar Live?", "What is an avatar?",
                 "Explain how UCXO handles document control and give one simple example."):
        pcm = t.synthesize(text)
        lines[text] = (.8 * np.interp(np.arange(round(len(pcm)*16000/t.sample_rate))*t.sample_rate/16000,
                                     np.arange(len(pcm)), pcm)).astype("float32")
    c = Caller("127.0.0.1", 8787)
    try:
        c.start()
        c.wait_for(lambda: any(e["type"] == "ready" for e in c.events), 10, "ready")
        c.say("brand", lines["What is U Avatar Live?"])
        c.wait_for(lambda: bool(c.playback_started) or bool(c.errors), 30, "brand audible")
        initial = min(c.playback_started)
        c.say("interrupt", lines["What is an avatar?"])
        c.wait_for(lambda: (initial in c.cut_turns and any(i > initial and m.get("chunks_sent", 0)
                   for i,m in c.metrics.items())) or bool(c.errors), 35, "interruption and new reply")
        interruption = {"captions": list(c.captions),
                        "stop_ms": c.metrics[initial].get("barge_onset_to_playback_stop_ms"),
                        "reply_ms": max(c.metrics.items())[1].get("eos_to_first_audible_ms")}
        answer = next((text.lower() for who, i, text in reversed(c.captions) if who == "avatar" and i > initial), "")
        followup_caption = next((text.lower() for who, i, text in reversed(c.captions) if who == "user" and i > initial), "")
        checks = (c.late_chunks == 0 and "digital representation" in answer and "game" in answer and
                  "avatar-live" not in followup_caption and max(c.metrics.items())[1].get("chunks_sent") == 1)
        gap_offset = len(c.gaps_ms)
        next_id = max(c.metrics)
        c.say("long", lines["Explain how UCXO handles document control and give one simple example."])
        c.wait_for(lambda: any(i > next_id for i in c.metrics) or bool(c.errors), 35, "long answer")
        m = max(c.metrics.items())[1]
        print(json.dumps({"baseline": args.baseline, "interruption": interruption,
                          "continued_reply": {"caption": c.captions[-1], "chunks": m.get("chunks_sent"),
                                              "first_audio_ms": m.get("eos_to_first_audible_ms"),
                                              "gaps_ms": c.gaps_ms[gap_offset:]}, "errors": c.errors,
                          "new_question_answered": checks}, indent=2))
        return int(bool(c.errors) or not m.get("chunks_sent") or (not args.baseline and not checks))
    finally:
        c.close()


if __name__ == "__main__":
    raise SystemExit(main())
