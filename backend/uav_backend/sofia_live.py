"""Optional POST /api/sofia/ask. No saved turns and no prompt logging."""
import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import select
import sys
import threading
import time
from collections import Counter, OrderedDict, deque
from pathlib import Path

from .sofia_answers import Answers, Cancelled, Request, Speaker
from .sofia_company import asks, names
from .sofia_policy import FACTS

_ready = threading.Lock()
KEPT = 48  # spoken sentences of the cards, about 0.4 MB each
WRITE_S = 10  # so long a visitor may take to read one sentence of the answer


class Service:
    def __init__(self, settings=None):
        self.answers = Answers.of(settings) if settings else Answers()
        self.tongues = "languages" in self.answers.parts
        self.speaker = None
        self.per_minute = settings.sofia_per_minute if settings else 6
        self.folder = Path(settings.sofia_spoken_dir) if settings and settings.sofia_spoken_dir else None
        self.worker = threading.Lock()
        self.lock = threading.Lock()
        self.missing = Counter()
        self.times = {}  # by a keyed hash: no address in clear
        self.key, self.swept = secrets.token_bytes(32), 0.0
        self.known = self.answers.own_sentences()  # only these are kept once spoken, never a word that came from a visitor
        self.spoken, self.readied = OrderedDict(), False
        self.recorded = bool(self.folder and not settings.sofia_voice_dir)  # a server without her voice: only what lies in the folder
        if self.recorded:
            self.answers.can = self.lies

    def begin(self):
        """At the start of the server: the first question finds everything loaded."""
        for sentence in self.answers.first_sentences():
            self.laid(sentence)
        return "answers from the cards, " + (f"{sum(self.file(s).is_file() for s in self.known)} of {len(self.known)} sentences recorded, no voice of her own" if self.recorded else "her voice says what is not recorded")

    def say(self, settings, request, sentence):
        """The spoken sentence. The caller holds `worker`. Hebrew has no voice here: it goes to the page in writing."""
        if self.in_writing(sentence):
            return {"text": sentence, "tongue": "he"}
        if sentence in self.spoken:
            self.spoken.move_to_end(sentence)
            return self.spoken[sentence]
        made = self.laid(sentence)
        if not made and self.recorded:
            raise ValueError("Not recorded")
        if not made:
            if not self.speaker:
                self.speaker = Speaker(settings.sofia_voice_dir)
                self.speaker.tongues = self.tongues
            try:
                made = self.speaker.render(request, sentence, company=bool(self.answers.packs))
            except ValueError:
                if self.tongues and (t := self.speaker.tongue_of(sentence)) != "en":  # the times of its words were not found: better in writing than not at all
                    return {"text": sentence, "tongue": t}
                raise
        if sentence in self.known:
            self.spoken[sentence] = made
            while len(self.spoken) > KEPT:
                self.spoken.popitem(last=False)
        return made

    def in_writing(self, sentence):
        return self.tongues and bool(re.search("[\u05d0-\u05ea]", sentence))

    def file(self, sentence):
        return self.folder / (hashlib.sha256(sentence.encode()).hexdigest()[:32] + ".json")

    def lies(self, sentences, quiet=False):
        """Are all of them recorded? What is missing is noted by the name of its file: never a word. `quiet`: there may be another wording."""
        missing = [self.file(s).stem if s in self.known else "made up" for s in sentences if not self.in_writing(s) and (s not in self.known or not self.file(s).is_file())]
        for name in missing if not quiet else ():
            if not self.missing[name]:
                print("sofia: not recorded", name, flush=True)
            self.missing[name] += 1
        return not missing

    def laid(self, sentence):
        """The same sentence, spoken before and kept in the folder. Another voice needs another folder."""
        if self.folder and sentence in self.known:
            try:
                made = json.loads(self.file(sentence).read_text("utf-8"))
                return made if made["text"] == sentence else None
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return None

    def lay(self, settings):
        """Speak what is asked most about every product into the folder. A sentence that is there already is left alone."""
        self.folder.mkdir(parents=True, exist_ok=True)
        todo = [s for s in dict.fromkeys(self.answers.first_sentences(products=True)) if s in self.known and not self.laid(s)]
        for i, sentence in enumerate(todo, 1):
            try:
                made = json.dumps(self.say(settings, Request(""), sentence), allow_nan=False, default=float, separators=(",", ":"))
            except ValueError:  # the times of its words cannot be found: it is made when somebody asks
                continue
            half = self.file(sentence).with_suffix(".part")
            half.write_text(made, "utf-8")
            os.replace(half, self.file(sentence))
            if i % 20 == 0 or i == len(todo):
                print(f"{i} of {len(todo)} sentences", flush=True)

    def ready(self, app):
        """Once, when the first page asks whether she is live: her voice and the first sentences about each company. A question goes before, a call ends it."""
        with self.lock:
            if self.readied or self.recorded or not self.answers.packs:
                return
            self.readied = True

        def work():
            request = Request("", lambda: bool(app.active))
            try:
                for sentence in self.answers.first_sentences():
                    with self.worker:
                        self.say(app.settings, request, sentence)
                    time.sleep(.2)
            except Exception:  # a call came, or her voice is missing: then it is made when somebody asks
                pass
        threading.Thread(target=work, daemon=True, name="sofia-ready").start()

    def admit(self, client, now, own=False):
        """`own`: the page only asks whether he speaks of himself. That costs no language model, and a talk has more of it: counted for itself."""
        most = self.per_minute * 4 if own else self.per_minute
        with self.lock:
            client = hmac.new(self.key, (client + " own" * own).encode("utf-8", "replace"), hashlib.sha256).digest()
            if now - self.swept >= 60 or len(self.times) >= 4096:
                self.swept = now
                self.times = {key: q for key, q in self.times.items() if q[-1] > now - 60}
                if len(self.times) >= 4096 and client not in self.times:
                    return False
            q = self.times.setdefault(client, deque())
            while q and q[0] <= now - 60:
                q.popleft()
            if len(q) >= most:
                return False
            q.append(now)
            return True

    def warm(self, settings):
        with self.worker:
            self.speaker = Speaker(settings.sofia_voice_dir)
            self.speaker.tongues = self.tongues
            request = Request(settings.sofia_ollama)
            if request.model:
                self.answers.reference = request.embed(list(FACTS.values()))
                next(request.generate("Say hello.", []), None)
            # Warm the voice without depending on a particular phonetic alignment.
            self.speaker.voice.render("Hello, how can I help you?")

    def send(self, handler, app, question, history, own=None):
        done = threading.Event()
        cancelled = threading.Event()
        req = Request("" if self.recorded else app.settings.sofia_ollama, cancelled.is_set)
        in_call = (lambda: False) if self.recorded else (lambda: bool(app.active))  # recordings take nothing from a call

        def watch():
            while not done.wait(.06):
                try:
                    if not in_call() and not select.select([handler.connection], [], [], 0)[0]:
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
            if in_call():
                return write({"id": "busy_live"})
            for sentence in self.answers.stream(req, question, history, **({} if own is None else {"own": own})):
                req.check()
                if sentence in FACTS or sentence.endswith("_live") or sentence in ("yours", "himself"):
                    write({"id": sentence})
                else:
                    write(self.say(app.settings, req, sentence))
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


def service_of(app):
    with _ready:
        if not hasattr(app, "sofia_service"):
            app.sofia_service = Service(app.settings)
    return app.sofia_service


def handle(handler, app, origins):
    handler.close_connection = True

    parts = {"interaction": list(app.settings.sofia_interaction)} if getattr(app.settings, "sofia_interaction", ()) else {}  # of SOFIA_INTERACTION; none: the answers as before, byte for byte

    def reject(code):
        return handler._json(code, {"live": False, **(parts if code == 200 else {})})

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
            if app.settings.knowledge:
                service_of(app).ready(app)
                return handler._json(200, {"live": True, "cards": True, "soon": service_of(app).recorded, "names": names(service_of(app).answers.packs), "asks": asks(service_of(app).answers.packs), **parts})
            return handler._json(200, {"live": True, **parts})
        question, history = validate(body)
        own = body["own"] if parts and isinstance(body.get("own"), bool) else None  # only a page that knows the parts sends it
    except (ValueError, RecursionError):
        return reject(400)
    service = service_of(app)
    if app.active and not service.recorded:
        return reject(503)
    if not service.admit(handler._client(), time.monotonic(), **({"own": True} if own else {})):
        return reject(429)
    service.send(handler, app, question, history, **({} if own is None else {"own": own}))


def main():
    """Local preview with no trainer, no Nancy models and no external services."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace
    from .config import load_settings
    if sys.argv[1:] == ["speak"]:
        settings = load_settings()
        if not (settings.knowledge and settings.sofia_spoken_dir):
            raise SystemExit("Set KNOWLEDGE and SOFIA_SPOKEN_DIR.")
        return Service(settings).lay(settings)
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
