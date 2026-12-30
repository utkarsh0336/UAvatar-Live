"""The real server with public calls and a film in place of the face model, for frontend/scripts/measure-live-net.mjs: how a live video call travels over a slow line.

    python -m tests.live_net_server <port> <dist> <seconds of a call> <film.mp4>

The film is real output of the face model and stays outside this repository. Its pictures are sent as the face server sends them: JPEG 92, 28 at once, 26 a second.
Ear, voice (a tone) and language model are the stand-ins of visitors_server.py. LIVE_PICTURES=small switches on the way for slow lines.

FACE_WIRE=jpeg|h264: instead the session of the real face server (benchmark/flashhead/pod/fh_stream_server.py) with the film in place of the model, 28 pictures in
28/26.3 s. FACE_LINE="3000,250": between it and this server a line of 3000 kbit/s with 250 ms there and back, for all bytes together, without packet loss.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import queue
import socket
import socketserver
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from uav_backend.config import Settings
from uav_backend.live_provider import StaticLiveProvider
from uav_backend.llm import FixtureLLM
from uav_backend.server import App, serve

from .visitors_server import HEARD, Ear, Voice, visitor

SLICE, PER_SECOND = 28, 26.3   # FlashHead Pro on an RTX PRO 6000, measured on 29 December 2026


def film(path: str, most: int = 750) -> list[bytes]:
    import av
    from PIL import Image
    out: list[bytes] = []
    for frame in av.open(path).decode(video=0):
        b = io.BytesIO()
        Image.fromarray(frame.to_ndarray(format="rgb24")).save(b, "JPEG", quality=92)
        out.append(b.getvalue())
        if len(out) == most:
            break
    return out


class LongVoice(Voice):
    """A sentence lasts 5 s, so that an answer has the length of a real one."""

    def synthesize(self, text):
        return (0.05 * np.sin(np.arange(5 * 24000) * 2 * np.pi * 180 / 24000)).astype("float32")


class Face(socketserver.StreamRequestHandler):
    def send(self, typ: bytes, body: bytes) -> None:
        with self.gate:
            self.wfile.write(struct.pack("<I", len(body) + 1) + typ + body)

    def picture(self, kind: int, turn: int, k: int) -> None:
        self.at += 1
        self.send(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + self.server.pictures[self.at % len(self.server.pictures)])

    def handle(self) -> None:
        self.gate, self.at, self.turn, self.alive = threading.Lock(), 0, None, True
        self.send(b"M", json.dumps({"type": "hello", "renderer": "film", "can_change": True}).encode())
        for f in (self.listening, self.speaking):
            threading.Thread(target=f, daemon=True).start()
        try:
            while h := self.rfile.read(4):
                body = self.rfile.read(struct.unpack("<I", h)[0])
                typ, p = body[:1], body[1:]
                if typ == b"P":
                    self.send(b"P", p)
                elif typ == b"V":
                    self.send(b"M", json.dumps({"type": "avatar", "ok": True}).encode())
                elif typ == b"B":
                    self.turn = {"turn": json.loads(p)["turn"], "sound": 0, "end": False, "k": 0}
                elif typ == b"A" and self.turn:
                    self.turn["sound"] += (len(p) - 8) // 2 / 640
                elif typ == b"E" and self.turn:
                    self.turn["end"] = True
                elif typ == b"C" and self.turn and self.turn["turn"] == json.loads(p)["turn"]:
                    self.turn = None
        except OSError:
            pass
        self.alive = False

    def listening(self) -> None:
        at = time.perf_counter()
        try:
            while self.alive:
                at += 1 / 25
                if self.turn is None:
                    self.picture(0, 0, 0)
                time.sleep(max(0, at - time.perf_counter()))
        except OSError:
            pass

    def speaking(self) -> None:
        try:
            while self.alive:
                t = self.turn
                if t is None or not (t["end"] or t["sound"] - t["k"] >= SLICE):
                    time.sleep(0.005)
                    continue
                if t["k"] >= t["sound"]:
                    self.turn = None
                    continue
                time.sleep(SLICE / PER_SECOND)
                for _ in range(SLICE):
                    if self.turn is t and t["k"] < t["sound"]:
                        self.picture(1, t["turn"], t["k"])
                        t["k"] += 1
        except OSError:
            pass


class Slow:
    """A line between the face server and this server. What does not fit waits in it, as in the buffers of a real one (`room` bytes, then the sender waits)."""

    def __init__(self, to: int, kbit: float, way_ms: float, room: int = 512 * 1024):
        self.to, self.rate, self.way, self.room, self.passed = to, kbit * 125, way_ms / 2000, room, 0
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        while True:
            a, _ = self.srv.accept()
            b = socket.create_connection(("127.0.0.1", self.to))
            for s in (a, b):
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=self._carry, args=(a, b, False), daemon=True).start()
            threading.Thread(target=self._carry, args=(b, a, True), daemon=True).start()

    def _carry(self, a, b, down: bool) -> None:
        waiting: queue.Queue = queue.Queue()
        inside, free = [0], threading.Condition()

        def out() -> None:
            while (item := waiting.get()) is not None:
                time.sleep(max(0.0, item[0] - time.perf_counter()))
                with contextlib.suppress(OSError):
                    b.sendall(item[1])
                self.passed += len(item[1]) if down else 0
                with free:
                    inside[0] -= len(item[1])
                    free.notify()
            with contextlib.suppress(OSError):
                b.shutdown(socket.SHUT_RDWR)
        threading.Thread(target=out, daemon=True).start()
        at = 0.0
        with contextlib.suppress(OSError):
            while piece := a.recv(4096):
                with free:
                    free.wait_for(lambda: inside[0] < self.room)
                    inside[0] += len(piece)
                at = max(at, time.perf_counter()) + len(piece) / self.rate
                waiting.put((at + self.way, piece))
        waiting.put(None)


def real_face(path: str, wire: str) -> int:
    """The face server's own session; only the model is a film."""
    from types import SimpleNamespace

    from . import test_face_start
    fh, pictures = test_face_start.server(), []
    import av
    for frame in av.open(path).decode(video=0):
        pictures.append(frame.to_ndarray(format="bgr24"))
        if len(pictures) == 500:
            break
    at = [0]

    def step(sound):
        time.sleep(SLICE / PER_SECOND)
        at[0] += SLICE
        return np.stack([pictures[(at[0] + i) % len(pictures)] for i in range(SLICE)])
    args = SimpleNamespace(av_shift=2, jpeg_q=85, wire=wire, overlap=True)
    head = SimpleNamespace(slice=SLICE, hd=None, detail=None, lib=None, idle_source="film", model_type="pro", load_s=0, step_s=0, step=step, avatars=SimpleNamespace(wear=lambda who: None))
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            c, _ = srv.accept()
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            head.lib = fh.CachedSilentMotion(pictures[:4 * SLICE], fh.Session(None, head, args).enc)
            with contextlib.suppress(OSError):
                fh.Session(c, head, args).run()
            c.close()
    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def main() -> None:
    port, dist, seconds, path = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
    os.environ["SPEECH_KEEP_WARM_S"] = "0"
    if wire := os.environ.get("FACE_WIRE"):
        there = real_face(path, wire)
    else:
        face = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Face)
        face.daemon_threads, face.pictures = True, film(path)
        threading.Thread(target=face.serve_forever, daemon=True).start()
        there = face.server_address[1]
    slow = Slow(there, *map(float, os.environ["FACE_LINE"].split(","))) if os.environ.get("FACE_LINE") else None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "spm").mkdir()
        (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
        app = App(Settings(port=port, knowledge="spm", knowledge_dir=d, static_dir=dist, media_dir="", trust_proxy=True, public_calls=True, public_call_s=seconds,
                           visitors_file=str(Path(d) / "visitors.json")), Ear(), LongVoice(), FixtureLLM(0, 0, "It is a nice day."))
        app.live_provider = StaticLiveProvider(slow.port if slow else there, None, label="rehearsal")
        srv = serve(app.settings, app, {f"http://127.0.0.1:{port + n}" for n in (0, 1, 2)})
        visitor(port + 1, port, "203.0.113.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print("ready", flush=True)
        for line in io.TextIOWrapper(sys.stdin.buffer, "utf-8"):
            if line.startswith("!cpu"):
                print(f"cpu {time.process_time():.2f}", flush=True)
            elif line.startswith("!face"):  # bytes that came over the line of the face server until now
                print(f"face {slow.passed if slow else 0}", flush=True)
            else:
                HEARD.append(line.strip())
        srv.shutdown()


if __name__ == "__main__":
    main()
