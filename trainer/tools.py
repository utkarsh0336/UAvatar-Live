"""The programs that do the real work on the graphics card of this PC, each in a Python of its own. Only one of them is loaded at a time: it keeps its model for
the next job of the same kind, and ends as soon as another kind needs the memory.

They speak in lines of JSON, one question and one answer. They end by themselves when the pipe closes, so nothing stays on the card, whatever happens here.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import store
from .settings import REPO, data


@dataclass(frozen=True)
class Tool:
    model: str  # in trainer/store.py
    program: str
    free_gb: float  # so much graphics memory has to be free before it starts
    kinds: tuple[str, ...]  # the jobs that it does


TOOLS = {"pictures": Tool("pictures", "trainer/steps/pictures_program.py", 6.0, ("picture.make", "pose.make"))}


class Ended(Exception):
    """In one sentence, why there is no answer."""


class Hand:
    """What this process holds in its hand: at most one tool."""

    def __init__(self) -> None:
        self.name, self.gpu, self.most_gb = "", "", 0.0
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return bool(self.process) and self.process.poll() is None

    def ask(self, name: str, question: dict) -> dict:
        with self.lock:
            if self.name != name or not self.loaded:
                self.put_down()
                self._take(name)
            answer = self._say(json.dumps(question))
        self.most_gb = max(self.most_gb, answer.get("memory_gb", 0))
        if problem := answer.get("problem"):
            if "memory" in problem:
                self.put_down()  # and before the next one the free memory is looked at again
            raise Ended(problem)
        return answer

    def _take(self, name: str) -> None:
        tool = TOOLS[name]
        if not store.there(tool.model):
            raise Ended(f"The model is not on this PC yet. This loads it: “python -m trainer.store get {tool.model}”")
        self.name, self.process = name, subprocess.Popen([store.python(name), "-X", "utf8", REPO / tool.program, store.folder(tool.model)], cwd=REPO,
                                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.gpu = self._say("").get("gpu", "")

    def _say(self, line: str) -> dict:
        process = self.process
        try:
            if line:
                process.stdin.write(line + "\n")
                process.stdin.flush()
            if said := process.stdout.readline():
                return json.loads(said)
        except (OSError, ValueError):
            pass
        self.put_down()  # it is ending, perhaps not quite yet: the next question gets a new one
        raise Ended("The program that makes the pictures ended. The window in which the service runs shows why")

    def put_down(self) -> None:
        """Ends the tool, also in the middle of its work. The memory of the card is free after that."""
        process, self.process = self.process, None
        if process:
            process.kill()
            process.wait()


HAND = Hand()


def _smi(*question: str) -> list[str]:
    try:
        return subprocess.run(["nvidia-smi", *question, "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, check=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        return []


def free_gb() -> tuple[float, float] | None:
    """Free and whole memory of the first NVIDIA card. None: there is none."""
    said = _smi("--query-gpu=memory.free,memory.total")
    return tuple(int(n) / 1024 for n in said[0].split(",")) if said and all(n.strip().isdigit() for n in said[0].split(",")) else None


def ours_works() -> bool:
    """One of these tools is on the card now, also if another process of this module holds it."""
    here = str(store.big("envs")).lower()
    return any(line.split(",", 1)[-1].strip().lower().startswith(here) for line in _smi("--query-compute-apps=pid,process_name"))


SIGN, FRESH = "works-on-the-card", 30  # seconds: whoever dies does not take its sign away


def card_is_taken() -> bool:
    """A job works on the graphics card now, perhaps in another process: the place "desktop" renews a sign in its folder. The answer model of a lesson then stays on the
    processor, because two programs on one card make each other many times slower. TRAINER_CARD=off says the same, for a test beside a job."""
    def fresh(sign: Path) -> bool:
        try:
            return time.time() - sign.stat().st_mtime < FRESH
        except OSError:
            return False  # taken away just now
    return os.environ.get("TRAINER_CARD") == "off" or any(map(fresh, (data() / "work/now").glob(f"*/{SIGN}")))


def taken(need: float) -> str:
    """Why nothing can start now, or "". """
    memory = free_gb()
    if not memory:
        return "There is no NVIDIA graphics card that works on this device."
    return "" if memory[0] >= need else f"Another program takes the graphics card: only {memory[0]:.1f} of {memory[1]:.0f} GB are free, {need:.0f} are needed. Close it, for example Unreal Editor, a game or Ollama."
