"""Opt-in smoke against the running localhost Groq Sales voice server.

Only synthetic phrases are used. No API key is read by this client. An already
authorized server is required. Audio playback is simulated, not a browser test.
"""
import json
import re
import threading
import time
from pathlib import Path
from urllib.request import urlopen

import numpy as np

from tests.fixture_call import Caller
from uav_backend.speech import KokoroTTS


def main():
    with urlopen("http://127.0.0.1:8787/api/health", timeout=3) as response:
        health = json.load(response)
    if (health.get("llm_provider") != "groq-sales-local"
        or not health.get("groq_key_configured") or health.get("active_calls") != 0):
        raise SystemExit("Requires an idle, authorized localhost Groq Sales backend.")
    base = Path.home() / ".cache/uavatar-live/models/kokoro"
    tts = KokoroTTS(str(base / "kokoro-v1.0.onnx"), str(base / "voices-v1.0.bin"), voice="am_michael")
    prompts = [
        "What is my name?",
        "What does UCXO do for approvals?",
        "What is the price, and does it integrate with SAP?",
        "No meeting, thanks.",
    ]
    lines = []
    for prompt in prompts:
        pcm = tts.synthesize(prompt)
        lines.append((np.interp(np.arange(round(len(pcm) * 16000 / tts.sample_rate)) *
                               tts.sample_rate / 16000, np.arange(len(pcm)), pcm) * 0.8).astype("float32"))
    c = Caller("127.0.0.1", 8787)
    try:
        c.send({"type": "hello", "sampleRate": 16000, "mode": "voice", "display_name": "Asha"})
        for loop in (c.mic_loop, c.recv_loop, c.playback_clock):
            threading.Thread(target=loop, daemon=True).start()
        c.wait_for(lambda: bool(c.metrics) or bool(c.errors), 15, "welcome audio")
        if c.errors:
            raise SystemExit("Voice server reported a welcome error.")
        greeting = next((t for who, _, t in c.captions if who == "avatar"), "")
        turns = []
        for idx, line in enumerate(lines):
            time.sleep(1.6)
            c.say(str(idx), line)
            def buyer_id():
                return next((i for who, i, _ in c.captions if who == "user" and i not in turns), None)
            c.wait_for(lambda: buyer_id() is not None or bool(c.errors), 30, "buyer caption")
            if c.errors:
                raise SystemExit("Voice server reported a provider or call error.")
            turns.append(buyer_id())
            c.wait_for(lambda: turns[-1] in c.metrics or bool(c.errors), 35, "playout metrics")
            if c.errors:
                raise SystemExit("Voice server reported a provider or call error.")
        replies = {i: t for who, i, t in c.captions if who == "avatar"}
        name, overview, pricing, refusal = (replies.get(i, "") for i in turns)
        checks = {
            "name_greet_and_recall": "Asha" in greeting and "Asha" in name and c.metrics[turns[0]]["llm_first_token_ms"] is None,
            "distinct_generated_answers": len({overview, pricing, refusal}) == 3 and all(
                c.metrics[i]["llm_first_token_ms"] is not None and c.metrics[i]["chunks_sent"] > 0 for i in turns[1:]),
            "approval_context": bool(re.search(r"\bUCXO\b", overview, re.I)) and "approv" in overview.lower(),
            "no_claimed_price_or_sap": bool(re.search(r"confirm|verified|don.t|can.t|not have|check|unknown|pricing isn.t", pricing, re.I))
                and not re.search(r"[$\u20b9\u20ac\u00a3]|\b(?:integrates|compatible|works) with SAP\b|\b\d+\b", pricing, re.I),
            "respects_refusal": bool(refusal) and not re.search(r"\?|\b(booked|scheduled|set up)\b", refusal, re.I),
        }
        fields = ("stt_ms", "llm_first_token_ms", "first_text_to_tts_ms", "first_tts_ms", "first_tts_chars",
                  "first_tts_lock_wait_ms", "audio_sent_to_playout_ack_ms", "eos_to_first_audible_ms", "model")
        print(json.dumps({"checks": checks, "replies": [name, overview, pricing, refusal],
                          "simulated_playout": [{k:c.metrics[i].get(k) for k in fields} for i in turns]}, indent=2))
        return 0 if all(checks.values()) else 1
    finally:
        c.close()


if __name__ == "__main__":
    raise SystemExit(main())
