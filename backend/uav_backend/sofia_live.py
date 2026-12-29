"""Optional POST /api/sofia/ask. No saved turns and no prompt logging."""
import hashlib
import hmac
import json
import queue
import secrets
import select
import threading
import time
from collections import deque

from .sofia_answers import Answers, Cancelled, Request, Speaker
from .sofia_policy import FACTS

_ready = threading.Lock()
WRITE_S = 10  # so long a visitor may take to read one sentence of the answer


class Service:
    def __init__(self, settings=None):
        self.answers = Answers.of(settings) if settings else Answers()
        self.speaker = None
        self.worker = threading.Lock()
        self.lock = threading.Lock()
        self.times = {}  # by a keyed hash: no address in clear
        self.key, self.swept = secrets.token_bytes(32), 0.0

    def admit(self, client, now):
        with self.lock:
            client = hmac.new(self.key, client.encode("utf-8", "replace"), hashlib.sha256).digest()
            if now - self.swept >= 60 or len(self.times) >= 4096:
                self.swept = now
                self.times = {key: q for key, q in self.times.items() if q[-1] > now - 60}
                if len(self.times) >= 4096 and client not in self.times:
                    return False
            q = self.times.setdefault(client, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= 6:
                return False
            q.append(now)
            return True

    def warm(self, settings):
        with self.worker:
            self.speaker = Speaker(settings.sofia_voice_dir)
            request = Request(settings.sofia_ollama)
            self.answers.reference = request.embed(list(FACTS.values()))
            next(request.generate("Say hello.", []), None)
            # Warm the voice without depending on a particular phonetic alignment.
            self.speaker.voice.render("Hello, how can I help you?")

    def send(self, handler, app, question, history):
        done = threading.Event()
        cancelled = threading.Event()
        req = Request(app.settings.sofia_ollama, cancelled.is_set)

        def watch():
            while not done.wait(.06):
                try:
                    if not app.active and not select.select([handler.connection], [], [], 0)[0]:
                        continue
                except (ValueError, OSError):
                    pass
                cancelled.set()
                req.cancel()
                return

        # The answer is written beside the work: whoever does not read it keeps only his own line waiting, never the worker.
        lines = queue.SimpleQueue()

        def write(item):
            req.check()
            lines.put((json.dumps(item, allow_nan=False, default=float, separators=(",", ":")) + "\n").encode())

        def deliver():
            try:
                while (line := lines.get()) is not None:
                    handler.wfile.write(line)
                    handler.wfile.flush()
            except (OSError, ValueError):  # gone, or takes nothing
                cancelled.set()
                req.cancel()

        handler.connection.settimeout(WRITE_S)
        handler.send_response(200)
        handler.send_header("Content-Type", "application/x-ndjson")
        handler.send_header("X-Accel-Buffering", "no")
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("Connection", "close")
        handler.end_headers()
        thread = threading.Thread(target=watch, daemon=True)
        thread.start()
        writer = threading.Thread(target=deliver, daemon=True, name="sofia-answer")
        writer.start()
        acquired = False
        try:
            until = time.monotonic() + 8
            while not acquired:
                req.check()
                remaining = until - time.monotonic()
                if remaining <= 0:
                    return write({"id": "busy_live"})
                acquired = self.worker.acquire(timeout=min(.1, remaining))
            if app.active:
                return write({"id": "busy_live"})
            for sentence in self.answers.stream(req, question, history):
                req.check()
                if sentence in FACTS or sentence.endswith("_live"):
                    write({"id": sentence})
                else:
                    if not self.speaker:
                        self.speaker = Speaker(app.settings.sofia_voice_dir)
                    write(self.speaker.render(req, sentence, company=bool(self.answers.packs)))
        except (Cancelled, ConnectionError):
            pass
        except Exception:
            # No exception text: third-party messages can contain visitor input.
            try:
                write({"id": "busy_live"})
            except (OSError, Cancelled):
                pass
        finally:
            if acquired:
                self.worker.release()
            lines.put(None)
            writer.join()
            done.set()
            req.cancel()


def validate(body):
    if not isinstance(body, dict):
        raise ValueError
    question, history = body.get("question"), body.get("history", [])
    if not isinstance(question, str) or not question.strip() or len(question) > 300:
        raise ValueError
    if not isinstance(history, list) or len(history) > 8:
        raise ValueError
    for pair in history:
        if not isinstance(pair, list) or len(pair) != 2 or not all(
                isinstance(s, str) and len(s) <= 400 for s in pair):
            raise ValueError
    return question.strip(), history


def handle(handler, app, origins):
    handler.close_connection = True

    def reject(code):
        return handler._json(code, {"live": False})

    if not app.settings.sofia_live:
        return reject(200) if handler.headers.get("X-Sofia-Probe") == "1" else reject(404)
    h = handler.headers
    if h.get("Origin") not in origins or h.get("Sec-Fetch-Site", "same-origin") != "same-origin":
        return reject(403)
    if h.get_content_type() != "application/json" or h.get("Transfer-Encoding"):
        return reject(415)
    try:
        length = int(h.get("Content-Length", "0"))
        if not 1 <= length <= 16384:
            return reject(413)
        body = json.loads(handler.rfile.read(length))
        if body == {"probe": True}:
            return handler._json(200, {"live": True, **({"cards": True} if app.settings.knowledge else {})})
        question, history = validate(body)
    except (ValueError, RecursionError):
        return reject(400)
    with _ready:
        if not hasattr(app, "sofia_service"):
            app.sofia_service = Service(app.settings)
    service = app.sofia_service
    if app.active:
        return reject(503)
    if not service.admit(handler._client(), time.monotonic()):
        return reject(429)
    service.send(handler, app, question, history)


def main():
    """Local preview with no trainer, no Nancy models and no external services."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace
    from .config import load_settings
    from pathlib import Path
    settings = load_settings(Path(__file__).with_suffix(".local.env"))
    if not settings.sofia_live:
        raise SystemExit("Set SOFIA_LIVE=1 to enable local answers.")
    app = SimpleNamespace(settings=settings, active=0, sofia_service=Service(settings))
    origins = {"http://127.0.0.1:5290", "http://localhost:5290"}

    class Preview(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _client(self):
            return self.client_address[0]

        def _json(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path == "/api/sofia/ask":
                return handle(self, app, origins)
            self._json(404, {})

        def do_GET(self):
            if self.path == "/api/access":
                return self._json(200, {"required": False, "ok": True, "calls_available": False})
            self._json(404, {})

    with ThreadingHTTPServer(("127.0.0.1", 8890), Preview) as server:
        app.sofia_service.warm(settings)
        print("Sofia ready on 127.0.0.1:8890", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
