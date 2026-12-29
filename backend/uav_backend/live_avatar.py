"""Live (streaming) avatar renderer client: forwards each turn's TTS audio to a streaming avatar server and relays its
frames to the caller's browser. Benchmark wiring only: enabled with LIVE_AVATAR=musetalk, off by default, and the
hosted deployment does not set it.

The avatar server (benchmark/musetalk/pod/mt_stream_server.py) runs on a GPU Pod and is reached through an SSH tunnel
on 127.0.0.1:LIVE_AVATAR_PORT. This client never starts, stops or provisions anything.

Frames go to the browser as binary WebSocket messages:
  <u32 MAGIC><u8 kind><u32 turn><u32 k><u32 base> JPEG    (kind 0 = idle base frame, 1 = frame k of the turn)
Audio messages start with the turn id (a small number), so MAGIC cannot collide with them.
"""
from __future__ import annotations

import json
import socket
import struct
import threading
import time
from typing import Callable

import numpy as np

from .avatar import resample_24k_to_16k
from .sales_motion import CUES, worker_profile

FRAME_MAGIC = 0xAF00AF00


class LiveAvatarError(RuntimeError):
    code = "lost"   # "face": this server cannot show the avatar that was called


class StreamingAvatarClient:
    live = True

    def __init__(self, port: int, send_bytes: Callable[[bytes], None], on_event: Callable[[dict], None],
                 log=print, name: str = "MuseTalk 1.5", host: str = "127.0.0.1", avatar: str | None = None):
        """`avatar`: whose face (the id of the profile; "" = the server's own first one). A server that can change gets it before anything of this
        call is shown; one that cannot has the picture of Nancy only, so for another avatar it is refused."""
        self.name = name
        self.send_bytes, self.on_event, self.log = send_bytes, on_event, log
        try:
            self.sock = socket.create_connection((host, port), timeout=5)
        except OSError as e:
            raise LiveAvatarError(f"live avatar server not reachable on {host}:{port}: {e}") from e
        self.sock.settimeout(None)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.lock = threading.Lock()
        self.closed = False
        self.rtts: list[float] = []
        self.frames_relayed = 0
        self.hello: dict | None = None
        self.shown: dict | None = None        # the server's answer to the chosen avatar
        self.held = avatar is not None        # no frame goes to the browser until it is known whose face it is
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._pinger, daemon=True).start()
        t_end = time.time() + (3 if avatar is None else 15)  # over a tunnel the first answer may take a while
        while self.hello is None and time.time() < t_end and not self.closed:
            time.sleep(0.02)
        if self.hello and self.hello.get("renderer") and not self.hello.get("fake"):
            self.name = str(self.hello["renderer"])[:60]  # the pod says which renderer it runs (e.g. FlashHead Lite)
        if avatar is not None:
            self._choose(avatar)
        if self.hello and self.hello.get("fake"):
            self.name = "FAKE renderer (rehearsal, not MuseTalk)"

    CHANGE_TIMEOUT_S = 60.0  # another picture and its clips; the seconds on a real card are not measured

    def _choose(self, avatar: str) -> None:
        if self.hello is None:
            self.close()
            raise LiveAvatarError("the face server did not say hello")
        if not (self.hello or {}).get("can_change"):
            if avatar not in ("", "nancy") and not (self.hello or {}).get("fake"):
                self._refuse("this face server has one picture only and cannot change it")
            self.held = False
            return
        self._send(b"V", json.dumps({"avatar": avatar}).encode())
        t_end = time.time() + self.CHANGE_TIMEOUT_S
        while self.shown is None and time.time() < t_end and not self.closed:
            time.sleep(0.02)
        if not (self.shown or {}).get("ok"):
            self._refuse("the face server does not show this avatar: " + str((self.shown or {}).get("problem") or "no answer"))

    def _refuse(self, why: str) -> None:
        self.close()
        error = LiveAvatarError(why)
        error.code = "face"
        raise error

    # ---- AvatarRenderer ----
    def begin_turn(self, turn_id: int, emotion: str) -> None:
        self._send(b"B", json.dumps({"turn": turn_id, "emotion": emotion}).encode())

    def begin_sales_motion(self, turn_id: int, emotion: str, cue: str) -> None:
        # The cue shares the first audio turn's ordered begin message. Never send text,
        # images, video, or likeness data through this motion extension.
        profile = worker_profile(self.hello)
        if profile is None or not isinstance(cue, str) or cue not in CUES:
            self.begin_turn(turn_id, emotion)
            return
        self._send(b"B", json.dumps({"turn": turn_id, "emotion": emotion,
                                     "motion": {"profile": profile, "cue": cue}}).encode())

    def push_audio(self, turn_id: int, seq: int, audio_24k: np.ndarray, pts_s: float) -> None:
        pcm = (np.clip(resample_24k_to_16k(audio_24k), -1, 1) * 32767).astype("<i2").tobytes()
        self._send(b"A", struct.pack("<II", turn_id, seq) + pcm)

    def end_turn(self, turn_id: int) -> None:
        self._send(b"E", json.dumps({"turn": turn_id}).encode())

    def cancel(self, turn_id: int) -> None:
        self._send(b"C", json.dumps({"turn": turn_id}).encode())

    def presence(self, state: str) -> None:
        """Conversation state for Nancy's silent behaviour: "idle" | "listening" | "thinking".
        Servers that do not know b'S' ignore it."""
        self._send(b"S", json.dumps({"state": state}).encode())

    def close(self) -> None:
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()

    # ---- io ----
    def _send(self, typ: bytes, payload: bytes) -> None:
        if self.closed:
            return
        try:
            with self.lock:
                self.sock.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)
        except OSError as e:
            self.log(f"live avatar send failed: {e}")
            self.closed = True

    def _rx(self, n: int) -> bytes:
        b = bytearray()
        while len(b) < n:
            x = self.sock.recv(n - len(b))
            if not x:
                raise ConnectionError("live avatar server closed the connection")
            b += x
        return bytes(b)

    def _reader(self) -> None:
        try:
            while not self.closed:
                n = struct.unpack("<I", self._rx(4))[0]
                body = self._rx(n)
                typ, p = body[:1], body[1:]
                if typ == b"F":
                    if self.held:
                        continue
                    kind, turn, k, base, _t = struct.unpack("<BIIId", p[:21])
                    try:
                        self.send_bytes(struct.pack("<IBIII", FRAME_MAGIC, kind, turn, k, base) + p[21:])
                        self.frames_relayed += 1
                    except OSError:
                        self.closed = True
                elif typ == b"M":
                    ev = json.loads(p)
                    if ev.get("type") == "hello":
                        self.hello = ev
                    elif ev.get("type") == "avatar":
                        self.held, self.shown = not ev.get("ok"), ev
                        continue
                    self.on_event(ev)
                elif typ == b"P":
                    self.rtts.append((time.perf_counter() - json.loads(p)["t"]) * 1000)
        except (ConnectionError, OSError) as e:
            if not self.closed:
                self.log(f"live avatar connection lost: {e}")
                self.on_event({"type": "lost", "error": str(e)})
        self.closed = True

    def _pinger(self) -> None:
        while not self.closed:
            self._send(b"P", json.dumps({"t": time.perf_counter()}).encode())
            time.sleep(2.0)

    def rtt_summary(self) -> dict:
        r = sorted(self.rtts)
        if not r:
            return {}
        return {"n": len(r), "median_ms": round(r[len(r) // 2], 1), "max_ms": round(r[-1], 1)}
