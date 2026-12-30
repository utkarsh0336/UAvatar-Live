"""Minimal RFC 6455 WebSocket support on top of http.server (standard library only)."""
from __future__ import annotations

import base64
import hashlib
import socket
import struct
import sys
import threading
import time

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONT, OP_TEXT, OP_BIN, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA
MAX_MESSAGE = 8 * 1024 * 1024
MAX_TEXT = 64 * 1024  # a text message from a browser; sound comes as binary frames
SEND_S = 10         # the other side does not take one message in this time: the line is dead
CLOSE_ANSWER_S = 3  # so long the other side may take to answer the close


class ConnectionClosed(Exception):
    pass


def accept_key(client_key: str) -> str:
    return base64.b64encode(hashlib.sha1((client_key + GUID).encode()).digest()).decode()


class WebSocket:
    def __init__(self, sock: socket.socket, rfile, mask_outgoing: bool = False):
        self.sock = sock
        self.rfile = rfile
        self.mask_outgoing = mask_outgoing  # True only for clients
        self.send_lock = threading.Lock()
        self.closed = False
        self.lane = None  # live_avatar.Lane while a live video call sends in small portions
        if not mask_outgoing:
            try:  # only for sending: a side that listens in silence is no fault
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO,
                                struct.pack("@I", SEND_S * 1000) if sys.platform == "win32" else struct.pack("@ll", 1, 0))
            except (OSError, AttributeError):  # a stand-in of the tests
                pass

    def cut(self) -> None:
        """Ends the line without a word. A read that waits ends too (not on Windows: there it ends when the other side goes)."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.rfile.read(n - len(buf))
            if not chunk:
                raise ConnectionClosed()
            buf += chunk
        return buf

    def recv(self) -> tuple[int, bytes]:
        """Return (opcode, payload) for the next complete text/binary message."""
        message, message_op = b"", None
        while True:
            b1, b2 = self._read_exact(2)
            fin, op = b1 & 0x80, b1 & 0x0F
            masked, length = b2 & 0x80, b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read_exact(8))[0]
            text = (message_op if op == OP_CONT else op) == OP_TEXT and not self.mask_outgoing
            if length + len(message) > (MAX_TEXT if text else MAX_MESSAGE):  # also a message in many small pieces
                self.close(1009)
                raise ConnectionClosed()
            if op == OP_CONT and message_op is None:  # a piece of no message
                self.close(1002)
                raise ConnectionClosed()
            mask = self._read_exact(4) if masked else None
            payload = self._read_exact(length)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload)) if length < 64 else _unmask(payload, mask)
            if op == OP_PING:
                self._send_frame(OP_PONG, payload)
                continue
            if op == OP_PONG:
                if self.lane:
                    self.lane.answered(payload)
                continue
            if op == OP_CLOSE:
                if not self.closed:
                    try:
                        self._send_frame(OP_CLOSE, payload[:2])
                    except OSError:
                        pass
                self.closed = True
                raise ConnectionClosed()
            if op in (OP_TEXT, OP_BIN):
                message_op, message = op, payload
            elif op == OP_CONT:
                message += payload
            if fin and message_op is not None:
                if self.lane and message_op == OP_TEXT and self.lane.told(message):
                    message, message_op = b"", None  # it was about the line, not about the call
                    continue
                return message_op, message

    def _send_all(self, data: bytes) -> None:
        if self.mask_outgoing:
            return self.sock.sendall(data)
        rest, end = memoryview(data), time.monotonic() + SEND_S
        while rest:
            try:
                rest = rest[self.sock.send(rest):]
            except BlockingIOError:  # nothing went out for a second
                pass
            if rest and time.monotonic() > end:
                raise TimeoutError("the other side takes nothing")

    def _send_frame(self, op: int, payload: bytes) -> None:
        header = bytearray([0x80 | op])
        mask_bit = 0x80 if self.mask_outgoing else 0
        n = len(payload)
        if n < 126:
            header.append(mask_bit | n)
        elif n < 65536:
            header.append(mask_bit | 126)
            header += struct.pack(">H", n)
        else:
            header.append(mask_bit | 127)
            header += struct.pack(">Q", n)
        if self.mask_outgoing:
            import os

            mask = os.urandom(4)
            header += mask
            payload = _unmask(payload, mask)
        with self.send_lock:
            try:
                self._send_all(bytes(header) + payload)
            except OSError:  # perhaps half of the frame is out: nothing can follow it
                self.closed = True
                self.cut()
                raise

    def send_text(self, text: str) -> None:
        if not self.closed and not (self.lane and self.lane.keeps(text)):
            self._send_frame(OP_TEXT, text.encode("utf-8"))

    def send_bytes(self, data: bytes) -> None:
        if not self.closed and not (self.lane and self.lane.sound(data)):
            self._send_frame(OP_BIN, data)

    def ping(self, payload: bytes) -> None:
        """Every browser answers with the same bytes, once all that was sent before has arrived."""
        if not self.closed:
            self._send_frame(OP_PING, payload)

    def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self._send_frame(OP_CLOSE, struct.pack(">H", code) + reason.encode("utf-8")[:120])
        except OSError:
            return
        if not self.mask_outgoing:
            timer = threading.Timer(CLOSE_ANSWER_S, self.cut)
            timer.daemon = True
            timer.start()


def _unmask(payload: bytes, mask: bytes) -> bytes:
    import numpy as np

    arr = np.frombuffer(payload, dtype=np.uint8)
    m = np.frombuffer((mask * (len(payload) // 4 + 1))[: len(payload)], dtype=np.uint8)
    return (arr ^ m).tobytes()


def client_connect(host: str, port: int, path: str = "/ws", timeout: float = 10.0) -> WebSocket:
    """Tiny WebSocket client for local tests."""
    import os

    sock = socket.create_connection((host, port), timeout=timeout)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
    sock.sendall(req.encode())
    rfile = sock.makefile("rb")
    status = rfile.readline()
    if b" 101 " not in status:
        raise ConnectionError(f"handshake failed: {status!r}")
    while rfile.readline() not in (b"\r\n", b""):
        pass
    sock.settimeout(None)
    return WebSocket(sock, rfile, mask_outgoing=True)
