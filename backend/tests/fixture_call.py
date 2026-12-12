"""End-to-end spoken-call test with a scripted English caller.

Runs the real backend (Silero VAD, faster-whisper, Kokoro) in-process and a WebSocket client
that streams 16 kHz microphone audio in real time and simulates browser playback.

    python -m tests.fixture_call                 # offline: FixtureLLM, no network
    python -m tests.fixture_call --llm groq      # first live test: sends only the transcribed test lines

The caller's lines are synthesized locally with a different Kokoro voice (am_michael).
Nancy's audio is not fed back into the simulated microphone (equivalent to headphones / perfect AEC).
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np

from uav_backend.config import load_settings
from uav_backend.server import App, serve
from uav_backend.ws import ConnectionClosed, client_connect

SCRIPT = [
    ("q1", "Hi Nancy, what can you help me with today?"),
    ("q2", "Can you tell me how onboarding works for a small clinic?"),
    ("int", "Sorry, wait. Can you keep it short?"),
]
FRAME = 320  # 20 ms at 16 kHz
ROOT = Path(__file__).resolve().parents[2]


def synth_lines(tts) -> dict[str, np.ndarray]:
    from kokoro_onnx import Kokoro

    s = load_settings()
    k = Kokoro(s.kokoro_model, s.kokoro_voices)
    out = {}
    for key, text in SCRIPT:
        a, sr = k.create(text, voice="am_michael", lang="en-us")
        n = int(len(a) * 16000 / sr)
        out[key] = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32) * 0.8
    return out


class Caller:
    def __init__(self, host: str, port: int):
        self.ws = client_connect(host, port)
        self.say_q: queue.Queue[np.ndarray] = queue.Queue()
        self.events: list[dict] = []
        self.metrics: dict[int, dict] = {}
        self.captions: list[tuple[str, int, str]] = []
        self.cond = threading.Condition()
        self.t0 = time.perf_counter()
        self.speech_done_t: dict[str, float] = {}
        self.current_line: str | None = None
        # simulated playback
        self.play_turn: int | None = None
        self.play_end = 0.0
        self.chunk_starts: list[float] = []
        self.cut_turns: set[int] = set()
        self.late_chunks = 0
        self.pending_end: int | None = None
        self.playback_started: dict[int, float] = {}
        self.errors: list[str] = []
        self.gaps_ms: list[float] = []
        self.closed = False

    def start(self) -> None:
        self.ws.send_text(json.dumps({"type": "hello", "sampleRate": 16000}))
        threading.Thread(target=self.mic_loop, daemon=True).start()
        threading.Thread(target=self.recv_loop, daemon=True).start()
        threading.Thread(target=self.playback_clock, daemon=True).start()

    def say(self, key: str, audio: np.ndarray) -> None:
        self.say_q.put((key, audio))

    def mic_loop(self) -> None:
        buf, key, nxt = np.zeros(0, dtype=np.float32), None, time.perf_counter()
        while not self.closed:
            if len(buf) == 0:
                if key:
                    self.speech_done_t[key] = time.perf_counter()
                    key = None
                try:
                    key, buf = self.say_q.get_nowait()
                except queue.Empty:
                    pass
            frame = buf[:FRAME] if len(buf) else np.zeros(FRAME, dtype=np.float32)
            buf = buf[FRAME:]
            if len(frame) < FRAME:
                frame = np.pad(frame, (0, FRAME - len(frame)))
            noise = np.random.default_rng().normal(0, 0.002, FRAME).astype(np.float32)  # quiet room
            pcm = (np.clip(frame + noise, -1, 1) * 32767).astype("<i2").tobytes()
            try:
                self.ws.send_bytes(pcm)
            except OSError:
                return
            nxt += 0.02
            time.sleep(max(0.0, nxt - time.perf_counter()))

    def send(self, obj: dict) -> None:
        try:
            self.ws.send_text(json.dumps(obj))
        except OSError:
            pass

    def recv_loop(self) -> None:
        try:
            while True:
                op, payload = self.ws.recv()
                now = time.perf_counter()
                if op == 0x2:
                    turn_id, seq = struct.unpack("<II", payload[:8])
                    if turn_id in self.cut_turns:
                        self.late_chunks += 1  # discarded: belongs to an interrupted turn
                        continue
                    dur = (len(payload) - 8) / 2 / 24000
                    with self.cond:
                        if self.play_turn != turn_id:
                            self.play_turn, self.play_end, self.chunk_starts = turn_id, now, []
                            self.playback_started[turn_id] = now
                            self.send({"type": "playback", "event": "started", "turn_id": turn_id, "wait_ms": 0,
                                       "output_latency_ms": 0})
                        if self.chunk_starts and now > self.play_end:
                            self.gaps_ms.append(round((now - self.play_end) * 1000, 1))  # playback underrun
                        start = max(self.play_end, now)
                        self.chunk_starts.append(start)
                        self.play_end = start + dur
                        self.cond.notify_all()
                    continue
                msg = json.loads(payload)
                msg["_t"] = round(now - self.t0, 3)
                with self.cond:
                    self.events.append(msg)
                    t = msg["type"]
                    if t == "metrics":
                        self.metrics[msg["turn_id"]] = msg
                    elif t == "caption" and msg.get("final"):
                        self.captions.append((msg["speaker"], msg["turn_id"], msg["text"]))
                    elif t == "interrupt":
                        tid = msg["turn_id"]
                        self.cut_turns.add(tid)
                        t_stop0 = time.perf_counter()
                        pending = sum(1 for s in self.chunk_starts if s > t_stop0) if self.play_turn == tid else 0
                        self.play_turn, self.play_end, self.chunk_starts = None, 0.0, []
                        self.pending_end = None
                        self.send({"type": "playback", "event": "stopped", "turn_id": tid,
                                   "discarded_chunks": pending,
                                   "stop_ms": round((time.perf_counter() - t_stop0) * 1000, 2)})
                    elif t == "turn_audio_done":
                        self.pending_end = msg["turn_id"]
                    elif t == "error":
                        self.errors.append(msg["message"])
                    self.cond.notify_all()
        except (ConnectionClosed, OSError):
            self.closed = True

    def playback_clock(self) -> None:
        while not self.closed:
            time.sleep(0.01)
            with self.cond:
                if self.pending_end is not None and self.play_turn == self.pending_end \
                        and time.perf_counter() >= self.play_end:
                    self.send({"type": "playback", "event": "ended", "turn_id": self.pending_end})
                    self.pending_end, self.play_turn = None, None
                    self.cond.notify_all()

    def wait_for(self, pred, timeout: float, what: str):
        end = time.perf_counter() + timeout
        with self.cond:
            while not pred():
                left = end - time.perf_counter()
                if left <= 0:
                    raise TimeoutError(f"timed out waiting for {what}")
                self.cond.wait(left)

    def close(self) -> None:
        self.send({"type": "bye"})
        self.closed = True


def run(llm: str, port: int, interrupt_after_s: float) -> dict:
    settings = load_settings()
    settings.llm_provider = llm
    settings.port = port
    if llm == "groq" and not settings.groq_key_configured:
        sys.exit(f"GROQ_API_KEY is not set in {settings.env_path}")
    t = time.perf_counter()
    app = App(settings)
    print(f"models loaded in {time.perf_counter() - t:.1f}s; llm={app.llm.name} model={getattr(app.llm, 'model', '')}")
    lines = synth_lines(app.tts)
    srv = serve(settings, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c = Caller(settings.host, port)
    c.start()
    try:
        time.sleep(1.0)
        # Turn 1: plain question, let the reply play out.
        c.say("q1", lines["q1"])
        c.wait_for(lambda: 1 in c.metrics, 90, "turn 1 reply")
        time.sleep(0.8)
        # Turn 2: question, then interrupt while Nancy is speaking.
        c.say("q2", lines["q2"])
        c.wait_for(lambda: 2 in c.playback_started, 90, "turn 2 playback")
        time.sleep(interrupt_after_s)
        c.say("int", lines["int"])
        c.wait_for(lambda: 2 in c.metrics, 30, "turn 2 interrupt metrics")
        c.wait_for(lambda: 3 in c.metrics, 90, "turn 3 reply")
        time.sleep(0.5)
    finally:
        c.close()
        srv.shutdown()
    return {"llm": llm, "model": getattr(app.llm, "model", ""), "captions": c.captions, "metrics": c.metrics,
            "late_chunks_after_interrupt": c.late_chunks, "playback_gaps_ms": c.gaps_ms, "errors": c.errors,
            "caller_speech_done_t": {k: round(v - c.t0, 3) for k, v in c.speech_done_t.items()}}


def report(r: dict) -> bool:
    ok = True
    print("\nConversation")
    for spk, tid, text in r["captions"]:
        print(f"  [{tid}] {'Caller' if spk == 'user' else 'Nancy '}: {text}")
    print("\nTimings (ms)")
    for tid in sorted(r["metrics"]):
        m = r["metrics"][tid]
        print(f"  turn {tid}: endpoint_wait {m['endpoint_wait_ms']}, stt {m['stt_ms']}, "
              f"llm_first_token {m['llm_first_token_ms']}, first_tts {m['first_tts_ms']} "
              f"({m['first_tts_chars']} chars), eos->first_audible {m.get('eos_to_first_audible_ms')}")
        if m.get("interrupted"):
            print(f"          interrupt: barge_onset->interrupt_sent {m['barge_onset_to_interrupt_sent_ms']}, "
                  f"barge_onset->playback_stop {m['barge_onset_to_playback_stop_ms']}, "
                  f"discarded queued chunks {m['discarded_chunks']}, chunks sent {m['chunks_sent_before_interrupt']}")
    want = {1: SCRIPT[0][1], 2: SCRIPT[1][1]}
    for tid, text in want.items():
        got = next((t for s, i, t in r["captions"] if s == "user" and i == tid), "")
        norm = lambda x: "".join(ch for ch in x.lower() if ch.isalnum())
        ok &= norm(got) == norm(text)
        print(f"  {'ok ' if norm(got) == norm(text) else 'BAD'} transcript turn {tid}: {got!r}")
    ok &= bool(r["metrics"].get(2, {}).get("interrupted"))
    print(f"  {'ok ' if r['metrics'].get(2, {}).get('interrupted') else 'BAD'} turn 2 interrupted by barge-in")
    t3 = next((t for s, i, t in r["captions"] if s == "user" and i == 3), "")
    print(f"  {'ok ' if 'short' in t3.lower() else 'BAD'} interruption became the next user turn: {t3!r}")
    ok &= "short" in t3.lower()
    print(f"  {'ok ' if r['late_chunks_after_interrupt'] == 0 else 'note'} audio chunks arriving after interrupt: "
          f"{r['late_chunks_after_interrupt']} (dropped by client)")
    print(f"  {'ok ' if not r['playback_gaps_ms'] else 'note'} playback underruns between chunks: {r['playback_gaps_ms'] or 'none'}")
    ok &= not r["errors"]
    if r["errors"]:
        print("  BAD errors:", r["errors"])
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", choices=["fixture", "groq"], default="fixture")
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--interrupt-after", type=float, default=1.2, help="seconds into Nancy's turn-2 reply")
    a = ap.parse_args()
    result = run(a.llm, a.port, a.interrupt_after)
    good = report(result)
    out_dir = Path(os.environ.get("FIXTURE_OUT_DIR", ROOT / "benchmark" / "runs" / "voice-preview"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{a.llm}.json"
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"\nsaved {out}\n{'PASS' if good else 'FAIL'}")
    sys.exit(0 if good else 1)
