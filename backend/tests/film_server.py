"""The real server for frontend/scripts/film-call.mjs: real ear, real voice, the cards of KNOWLEDGE_DIR. Only the language model is a stand-in: after the usual time of the real one it
says what FILM_TALK has for the caller's words ({"a word of his line": "the answer"}). Where the brain chooses among several ways to say something it takes the first, so that two films can be
compared. It runs with the backend of the folder that PYTHONPATH names: a state before a change is filmed by the same rules."""
import json
import os
import sys
import threading
from types import SimpleNamespace

from uav_backend import brain, llm, server

TALK = json.loads(os.environ["FILM_TALK"])
brain.random = SimpleNamespace(choice=lambda ways: ways[0])
stream = llm.FixtureLLM.stream


def answer(self, messages, cancel: threading.Event, stats):
    last = messages[-1]["content"] if isinstance(messages[-1], dict) else messages[-1].content
    say = next((v for k, v in TALK.items() if k in last.lower()), "I am not sure about that.")
    self.first_token_delay_s, self.token_delay_s, self.reply = 0.7, 0.01, "TALK " + say
    return stream(self, messages, cancel, stats)


llm.FixtureLLM.stream = answer
if __name__ == "__main__":
    sys.exit(server.main(["--llm", "fixture"]))
