"""The first version of the service, on Python's own web server, with a contract of its own. The studio pages still speak to it: `python -m trainer try` and
`python -m trainer practice` use it until prompt 4 puts the pages on trainer/service. Then this folder goes. Nothing new is built here.
"""
from __future__ import annotations

import shutil
from pathlib import Path


def sample(eitan: Path, to: Path) -> None:
    """A copy of the sample Eitan in the form of the kit. The first version knows no other, and the new service keeps it as kit.json."""
    shutil.copytree(eitan, to)
    if (to / "kit.json").is_file():
        (to / "kit.json").replace(to / "avatar.json")
