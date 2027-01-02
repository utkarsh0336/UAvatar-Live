"""The words of aiohttp that the bridge to Modal uses (backend/modal_live/live_app.py), spoken with wsproto: the Python of the tests has no aiohttp, the one of Modal has.
Only for the made-up Modal beside it: it speaks with 127.0.0.1 and nobody else."""
from __future__ import annotations

import asyncio
import enum
from types import SimpleNamespace
from urllib.parse import urlsplit

from wsproto import ConnectionType, WSConnection
from wsproto.events import AcceptConnection, BytesMessage, CloseConnection, Ping, RejectConnection, Request, TextMessage
from wsproto.utilities import RemoteProtocolError


class ClientError(Exception):
    pass


class ClientConnectorError(ClientError):
    pass


class WSServerHandshakeError(ClientError):
    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


class WSMsgType(enum.Enum):
    TEXT, BINARY, CLOSED = 1, 2, 257


def ClientTimeout(**said):  # noqa: N802 - its name there
    return SimpleNamespace(**said)


class _Line:
    def __init__(self, reader, writer) -> None:
        self.reader, self.writer, self.ws, self.open = reader, writer, WSConnection(ConnectionType.CLIENT), True
        self.events: list = []

    async def _event(self):
        while not self.events:
            try:
                piece = await self.reader.read(1 << 16)
                self.ws.receive_data(piece or None)
                self.events = list(self.ws.events())
                if not piece:
                    self.events.append(CloseConnection(1006))
            except (OSError, RemoteProtocolError):
                self.events.append(CloseConnection(1006))
        return self.events.pop(0)

    def _send(self, event) -> None:
        try:
            self.writer.write(self.ws.send(event))
        except Exception as e:  # noqa: BLE001 - a closed line, whatever wsproto calls it
            raise ClientError(str(e)) from None

    async def receive(self):
        said, kind = b"", None
        while self.open:
            e = await self._event()
            if isinstance(e, Ping):
                self._send(e.response())
            elif isinstance(e, (TextMessage, BytesMessage)):
                kind = WSMsgType.TEXT if isinstance(e, TextMessage) else WSMsgType.BINARY
                said = said + e.data if said else e.data
                if e.message_finished:
                    return SimpleNamespace(type=kind, data=said)
            elif isinstance(e, CloseConnection):
                self.open = False
        return SimpleNamespace(type=WSMsgType.CLOSED, data=None)

    async def send_bytes(self, piece: bytes) -> None:
        self._send(BytesMessage(data=piece))
        await self.writer.drain()

    def __aiter__(self):
        return self

    async def __anext__(self):
        if (m := await self.receive()).type is WSMsgType.CLOSED:
            raise StopAsyncIteration
        return m

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        if self.open:
            self.open = False
            try:
                self._send(CloseConnection(1000))
                await self.writer.drain()
            except (ClientError, OSError):
                pass
        self.writer.close()


class _Asking:
    """What ws_connect gives back: one waits for it, or uses it with `async with`."""

    def __init__(self, work) -> None:
        self.work, self.line = work, None

    def __await__(self):
        return self.work.__await__()

    async def __aenter__(self):
        self.line = await self.work
        return self.line

    async def __aexit__(self, *_):
        await self.line.__aexit__()


class ClientSession:
    def __init__(self, headers=None, timeout=None) -> None:
        self.headers = headers or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    def ws_connect(self, url: str, **_):
        return _Asking(self._open(url))

    async def _open(self, url: str) -> _Line:
        at = urlsplit(url)
        if at.hostname != "127.0.0.1":
            raise ClientConnectorError("the made-up Modal is only on this computer")
        try:
            line = _Line(*await asyncio.open_connection(at.hostname, at.port))
        except OSError as e:
            raise ClientConnectorError(str(e)) from None
        line._send(Request(host=at.netloc, target=at.path, extra_headers=[(k.encode(), v.encode()) for k, v in self.headers.items()]))
        e = await line._event()
        if isinstance(e, AcceptConnection):
            return line
        line.writer.close()
        raise WSServerHandshakeError(e.status_code if isinstance(e, RejectConnection) else 503)
