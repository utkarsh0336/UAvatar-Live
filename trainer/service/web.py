"""Who may ask, the calls, the answers when something is wrong, and the log."""
from __future__ import annotations

import errno
import functools
import hashlib
import inspect
import logging
import os
import socket
import threading
import time
from logging.handlers import RotatingFileHandler

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException

from ..contract import calls, schema
from ..settings import data, settings
from . import docs, lessons
from .avatars import Service
from .problems import Refused
from .store import GONE, NO_ROOM

HOST = "127.0.0.1"
MB = 1_000_000


def application(service: Service, port: int, log: logging.Handler) -> FastAPI:
    """Every call of the contract, with the function of the same name behind it."""
    app = calls.empty()
    for route in calls.app.routes:
        if isinstance(route, APIRoute):
            app.add_api_route(route.path, _bound(route.endpoint, getattr(service, route.name)), methods=route.methods, status_code=route.status_code,
                              response_class=route.response_class, responses=route.responses)
        elif isinstance(route, APIWebSocketRoute):
            app.add_api_websocket_route(route.path, _bound(route.endpoint, getattr(service, route.name)), name=route.name)
    app.add_api_route("/docs", lambda: HTMLResponse(docs.page(schema.openapi(app)), headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}),
                      include_in_schema=False)
    app.add_exception_handler(Refused, lambda _, e: _answer(e))
    app.add_exception_handler(RequestValidationError, _wrong)
    app.add_exception_handler(HTTPException, _failed)
    app.add_exception_handler(Exception, _failed)
    app.add_middleware(Door, log=log, most=(service.limits.photos * service.limits.photo_mb + 10) * MB,
                       origins={f"http://{host}:{p}" for host in (HOST, "localhost") for p in (settings().page, port)})
    mine = len(app.routes)
    lessons.add(app, service)  # what the school asks for: a lesson in his voice, and his place in a class
    for route in app.routes[mine:]:  # between the school and this service only: the contract with the pages, and /docs, do not have them
        route.include_in_schema = False
    return app


def _bound(form, work):
    """`form` is the function of the contract: name, parameters, text. `work` does it, in a thread of its own unless it waits by itself (async)."""
    if inspect.iscoroutinefunction(work):
        async def call(**given):
            return await work(**given)
    else:
        def call(**given):
            return work(**given)
    return functools.wraps(form)(call)


def _answer(no: Refused, **headers: str) -> JSONResponse:
    return JSONResponse(no.problem.model_dump(), no.status, headers)


def _wrong(_: Request, e: RequestValidationError) -> JSONResponse:
    """The first mistake in one sentence, with its place."""
    first = e.errors()[0]
    kind, *place = first["loc"]
    if kind == "path" and place == ["id"]:
        return _answer(Refused(404, GONE))
    return _answer(Refused(422, f"{', '.join(str(p) for p in place) or 'This'}: {first['msg']}."))


def _failed(_: Request, e: Exception) -> JSONResponse:
    # After a mistake in the code the web server ends the connection. Without this word a page could still send its next question into it.
    # Anywhere else it stays open: an answer in the middle of an upload would get lost with it.
    more = {} if isinstance(e, HTTPException) else {"Connection": "close"}
    if isinstance(cause := e.__cause__ or e, OSError) and cause.errno == errno.ENOSPC:
        return _answer(Refused(507, NO_ROOM), **more)
    if isinstance(e, HTTPException):
        return _answer(Refused(e.status_code, "There is no such call." if e.status_code in (404, 405) else "This cannot be read."))
    return _answer(Refused(500, "The service made a mistake. The window in which it runs shows more."), **more)


class Door:
    """Lets in only the website of this PC and the service's own page /docs: no other website in my browser, and nobody from outside.

    One line in the log for each call: what, how long, how much. No names, no photos and no texts: an avatar stands there as six signs that say nothing.
    """

    def __init__(self, app, log: logging.Handler, most: float, origins: set[str]) -> None:
        self.app, self.log, self.most, self.origins = app, log, most, origins

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        began, headers, told = time.perf_counter(), Headers(scope=scope), {"status": 0, "out": 0}

        async def sending(message) -> None:
            if message["type"] == "http.response.start":
                told["status"] = message["status"]
                for name, value in (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin")):
                    MutableHeaders(scope=message).setdefault(name, value)
            told["out"] += len(message.get("body") or b"")
            await send(message)

        try:
            if not (no := self._no(scope, headers)):
                try:
                    await self.app(scope, receive, sending)
                except Exception as wrong:
                    gone = told["status"] and isinstance(wrong, OSError)  # a file that I deleted while it was on its way: the answer breaks off
                    told["status"] = 0 if gone else told["status"] or 500
                    if not gone:
                        raise
            elif scope["type"] == "http":
                await _answer(no)(scope, receive, sending)
            else:
                told["status"] = no.status
                await send({"type": "websocket.close", "code": 1008, "reason": no.problem.say})
        finally:
            who = scope.get("path_params", {}).get("id")
            line = " | ".join([time.strftime("%Y-%m-%d %H:%M:%S"), f"{scope.get('method', 'LIVE')} {getattr(scope.get('route'), 'path', 'a call that does not exist')}",
                               hashlib.sha256(who.encode()).hexdigest()[:6] if who else "-", str(told["status"] or "broken off"), f"{1000 * (time.perf_counter() - began):.0f} ms",
                               f"in {int(headers.get('content-length') or 0) / MB:.1f} MB, out {told['out'] / MB:.1f} MB"])
            self.log.handle(logging.makeLogRecord({"msg": line}))

    def _no(self, scope, headers: Headers) -> Refused | None:
        host, origin, site = headers.get("host", "").rsplit(":", 1)[0], headers.get("origin"), headers.get("sec-fetch-site", "none")
        # A picture in a foreign page is asked for without an origin, but the browser says where it stands.
        if host not in (HOST, "localhost") or (origin not in self.origins if origin else site not in ("none", "same-origin")):
            return Refused(403, "This page may not use the service.")
        if int(headers.get("content-length") or 0) > self.most and scope["path"] != "/avatars/import":
            return Refused(413, "That is too much at once. Please send fewer photos.")
        return None


class Running:
    """One service with its port. First the port, then the folders: two services never work on the same ones."""

    def __init__(self, port: int) -> None:
        self.socket = socket.socket()
        # On Windows the usual option would let two services use the same port.
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if os.name == "nt" else socket.SO_REUSEADDR, 1)
        try:
            self.socket.bind((HOST, port))
            self.socket.listen(512)  # who asks while the service is still starting waits
        except OSError:
            self.socket.close()
            raise
        self.port = self.socket.getsockname()[1]
        self.service = Service()
        (data() / "logs").mkdir(exist_ok=True)
        self.log = RotatingFileHandler(data() / "logs/service.log", maxBytes=MB, backupCount=3, encoding="utf-8", delay=True)
        config = uvicorn.Config(application(self.service, self.port, self.log), log_config=None, access_log=False, backlog=512, timeout_graceful_shutdown=5)
        self.server = uvicorn.Server(config)
        self.service.ending = lambda: self.server.should_exit

    def run(self) -> None:
        """Works until it is told to end."""
        try:
            self.server.run(sockets=[self.socket])
        finally:
            self.log.close()
            try:
                self.service.school.close()
            finally:
                self.service.close()

    def end(self) -> None:
        self.server.should_exit = True

    def __enter__(self) -> "Running":
        """In a thread of its own, for the tests."""
        self.thread = threading.Thread(target=self.run)
        self.thread.start()
        while not self.server.started and self.thread.is_alive():
            time.sleep(0.005)
        return self

    def __exit__(self, *_) -> None:
        self.end()
        self.thread.join()
