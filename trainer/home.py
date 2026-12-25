"""Where the private files of the module lie, and how they are written."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from functools import cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def home() -> Path:
    """The data folder of this device. It is private and never inside the repository."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def big(name: str) -> Path:
    """The folder for the models or for the Python environment. Never where OneDrive would copy it into the cloud."""
    here = os.environ.get("UAVATAR_TRAINER_BIG") or (Path.home() / "UAvatar-trainer" if "onedrive" in str(home()).lower() else home())
    return Path(here) / name


@cache
def load(name: str) -> dict:
    """One list of trainer/data. The lists lead, the code follows them. Do not change what you get."""
    return json.loads((REPO / "trainer/data" / f"{name}.json").read_text("utf-8"))


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write(path: Path, data: bytes | dict) -> None:
    """All or nothing: after a power cut the old file is there or the new one, never half of one."""
    if isinstance(data, dict):
        data = json.dumps(data, ensure_ascii=False, indent=1).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    with open(new, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    for pause in (0.01, 0.05, 0.2, 1, 2):
        try:
            return os.replace(new, path)
        except PermissionError:  # Windows: a virus scanner holds the old file for a moment
            time.sleep(pause)
    os.replace(new, path)
