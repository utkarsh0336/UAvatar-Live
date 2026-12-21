"""Loopback CPU fixture for the live renderer wire protocol; never a likeness model."""
from pathlib import Path
import json
import socketserver
import struct
import threading
import time

JPEG_NAMES = ("idle", "listening", "thinking", "speak0", "speak1", "speak2")


class _FixtureConnection(socketserver.StreamRequestHandler):
    def send_packet(self, typ, body):
        self.wfile.write(struct.pack("<I", len(body)+1) + typ + body)

    def frame(self, key, turn=0, k=0):
        image = self.server.frames[key]
        self.send_packet(b"F", struct.pack("<BIIId", int(turn != 0), turn, k, 0, time.perf_counter()) + image)

    def handle(self):
        self.request.settimeout(30)
        turn, count, carry, presence = 0, 0, 0, "idle"
        try:
            self.send_packet(b"M", json.dumps({"type":"hello","fake":True,"fps":25}).encode())
            self.frame("idle")
            while h := self.rfile.read(4):
                if len(h) != 4:
                    return
                n, = struct.unpack("<I", h)
                if not 1 <= n <= 1_000_000:
                    return
                body = self.rfile.read(n)
                if len(body) != n:
                    return
                typ, p = body[:1], body[1:]
                if typ == b"P":
                    self.send_packet(b"P", p)
                    if not turn:
                        self.frame(presence)
                elif typ in (b"B", b"E", b"C"):
                    tid = int(json.loads(p)["turn"])
                    if typ == b"B":
                        turn, count, carry = tid, 0, 0
                    elif tid == turn:
                        if typ == b"E" and carry:
                            self.frame("speak0", turn, count)
                        turn = 0
                        self.frame(presence)
                elif typ == b"S":
                    state = json.loads(p).get("state")
                    presence = state if state in ("idle","listening","thinking") else "idle"
                    if turn == 0:
                        self.frame(presence)
                elif typ == b"A" and len(p) >= 8:
                    tid, _ = struct.unpack("<II", p[:8])
                    if not turn or turn != tid:
                        continue
                    # 16 kHz mono PCM16; calendar a marker at each 40 ms audio tick.
                    # This cycles three graphic shapes; it is not human mouth movement or lip sync.
                    frames, carry = divmod(carry+(len(p)-8)//2, 640)
                    for _ in range(frames):
                        self.frame(f"speak{count % 3}", turn, count)
                        count += 1
        except (ConnectionError, OSError, ValueError, KeyError, struct.error):
            return


def start_fixture(folder: Path):
    frames = {}
    for key in JPEG_NAMES:
        p = folder / f"{key}.jpg"
        if not p.is_file() or not 0 < p.stat().st_size <= 100_000:
            raise ValueError("Missing bounded local video rehearsal frame assets. Run the local fixture prep.")
        data = p.read_bytes()
        if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
            raise ValueError("Invalid rehearsal JPEG.")
        frames[key] = data
    server = socketserver.ThreadingTCPServer(("127.0.0.1",0), _FixtureConnection)
    server.daemon_threads = True
    server.frames = frames
    threading.Thread(target=server.serve_forever, daemon=True, name="local-video-fixture").start()
    return server
