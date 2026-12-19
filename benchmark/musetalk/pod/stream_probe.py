"""Protocol probe for mt_stream_server.py: send one reply WAV as TTS-like chunks, collect frames, report timings.
Used for the local rehearsal (fake and CPU-real) and as the first on-Pod smoke check before the browser test.
  python stream_probe.py <wav> [--port 8790] [--chunks 2.4,4.7] [--cancel-after 2.0] [--out dir]
"""
import argparse
import json
import socket
import struct
import threading
import time
import wave
from pathlib import Path

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("wav")
ap.add_argument("--port", type=int, default=8790)
ap.add_argument("--chunks", default="", help="cut points in seconds (TTS sentence boundaries)")
ap.add_argument("--cancel-after", type=float, default=0, help="send cancel this many seconds after the first frame")
ap.add_argument("--out", type=Path)
ap.add_argument("--save-all", action="store_true", help="keep every reply frame (frames/NNNNN.jpg) for a review clip")
ap.add_argument("--turn", type=int, default=1)
a = ap.parse_args()

with wave.open(a.wav) as w:
    sr, x = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2")
    if w.getnchannels() > 1:
        x = x[:: w.getnchannels()]
if sr != 16000:
    t = np.arange(0, len(x) * 16000 // sr) * sr / 16000
    x = np.interp(t, np.arange(len(x)), x.astype(np.float32)).astype("<i2")
cuts = [0] + [int(float(c) * 16000) for c in a.chunks.split(",") if c] + [len(x)]

s = socket.create_connection(("127.0.0.1", a.port))
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


def send(typ, p):
    s.sendall(struct.pack("<I", len(p) + 1) + typ + p)


def rx(n):
    b = bytearray()
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            raise ConnectionError
        b += c
    return bytes(b)


frames, events, idle = [], [], [0]
done = threading.Event()
t_first_audio = [None]


def reader():
    try:
        while True:
            n = struct.unpack("<I", rx(4))[0]
            body = rx(n)
            typ, p = body[:1], body[1:]
            if typ == b"F":
                kind, turn, k, base, ts = struct.unpack("<BIIId", p[:21])
                if kind == 1:
                    frames.append((k, time.time(), len(p) - 21))
                    if a.out and a.save_all:
                        (a.out / "frames").mkdir(parents=True, exist_ok=True)
                        (a.out / "frames" / f"{k:05d}.jpg").write_bytes(p[21:])
                    if a.out and k in (0, 10, 50, 100):
                        (a.out / f"probe_k{k:03d}.jpg").write_bytes(p[21:])
                else:
                    idle[0] += 1
            elif typ == b"M":
                e = json.loads(p)
                events.append(e)
                print("event", json.dumps(e)[:300], flush=True)
                if e.get("type") == "turn_done":
                    done.set()
    except ConnectionError:
        done.set()


threading.Thread(target=reader, daemon=True).start()
if a.out:
    a.out.mkdir(parents=True, exist_ok=True)
time.sleep(1.0)
idle_1s = idle[0]
send(b"B", json.dumps({"turn": a.turn}).encode())
t0 = time.time()
for i in range(len(cuts) - 1):
    send(b"A", struct.pack("<II", a.turn, i) + x[cuts[i]:cuts[i + 1]].tobytes())
    if i == 0:
        t_first_audio[0] = time.time()
send(b"E", json.dumps({"turn": a.turn}).encode())
if a.cancel_after:
    while not frames and time.time() - t0 < 60:
        time.sleep(0.005)
    time.sleep(a.cancel_after)
    tc = time.time()
    send(b"C", json.dumps({"turn": a.turn}).encode())
    n_at_cancel = len(frames)
    time.sleep(1.0)
    print("cancel: frames at cancel", n_at_cancel, "frames 1 s later", len(frames))
done.wait(timeout=600)
time.sleep(1.5)
res = {"audio_s": round(len(x) / 16000, 3), "frames": len(frames), "expected": len(x) // 640,
       "idle_fps_before": idle_1s, "ordered": [f[0] for f in frames] == list(range(len(frames)))}
if frames:
    res["send_to_first_frame_ms"] = round((frames[0][1] - t_first_audio[0]) * 1000, 1)
    span = frames[-1][1] - frames[0][1]
    res["gen_fps"] = round((len(frames) - 1) / span, 1) if span > 0 else None
    res["mean_jpeg_kb"] = round(sum(f[2] for f in frames) / len(frames) / 1024, 1)
print("PROBE", json.dumps(res))
if a.out:
    (a.out / "probe.json").write_text(json.dumps({"result": res, "events": events}, indent=1))
