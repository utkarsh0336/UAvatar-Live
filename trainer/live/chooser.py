"""Chooses among the neutral movements only: those without a meaning, which start and end in the present pose (choice_rules.json, "small_model").

The fixed rules (rules.py) give the chooser the movements that it may take; it never sees one with a meaning. The first version chooses at random,
and
the lesson must also work like that. The small model (Qwen3.5-0.8B, small_model.py) takes its place only for a comparison: see `chooser`.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

from ..settings import big, no_window


@dataclass(frozen=True)
class Moment:
    """What the small model sees: the sentence that comes next and its length, what is on the board, the mood, the last three movements."""

    sentence: str = ""
    seconds: float = 0
    board: tuple[str, ...] = ()
    mood: str = "cheerful"
    last: tuple[str, ...] = ()


class Chooser(Protocol):
    name: str

    def choose(self, allowed: list[str], moment: Moment) -> str: ...


@dataclass
class AtRandom:
    """Random within the limits that the rules have applied already. The same seed gives the same lesson: after a lost connection the plan is the same."""

    seed: int = 0
    name: str = "random"
    _random: random.Random = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._random = random.Random(self.seed)

    def choose(self, allowed: list[str], moment: Moment) -> str:
        return self._random.choice(sorted(allowed))


class SmallModel:
    """The trained model, in a program of its own (small_model.py, in the Python that has torch). It gives each movement a number, and the highest
    allowed one is taken: the same lesson gives the same plan. What it was not trained for stays at random, and so does everything if it does not answer."""

    name = "small model"

    def __init__(self, seed: int = 0) -> None:
        self.random = AtRandom(seed)

    def choose(self, allowed: list[str], moment: Moment) -> str:
        numbers = _numbers(moment) if moment.sentence else {}
        if not numbers or not set(allowed) <= set(numbers):
            return self.random.choose(allowed, moment)
        return max(sorted(allowed), key=lambda id: numbers[id])


_lock, _known = threading.Lock(), {}
_program: subprocess.Popen | None = None
_broken = False


def there() -> bool:
    return (big("models/choose") / "head.pt").is_file() and torch_python().is_file()


def torch_python() -> Path:
    return big("envs/gpu") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _numbers(moment: Moment) -> dict[str, float]:
    """One question to the model. Its program starts with the first one and ends with the service. Once it has failed, it is not asked again."""
    global _program, _broken
    key = json.dumps([asdict(moment)], ensure_ascii=False)
    with _lock:
        if key in _known or _broken:
            return _known.get(key, {})
        try:
            if _program is None:
                _program = subprocess.Popen([torch_python(), "-X", "utf8", Path(__file__).with_name("small_model.py"), "serve", big("models/choose"), "cpu"],
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=no_window())
                if _program.stdout.readline().strip() != "ready":
                    raise OSError("it did not start")
            _program.stdin.write(key + "\n")
            _program.stdin.flush()
            _known[key] = json.loads(_program.stdout.readline())[0]
        except (OSError, ValueError):
            _broken = True
        return _known.get(key, {})


def close() -> None:
    global _program
    if _program is not None:
        _program.stdin.close()
        _program.wait(10)
        _program = None


def chooser(seed: int = 0) -> Chooser:
    """The random one. The small model was trained, but an independent blind judge did not find it better (STATUS.md, 26 December 2026), so it only
    chooses with TRAINER_CHOOSER=model: for the next comparison, when there are real clips to look at."""
    return SmallModel(seed) if os.environ.get("TRAINER_CHOOSER", "") == "model" and there() else AtRandom(seed)
