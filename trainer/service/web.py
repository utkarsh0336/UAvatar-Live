"""The calls of the contract as a small web server, only for this device: 127.0.0.1:8788."""
from __future__ import annotations

import json
import os
import re
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from ..settings import settings
from . import first_contract as contract
from .trainer import Problem, Trainer

HOST = "127.0.0.1"
MOST_BYTES = 200_000_000
TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".mp4": "video/mp4", ".json": "application/json"}


def read_form(body: bytes, kind: str) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    """The fields and the files of a form that a browser sends (multipart/form-data)."""
    border = re.search(r'boundary="?([^";]+)', kind)
    if not border:
        raise Problem(400, "This form cannot be read.")
    fields, files = {}, {}
    for part in body.split(b"--" + border[1].encode())[1:-1]:
        head, _, data = part[2:-2].partition(b"\r\n\r\n")  # every part begins and ends with a line break
        name, file = re.search(rb'\bname="([^"]*)"', head), re.search(rb'filename="([^"]*)"', head)
        if name and file:
            files[name[1].decode()] = (file[1].decode("utf-8", "replace"), data)
        elif name:
            fields[name[1].decode()] = data.decode("utf-8", "replace")
    return fields, files


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    trainer: Trainer

    # --- the calls ---
    def avatars(self):
        self.answer(200, "avatars", [self.trainer.short(id) for id in self.trainer.store.ids()])

    def create(self):
        self.answer(201, "avatar", self.trainer.create(*self.about()))

    def avatar(self, id):
        self.answer(200, "avatar", self.trainer.view(id))

    def change(self, id):
        self.answer(200, "avatar", self.trainer.change(id, *self.about()))

    def delete(self, id):
        self.trainer.delete(id)
        self.head(204, {"Content-Length": "0"})

    def photos(self, id):
        fields, files = self.body()
        if not files:
            contract.check("photos", fields)
        self.answer(200, "avatar", self.trainer.photos(id, {k: data for k, (_, data) in files.items()}, fields.get("leave_out", [])))

    def check(self, id):
        self.answer(200, "avatar", self.trainer.check(id, **self.asked("start_check")))

    def approve(self, id):
        self.answer(200, "avatar", self.trainer.approve(id, **self.asked("approve")))

    def train(self, id):
        self.answer(200, "avatar", self.trainer.train(id, **self.asked("train")))

    def again(self, id):
        self.answer(200, "avatar", self.trainer.again(id, **self.asked("again")))

    def stop(self, id):
        self.answer(200, "avatar", self.trainer.stop(id))

    def places(self):
        self.answer(200, "places", self.trainer.places(parse_qs(urlsplit(self.path).query).get("avatar", [""])[0]))

    def live(self, id):
        self.trainer.view(id)
        raise Problem(501, "The live lesson comes with prompt 7.")

    def events(self, id):
        """Sends the avatar now and after every change, five times a second at most. The page closes the connection when it has seen enough."""
        store = self.trainer.store
        view, seen = self.trainer.view(id), store.wait(id, -1, 0)
        self.close_connection = True
        self.head(200, {"Content-Type": "text/event-stream", "Connection": "close"})
        while True:
            self.wfile.write(f"event: avatar\ndata: {json.dumps(view)}\n\n".encode())
            self.wfile.flush()
            self.server.closing.wait(0.2)
            while (now := store.wait(id, seen, 10)) == seen:
                if self.server.closing.is_set():
                    return
                self.wfile.write(b": still here\n\n")  # finds out whether the page is still there
                self.wfile.flush()
            seen = now
            try:
                view = self.trainer.view(id)
            except Problem:
                self.wfile.write(b"event: gone\ndata: {}\n\n")
                return

    def file(self, id, name):
        path = self.trainer.file(id, name)
        if path.suffix not in TYPES:
            raise Problem(404, "There is no such file.")
        size = path.stat().st_size
        start, end = 0, size - 1
        head = {"Content-Type": TYPES[path.suffix], "Accept-Ranges": "bytes", "Cache-Control": "private, max-age=86400"}  # a new result has a new name
        part = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if part and any(part.groups()):  # sound and video: a browser asks for pieces
            start, end = (int(part[1]), min(int(part[2] or end), end)) if part[1] else (max(0, size - int(part[2])), end)
            if start > end:
                return self.head(416, {"Content-Range": f"bytes */{size}", "Content-Length": "0"})
            head["Content-Range"] = f"bytes {start}-{end}/{size}"
        self.head(206 if "Content-Range" in head else 200, head | {"Content-Length": str(end - start + 1)})
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left and (piece := f.read(min(1 << 18, left))):
                self.wfile.write(piece)
                left -= len(piece)

    ONE = r"/avatars/([a-z0-9-]+)"
    CALLS = [("GET", "/avatars", avatars), ("POST", "/avatars", create), ("GET", ONE, avatar), ("PATCH", ONE, change), ("DELETE", ONE, delete),
             ("POST", ONE + "/photos", photos), ("POST", ONE + "/check", check), ("POST", ONE + "/approve", approve), ("POST", ONE + "/train", train),
             ("POST", ONE + "/again", again), ("POST", ONE + "/stop", stop), ("GET", ONE + "/events", events), ("GET", ONE + "/files/(.+)", file),
             ("GET", "/places", places), ("GET", ONE + "/live", live)]

    # --- in and out ---
    def do(self):
        self.sent, self.raw = False, b""
        try:
            self.guard()
            length = int(self.headers.get("Content-Length") or 0)
            if length > MOST_BYTES:
                self.close_connection = True
                raise Problem(413, "That is too much at once. Please send fewer photos.")
            self.raw = self.rfile.read(length)
            path = unquote(urlsplit(self.path).path)
            for verb, pattern, act in self.CALLS:
                if verb == self.command and (match := re.fullmatch(pattern, path)):
                    return act(self, *match.groups())
            raise Problem(404, "There is no such call.")
        except Problem as p:
            self.answer(p.status, "error", {"error": str(p)})
        except contract.Wrong as e:
            self.answer(400, "error", {"error": str(e)})
        except (ConnectionError, TimeoutError):  # the page was closed
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.close_connection = True
            if not self.sent:
                self.answer(500, "error", {"error": "The service made a mistake. The window in which it runs shows more."})

    do_GET = do_POST = do_PATCH = do_DELETE = do

    def guard(self):
        """Only the website on this device may ask: no other website in my browser, and nobody from outside (as in backend/uav_backend/server.py)."""
        origin, host = self.headers.get("Origin", ""), (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if origin and origin not in self.server.origins or host not in ("127.0.0.1", "localhost") or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.close_connection = True
            raise Problem(403, "This page may not use the service.")

    def body(self) -> tuple[dict, dict[str, tuple[str, bytes]]]:
        kind = self.headers.get("Content-Type", "")
        if kind.startswith("multipart/form-data"):
            return read_form(self.raw, kind)
        try:
            fields = json.loads(self.raw or b"{}")
        except ValueError:
            fields = None
        if not isinstance(fields, dict):
            raise Problem(400, "This is neither a form nor JSON.")
        return fields, {}

    def asked(self, what: str) -> dict:
        """The JSON of a call, checked against the contract."""
        fields = self.body()[0]
        contract.check(what, fields)
        return fields

    def about(self) -> tuple[dict, tuple[str, bytes] | None]:
        """Name, person, look and words for the voice, and perhaps the signed form."""
        fields, files = self.body()
        contract.check("about", fields)
        return fields, files.get("consent")

    def head(self, status: int, headers: dict[str, str]) -> None:
        self.sent = True
        self.send_response(status)
        for k, v in {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin", **headers}.items():
            self.send_header(k, v)
        self.end_headers()

    def answer(self, status: int, what: str, value) -> None:
        body = json.dumps(value).encode()
        try:
            self.head(status, {"Content-Type": "application/json", "Content-Length": str(len(body))})
            self.wfile.write(body)
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def log_message(self, *args) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 512  # a page with 80 clips asks for all of them at once; Python's own number is 5, and the rest would be refused
    allow_reuse_address = os.name != "nt"  # on Windows this would let two services use the same port

    def __init__(self, port: int) -> None:
        self.origins = {f"http://{host}:{settings().page}" for host in (HOST, "localhost")}  # the website on this device
        self.closing = threading.Event()
        super().__init__((HOST, port), type("Bound", (Handler,), {}))  # first the port: two services never work on the same folders
        self.trainer = self.RequestHandlerClass.trainer = Trainer()

    def close(self) -> None:
        self.closing.set()
        self.shutdown()
        self.server_close()
        self.trainer.close()

    def handle_error(self, request, client_address) -> None:
        pass  # a page that was closed in the middle of an answer
