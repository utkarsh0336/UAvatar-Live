"""Small files that only the server may read."""
from __future__ import annotations

import os
from pathlib import Path


def write_private(file, text: str) -> None:
    """In one step, and readable for the owner alone from the first moment."""
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.unlink(missing_ok=True)  # one that was left over keeps its old rights
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(new, path)
