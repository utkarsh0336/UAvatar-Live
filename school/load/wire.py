"""The lines of the invented people: HTTP/1.1 and WebSocket on plain sockets of asyncio, as little work as possible. The program that loads the service runs on the same PC,
so every millisecond that it needs for itself is missing there."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import struct
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass

from .numbers import Book

PATIENCE = 30.0  # seconds until a call counts as not answered; a page gives up long before


LESSON = re.compile(r"/classroom/(?:sessions|live)/([0-9a-f-]{36})")


@dataclass(frozen=True)
class Place:
    """Where the service listens. With several copies of it: what belongs to one lesson goes always to the same copy, everything else to any of them, as the Caddyfile does it."""

    host: str
    ports: tuple[int, ...]
    tls: bool = False
    name: str = ""  # the name that a server wants to be called by
    before: str = ""  # what stands before every call when a server in front is asked: /school-api

    def port(self, path: str, any_: int = 0) -> int:
        found = LESSON.search(path)
        return self.ports[(zlib.crc32(found[1].encode()) if found else any_) % len(self.ports)]

    async def open(self, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return await asyncio.open_connection(self.host, port, ssl=self.tls or None)


class Browser:
    """All lines of one browser, with the same cookies: for each copy of the service as many as a browser opens to one address, six. The seventh call at once waits."""

    MOST = 6

    def __init__(self, place: Place, book: Book, nr: int) -> None:
        self.place, self.book, self.nr, self.cookies, self.lines = place, book, nr, {}, {}
        self.until = 0.0  # no line before this moment (cuts.py)

    @property
    def off(self) -> bool:
        return time.monotonic() < self.until

    def cut(self, seconds: float) -> None:
        """This device loses its line for so long: what is on its way breaks without a word, and nothing opens."""
        self.until = max(self.until, time.monotonic() + seconds)
        for line in (one for lines in self.lines.values() for one in lines):
            line.break_()

    async def call(self, what: str, method: str, path: str, body: object = None, fine: tuple[int, ...] = (), lost: object = None) -> object | None:
        self.nr += 1
        if self.off:
            await asyncio.sleep(0.05)
            self.book.note(what, 0, "cut")
            return lost
        port = self.place.port(path, self.nr)
        lines = self.lines.setdefault(port, [])
        line = next((one for one in lines if not one.one.locked()), None)
        if line is None and len(lines) < self.MOST:
            lines.append(line := Line(self.place, port, self.book, self.cookies))
            line.away = lambda: self.off
        return await (line or lines[self.nr % self.MOST]).call(what, method, path, body, fine, lost)

    def close(self) -> None:
        for line in (one for lines in self.lines.values() for one in lines):
            line.close()


class Line:
    """A connection that stays open, one call after the other."""

    def __init__(self, place: Place, port: int, book: Book, cookies: dict[str, str]) -> None:
        self.place, self.port, self.book, self.cookies = place, port, book, cookies
        self.host = place.name or f"{place.host}:{port}"
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.one = asyncio.Lock()
        self.cut, self.away = False, lambda: False

    def break_(self) -> None:
        if self.writer:
            self.cut = True
            self.writer.transport.abort()

    async def call(self, what: str, method: str, path: str, body: object = None, fine: tuple[int, ...] = (), lost: object = None) -> object | None:
        """`what`: the name in the table. None: a refusal; `fine`: refusals that belong to a lesson, such as "the question is over". `lost`: what comes back when no answer came."""
        async with self.one:  # the time in this queue is the browser's, not the service's
            began = time.perf_counter()
            try:
                status, content = await asyncio.wait_for(self._ask(method, path, body), PATIENCE)
            except (OSError, EOFError, TimeoutError, ValueError) as e:
                self.book.note(what, time.perf_counter() - began, "cut" if self.cut else type(e).__name__)
                self.close()
                return lost
            self.book.note(what, time.perf_counter() - began, "" if status < 400 or status in fine else str(status), len(content))
        if status >= 400:
            return None
        try:
            return json.loads(content) if content else {}
        except ValueError:
            return content

    async def _ask(self, method: str, path: str, body: object) -> tuple[int, bytes]:
        fresh = self.writer is None or self.writer.is_closing()
        if fresh:
            self.cut = self.away()
            if self.cut:
                raise ConnectionResetError("this device has no line")
            self.reader, self.writer = await self.place.open(self.port)
        content = b"" if body is None else json.dumps(body).encode()
        head = [f"{method} {self.place.before}{path} HTTP/1.1", f"Host: {self.host}", "Accept: application/json"]
        if self.cookies:
            head.append("Cookie: " + "; ".join(f"{k}={v}" for k, v in self.cookies.items()))
        if body is not None:
            head += ["Content-Type: application/json", f"Content-Length: {len(content)}"]
        self.writer.write("\r\n".join([*head, "", ""]).encode() + content)
        try:
            await self.writer.drain()
            return await self._answer()
        except (OSError, EOFError):
            if fresh or self.cut:
                raise
            self.close()  # the service closes a line that was quiet for a while: a browser opens a new one and nobody sees it
            return await self._ask(method, path, body)

    async def _answer(self) -> tuple[int, bytes]:
        head = (await self.reader.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
        status, length, pieces, ends = int(head[0].split()[1]), 0, False, False
        for line in head[1:]:
            name, _, value = line.partition(":")
            name, value = name.lower(), value.strip()
            if name == "content-length":
                length = int(value)
            elif name == "transfer-encoding":
                pieces = value.lower() == "chunked"
            elif name == "connection":
                ends = value.lower() == "close"
            elif name == "set-cookie":
                key, _, rest = value.partition("=")
                for port in self.place.ports:  # on a PC the name of the cookie ends with the port of the copy that gave it; every copy takes it
                    self.cookies[key.removesuffix(str(self.port)) + str(port) if key.endswith(str(self.port)) else key] = rest.split(";")[0]
        content = b""
        if pieces:
            while size := int((await self.reader.readline()).split(b";")[0], 16):
                content += await self.reader.readexactly(size)
                await self.reader.readline()
            await self.reader.readline()
        elif length:
            content = await self.reader.readexactly(length)
        if ends:
            self.close()
        return status, content

    def close(self) -> None:
        if self.writer:
            self.writer.close()
        self.writer = None


class Screen:
    """One WebSocket of a screen: `on(message, when)` gets every message with the moment at which it was there. `face`: how it wants his live face; its pictures are only counted."""

    def __init__(self, on: Callable[[dict, float], None], face: str = "none") -> None:
        self.on, self.face, self.writer, self.ended = on, face, None, False

    async def run(self, place: Place, path: str, book: Book) -> None:
        """Until the line ends. Whoever wants it again asks for a new ticket."""
        began = time.perf_counter()
        try:
            port = place.port(path)
            reader, self.writer = await asyncio.wait_for(place.open(port), PATIENCE)
            self.writer.write((f"GET {place.before}{path} HTTP/1.1\r\nHost: {place.name or f'{place.host}:{port}'}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                               f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n\r\n").encode())
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), PATIENCE)
        except (OSError, EOFError, TimeoutError) as e:
            return book.note("live line opens", time.perf_counter() - began, type(e).__name__)
        status = head.split()[1].decode()
        book.note("live line opens", time.perf_counter() - began, "" if status == "101" else status)
        if status != "101":
            return self.close()
        self.say({"face": self.face})
        text = b""
        try:
            while True:
                first, second = await reader.readexactly(2)
                length = second & 127
                if length == 126:
                    length = struct.unpack(">H", await reader.readexactly(2))[0]
                elif length == 127:
                    length = struct.unpack(">Q", await reader.readexactly(8))[0]
                piece, kind = await reader.readexactly(length), first & 15
                if kind == 8:
                    break
                if kind == 9:
                    self._frame(10, piece)
                elif kind in (0, 1):
                    text += piece
                    if first & 128:
                        self.on(json.loads(text), time.perf_counter())
                        text = b""
                elif kind == 2:
                    self.on({"n": 0, "kind": "picture", "bytes": len(piece)}, time.perf_counter())
        except (OSError, EOFError):
            pass
        if not self.ended:
            book.note("live line broke", 0, "broke")
        self.close()

    def say(self, words: dict) -> None:
        self._frame(1, json.dumps(words).encode())

    def _frame(self, kind: int, content: bytes) -> None:
        mask = os.urandom(4)
        size = bytes([128 | len(content)]) if len(content) < 126 else bytes([254]) + struct.pack(">H", len(content))
        self.writer.write(bytes([128 | kind]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(content)))

    def cut(self) -> None:
        """The line breaks without a word, as in a lift."""
        if self.writer:
            self.writer.transport.abort()

    def close(self) -> None:
        self.ended = True
        if self.writer:
            self.writer.close()
