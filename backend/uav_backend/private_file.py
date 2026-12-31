"""Small files that only the server may read."""
from __future__ import annotations

import os
import time
from pathlib import Path

WINDOWS = os.name == "nt"


def write_private(file, text: str) -> None:
    """In one step, and readable for the owner alone from the first moment."""
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)  # one that was left over keeps its old rights
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(new, path)


def write_whole(file, text: str, wait: float = 1.0) -> None:
    """In one step: who reads the file sees the old text or the new one. Windows refuses while another program (a virus scanner, the search) looks at it, so there it is tried again for `wait` seconds."""
    path, end = Path(file), time.monotonic() + wait
    new = path.with_suffix(".tmp")
    while True:
        try:
            new.write_text(text, encoding="utf-8")
            return os.replace(new, path)
        except PermissionError:
            if not WINDOWS or time.monotonic() > end:
                raise
            time.sleep(0.02)
