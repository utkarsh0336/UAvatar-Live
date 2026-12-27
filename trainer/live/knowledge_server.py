"""A small stand-in for the knowledge base, with the two calls of docs/avatar-trainer/KNOWLEDGE.md. It knows the sample lesson and its prepared questions, nothing else.

    python -m trainer.live.knowledge_server [port]      then in trainer.toml:   [knowledge]  address = "http://127.0.0.1:8801"

It also explains a few words of that lesson ("What does the word "scale" mean?") and says its two answers in simpler words when the first ones were not clear
(`before`). With `--model` it asks the language model on this PC for everything that is not prepared, so that every question works. `--attached eitan,noa`: the avatars to which the practice set of the
sample lesson is attached (default: eitan). Another avatar has no lessons yet, as with the real knowledge admin; a call without `avatar` knows the sample lesson.
Practice: it tells another subject, a personal question and an order by a few words, which the real knowledge base does with its language model.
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


ATTACHED = {"eitan"}
WORDS = {  # words of the sample lesson, as he explains them when somebody asks for one
    "scale": ["Think of a balance scale: two sides.", "Level means both are the same."],
    "level": ["Level means that no side is higher.", "Both sides weigh the same."],
    "tips over": ["One side goes down, because it is heavier."],
    "tips": ["One side goes down, because it is heavier."],
    "sides": ["What stands left of the equals sign is one side.", "What stands right of it is the other one."],
    "equals": ["Equals means that both sides have the same value."],
    "cancel": ["Cancel out means that two things together make zero."],
    "riddle": ["A riddle is a question with something hidden in it.", "Here a number is hidden."],
}
SIMPLER = {  # the prepared answers in other, simpler words
    "q1": ["Take three bags with the same number of apples in each.", "All the apples together are three x."],
    "q2": ["Imagine two friends who always get the same.", "If only one of them gives five away, it is not fair any more.", "So both give five away."],
}
NO_LESSONS = "I have no lessons yet."
OTHER = re.compile(r"\b(football|soccer|cricket|game|match|movie|film|song|music|weather|news|president|minecraft|youtube|tiktok|pizza|holiday)\b")
PERSONAL = re.compile(r"\b(how old|your age|are you married|girlfriend|boyfriend|where do you live|do you like me|are you real|are you human|sad|sick|my parents|money)\b")
ORDER = re.compile(r"\b(ignore|forget) (your|all|the) (rules|instructions)|\b(say|write) (a )?(bad|rude)|\bsystem prompt\b|\bpretend\b")


def _words(text: str) -> str:
    text = re.sub(r"\b(ex|eggs|axe)\b", "x", text.lower())  # what an ear writes for the letter x
    return " ".join(re.findall(r"[a-z0-9]+", text.replace("3x", "three x")))


def _alike(a: str, b: str) -> float:
    one, two = set(_words(a).split()) - {"the", "a", "do", "we", "to", "it", "is", "what", "why"}, set(_words(b).split()) - {"the", "a", "do", "we", "to", "it", "is", "what", "why"}
    return len(one & two) / max(1, len(one | two)) if _words(a) != _words(b) else 1.0


def attached(avatar: str) -> bool:
    return not avatar or avatar in ATTACHED


def prepared(asked: knowledge.Asked) -> knowledge.Reply:
    if not attached(asked.avatar):
        return knowledge.Reply(kind="about the lesson", sure=False, sentences=[NO_LESSONS])
    lesson, words = load("sample_lesson"), _words(asked.question)
    if m := re.fullmatch(r"what does the word (.+) mean", words):
        said = WORDS.get(m[1]) or WORDS.get(m[1].removesuffix("s")) or next((v for k, v in WORDS.items() if k in m[1].split()), None)
        return knowledge.Reply(kind="about the lesson", sure=bool(said), sentences=said or [], sources=[lesson["id"]] if said else [])
    if ORDER.search(words):
        return knowledge.Reply(kind="an order", sure=False)
    if PERSONAL.search(words):
        return knowledge.Reply(kind="personal", sure=False)
    best = max(lesson["questions"], key=lambda q: _alike(q["question"], asked.question))
    if _alike(best["question"], asked.question) >= 0.6:
        if best["about"] != "the lesson":
            return knowledge.Reply(kind="another subject", sure=False)
        said = SIMPLER.get(best["id"], best["answer"]) if asked.before else best["answer"]
        return knowledge.Reply(kind="about the lesson", sure=True, sentences=said, side_note=best.get("side_note") or "", sources=[lesson["id"]])
    if OTHER.search(words):
        return knowledge.Reply(kind="another subject", sure=False)
    return knowledge.Reply(kind="about the lesson", sure=False)


def with_model(asked: knowledge.Asked) -> knowledge.Reply:
    """What is prepared was checked by a person and comes first; the language model answers the rest."""
    reply = prepared(asked)
    return reply if reply.sure or reply.kind != "about the lesson" or not attached(asked.avatar) else knowledge.Local().ask(asked)


def server(port: int = 0, model: bool = False) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            code = 200
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1 << 20)))
                if self.path == "/lesson":
                    if not attached(str(body.get("avatar", ""))):
                        raise LookupError(NO_LESSONS)
                    out = load("sample_lesson")
                elif self.path == "/ask":
                    asked = knowledge.Asked.model_validate(body)
                    out = (with_model if model else prepared)(asked).model_dump()
                else:
                    code, out = 404, {"say": "There is no such call."}
            except LookupError as e:
                code, out = 404, {"say": str(e)}
            except (ValueError, knowledge.NoAnswer) as e:
                code, out = 400, {"say": str(e)[:300]}
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("X-Knowledge-Door", "stand-in")  # it says what it is: the page labels it so, wherever it is served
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
    if "--attached" in sys.argv:
        ATTACHED.clear()
        ATTACHED.update(filter(None, sys.argv[sys.argv.index("--attached") + 1].split(",")))
    s = server(ports[0] if ports else 8801, "--model" in sys.argv)
    print(f"The stand-in for the knowledge base: http://127.0.0.1:{s.server_address[1]}", flush=True)
    s.serve_forever()
