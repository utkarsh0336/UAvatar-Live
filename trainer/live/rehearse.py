"""The whole plan of a lesson as a table, without a browser and without sound: what begins at which second, and why.

    python -m trainer.live.rehearse [lesson.json] [--seed N]
"""
from __future__ import annotations

import sys
from pathlib import Path

from ..contract import Lesson
from ..lists import load
from . import rules, timeline
from .chooser import chooser


def main(args: list[str]) -> None:
    seed = int(args[args.index("--seed") + 1]) if "--seed" in args else None
    files = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--seed")]
    lesson = Lesson.model_validate_json(Path(files[0]).read_bytes()) if files else Lesson(**load("sample_lesson"))
    cues = rules.full(lesson, chooser(seed) if seed is not None else None)
    print(f"{lesson.title} ({lesson.mood}), {len(lesson.steps)} steps")
    print(timeline.table(cues))
    for a, b, why in timeline.silences(cues):
        if b - a > timeline.MOST_SILENCE:
            print(f"silent {a:.2f} to {b:.2f}: {why or 'WITHOUT A REASON'}")


if __name__ == "__main__":
    main(sys.argv[1:])
