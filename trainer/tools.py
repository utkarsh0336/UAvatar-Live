"""The programs that do the real work on the graphics card of this PC, each in a Python of its own. Only one large one is loaded at a time: it keeps its model for
the next job of the same kind, and ends as soon as another kind needs the memory. A small one may stand beside it while there is room for both.

They speak in lines of JSON, one question and one answer. They end by themselves when the pipe closes, so nothing stays on the card, whatever happens here.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import store
from .settings import REPO, data, no_window


@dataclass(frozen=True)
class Tool:
    models: tuple[str, ...]  # in trainer/store.py; the program gets their folders, and the first one brings the Python. None: a stand-in, in this Python
    program: str
    free_gb: float  # so much graphics memory has to be free before it starts
    kinds: tuple[str, ...] = ()  # the jobs that it does
    small: bool = False  # it only helps with the jobs of a large one, and stays beside it when the card has room for both


TOOLS = {
    "pictures": Tool(("pictures",), "trainer/steps/pictures_program.py", 6.0, ("picture.make", "pose.make")),
    "clips": Tool(("clips-draft",), "trainer/steps/clips_program.py", 6.5, ("clip.make",)),  # the most that was measured: 6.26
    "finish": Tool(("cutout", "between", "tip"), "trainer/steps/finish_program.py", 4.0, small=True),
    "voxcpm": Tool(("voice",), "trainer/steps/voice_program.py", 5.8, ("voice.make", "voice.read", "voice.train", "voice.prove", "lesson.make")),
}
if os.environ.get("TRAINER_CLIPS") == "full":  # a large rented card (Modal): the whole model in 16 bit, 20 steps with guidance. The owner's decision of 27 December 2026
    TOOLS["clips"] = Tool(("clips-full",), "trainer/steps/clips_full_program.py", 80.0, ("clip.make",))
    TOOLS["clips-led"] = Tool(("clips-led", "clips-full"), "trainer/steps/clips_led_program.py", 88.0)  # clips.py asks for it when a film leads. Never tried with the real model
if os.environ.get("TRAINER_CLIPS_STAND_IN") == "1":  # practice without a card: the three networks of the finishing need half an hour for a clip there, this needs seconds
    TOOLS["finish"] = Tool((), "trainer/steps/finish_stand_in.py", 0.0, small=True)
    TOOLS["clips-led"] = Tool(("clips-full", "clips-full"), "trainer/steps/clips_led_program.py", 0.0)  # its tiny model needs only the list of words and the scheduler


class Ended(Exception):
    """In one sentence, why there is no answer."""


class Hand:
    """What this process holds in its hand: at most one large tool, and a small one."""

    def __init__(self, small: bool = False) -> None:
        self.small = None if small else Hand(small=True)
        self.name, self.gpu, self.most_gb = "", "", 0.0
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return bool(self.process) and self.process.poll() is None

    def ask(self, name: str, question: dict) -> dict:
        if self.small and TOOLS[name].small:
            return self._ask_small(name, question)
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

    def _ask_small(self, name: str, question: dict) -> dict:
        if not self.small.loaded and self.loaded and (memory := free_gb()) and memory[0] < TOOLS[name].free_gb:
            self.put_down()  # there is no room for both: the large one is loaded again when it is needed
        answer = self.small.ask(name, question)
        self.gpu, self.most_gb = self.gpu or self.small.gpu, max(self.most_gb, answer.get("memory_gb", 0))
        return answer

    def _take(self, name: str) -> None:
        tool = TOOLS[name]
        for model in tool.models:
            if not store.there(model):
                raise Ended(f"The model is not on this PC yet. This loads it: “python -m trainer.store get {model}”")
        self.name, self.process = name, subprocess.Popen([store.python(store.MODELS[tool.models[0]].python) if tool.models else sys.executable, "-X", "utf8", REPO / tool.program, *map(store.folder, tool.models)],
                                                         cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", creationflags=no_window())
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
        raise Ended("The program that did this work ended. The window in which the service runs shows why")

    def put_down(self) -> None:
        """Ends the tools, also in the middle of their work. The memory of the card is free after that."""
        if self.small:
            self.small.put_down()
        process, self.process = self.process, None
        if process:
            process.kill()
            process.wait()


HAND = Hand()


def _smi(*question: str) -> list[str]:
    try:
        return subprocess.run(["nvidia-smi", *question, "--format=csv,noheader,nounits"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, check=True,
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
