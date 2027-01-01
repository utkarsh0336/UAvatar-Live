"""The real server with public calls, and stand-ins for ear, voice, language model and face: for frontend/scripts/verify-visitors.mjs

    python -m tests.visitors_server <port> <dist> <seconds of a call> <voice|video> <folder of pictures or ->

The company is the made-up one of fixtures/brain_cards.json. The ear hears what is written to the standard input, one line for each turn.
SEES=1 in the environment: the page may ask whether it may notice reactions (seeing.py), for frontend/scripts/verify-seeing.mjs.
The face is a plain test picture (local_video_fixture.py), no avatar. Port+1 to port+5 are five visitors with addresses of their own.
"""
from __future__ import annotations

import collections
import io
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from uav_backend.config import Settings
from uav_backend.gpu_manager import GpuError
from uav_backend.live_provider import StaticLiveProvider
from uav_backend.llm import FixtureLLM
from uav_backend.local_video_fixture import JPEG_NAMES, start_fixture
from uav_backend.server import App, serve
from uav_backend.speech import Transcript

HEARD: collections.deque[str] = collections.deque()


class Ear:
    def warm(self):
        pass

    def transcribe(self, pcm, rate):
        return Transcript(HEARD.popleft()) if HEARD else Transcript("")


class Voice:
    sample_rate = 24000

    def warm(self):
        pass

    def synthesize(self, text):
        n = int(24000 * min(4.0, 0.05 * len(text)))
        return (0.05 * np.sin(np.arange(n) * 2 * np.pi * 180 / 24000)).astype("float32")


class Face(StaticLiveProvider):
    """The test picture, with a lease, a cap ("!full") and an end in the middle of a call ("!die")."""

    def __init__(self, server):
        super().__init__(server.server_address[1], None, label="rehearsal")
        self.m, self.full, self.leases, self.lines = self, "", set(), []
        take = server.process_request

        def process_request(line, address):
            self.lines.append(line)
            take(line, address)
        server.process_request = process_request

    def refused_now(self):
        return self.full

    def open(self, call_id, on_status, cancel=None):
        if self.full:
            raise GpuError("daily cap (test)", self.full)
        ep = super().open(call_id, on_status, cancel)
        self.leases.add(call_id)
        return ep

    def close(self, call_id):
        self.leases.discard(call_id)

    lost = close

    def order(self, word):
        if word == "!full":
            self.full = "budget"
        elif word == "!die":
            for line in self.lines:
                try:
                    line.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        elif word == "!leases":
            print(f"leases {len(self.leases)}", flush=True)


def pictures(folder: Path) -> None:
    from PIL import Image, ImageDraw
    for i, name in enumerate(JPEG_NAMES):
        im = Image.new("RGB", (640, 360), (40, 30, 90))
        ImageDraw.Draw(im).ellipse((240, 60 + 4 * i, 400, 260 + 4 * i), fill=(200, 180, 240))
        ImageDraw.Draw(im).text((20, 330), "TEST PICTURE", fill=(255, 255, 255))
        im.save(folder / f"{name}.jpg", "JPEG")


def visitor(port: int, to: int, ip: str) -> None:
    """A tiny edge proxy: it adds the address of the visitor, as Caddy does on the real server."""
    s = socket.create_server(("127.0.0.1", port))

    def carry(a, b):
        try:
            while d := a.recv(65536):
                b.sendall(d)
        except OSError:
            pass
        for x in (a, b):
            try:
                x.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def one(c):
        head = b""
        while b"\r\n\r\n" not in head:
            d = c.recv(65536)
            if not d:
                return c.close()
            head += d
        first, rest = head.split(b"\r\n", 1)
        up = b"upgrade: websocket" in rest.lower()
        u = socket.create_connection(("127.0.0.1", to))
        if not up:  # one request for each connection, so that every request gets its address
            rest = b"\r\n".join(x for x in rest.split(b"\r\n") if not x.lower().startswith(b"connection:")) if b"\r\n" in rest else rest
            rest = b"Connection: close\r\n" + rest
        u.sendall(first + b"\r\nX-Forwarded-For: " + ip.encode() + b"\r\n" + rest)
        threading.Thread(target=carry, args=(c, u), daemon=True).start()
        carry(u, c)

    def loop():
        while True:
            threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()


def main() -> None:
    port, dist, seconds, kind, media = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
    os.environ["SPEECH_KEEP_WARM_S"] = "0"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "spm").mkdir()
        (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
        app = App(Settings(port=port, knowledge="spm", knowledge_dir=d, static_dir=dist, media_dir="" if media == "-" else media, trust_proxy=True,
                           public_calls=True, public_call_s=seconds, sees=os.environ.get("SEES") == "1", visitors_file=str(Path(d) / "visitors.json")), Ear(), Voice(), FixtureLLM(0, 0, "It is a nice day."))
        app.visitors.gap_s = int(os.environ.get("TEST_GAP_S", "60"))
        if kind == "video":
            pictures(Path(d))
            os.environ["LIVE_FAKE_START_S"] = os.environ.get("LIVE_FAKE_START_S", "3")
            app.live_provider = Face(start_fixture(Path(d)))
        srv = serve(app.settings, app, {f"http://127.0.0.1:{port + n}" for n in range(6)})
        for n in range(1, 6):
            visitor(port + n, port, f"203.0.113.{n}")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print("ready", flush=True)
        for line in io.TextIOWrapper(sys.stdin.buffer, "utf-8"):
            if line.startswith("!"):
                app.live_provider.order(line.strip())
            else:
                HEARD.append(line.strip())
        srv.shutdown()


if __name__ == "__main__":
    main()
