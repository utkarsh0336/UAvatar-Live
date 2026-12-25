"""Chooses among the neutral movements only: those without a meaning, which start and end in the present pose (choice_rules.json, "small_model").

The fixed rules (rules.py) give the chooser the movements that it may take; it never sees one with a meaning. The first version chooses at random,
and the lesson must also work like that. The small model (Qwen3.5-0.8B, trained on the desktop in the way of benchmark/local_llm/router_cls.py)
takes its place only where it was trained and passed a blind comparison with the random choice: see docs/avatar-trainer/STATUS.md.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Protocol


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


def chooser(seed: int = 0) -> Chooser:
    """The chooser of this device. The small model is not trained yet (it waits for the desktop), so it is the random one."""
    return AtRandom(seed)
