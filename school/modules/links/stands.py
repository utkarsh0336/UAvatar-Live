"""Practice programs: small stand-ins for the programs of others, written here, with invented people. They are the other side in the tests and on a PC in practice mode, so that
everything can be tried before a school gives us its address, its account and its key. They say themselves everywhere that they are practice, and a server does not have them.

A stand-in is a class with one method: answer(method, path, query, headers, body) -> Said. It is used in two ways:
    with serve(stand) as address: ...       a small server of its own on a free port of this computer, for the tests
    /links/practice/<name>/...              inside our own service, for the pages (the router below)
"""
from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Protocol
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from school.problems import Refused
from school.settings import practice


@dataclass
class Said:
    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)


def as_json(body: object, status: int = 200, **headers: str) -> Said:
    return Said(status, json.dumps(body, ensure_ascii=False).encode(), {"Content-Type": "application/json"} | {k.replace("_", "-"): v for k, v in headers.items()})


class Stand(Protocol):
    def answer(self, method: str, path: str, query: dict[str, str], headers: dict[str, str], body: bytes) -> Said: ...


def form(body: bytes) -> dict[str, str]:
    return dict(parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True))


@contextmanager
def serve(stand: Stand) -> Iterator[str]:
    """The stand-in on a free port of this computer: its address. Only for tests."""
    class Asked(BaseHTTPRequestHandler):
        def _any(self) -> None:
            parts = urlsplit(self.path)
            body = self.rfile.read(int(self.headers.get("content-length") or 0))
            said = stand.answer(self.command, parts.path, dict(parse_qsl(parts.query, keep_blank_values=True)), {k.lower(): v for k, v in self.headers.items()}, body)
            self.send_response(said.status)
            for k, v in ({"Content-Length": str(len(said.body))} | said.headers).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(said.body)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _any

        def log_message(self, *_) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Asked)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


# ---- inside our own service, in practice mode only. Each stand-in puts itself here: PLACES["roster"] = function(rest of the path) -> (the stand-in, the path inside it)

PLACES: dict[str, Callable[[str], tuple[Stand, str] | None]] = {}
router = APIRouter()


@router.get("/practice/{name}/{path:path}", openapi_extra={"x-open": True})
@router.post("/practice/{name}/{path:path}", openapi_extra={"x-open": True})
@router.put("/practice/{name}/{path:path}", openapi_extra={"x-open": True})
@router.patch("/practice/{name}/{path:path}", openapi_extra={"x-open": True})
async def practice_program(name: str, path: str, request: Request) -> Response:
    """Open, because it plays a program that is not ours; on a server it is not there. It knows invented people only, and asks for its own key."""
    found = PLACES[name](path) if practice() and name in PLACES else None
    if found is None:
        raise Refused(404, "There is no such call.", code="no_call")
    stand, rest = found
    body = await request.body()
    said = await run_in_threadpool(stand.answer, request.method, "/" + rest, dict(request.query_params), dict(request.headers), body)
    return Response(said.body, said.status, {k: v for k, v in said.headers.items() if k.lower() != "content-length"})
