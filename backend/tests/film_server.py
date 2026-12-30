"""The real server for frontend/scripts/film-call.mjs: real ear, real voice, the cards of KNOWLEDGE_DIR. Only the language model is a stand-in that always says FILM_OPEN, after the
usual time of the real one. It runs with the backend of the folder that PYTHONPATH names, so that a state before a change can be filmed by the same rules."""
import os
import sys

from uav_backend import llm, server

begin = llm.FixtureLLM.__init__
llm.FixtureLLM.__init__ = lambda self, *a, **k: begin(self, 0.7, 0.01, os.environ["FILM_OPEN"])
sys.exit(server.main(["--llm", "fixture"]))
