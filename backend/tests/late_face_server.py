"""The real server with public calls and a made-up face server whose pictures come late and in bursts, for frontend/scripts/verify-lips.mjs: voice and lips together, no two faces.

    python -m tests.late_face_server <port> <dist> <seconds of a call>

Made up: the face (a plain green square with its number as black and white fields, blue while he listens), ear and voice (a tone as long as Kokoro speaks) and the language model.
The face server keeps the times of the real one (benchmark/flashhead/pod/fh_stream_server.py): it needs the sound of 28 pictures, draws them in 1.01 s, sends them at once, and mixes
the first six with the last listening picture. Between it and this server lies a line of LATE_LINE (kbit/s, ms there and back). LATE: "3:2.6,4:0:0.9" = in answer 3 the first
pictures come 2.6 s later, in answer 4 the second batch 0.9 s later. LATE_EAR: seconds of the ear's work. No network, no GPU. The company is the made-up one of fixtures/brain_cards.json.

For frontend/scripts/measure-answer.mjs: the ear hears the last line of the standard input; the line "!new" forgets every sentence of a card that lies ready, "!lay" lays them ready again.
REAL_SPEECH=1: a call by voice with the real ear and voice of this computer (WHISPER_DEVICE, KOKORO_DEVICE as in the server), no face.
"""
from __future__ import annotations

import io
import json
import os
import socketserver
import struct
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from uav_backend.config import load_settings
from uav_backend.live_avatar import StreamingAvatarClient
from uav_backend.live_provider import StaticLiveProvider
from uav_backend.llm import FixtureLLM
from uav_backend.server import App, serve
from uav_backend.speech import Transcript

from .live_net_server import Slow
from .visitors_server import HEARD, visitor

BATCH, DRAWS_S, SIZE = 28, 1.01, 256
TAIL = int(os.environ.get("LATE_TAIL", "0"))  # so many pictures after the last word, like a card that can settle; 0: one that cannot
GREEN, BLUE = (30, 180, 60), (20, 60, 200)


def picture(k: int | None, blue: float = 0.0) -> bytes:
    """Picture k of an answer (None: he listens), mixed with that much of the listening picture. The number stands in ten fields, the lowest bit on the left."""
    from PIL import Image
    a = np.zeros((SIZE, SIZE, 3), np.float32)
    a[:] = BLUE if k is None else GREEN
    if k is not None:
        for bit in range(10):
            a[112:144, 48 + 16 * bit:64 + 16 * bit] = 255 if k >> bit & 1 else 0
        a = a * (1 - blue) + np.array(BLUE, np.float32) * blue
    out = io.BytesIO()
    Image.fromarray(a.astype(np.uint8)).save(out, "JPEG", quality=70)
    return out.getvalue()


LISTENS = picture(None)
SPEAKS = [picture(k, (6 - k) / 7 if k < 6 else 0.0) for k in range(600)]


def late(text: str) -> dict[int, list[float]]:
    return {int(t): [float(x) for x in rest] for t, *rest in (part.split(":") for part in text.split(",") if part)}


class Ear:
    """It hears the line that was written last. Not one line for each time it listens: it is also asked at a short pause after which the caller goes on."""

    def warm(self):
        pass

    def transcribe(self, pcm, rate):
        while len(HEARD) > 1:
            HEARD.popleft()
        return Transcript(HEARD[0] if HEARD else "")


class Face(socketserver.StreamRequestHandler):
    LATE = late(os.environ.get("LATE", ""))
    KEEP = os.environ.get("LATE_KEEP") == "1"  # like fh_stream_server.py --keep: the first pictures of a card are there at once, if Y named it before
    kept: set[str] = set()

    def send(self, typ: bytes, body: bytes) -> None:
        with self.gate:
            self.wfile.write(struct.pack("<I", len(body) + 1) + typ + body)

    def picture(self, kind: int, turn: int, k: int, data: bytes) -> None:
        self.send(b"F", struct.pack("<BIIId", kind, turn, k, 0, time.time()) + data)

    def handle(self) -> None:
        self.gate, self.turn, self.alive, self.seen, self.answers, cancelled = threading.Lock(), None, True, False, 0, set()
        self.send(b"M", json.dumps({"type": "hello", "renderer": "made up", "can_change": True, "can_hold": True, **({"can_keep": True} if self.KEEP else {}), **({"can_settle": True} if TAIL else {})}).encode())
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
                elif typ == b"B" and (msg := json.loads(p))["turn"] not in cancelled:
                    self.turn = {"turn": msg["turn"], "sound": 0, "end": False, "came": None, "hold": msg.get("hold", False), "kept": msg.get("begin") in self.kept, "settles": msg.get("settles", False)}
                elif typ == b"Y":
                    self.kept.add(p[:20].hex())
                elif typ == b"G" and self.turn and self.turn["turn"] == json.loads(p)["turn"]:
                    self.turn["hold"] = False
                elif typ == b"A" and self.turn and self.turn["turn"] == struct.unpack("<I", p[:4])[0]:
                    self.turn["came"] = self.turn["came"] or time.time()
                    self.turn["sound"] += (len(p) - 8) // 2 / 640
                elif typ == b"E" and self.turn:
                    self.turn["end"] = True
                elif typ == b"C":
                    cancelled.add(json.loads(p)["turn"])
                    if self.turn and self.turn["turn"] in cancelled:
                        self.turn = None
        except OSError:
            pass
        self.alive = False

    def listening(self) -> None:
        at = time.perf_counter()
        try:
            while self.alive:
                at += 1 / 25
                if not self.seen:
                    self.picture(0, 0, 0, LISTENS)
                time.sleep(max(0, at - time.perf_counter()))
        except OSError:
            pass

    def speaking(self) -> None:
        try:
            while self.alive:
                t = self.turn
                if t is None or not (t["end"] or t["sound"] >= BATCH):
                    time.sleep(0.005)
                    continue
                k, batch, way, held = 0, 0, self.LATE.get(self.answers + 1, []), 0.0
                due = time.perf_counter()  # when the picture is there: a delay on the line does not slow down the drawing after it
                while self.turn is t:
                    if not (t["end"] or t["sound"] - k >= BATCH):
                        time.sleep(0.005)
                        due = max(due, time.perf_counter())
                        continue
                    if k >= t["sound"]:
                        break
                    due += (0 if t["kept"] and batch == 0 else DRAWS_S) + (way[0] if way and batch == 0 else 0)
                    time.sleep(max(0, due + (way[batch] if batch and batch < len(way) else 0) - time.perf_counter()))
                    if batch == 0:
                        ready = time.perf_counter()
                        while t["hold"] and self.turn is t and self.alive:
                            time.sleep(0.002)
                        held = time.perf_counter() - ready
                        self.answers += self.turn is t
                    batch += 1
                    for _ in range(BATCH):
                        if self.turn is t and k < t["sound"]:
                            self.seen = True
                            self.picture(1, t["turn"], k, SPEAKS[k])
                            if k == 0:
                                self.send(b"M", json.dumps({"type": "first_frame", "turn": t["turn"], "audio_rx_to_first_frame_ms": round((time.time() - t["came"]) * 1000, 1), "held_ms": round(held * 1000, 1)}).encode())
                            k += 1
                for after in range(TAIL if self.turn is t and t["settles"] else 0):
                    self.picture(1, t["turn"], k + after, SPEAKS[k + after])
                if self.turn is t:
                    self.turn = None
                self.seen = False
        except OSError:
            pass


class Voice:
    """A tone as long as Kokoro needs for the words (91 letters: 7.1 s), 0.7 s of work. `cards`: what the server's voices.py keeps is made without the wait."""
    sample_rate = 24000

    def warm(self):
        pass

    def synthesize(self, text: str) -> np.ndarray:
        n = int(24000 * 0.078 * len(text))
        return (0.05 * np.sin(np.arange(n) * 2 * np.pi * 180 / 24000)).astype("float32")


class Speech(socketserver.StreamRequestHandler):
    """In the place of benchmark/musetalk/pod/speech_worker.py: ear 0.35 s, voice 0.45 s."""
    EAR_S = float(os.environ.get("LATE_EAR", "0.35"))

    def handle(self) -> None:
        def tx(typ: bytes, body: bytes) -> None:
            self.wfile.write(struct.pack("<I", len(body) + 1) + typ + body)
        try:
            while h := self.rfile.read(4):
                body = self.rfile.read(struct.unpack("<I", h)[0])
                typ, p = body[:1], body[1:]
                if typ == b"P":
                    tx(b"P", json.dumps({"device": "stand-in"}).encode())
                elif typ == b"H":
                    tx(b"H", p[:4] + json.dumps({"voice": json.loads(p[4:]).get("voice"), "ahead": True}).encode())
                elif typ in (b"S", b"R"):
                    time.sleep(self.EAR_S)
                    said = Ear().transcribe(p[4:], 16000)
                    tx(b"T", p[:4] + json.dumps({"text": said.text, "avg_logprob": said.avg_logprob, "compression_ratio": said.compression_ratio, "no_speech_prob": said.no_speech_prob}).encode())
                elif typ == b"K":
                    time.sleep(0.45)
                    tx(b"W", p[:4] + struct.pack("<If", 24000, 450) + (Voice().synthesize(json.loads(p[4:])["text"]) * 32767).astype("<i2").tobytes())
        except OSError:
            pass


def open_port(handler) -> int:
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def main() -> None:
    port, dist, seconds = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    os.environ["SPEECH_KEEP_WARM_S"] = "0"
    kbit, way = map(float, os.environ.get("LATE_LINE", "4000,270").split(","))
    face, speech = (Slow(open_port(h), kbit, way).port for h in (Face, Speech))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "spm").mkdir()
        (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
        real = os.environ.get("REAL_SPEECH") == "1"
        app = App(replace(load_settings(Path("none")), port=port, knowledge="spm", knowledge_dir=d, static_dir=dist, media_dir="", trust_proxy=True, public_calls=True, public_call_s=seconds,
                          visitors_file=str(Path(d) / "visitors.json"), llm_provider="fixture", sales_nancy=False), *(() if real else (Ear(), Voice())),
                  llm=FixtureLLM(0.9, 0, "It is a nice and sunny day in most of the places that I know."))
        app.visitors.gap_s = 0
        if not real:
            app.live_provider = StaticLiveProvider(face, speech, label="rehearsal")
        srv = serve(app.settings, app, {f"http://127.0.0.1:{port + n}" for n in range(3)})
        for n in (1, 2):
            visitor(port + n, port, f"203.0.113.{n}")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print("ready", flush=True)
        for line in io.TextIOWrapper(sys.stdin.buffer, "utf-8"):
            if line.strip() not in ("!new", "!lay"):
                HEARD.append(line.strip())
            for voice in app.voices.values() if line.startswith("!") else ():
                voice.kept.clear()
                for card in voice.cards if line.startswith("!lay") else ():
                    Face.kept.add(StreamingAvatarClient.name_of(voice.voice, card, voice.synthesize(card)))  # as if they were drawn in an earlier call
        srv.shutdown()


if __name__ == "__main__":
    main()
