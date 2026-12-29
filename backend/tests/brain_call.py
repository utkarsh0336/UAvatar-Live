"""A whole call with the real ear and the real voice on the processor: the caller's lines are spoken by another voice.

    KNOWLEDGE=<pack> KNOWLEDGE_DIR=<folder> python -m tests.brain_call [--avatar eitan] [--llm groq] [--lines file.txt]

Prints what was heard, what was said, and the time from the end of the caller's speech to the first sound. Without --llm groq there is no network.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

import numpy as np

from tests.fixture_call import Caller
from uav_backend.config import load_settings
from uav_backend.server import App, serve

LINES = ["What can you tell me about your company?", "Why is the sky blue?", "How much does it cost?", "Are you a real person?", "Thank you, goodbye."]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--avatar", default="eitan"), ap.add_argument("--llm", default="fixture"), ap.add_argument("--port", type=int, default=8899), ap.add_argument("--lines", type=Path)
    a = ap.parse_args()
    s = load_settings()
    s.llm_provider, s.port = a.llm, a.port
    app = App(s)
    lines = [x for x in a.lines.read_text("utf-8").split("\n") if x.strip()] if a.lines else LINES
    srv = serve(s, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c = Caller(s.host, a.port)
    c.ws.send_text(json.dumps({"type": "hello", "sampleRate": 16000, "avatar": a.avatar}))
    for loop in (c.mic_loop, c.recv_loop, c.playback_clock):
        threading.Thread(target=loop, daemon=True).start()
    first, waits = 1, []
    try:
        c.wait_for(lambda: first in c.metrics, 60, "the welcome")
        for n, text in enumerate(lines, 2):
            sound = app.tts.k.create(text, voice="af_sarah", lang="en-us")[0]
            m = int(len(sound) * 16000 / 24000)
            c.say(str(n), np.interp(np.linspace(0, len(sound) - 1, m), np.arange(len(sound)), sound).astype(np.float32) * 0.8)
            c.wait_for(lambda n=n: any(k >= n and k not in done for k in c.metrics), 60, text) if (done := set(c.metrics)) else None
            turn = max(c.metrics)
            waits.append((c.playback_started.get(turn, 0) - c.speech_done_t[str(n)]) * 1000)
            time.sleep(0.4)
    finally:
        c.close()
        srv.shutdown()
    for who, turn, text in c.captions:
        print(f"  [{turn}] {'caller' if who == 'user' else 'avatar'}: {text}")
    print("first sound after the caller's last word, ms:", [round(w) for w in waits], "| gaps while speaking, ms:", c.gaps_ms, "| errors:", c.errors)
    print("tables:", [(m["title"], len(m["rows"])) for m in c.events if m["type"] == "table"])
    return bool(c.errors)


if __name__ == "__main__":
    raise SystemExit(main())
