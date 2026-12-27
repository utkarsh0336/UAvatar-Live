"""How the service is served: the address of a caller cannot be written by the caller himself."""
from __future__ import annotations

import socket
import threading
import time
import urllib.request
from contextlib import contextmanager

import uvicorn
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from school.settings import serving


def _who(request):
    return PlainTextResponse(request.client.host)


@contextmanager
def served(app, **options):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning", **options))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    until = time.monotonic() + 120  # the whole app builds the third practice school (module 17) at its first start: on a busy PC that takes longer than a few seconds
    while not server.started and thread.is_alive() and time.monotonic() < until:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(5)


def asked(base: str, forwarded: str) -> str:
    return urllib.request.urlopen(urllib.request.Request(base + "/", headers={"X-Forwarded-For": forwarded}), timeout=5).read().decode()


def test_a_caller_cannot_choose_his_address(monkeypatch):
    monkeypatch.delenv("SCHOOL_PROXY", raising=False)
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    with served(Starlette(routes=[Route("/", _who)]), **serving()) as base:
        assert asked(base, "203.0.113.9") == "127.0.0.1"


def test_behind_our_own_proxy_its_header_counts(monkeypatch):
    monkeypatch.setenv("SCHOOL_PROXY", "127.0.0.1")
    assert serving()["proxy_headers"] is True
    with served(Starlette(routes=[Route("/", _who)]), **serving()) as base:
        assert asked(base, "203.0.113.9") == "203.0.113.9"
