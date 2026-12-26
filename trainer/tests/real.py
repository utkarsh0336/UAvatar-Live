"""A copy of an avatar with its real poses and clips, to try the pages with it: python -m trainer try <its data folder>. Nothing is trained there, and the folder itself stays as it is."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from ..contract import Avatar
from ..names import LESSON
from ..steps import practice


def copy(data: Path, to: Path) -> None:
    """`to` is the data folder of this program. Where the sample lesson is not made yet, the one of practice mode stands there, and the page says so."""
    a = json.loads((data / "avatars/eitan/avatar.json").read_text("utf-8"))  # first: a clip that comes later is not in it yet
    for part in ("avatars/eitan", "classroom", "practice"):
        shutil.copytree(data / part, to / part, ignore=shutil.ignore_patterns("raw.*", "avatar.json"), dirs_exist_ok=True)
    a |= {"state": "stopped", "before": "training", "problem": None, "progress": None}  # else the service would go on with the training
    mine = to / "avatars/eitan"
    lesson = next(r for r in a["others"] if r["id"] == "lesson")
    if lesson["state"] != "done":
        (mine / "lesson/try-00").mkdir(parents=True)
        practice.lesson(mine / "lesson/try-00")
        lesson |= {"state": "done", "practice": True, "file": f"lesson/try-00/{LESSON}", "problem": ""}
    (mine / "avatar.json").write_text(Avatar.model_validate(a).model_dump_json(indent=1), "utf-8")


if __name__ == "__main__":
    copy(*map(Path, sys.argv[1:]))
