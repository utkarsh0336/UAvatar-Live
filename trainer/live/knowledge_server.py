"""A small stand-in for the knowledge base, with the two calls of docs/avatar-trainer/KNOWLEDGE.md. It knows the sample lesson and its prepared questions, nothing else.

    python -m trainer.live.knowledge_server [port]      then in trainer.toml:   [knowledge]  address = "http://127.0.0.1:8801"

With `--model` it asks the language model on this PC, so that every question works.
"""
from __future__ import annotations

import json
import re
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..lists import load
from . import knowledge


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("3x", "three x")))


def prepared(asked: knowledge.Asked) -> knowledge.Reply:
    lesson = load("sample_lesson")
    for q in lesson["questions"]:
        if _words(q["question"]) == _words(asked.question) and q["about"] == "the lesson":
            return knowledge.Reply(kind="about the lesson", sure=True, sentences=q["answer"], side_note=q.get("side_note") or "", sources=[lesson["id"]])
    return knowledge.Reply(kind="about the lesson", sure=False)


def server(port: int = 0, model: bool = False) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            code = 200
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1 << 20)))
                if self.path == "/lesson":
                    out = load("sample_lesson")
                elif self.path == "/ask":
                    asked = knowledge.Asked.model_validate(body)
                    out = (knowledge.Local().ask(asked) if model else prepared(asked)).model_dump()
                else:
                    code, out = 404, {"say": "There is no such call."}
            except (ValueError, knowledge.NoAnswer) as e:
                code, out = 400, {"say": str(e)[:300]}
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_) -> None:  # questions of students do not go into a log
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


@contextmanager
def running(model: bool = False) -> Iterator[str]:
    s = server(model=model)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{s.server_address[1]}"
    finally:
        s.shutdown()
        s.server_close()


if __name__ == "__main__":
    ports = [int(a) for a in sys.argv[1:] if a.isdigit()]
    s = server(ports[0] if ports else 8801, "--model" in sys.argv)
    print(f"The stand-in for the knowledge base: http://127.0.0.1:{s.server_address[1]}", flush=True)
    s.serve_forever()
