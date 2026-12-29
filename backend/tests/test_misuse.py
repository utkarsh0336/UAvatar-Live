"""Visitors that do not behave, against the real server on 127.0.0.1: python -m tests.test_misuse

After each case: no active call, no place, no lease of the GPU, no thread left, and the server still answers.
Ear, voice, language model and face are stand-ins (tests/visitors_server.py); the lease is kept by the real LivePodManager with a fake RunPod.
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

from tests.sales_eval import FakeSTT
from tests.test_gpu_manager import Clock, FakeApi, make
from tests.visitors_server import Voice, pictures
from uav_backend import conversation as conversation_mod
from uav_backend import server as server_mod
from uav_backend import ws as ws_mod
from uav_backend.config import Settings
from uav_backend.live_provider import RunPodLiveProvider
from uav_backend.llm import FixtureLLM
from uav_backend.local_video_fixture import start_fixture
from uav_backend.server import App, serve
from uav_backend.visitors import KEEP_S
from uav_backend.ws import MAX_MESSAGE, ConnectionClosed, WebSocket

PASSED = 0
WINDOWS = sys.platform == "win32"  # there a read that waits is not ended from the own side, so the page has to go away itself
FIX = Path(__file__).parent / "fixtures" / "brain_cards.json"


def check(ok: bool, what: str) -> None:
    global PASSED
    if not ok:
        raise AssertionError(what)
    PASSED += 1
    print("ok", what, flush=True)


def until(f, what: str, s: float = 8) -> None:
    end = time.time() + s
    while not f():
        if time.time() > end:
            names = sorted(t.name for t in threading.enumerate())
            raise AssertionError(f"waited in vain: {what}; threads: {names}")
        time.sleep(0.02)


class Rig:
    """One server for one case, with a clock for the limits that the test may move."""

    def __init__(self, folder: Path, video: bool = False, call_s: int = 120, max_call_s: int = 900):
        (folder / "spm").mkdir(parents=True)
        (folder / "spm" / "cards.json").write_text(FIX.read_text("utf-8"), "utf-8")
        s = Settings(port=0, knowledge="spm", knowledge_dir=str(folder), public_calls=True, public_call_s=call_s, trust_proxy=True,
                     max_call_s=max_call_s, visitors_file=str(folder / "v.json"))
        self.app = App(s, FakeSTT(), Voice(), FixtureLLM(0, 0, "Yes."))
        self.ahead = 0.0
        self.app.visitors.clock = lambda: time.time() + self.ahead
        self.pods = self.api = self.face = None
        if video:
            pictures(folder)
            self.gpu_clock = Clock()
            self.api = FakeApi(self.gpu_clock)
            self.face = start_fixture(folder)
            self.face_lines, begin = [], self.face.process_request
            self.face.process_request = lambda line, a: (self.face_lines.append(line), begin(line, a))
            self.pods = make(folder / "gpu", self.gpu_clock, self.api, max_starts_per_day=1, local_port=self.face.server_address[1], local_speech_port=0)
            self.app.live_provider = RunPodLiveProvider(self.pods)
        self.srv = serve(s, self.app)
        self.srv.handle_error = lambda *_: None  # a broken connection prints no trace into the test
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.ask()
        until(lambda: not any(t.name.startswith("voice-") for t in threading.enumerate()), "the voice is ready")
        self.before = set(threading.enumerate())

    def ask(self, ip: str = "203.0.113.1", cookie: str = "") -> tuple[dict, str]:
        h = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            h.request("GET", "/api/access", headers={"X-Forwarded-For": ip, "Cookie": cookie, "Connection": "close"})
            r = h.getresponse()
            return json.loads(r.read()), (r.getheader("Set-Cookie") or "").split(";")[0]
        finally:
            h.close()

    def line(self, path: str, cookie: str = "", ip: str = "203.0.113.1", small: bool = False) -> WebSocket | str:
        """An open line, or the code of the refusal."""
        sock = socket.socket()
        if small:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        sock.settimeout(20)
        sock.connect(("127.0.0.1", self.port))
        sock.sendall((f"GET {path} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nX-Forwarded-For: {ip}\r\nCookie: {cookie}\r\n"
                      f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        f = sock.makefile("rb")
        status, n = f.readline(), 0
        while (h := f.readline()) not in (b"\r\n", b""):
            if h.lower().startswith(b"content-length:"):
                n = int(h.split(b":")[1])
        if b" 101 " in status:
            return WebSocket(sock, f, mask_outgoing=True)
        said = json.loads(f.read(n) or b"{}")
        f.close()
        sock.close()
        return said.get("code") or status.decode().split()[1]

    def call(self, mode: str = "voice", **k) -> WebSocket:
        ws = self.line("/ws", self.ask()[1], **k)
        assert isinstance(ws, WebSocket), ws
        say(ws, {"type": "hello", "avatar": "eitan", "mode": mode})
        return ws

    def clean(self, what: str, s: float = 8) -> None:
        until(lambda: self.app.active == 0 and not self.app.visitors.places and not self.app.visitors.queue, f"{what}: calls and places", s)
        if self.pods:
            until(lambda: not (self.pods.pod and self.pods.pod.calls), f"{what}: leases", s)
        until(lambda: not left(self.before), f"{what}: threads {[t.name for t in left(self.before)]}", s)
        check(self.ask("203.0.113.99")[0]["calls_available"], f"{what}: 0 calls, 0 places{', 0 leases' if self.pods else ''}, no thread left, the server answers")

    def stop(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        if self.face:
            self.face.shutdown()
            self.face.server_close()


def left(before: set) -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t not in before and t.is_alive()]


def say(ws: WebSocket, obj) -> None:
    ws.send_text(json.dumps(obj))


def told(ws: WebSocket, kind: str, **like) -> dict:
    while True:
        op, p = ws.recv()
        if op == 1 and (m := json.loads(p))["type"] == kind and all(m.get(k) == v for k, v in like.items()):
            return m


def drop(ws: WebSocket) -> None:
    """The tab is gone: no goodbye of the protocol, the line only ends."""
    try:
        ws.sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    ws.rfile.close()
    ws.sock.close()


def gone_on_windows(ws: WebSocket) -> None:
    if WINDOWS:
        drop(ws)


def end(ws: WebSocket) -> int | None:
    """Reads until the server ends the line. Its close code, or None when it only cut the line."""
    try:
        while True:
            b1, b2 = ws._read_exact(2)
            n = b2 & 127
            n = int.from_bytes(ws._read_exact(2 if n == 126 else 8), "big") if n > 125 else n
            p = ws._read_exact(n)
            if b1 & 15 == 8:
                return int.from_bytes(p[:2], "big")
    except (ConnectionClosed, OSError):
        return None


def video_live(ws: WebSocket) -> None:
    rid = told(ws, "avatar", live=True)["request_id"]
    say(ws, {"type": "live_media", "request_id": rid})
    told(ws, "clock")


def many_starts(d: Path) -> None:
    r = Rig(d)
    said = []
    for n in range(30):  # a new browser each time, 2 s between them
        got = r.line("/ws", r.ask()[1])
        said.append("call" if isinstance(got, WebSocket) else got)
        if isinstance(got, WebSocket):
            say(got, {"type": "hello", "avatar": "eitan"})
            told(got, "clock")
            drop(got)
            until(lambda: r.app.active == 0, "the call ended")
        r.ahead += 2
    check(said.count("call") == 1 and set(said[1:]) == {"gap"}, "30 starts in a minute from one address: 1 call, 29 refused")
    r.clean("30 starts")
    r.ahead += 61
    pages = [r.line("/ws/wait", r.ask()[1]) for _ in range(30)]
    got = [json.loads(ws.recv()[1])["type"] for ws in pages]
    check(got == ["turn"] + ["refused"] * 29, "30 waiting pages of one address: one has its place, 29 refused")
    for ws in pages:
        drop(ws)
    r.clean("30 waiting pages")
    r.stop()


def half_open(d: Path) -> None:
    r = Rig(d)
    socks = []
    for n in range(50):
        s = socket.create_connection(("127.0.0.1", r.port), timeout=5)
        if n % 2:
            s.sendall(b"GET /ws HTTP/1.1\r\nHost: x\r\nUpgr")
        socks.append(s)
    t0 = time.time()
    r.ask()
    ws = r.call()
    told(ws, "clock")
    check(time.time() - t0 < 3, "50 half open sockets: a page and a call beside them still work")
    drop(ws)
    for s in socks:
        s.close()
    r.clean("50 half open sockets")
    r.stop()


def broken_messages(d: Path) -> None:
    r = Rig(d, max_call_s=3)  # short: after a broken message server.py leaves the timer of MAX_CALL_S running until its end
    bad = {
        "no JSON": lambda w: w.send_text("{{{"),
        "a list": lambda w: w.send_text("[1]"),
        "no UTF-8": lambda w: w._send_frame(1, b"\xff\xfe\xfa"),
        "an odd number of sound bytes": lambda w: w.send_bytes(b"\x01\x02\x03"),
        "a number that is none": lambda w: say(w, {"type": "avatar_stats", "turn_id": "x"}),
        "a frame that says 1 TB": lambda w: w.sock.sendall(b"\x82\xff" + struct.pack(">Q", 1 << 40) + b"\0\0\0\0"),
        "half a frame, then gone": lambda w: (w.sock.sendall(b"\x82\xfe\x10\x00abcd1234"), drop(w)),
    }
    for path in ("/ws", "/ws/wait"):
        for name, send in bad.items():
            r.app.visitors.browsers.clear(), r.app.visitors.addresses.clear(), r.app.visitors.ended.clear(), r.app.visitors.unused.clear()
            ws = r.line(path, r.ask()[1])
            told(ws, "ready" if path == "/ws" else "turn")
            send(ws)
            if path == "/ws" and not ws.rfile.closed:  # what a waiting page says is not read
                end(ws)
            if not ws.rfile.closed:
                drop(ws)
            until(lambda: r.app.active == 0 and not r.app.visitors.places, f"{path} {name}")
    r.clean(f"{len(bad)} broken messages on both lines", 8)
    r.stop()


def oversized(d: Path) -> None:
    r = Rig(d)
    for path in ("/ws", "/ws/wait"):
        r.app.visitors.browsers.clear(), r.app.visitors.addresses.clear(), r.app.visitors.ended.clear(), r.app.visitors.unused.clear()
        ws = r.line(path, r.ask()[1])
        code: list = []
        t = threading.Thread(target=lambda: code.append(end(ws)), daemon=True)
        t.start()
        piece, sent = b"\0" * (1 << 20), 0
        try:
            for n in range(3 * MAX_MESSAGE >> 20):  # one message in pieces, each of them small enough
                ws.sock.sendall(bytes([2 if n == 0 else 0, 0x80 | 127]) + struct.pack(">Q", len(piece)) + b"\0\0\0\0" + piece)
                sent += len(piece)
        except OSError:
            pass
        t.join(8)
        check(sent < 3 * MAX_MESSAGE or code == [1009], f"{path}: a message of {3 * MAX_MESSAGE >> 20} MB in pieces is cut, not kept")
        drop(ws)
        until(lambda: r.app.active == 0 and not r.app.visitors.places, "the line is gone")
    r.clean("oversized messages")
    r.app.visitors.browsers.clear(), r.app.visitors.addresses.clear(), r.app.visitors.ended.clear(), r.app.visitors.unused.clear()
    ws = r.call()
    say(ws, {"type": "ping", "x": "y" * 60_000})
    ws.send_bytes(b"\0" * 200_000)
    told(ws, "clock")
    check(r.app.active == 1, "a text of 60 kB and sound of 200 kB are taken")
    say(ws, {"type": "avatar_stats", "turn_id": 1, "x": "y" * 70_000})
    check(end(ws) == 1009, "a text message of more than 64 kB ends the call")
    drop(ws)
    r.clean("a long text message")
    r.stop()


def forged(d: Path) -> None:
    r = Rig(d)
    real = r.ask()[1]
    name, _, value = real.partition("=")
    until_, number, sig = value.split(".")
    bad = [f"{name}={until_}.{'0' * 24}.{sig}", f"{name}=9999999999.{number}.{sig}", f"{name}={value}x", f"{name}=", f"{name}=..", "uav_access=1.2.3", f"{name}=\xb2.{number}.{sig}", ""]
    said = [r.line("/ws", c) for c in bad]
    check(said == ["cookie"] * len(bad), "a call with a forged cookie, or none, is refused")
    for c in bad:
        ws = r.line("/ws/wait", c)
        assert json.loads(ws.recv()[1])["code"] == "cookie"
        drop(ws)
    check(r.app.visitors.addresses == {}, "a forged cookie counts for nobody, and does not wait")
    r.clean("forged cookies")
    r.stop()


def silent_and_refused(d: Path) -> None:
    r = Rig(d, call_s=2)
    ws = r.call()  # not one sound, and at the end no answer to the close
    told(ws, "clock")
    check(end(ws) == 4001, "a call without a sound ends by its clock")
    gone_on_windows(ws)
    r.clean("a call without a sound")
    drop(ws)
    r.ahead += 61
    ws = r.call()
    say(ws, {"type": "mic", "enabled": False})
    told(ws, "clock")
    check(end(ws) == 4001, "a call with a refused microphone ends by its clock")
    gone_on_windows(ws)
    r.clean("microphone refused")
    drop(ws)
    r.stop()


def deaf(d: Path) -> None:
    """The page takes nothing any more, but its line stays open: the pictures fill the line. The server waits SEND_S (here 3 s) and ends it."""
    old, ws_mod.SEND_S = ws_mod.SEND_S, 3
    r = Rig(d, video=True, call_s=60)
    try:
        ws = r.call("live", small=True)
        video_live(ws)
        for k in r.face.frames:
            r.face.frames[k] = b"\0" * 900_000
        if WINDOWS:
            time.sleep(6)
        gone_on_windows(ws)
        t0 = time.time()
        r.clean("a page that takes nothing any more", 20)
        check(time.time() - t0 < 20, "long before its 60 s were over")
        drop(ws)
    finally:
        ws_mod.SEND_S = old
        r.stop()


def silent_video(d: Path) -> None:
    """Nothing comes from the page for RX_TIMEOUT_S (here 1 s), and it does not answer the close."""
    r = Rig(d, video=True)
    old, conversation_mod.Conversation.RX_TIMEOUT_S = conversation_mod.Conversation.RX_TIMEOUT_S, 1.0
    try:
        ws = r.call("live")
        video_live(ws)
        check(len(r.pods.pod.calls) == 1, "a video call has its lease")
        check(end(ws) == 1000, "without any sign of the page the server ends the call")
        gone_on_windows(ws)
        r.clean("a video call without any sound", 14)
        drop(ws)
    finally:
        conversation_mod.Conversation.RX_TIMEOUT_S = old
        r.stop()


def closed_tabs(d: Path) -> None:
    r = Rig(d, video=True)
    ws = r.call("live")
    video_live(ws)
    _, c = r.ask("203.0.113.2")
    waits = r.line("/ws/wait", c, "203.0.113.2")
    check(told(waits, "queue")["number"] == 1, "one speaks, one waits")
    drop(waits)
    until(lambda: not r.app.visitors.queue, "the closed tab left the queue")
    waits = r.line("/ws/wait", c, "203.0.113.2")
    told(waits, "queue")
    drop(ws)
    check(told(waits, "turn")["keep_s"] >= KEEP_S - 1, "the tab of the call is closed: the next has his turn")
    drop(waits)
    r.clean("tabs closed in a call and in the queue")
    r.stop()


def cap_in_call(d: Path) -> None:
    r = Rig(d, video=True)
    ws = r.call("live")
    video_live(ws)
    r.gpu_clock.t += 61 * 60  # the longest life of a server of the fake RunPod is over
    r.pods.heartbeat(next(iter(r.pods.pod.calls)))
    r.pods._reap_once()
    check(r.pods.pod is None and r.api.mine() == [], "the cap ends the GPU in the middle of the call")
    for s in r.face_lines:
        s.shutdown(socket.SHUT_RDWR)
    check(told(ws, "live_status", state="voice")["code"] == "lost", "the page hears that the video is lost")
    say(ws, {"type": "live_retry"})
    say(ws, {"type": "playback", "event": "none"})
    time.sleep(0.5)
    check(r.api.creates == 1 and r.pods.pod is None, "asking for the video again starts no second GPU")
    check(r.app.active == 1, "the call goes on by voice")
    say(ws, {"type": "bye"})
    end(ws)
    drop(ws)
    r.clean("a cap in the middle of a call")
    r.ahead += 61
    ws = r.call("live")
    check(told(ws, "live_status", state="failed")["code"] == "full" and r.api.creates == 1, "the next call hears that video is full for today, and starts no GPU")
    drop(ws)
    r.clean("a call past the cap")
    r.stop()


def no_hello(d: Path) -> None:
    r = Rig(d)
    ws = r.line("/ws", r.ask()[1])
    told(ws, "ready")
    heard = []
    r.app.stt.transcribe = lambda *a: heard.append(1)
    for m in ({"type": "live_voice_only"}, {"type": "mic", "enabled": True}, {"type": "live_retry"}):
        say(ws, m)
    loud = (b"\x00\x40" * 8 + b"\x00\xc0" * 8) * 100
    for _ in range(20):
        ws.send_bytes(loud)
    ws.send_bytes(b"\0" * 32_000)
    time.sleep(1.5)
    ws.sock.settimeout(1)
    seen = []
    try:
        while True:
            op, p = ws.recv()
            seen.append(json.loads(p)["type"] if op == 1 else "sound")
    except OSError:
        pass
    check(not heard and set(seen) <= {"state"}, "without a hello nobody listens and nobody answers")
    drop(ws)
    r.clean("a call without a hello")
    r.stop()


def one_try(d: Path) -> None:
    r = Rig(d, video=True)
    ws = r.call("live")
    told(ws, "avatar", live=True)  # the page never says that it shows the picture
    opened, real = [], r.app.live_provider.open
    r.app.live_provider.open = lambda *a: opened.append(1) or real(*a)
    for _ in range(3):
        say(ws, {"type": "live_retry"})
    say(ws, {"type": "ping"})
    time.sleep(1)
    check(not opened, "a visitor cannot ask for the GPU again in the same call")
    drop(ws)
    r.clean("a call that asks for the video again")
    r.stop()


CASES = (no_hello, one_try, many_starts, half_open, broken_messages, oversized, forged, silent_and_refused, closed_tabs, cap_in_call, silent_video, deaf)


def main() -> int:
    os.environ["SPEECH_KEEP_WARM_S"] = "0"
    old, server_mod.log = server_mod.log, lambda *_: None
    t0 = time.time()
    try:
        for case in [c for c in CASES if c.__name__ in sys.argv[1:]] or CASES:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
                case(Path(d) / "x")
    finally:
        server_mod.log = old
    print(f"\n{PASSED} checks passed in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
