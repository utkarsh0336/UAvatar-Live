"""How private files are written."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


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
