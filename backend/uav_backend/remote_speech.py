"""Speech on the live GPU pod (benchmark/musetalk/pod/speech_worker.py): the Whisper and Kokoro models
the backend runs on CPU (or a larger Whisper), reached through the SSH tunnel. Same STT/TTS interfaces as uav_backend.speech, so the
conversation code does not change.

Failure recovery: any error or timeout on the pod falls back to the local CPU model for that request, and after
`max_failures` consecutive failures the remote side is switched off for the rest of the call.
"""
from __future__ import annotations

import json
import socket
import struct
import threading
import time

import numpy as np

from .speech import Transcript


def hint_line(names, most: int = 400) -> str:
    """Names that may be said in the call, for the ear: each once, as many as fit, never cut in the middle."""
    line = ""
    for name in dict.fromkeys(n.strip() for n in names if n and n.strip()):
        longer = f"{line}, {name}" if line else name
        if len(longer) < most:
            line = longer
    return line + "." if line else ""


def pack_names(packs) -> list[str]:
    """The companies and the products of the cards (knowledge.py). With several packs each gets its turn, so none is left out of a short line."""
    rows = [[p.company_title(), *(p.title(c) for c in p.by if c != "company")] for p in packs]
    return [row[i] for i in range(max(map(len, rows), default=0)) for row in rows if i < len(row)]


class _Conn:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 8.0, first: dict | None = None):
        self.first, self.first_said = first, None  # said at the start of every connection; the worker's answer (None: it does not know it)
        self.addr, self.timeout = (host, port), timeout
        self.sock: socket.socket | None = None
        self.lock = threading.Lock()
        self.over = False  # the call ended while something was under way
        self.rid = 0

    def _open(self) -> socket.socket:
        s = socket.create_connection(self.addr, timeout=self.timeout)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        s.settimeout(self.timeout)
        return s

    def _rx(self, n: int) -> bytes:
        b = bytearray()
        while len(b) < n:
            x = self.sock.recv(n - len(b))
            if not x:
                raise ConnectionError("speech worker closed the connection")
            b += x
        return bytes(b)

    def call(self, typ: bytes, payload: bytes) -> tuple[bytes, bytes]:
        with self.lock:
            self.over = False
            self._begin()
            return self._ask(typ, payload)

    def begin(self) -> dict | None:
        with self.lock:
            self._begin()
            return self.first_said

    def _begin(self) -> None:
        if self.sock is None:
            self.sock = self._open()
            if self.first:
                said, p = self._ask(b"H", json.dumps(self.first).encode())
                self.first_said = json.loads(p) if said == b"H" else None

    def _ask(self, typ: bytes, payload: bytes) -> tuple[bytes, bytes]:
        self.rid += 1
        rid = self.rid
        try:
            body = struct.pack("<I", rid) + payload
            self.sock.sendall(struct.pack("<I", len(body) + 1) + typ + body)
            while True:
                n = struct.unpack("<I", self._rx(4))[0]
                msg = self._rx(n)
                rtyp, p = msg[:1], msg[1:]
                if rtyp == b"P":
                    continue
                if struct.unpack("<I", p[:4])[0] == rid:
                    return rtyp, p[4:]
        except (OSError, ConnectionError, struct.error):
            self.close_locked()
            raise

    def close_locked(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def close(self, over: bool = True) -> None:
        """The GPU ends after this: what is under way is not waited for, it ends with an error. `over`: the whole call ends, else it goes on without the GPU."""
        self.over = over
        if (s := self.sock) is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()  # Windows wakes the waiting one only with this
        if self.lock.acquire(timeout=0.2):
            self.close_locked()
            self.lock.release()


class _Remote:
    def __init__(self, port: int, fallback, log, max_failures: int, timeout: float, first: dict | None = None):
        self.conn = _Conn(port, timeout=timeout, first=first)
        self.fallback, self.log, self.max_failures = fallback, log, max_failures
        self.failures = 0
        self.last_ms: float | None = None  # pod-side compute time of the last request (metrics)
        self.used_remote = False

    @property
    def enabled(self) -> bool:
        return self.failures < self.max_failures

    def _failed(self, what: str, e: Exception) -> None:
        self.failures += 1
        self.log(f"remote {what} failed ({e}); using the local model"
                 + ("; remote speech off for this call" if not self.enabled else ""))

    def open_early(self) -> None:
        """The connection is there before the first sentence needs it: over a long way it costs several times there and back."""
        def begin() -> None:
            try:
                self.conn.begin()
            except (OSError, ValueError, struct.error):
                pass  # the first request tries again, and tells what is wrong
        threading.Thread(target=begin, daemon=True, name="speech-line").start()

    def close(self, over: bool = True) -> None:
        """`over=False`: only the video is gone. The local model takes the sentence or the question that is under way, and all that follows."""
        if not over:
            self.failures = self.max_failures
        self.conn.close(over)


class RemoteSTT(_Remote):
    def __init__(self, port: int, fallback, log=print, max_failures: int = 2, timeout: float = 6.0, hints: str = ""):
        super().__init__(port, fallback, log, max_failures, timeout, {"hints": hints} if hints else None)

    def transcribe(self, pcm16: bytes, sample_rate: int) -> Transcript:
        if self.enabled and sample_rate == 16000:
            try:
                typ, p = self.conn.call(b"S", pcm16)
                if typ == b"T":
                    d = json.loads(p)
                    self.last_ms, self.used_remote, self.failures = d.get("ms"), True, 0
                    return Transcript(d["text"], d["avg_logprob"], d["compression_ratio"], d["no_speech_prob"])
                raise RuntimeError(json.loads(p).get("error", "error"))
            except Exception as e:  # noqa: BLE001
                if self.conn.over:
                    return Transcript("")  # the call is over: nobody waits for it
                self._failed("STT", e)
        self.used_remote = False
        return self.fallback.transcribe(pcm16, sample_rate)


class RemoteTTS(_Remote):
    sample_rate = 24000

    def __init__(self, port: int, fallback, log=print, max_failures: int = 2, timeout: float = 6.0, voice: str = ""):
        super().__init__(port, fallback, log, max_failures, timeout, {"voice": voice} if voice else None)
        self.voice = voice

    def _laid_ready(self, text: str) -> np.ndarray | None:
        """voices.py made this sentence here already, with the same model and the same voice: the greeting and most cards. No way there and back, no work."""
        here = self.fallback
        if not self.voice or getattr(here, "voice", None) != self.voice:
            return None
        if (pcm := getattr(here, "ready", {}).get(text)) is not None:
            return pcm
        small = getattr(here, "kept", {}).get(text)
        return None if small is None else small.astype(np.float32) / 32767

    def synthesize(self, text: str) -> np.ndarray:
        if (pcm := self._laid_ready(text)) is not None:
            self.used_remote = False
            return pcm
        if self.enabled:
            try:
                if self.voice and (self.conn.begin() or {"voice": "af_heart"}).get("voice") != self.voice:  # an older worker has that one only
                    self.failures = self.max_failures  # it would speak with the voice of another avatar
                    raise RuntimeError("the worker does not have this voice")
                typ, p = self.conn.call(b"K", json.dumps({"text": text}).encode())
                if typ == b"W":
                    sr, ms = struct.unpack("<If", p[:8])
                    self.last_ms, self.used_remote, self.failures = round(ms, 1), True, 0
                    if sr != 24000:
                        raise RuntimeError(f"unexpected sample rate {sr}")
                    return np.frombuffer(p[8:], "<i2").astype(np.float32) / 32768.0
                raise RuntimeError(json.loads(p).get("error", "error"))
            except Exception as e:  # noqa: BLE001
                if self.conn.over:
                    return np.zeros(0, np.float32)
                self._failed("TTS", e)
        self.used_remote = False
        return self.fallback.synthesize(text)


def probe(port: int, timeout: float = 3.0) -> bool:
    """True when a speech worker answers a ping on this port."""
    return worker_device(port, timeout) is not None


def worker_device(port: int, timeout: float = 3.0) -> str | None:
    """The device the speech worker reports ("cuda", "cpu", or "remote" if it does not say); None if no answer."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
            s.settimeout(timeout)
            body = json.dumps({"t": time.time()}).encode()
            s.sendall(struct.pack("<I", len(body) + 1) + b"P" + body)
            head = b""
            while len(head) < 5:
                chunk = s.recv(5 - len(head))
                if not chunk:
                    return None
                head += chunk
            if head[4:5] != b"P":
                return None
            n = struct.unpack("<I", head[:4])[0] - 1
            data = b""
            while len(data) < n:
                chunk = s.recv(n - len(data))
                if not chunk:
                    break
                data += chunk
            try:
                return str(json.loads(data).get("device") or "remote")
            except ValueError:
                return "remote"
    except OSError:
        return None
