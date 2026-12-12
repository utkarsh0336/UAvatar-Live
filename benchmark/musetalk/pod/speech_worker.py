"""GPU speech worker for the Live Video Call pod: the SAME English-only Whisper base.en and Kokoro v1.0 (af_heart) the
backend uses, run on the GPU, served on 127.0.0.1:<port> (reached only through the backend's SSH tunnel).

It reuses uav_backend.speech (WhisperSTT, KokoroTTS, STT prompt, term fixes) so transcripts and voice match the CPU
path exactly; only the device changes (CUDA float16 for Whisper, CUDAExecutionProvider for Kokoro).

Framing (both directions): <u32 len><u8 type> payload
  client -> worker   S <u32 id> PCM16 LE mono 16 kHz          transcribe
                     K <u32 id> JSON {"text": ...}              synthesize
                     P <json>                                   ping (echoed, plus "device": cuda|cpu)
  worker -> client   T <u32 id> JSON {"text","avg_logprob","compression_ratio","no_speech_prob","ms"}
                     W <u32 id> <u32 sample_rate> <f32 ms> PCM16 LE mono
                     X <u32 id> JSON {"error": ...}
One connection per use (the backend opens one for STT and one for TTS); requests on a connection are served in order.

  python speech_worker.py --backend-src /workspace/uav-mt/backend --models /workspace/uav-mt/speech-models --port 8792
  python speech_worker.py ... --cpu        (local rehearsal on CPU)
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np


DEVICE = "unknown"  # set in main(); reported in ping replies

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def rx(c: socket.socket, n: int) -> bytes:
    b = bytearray()
    while len(b) < n:
        x = c.recv(n - len(b))
        if not x:
            raise ConnectionError("closed")
        b += x
    return bytes(b)


def tx(c: socket.socket, lock: threading.Lock, typ: bytes, payload: bytes) -> None:
    with lock:
        c.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)


def serve(c: socket.socket, stt, tts) -> None:
    lock = threading.Lock()
    try:
        while True:
            n = struct.unpack("<I", rx(c, 4))[0]
            body = rx(c, n)
            typ, p = body[:1], body[1:]
            if typ == b"P":
                try:
                    body = json.loads(p or b"{}")
                except ValueError:
                    body = {}
                body["device"] = DEVICE
                tx(c, lock, b"P", json.dumps(body).encode())
                continue
            rid = struct.unpack("<I", p[:4])[0]
            try:
                t0 = time.perf_counter()
                if typ == b"S":
                    tr = stt.transcribe(p[4:], 16000)
                    out = {"text": tr.text, "avg_logprob": tr.avg_logprob, "compression_ratio": tr.compression_ratio,
                           "no_speech_prob": tr.no_speech_prob, "ms": round((time.perf_counter() - t0) * 1000, 1)}
                    tx(c, lock, b"T", struct.pack("<I", rid) + json.dumps(out).encode())
                elif typ == b"K":
                    text = json.loads(p[4:])["text"]
                    audio = tts.synthesize(text)
                    ms = (time.perf_counter() - t0) * 1000
                    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
                    tx(c, lock, b"W", struct.pack("<IIf", rid, int(tts.sample_rate), ms) + pcm)
                else:
                    raise ValueError(f"unknown request type {typ!r}")
            except Exception as e:  # noqa: BLE001  report, keep serving
                tx(c, lock, b"X", struct.pack("<I", rid) + json.dumps({"error": str(e)[:300]}).encode())
    except (ConnectionError, OSError):
        pass
    finally:
        c.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend-src", required=True, type=Path, help="dir containing the uav_backend package")
    ap.add_argument("--models", required=True, type=Path, help="dir with whisper/base.en and kokoro/{onnx,voices}")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--cpu", action="store_true", help="rehearsal on CPU (no GPU)")
    args = ap.parse_args()
    sys.path.insert(0, str(args.backend_src.resolve()))
    from uav_backend.speech import KokoroTTS, WhisperSTT  # same classes as the backend

    t0 = time.time()
    m = args.models.resolve()
    if args.cpu:
        stt = WhisperSTT(str(m / "whisper" / "base.en"), "cpu", "int8")
        tts = KokoroTTS(str(m / "kokoro" / "kokoro-v1.0.onnx"), str(m / "kokoro" / "voices-v1.0.bin"), args.voice)
    else:
        import onnxruntime as ort
        from kokoro_onnx import Kokoro

        if hasattr(ort, "preload_dlls"):  # use the CUDA/cuDNN libraries shipped with the image's torch wheels
            ort.preload_dlls()

        stt = WhisperSTT(str(m / "whisper" / "base.en"), "cuda", "float16")
        tts = KokoroTTS.__new__(KokoroTTS)  # same class, GPU session
        sess = ort.InferenceSession(str(m / "kokoro" / "kokoro-v1.0.onnx"),
                                    providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        log("kokoro providers:", sess.get_providers())
        if sess.get_providers()[0] != "CUDAExecutionProvider":  # never report GPU while running Kokoro on CPU
            raise SystemExit("KOKORO_NOT_ON_GPU: " + str(sess.get_providers()))
        log("whisper device:", stt.model.model.device if hasattr(stt, "model") else "cuda (requested)")
        tts.k, tts.voice, tts.speed, tts.lock = Kokoro.from_session(sess, str(m / "kokoro" / "voices-v1.0.bin")), \
            args.voice, 1.0, threading.Lock()
    t1 = time.time()
    stt.warm()
    tts.warm()
    for s in ("Hi there, I'm Nancy.", "Sure, I can help with that."):  # settle kernels for short first chunks
        tts.synthesize(s)
    global DEVICE
    DEVICE = "cpu" if args.cpu else "cuda"
    log(f"speech models loaded {t1 - t0:.1f}s, warm {time.time() - t1:.1f}s, device={'cpu' if args.cpu else 'cuda'}")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(4)
    log(f"SPEECH READY port {args.port}")
    while True:
        c, _ = srv.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=serve, args=(c, stt, tts), daemon=True).start()


if __name__ == "__main__":
    raise SystemExit(main())
