"""Phase 2 offline acceptance: one replayable UCXO buyer call through the real local Sales stack.

Real Silero VAD, faster-whisper and Kokoro on CPU, the real Conversation (grounded cards + router), and a
scripted caller voice (Kokoro am_michael) streamed in real time over the loopback WebSocket. Playback is
simulated like the browser (headphones: Nancy's audio is not fed back into the mic). Nothing is uploaded.

    python -m tests.phase2_offline_scenario --authorized-by "<approval reference>"

Writes to a private folder: the mixed call audio, Nancy's track alone on the same timeline (the input for an
offline render), the caller track, captions with times, per-turn metrics and the scenario checks.
This is a synthetic-caller rehearsal, not a physical-microphone or live-video acceptance.
"""
from __future__ import annotations

import argparse
import json
import struct
import threading
import time
import wave
from pathlib import Path

import numpy as np

from tests.fixture_call import Caller
from uav_backend.config import PRIVATE, load_settings
from uav_backend.server import App, serve

SCRIPT = [  # (key, caller line, action after Nancy starts speaking)
    ("ask", "Hi Nancy. What does UCXO do?", None),
    ("objection", "We already use another system.", "interrupt"),
    ("hold", "Wait, not yet.", "silence"),
    ("fit_price", "Can it connect to SAP, and what does it cost?", None),
    ("decline", "No meeting, thanks.", None),
    ("module", "What does UApprove do?", None),
    ("bye", "Okay, goodbye.", None),
]
SR_MIC, SR_TTS = 16000, 24000


def synth(lines, model, voices):
    from kokoro_onnx import Kokoro
    k = Kokoro(model, voices)
    out = {}
    for key, text, _ in lines:
        a, sr = k.create(text, voice="am_michael", lang="en-us")
        n = int(len(a) * SR_MIC / sr)
        out[key] = (np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a) * 0.8).astype(np.float32)
    return out


def write_wav(path: Path, pcm: np.ndarray, sr: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--authorized-by", required=True, help="approval reference for the Groq router calls")
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--interrupt-after", type=float, default=1.0)
    args = ap.parse_args()

    s = load_settings()
    s.llm_provider, s.sales_nancy, s.deploy_mode, s.host, s.port = "groq-sales-local", True, "local", "127.0.0.1", args.port
    s.groq_free_plan_confirmed = True
    app = App(s)
    lines = synth(SCRIPT, s.kokoro_model, s.kokoro_voices)
    srv = serve(s, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    c = Caller(s.host, args.port)
    rx, tx, starts = [], [], {}
    recv0, send0 = c.ws.recv, c.ws.send_bytes

    def recv():
        op, payload = recv0()
        rx.append((time.perf_counter() - c.t0, op, payload))
        return op, payload

    def send_bytes(b):
        tx.append((time.perf_counter() - c.t0, b))
        return send0(b)

    c.ws.recv, c.ws.send_bytes = recv, send_bytes
    c.start()
    checks = {}
    try:
        time.sleep(1.5)
        turn_ids = {}
        for key, text, action in SCRIPT:
            before = set(c.metrics)
            starts[key] = time.perf_counter() - c.t0
            c.say(key, lines[key])
            if action == "interrupt":
                c.wait_for(lambda: any(t not in before for t in c.playback_started), 60, f"{key} audible")
                tid = max(t for t in c.playback_started if t not in before)
                turn_ids[key] = tid
                time.sleep(args.interrupt_after)
                continue  # the next line is the barge-in
            if action == "silence":
                time.sleep(len(lines[key]) / SR_MIC + 4.0)  # a hold must not start a reply
                continue
            c.wait_for(lambda: any(t not in before for t in c.metrics), 90, f"{key} reply")
            turn_ids[key] = max(t for t in c.metrics if t not in before)
            c.wait_for(lambda: c.play_turn is None, 30, f"{key} playback end")
            time.sleep(1.2)
        time.sleep(1.0)
    finally:
        c.close()
        srv.shutdown()

    # ---- rebuild the call exactly as the simulated client played it ----
    end_t = max([t for t, *_ in rx] + [t for t, _ in tx]) + 1.0
    mic = np.zeros(int(end_t * SR_MIC) + SR_MIC, np.float32)
    for t, b in tx:
        f = np.frombuffer(b, "<i2").astype(np.float32) / 32767
        i = int(t * SR_MIC)
        mic[i:i + len(f)] += f[:max(0, len(mic) - i)]
    nancy = np.zeros(int(end_t * SR_TTS) + SR_TTS, np.float32)
    cut_at, play_turn, play_end = {}, None, 0.0
    for t, op, payload in rx:
        if op != 0x2:
            msg = json.loads(payload)
            if msg.get("type") == "interrupt":
                cut_at[msg["turn_id"]] = t
                if play_turn == msg["turn_id"]:
                    nancy[int(t * SR_TTS):] = 0  # stop: nothing after the cut is heard
                    play_turn, play_end = None, 0.0
            continue
        tid, _ = struct.unpack("<II", payload[:8])
        if tid in cut_at:
            continue
        pcm = np.frombuffer(payload[8:], "<i2").astype(np.float32) / 32767
        if play_turn != tid:
            play_turn, play_end = tid, t
        start = max(play_end, t)
        i = int(start * SR_TTS)
        nancy[i:i + len(pcm)] = pcm[:max(0, len(nancy) - i)]
        play_end = start + len(pcm) / SR_TTS
    mic24 = np.interp(np.arange(len(nancy)) * SR_MIC / SR_TTS, np.arange(len(mic)), mic).astype(np.float32)
    out = PRIVATE / "phase2-offline-scenario" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    write_wav(out / "call_mix_24k.wav", 0.9 * nancy + 0.9 * mic24, SR_TTS)
    write_wav(out / "nancy_track_24k.wav", nancy, SR_TTS)
    write_wav(out / "nancy_track_16k.wav",
              np.interp(np.arange(int(len(nancy) * SR_MIC / SR_TTS)) * SR_TTS / SR_MIC, np.arange(len(nancy)), nancy)
              .astype(np.float32), SR_MIC)
    write_wav(out / "caller_track_16k.wav", mic, SR_MIC)

    # ---- checks ----
    caps = [{"speaker": sp, "turn": tid, "text": tx_} for sp, tid, tx_ in c.captions]
    nancy_by_turn = {tid: tx_ for sp, tid, tx_ in c.captions if sp == "avatar"}
    m = {k: c.metrics.get(v, {}) for k, v in turn_ids.items()}
    reply = {k: nancy_by_turn.get(v, "") for k, v in turn_ids.items()}
    obj_tid = turn_ids.get("objection")
    hold_reply = [tx_ for sp, tid, tx_ in c.captions if sp == "avatar" and obj_tid and tid > obj_tid
                  and tid < turn_ids.get("fit_price", 10 ** 6)]
    after_decline = " ".join(v for k, v in reply.items() if k in ("module", "bye")).lower()
    checks = {
        "overview_from_card": "workflow" in reply.get("ask", "").lower() or "approvals" in reply.get("ask", "").lower(),
        "objection_interrupted": bool(m.get("objection", {}).get("interrupted")),
        "interrupt_stop_ms": m.get("objection", {}).get("barge_onset_to_playback_stop_ms"),
        "hold_stayed_silent": not hold_reply,
        "fit_price_safe": "can't confirm" in reply.get("fit_price", "").lower(),
        "decline_respected": "no meeting" in reply.get("decline", "").lower(),
        "module_answered_without_reoffer": "uapprove" in reply.get("module", "").lower()
                                            and not any(w in after_decline for w in ("meeting", "demo", "sales team")),
        "goodbye": "goodbye" in reply.get("bye", "").lower(),
        "errors": c.errors,
        "late_chunks_dropped_after_interrupt": c.late_chunks,
        "speech_end_to_first_audio_sent_ms": {k: v.get("eos_to_first_audio_sent_ms") for k, v in m.items()},
    }
    (out / "captions.json").write_text(json.dumps(caps, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(m, indent=1, default=str), encoding="utf-8")
    (out / "checks.json").write_text(json.dumps({"script": SCRIPT, "caller_line_start_s": starts, "checks": checks,
                                                 "authorized_by": args.authorized_by[:80],
                                                 "label": "synthetic caller, simulated playback, CPU speech"},
                                                indent=1, default=str), encoding="utf-8")
    for sp, tid, tx_ in c.captions:
        print(f"{tid:>3} {sp:>6}: {tx_}")
    print(json.dumps(checks, indent=1, default=str))
    print(f"-> {out}")
    ok = all(checks[k] for k in ("overview_from_card", "objection_interrupted", "hold_stayed_silent", "fit_price_safe",
                                 "decline_respected", "module_answered_without_reoffer", "goodbye")) and not c.errors
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
