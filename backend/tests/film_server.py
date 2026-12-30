"""The real server for frontend/scripts/film-call.mjs: real ear, real voice, the cards of KNOWLEDGE_DIR. Only the language model is a stand-in: after the usual time of the real one it
says what FILM_TALK has for the caller's words ({"a word of his line": "the answer"}). Where the brain chooses among several ways to say something it takes the first, so that two films can be
compared. FILM_READY, a file of the recorded face ([{"text": ...}]): these sentences lie ready, because the voice of a video call is made by the graphics card in a tenth of a second and
here by the processor in one or two. Nothing else is laid ready beside the call. It runs with the backend of the folder that PYTHONPATH names: a state before a change is filmed by the same rules."""
import json
import os
import random
import re
import sys
import threading

from uav_backend import brain, llm, server, voices

TALK = json.loads(os.environ["FILM_TALK"])
random.choice = lambda ways: ways[0]
stream = llm.FixtureLLM.stream


def answer(self, messages, cancel: threading.Event, stats):
    last = messages[-1]["content"] if isinstance(messages[-1], dict) else messages[-1].content
    say = next((v for k, v in TALK.items() if k in last.lower()), "I am not sure about that.")
    self.first_token_delay_s, self.token_delay_s, self.reply = 0.7, 0.01, "TALK " + say
    return stream(self, messages, cancel, stats)


def lay_ready(self, lines, likely=tuple) -> None:
    if self._begun or self.voice != os.environ["FILM_VOICE"]:
        return
    self._begun = True
    for film in json.load(open(os.environ["FILM_READY"], encoding="utf-8")):
        for part in {film["text"], *re.split(r"(?<=[.?!]) ", film["text"])}:
            key = voices.clean_for_speech(brain.spoken(part))
            self.ready[key] = self._say(key)[0].copy()


llm.FixtureLLM.stream = answer
if os.environ.get("FILM_READY"):
    voices.Voiced.lay_ready = lay_ready
    getattr(brain, "_HEARD_WRONG", []).clear()  # the recorded face heard these words said the old way
if __name__ == "__main__":
    sys.exit(server.main(["--llm", "fixture"]))
