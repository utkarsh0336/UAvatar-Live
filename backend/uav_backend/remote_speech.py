"""Speech on the live GPU pod (benchmark/musetalk/pod/speech_worker.py): the Whisper and Kokoro models
the backend runs on CPU (or a larger Whisper), reached through the SSH tunnel. Same STT/TTS interfaces as uav_backend.speech, so the
conversation code does not change.

Failure recovery: any error or timeout on the pod falls back to the local CPU model for that request, and after
`max_failures` consecutive failures the remote side is switched off for the rest of the call.
"""
from __future__ import annotations

import json
import select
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


def quietest(pcm: np.ndarray, width: int = 480) -> int:
    """Where 20 ms are the quietest."""
    parts = len(pcm) // width
    if parts < 1:
        return 0
    return int(np.abs(pcm[:parts * width].astype(np.int32)).reshape(parts, width).sum(1).argmin()) * width + width // 2


class _Conn:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float = 8.0, first: dict | None = None):
        self.first, self.first_said = first, None  # said at the start of every connection; the worker's answer (None: it does not know it)
        self.addr, self.timeout = (host, port), timeout
        self.sock: socket.socket | None = None
        self.lock = threading.Lock()
        self.sending = threading.Lock()  # one message at a time; `lock` is held until an answer is there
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
        try:
            rtyp, left = self._head(typ, payload)
            return rtyp, self._rx(left)
        except (OSError, ConnectionError, struct.error):
            self.close_locked()
            raise

    def tell(self, typ: bytes, body: bytes) -> None:
        with self.sending:
            self.sock.sendall(struct.pack("<I", len(body) + 1) + typ + body)

    def _head(self, typ: bytes, payload: bytes) -> tuple[bytes, int]:
        """A request, until its answer begins. -> the type of the answer, and how many bytes of it follow"""
        self.rid += 1
        self.tell(typ, struct.pack("<I", self.rid) + payload)
        while True:
            n, rtyp = struct.unpack("<Ic", self._rx(5))
            if rtyp == b"P":
                self._rx(n - 1)
            elif struct.unpack("<I", self._rx(4))[0] == self.rid:
                return rtyp, n - 5
            else:
                self._rx(n - 5)

    def sound(self, payload: bytes):
        """A sentence of the voice (K) in pieces of PCM16, while it still comes. The first is a little longer than the sound of 28 pictures, with which the face
        server begins; then each is twice as long as the one before. They are cut where it is quietest, so that no cut is heard."""
        with self.lock:
            self.over = False
            self._begin()
            left, buf, need = 0, bytearray(), self.FIRST
            try:
                typ, left = self._head(b"K", payload)
                if typ != b"W":
                    raise RuntimeError(json.loads(self._rx(left)).get("error", "error"))
                sr, ms = struct.unpack("<If", self._rx(8))
                left -= 8
                yield sr, ms
                while left or buf:
                    if left and len(buf) < 2 * (need + self.SPARE):
                        part = self.sock.recv(min(left, 1 << 18))
                        if not part:
                            raise ConnectionError("speech worker closed the connection")
                        buf += part
                        left -= len(part)
                        continue
                    n = need + quietest(np.frombuffer(bytes(buf[2 * need:2 * (need + self.SPARE)]), "<i2")) if left else len(buf) // 2
                    piece = np.frombuffer(bytes(buf[:2 * n]), "<i2")
                    del buf[:2 * n]
                    if not left and not len(piece):
                        return
                    need *= 2
                    yield piece
            except GeneratorExit:  # nobody wants the rest, but the next sentence comes after it on the same line
                try:
                    self._rx(left)
                except (OSError, ConnectionError):
                    self.close_locked()
                raise
            except (OSError, ConnectionError, struct.error):
                self.close_locked()
                raise

    FIRST, SPARE = int(1.15 * 24000), int(0.2 * 24000)  # samples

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
    def __init__(self, port: int, fallback, log=print, max_failures: int = 2, timeout: float = 6.0, hints: str = "", languages: bool = False):
        super().__init__(port, fallback, log, max_failures, timeout, {**({"hints": hints} if hints else {}), **({"languages": True} if languages else {})} or None)
        self.languages = languages
        self.there = (-1, bytearray(), None)  # the caller's present line, what the worker has of it, and over which connection it went

    @property
    def takes_ahead(self) -> bool:
        return self.enabled and self.conn.sock is not None and bool((self.conn.first_said or {}).get("ahead"))

    def ahead(self, line: int, pcm16: bytes) -> bool:
        """The caller's sound while he still speaks: when he pauses, only its last moment is still to be sent, and not a line of some seconds.
        Called from the thread that receives his sound, so it never waits. False: not now, the same bytes come again with the next ones."""
        c, (at, sent, over) = self.conn, self.there
        sock = c.sock
        if sock is None or (line == at and over is not sock):
            return True  # a new connection in the middle of a line: this line is sent whole
        try:
            if not c.sending.acquire(blocking=False):
                return False
            try:
                if not select.select([], [sock], [], 0)[1]:
                    return False  # a slow line: his sound must not wait for it
                body = struct.pack("<I", line & 0xFFFFFFFF) + pcm16
                sock.sendall(struct.pack("<I", len(body) + 1) + b"U" + body)
            finally:
                c.sending.release()
        except (OSError, ValueError):  # closed in this moment; half a message may be under way, so the next request opens the line anew
            c.close(over=c.over)
            return True
        if line != at:
            self.there = (line, bytearray(pcm16), sock)
        else:
            sent += pcm16
        return True

    def _ask(self, pcm16: bytes) -> tuple[bytes, bytes]:
        line, sent, sock = self.there
        k = min(len(sent), len(pcm16))
        if k and sock is self.conn.sock and sent[:k] == pcm16[:k]:
            typ, p = self.conn.call(b"R", struct.pack("<II", line & 0xFFFFFFFF, k) + pcm16[k:])
            if typ == b"T":
                return typ, p  # else the worker has begun another line, or the connection is a new one
        return self.conn.call(b"S", pcm16)

    def transcribe(self, pcm16: bytes, sample_rate: int) -> Transcript:
        if self.enabled and sample_rate == 16000:
            try:
                typ, p = self._ask(pcm16)
                if typ == b"T":
                    d = json.loads(p)
                    self.last_ms, self.used_remote, self.failures = d.get("ms"), True, 0
                    said = Transcript(d["text"], d["avg_logprob"], d["compression_ratio"], d["no_speech_prob"], language=d.get("language", ""))
                    if self.languages and not said.language and hasattr(self.fallback, "after"):  # a worker that knows only English: this computer hears what was no English
                        return self.fallback.after(said, pcm16, sample_rate)
                    return said
                raise RuntimeError(json.loads(p).get("error", "error"))
            except Exception as e:  # noqa: BLE001
                if self.conn.over:
                    return Transcript("")  # the call is over: nobody waits for it
                self._failed("STT", e)
        self.used_remote = False
        return self.fallback.transcribe(pcm16, sample_rate)


    def rolling(self):
        """What is asked while he still speaks (interim.py): over a line of its own, so that the last ear never waits for a guess."""
        return There(self.conn.addr, languages=self.languages) if self.enabled else None


class There:
    """The rolling ear at the GPU. Its errors go to interim.RollingEar, which takes the ear of this computer then. They do not count as errors of the last ear."""

    def __init__(self, addr: tuple[str, int], timeout: float = 2.0, languages: bool = False):
        self.conn = _Conn(addr[1], addr[0], timeout, {"partials": True, **({"languages": True} if languages else {})})
        self.ready = False
        self.line, self.sent = None, 0

    def open(self) -> None:
        self.line = None  # a new line to the worker knows nothing of the sound that was sent over the old one
        if not (self.conn.begin() or {}).get("partials"):
            from .interim import OldWorker
            raise OldWorker("the worker does not guess")
        self.ready = True

    def look(self, line: int, rev: int, sound: np.ndarray):
        if line != self.line:
            self.line, self.sent = line, 0
        new = (np.clip(sound[self.sent:], -1, 1) * 32767).astype("<i2").tobytes()
        number = struct.pack("<I", line & 0xFFFFFFFF)
        with self.conn.lock:
            if self.conn.sock is None:
                raise ConnectionError("the line to the worker is closed")
            try:
                if new:
                    self.conn.tell(b"U", number + new)
                self.sent = len(sound)
                self.conn.tell(b"I", number + struct.pack("<I", rev))
                while True:  # an answer to a question before this one is of no use
                    n, typ = struct.unpack("<Ic", self.conn._rx(5))
                    d = json.loads(self.conn._rx(n - 1)) if typ == b"i" else self.conn._rx(n - 1) and {}
                    if d.get("line") == line & 0xFFFFFFFF and d.get("rev") == rev:
                        break
            except (OSError, ConnectionError, struct.error):
                self.conn.close_locked()
                raise
        if "error" in d:
            raise RuntimeError(str(d["error"])[:200])
        return str(d["text"]), int(d["stable"]), [(str(w), float(p)) for w, p in d["words"]], int(d["to"])

    def close(self) -> None:
        self.conn.close()


class RemoteTTS(_Remote):
    sample_rate = 24000

    def __init__(self, port: int, fallback, log=print, max_failures: int = 2, timeout: float = 3.0, voice: str = ""):  # the card needs a tenth of a second, the slowest way there and back was 1.8 s; this computer makes the sentence in 1 to 4 s
        super().__init__(port, fallback, log, max_failures, timeout, {"voice": voice} if voice else None)
        self.voice = voice
        self.near = getattr(fallback, "far", None) or getattr(fallback, "voice", None)  # what this computer speaks with, in the worker's words
        self.as_said = getattr(fallback, "as_said", lambda text: text)
        if hasattr(fallback, "rest"):
            self.rest = fallback.rest  # the pause between two sentences

    def _laid_ready(self, text: str, pace: float = 1.0) -> np.ndarray | None:
        """voices.py made this sentence here already, with the same model and the same voice: the greeting and most cards. No way there and back, no work."""
        here = self.fallback
        if not self.voice or self.near != self.voice:
            return None
        if pace != 1.0 and hasattr(here, "laid_paced"):
            return here.laid_paced(text, pace)
        if hasattr(here, "laid"):
            return here.laid(text)
        if (pcm := getattr(here, "ready", {}).get(text)) is not None:
            return pcm
        small = getattr(here, "kept", {}).get(text)
        return None if small is None else small.astype(np.float32) / 32767

    def synthesize(self, text: str) -> np.ndarray:
        pieces = list(self.pieces(text))
        return pieces[0] if len(pieces) == 1 else np.concatenate(pieces or [np.zeros(0, np.float32)])

    takes_pace = True

    def pieces(self, text: str, pace: float = 1.0):
        """The sentence in pieces, each as soon as it is here: a long one takes half a second and more over the line, and the face can begin with the first second of it.
        `pace` (reactions.py): only a worker that says "paces" when the line begins gets it. An older one says the sentence at the usual pace."""
        if (pcm := self._laid_ready(text, pace)) is not None:
            self.used_remote = False
            yield pcm
            return
        done = []
        if self.enabled:
            try:
                if self.voice and (self.conn.begin() or {"voice": "af_heart"}).get("voice") != self.voice:  # an older worker has that one only
                    self.failures = self.max_failures  # it would speak with the voice of another avatar
                    raise RuntimeError("the worker does not have this voice")
                if pace != 1.0 and not (self.conn.first_said or {}).get("paces"):
                    pace = 1.0
                come = self.conn.sound(json.dumps({"text": self.as_said(text), **({"pace": pace} if pace != 1.0 else {})}).encode())
                sr, ms = next(come)
                if sr != 24000:
                    raise RuntimeError(f"unexpected sample rate {sr}")
                self.last_ms, self.used_remote, self.failures = round(ms, 1), True, 0
                for piece in come:
                    done.append(piece.astype(np.float32) / 32768.0)
                    yield done[-1]
                if self.voice and self.near == self.voice and hasattr(self.fallback, "keep"):
                    self.fallback.keep(text, np.concatenate(done or [np.zeros(0, np.float32)]), *(() if pace == 1.0 else (pace,)))  # a card: the next time it lies ready here
                return
            except Exception as e:  # noqa: BLE001
                if self.conn.over:
                    return
                self._failed("TTS", e)
        self.used_remote = False
        whole = self.fallback.synthesize(text) if pace == 1.0 or not hasattr(self.fallback, "synthesize_paced") else self.fallback.synthesize_paced(text, pace=pace)[0]
        rest = whole[sum(map(len, done)):]  # the same voice: from where the line broke
        if len(rest):
            yield rest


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
