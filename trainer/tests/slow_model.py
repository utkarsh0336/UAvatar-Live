"""Practice: a stand-in for Ollama on this PC that can be slow in three ways: it loads slowly, loads the whole model again when a question comes with another context size
than the one it was loaded with (and gives a loading up when the caller goes away), and its first answers are slow although it is loaded. The last is what the rented card
showed on 27 December 2026; that it also loaded twice there was our guess, and the second recording of that day did not bear it out. Its few answers are written here, no model.

    python -m trainer.tests.slow_model [--load 50] [--again 14] [--answer 0.4] [--port 11434]       --again: every loading after the first one (the files are in memory then)
"""
from __future__ import annotations

import argparse
import json
import select
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NAME, OWN_CONTEXT = "qwen3.5:4b", 262144  # what Ollama takes by itself on a card with 96 GB
ANSWERS = {  # what the model on the card said, checked
    "check": ["Put your number in place of x.", "Calculate three times that number plus five.", "See if it equals twenty."],
    "both sides": ["We do it on both sides to keep the scale balanced.", "If we change only one side, the equality breaks."],
}


class SlowModel(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, load: float = 50, answer: float = 0.4, port: int = 0, again: float | None = None) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.load, self.answer, self.again = load, answer, load if again is None else again
        self.context: int | None = None  # the size with which it is loaded
        self.loads = self.given_up = 0
        self.slow_ones, self.slow = 0, 0.0  # so many first answers take so long
        self.one = threading.Lock()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(BaseHTTPRequestHandler):
    server: SlowModel

    def gone(self) -> bool:
        """The caller has closed the line: nothing more to read, and it is readable."""
        ready, _, _ = select.select([self.connection], [], [], 0)
        try:
            return bool(ready) and not self.connection.recv(1, 2)  # 2: MSG_PEEK
        except OSError:
            return True

    def waits(self, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.gone():
                return False
            time.sleep(0.02)
        return True

    def loaded(self, context: int) -> bool:
        s = self.server
        if s.context == context:
            return True
        s.context, s.loads = None, s.loads + 1
        if not self.waits(s.load if s.loads == 1 else s.again):  # "client connection closed before server finished loading, aborting load"
            s.given_up += 1
            return False
        s.context = context
        return True

    def says(self, out: dict) -> None:
        data = json.dumps(out).encode()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass

    def do_GET(self) -> None:
        self.says({"models": [{"name": NAME, "model": NAME, "size_vram": 1}] if self.server.context else []})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        with self.server.one:
            if not self.loaded(body.get("options", {}).get("num_ctx", OWN_CONTEXT)):
                return
            if self.path != "/api/chat":
                return self.says({"done": True})
            late = self.server.slow_ones > 0
            self.server.slow_ones -= late
            if not self.waits(self.server.slow if late else self.server.answer):
                return
        question = body["messages"][-1]["content"].lower()
        said = next((v for k, v in ANSWERS.items() if k in question), None)
        self.says({"message": {"content": json.dumps({"kind": "about the lesson", "sure": bool(said), "sentences": said or [], "side_note": ""})}})

    def log_message(self, *_) -> None:
        pass


@contextmanager
def running(load: float, answer: float) -> Iterator[SlowModel]:
    s = SlowModel(load, answer)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield s
    finally:
        s.shutdown()
        s.server_close()


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--load", type=float, default=50)
    a.add_argument("--again", type=float)
    a.add_argument("--answer", type=float, default=0.4)
    a.add_argument("--port", type=int, default=11434)
    args = a.parse_args()
    print(f"practice: a slow stand-in for Ollama on port {args.port}", flush=True)
    SlowModel(args.load, args.answer, args.port, args.again).serve_forever()
