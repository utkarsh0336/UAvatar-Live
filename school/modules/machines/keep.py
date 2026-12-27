"""Small files of module 15 beside the database, in the private data folder of this service: what has to survive while the database is away.

    outage.jsonl   every look that the database could not take: only states, never a number of the owner; taken in when it is back (watch.py)
    modal.json     the real looks at Modal's lists, and whether something may still run there (modal.py)

Never a key, an address or an amount.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from school.settings import data

_lock = threading.RLock()
_unsaved: dict[str, dict] = {}  # what could not be written (a full disk): it still counts while this service runs


def folder() -> Path:
    return data() / "machines"


def read(name: str) -> dict:
    with _lock:
        if name in _unsaved:
            return dict(_unsaved[name])
        try:
            said = json.loads((folder() / name).read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return said if isinstance(said, dict) else {}


def write(name: str, value: dict) -> None:
    """Whole or not at all: a program that ends in the middle leaves the old file."""
    with _lock:
        try:
            folder().mkdir(parents=True, exist_ok=True)
            part = folder() / f"{name}.part"
            part.write_text(json.dumps(value, indent=1), "utf-8")
            os.replace(part, folder() / name)
            _unsaved.pop(name, None)
        except OSError as e:
            _unsaved[name] = dict(value)
            logging.getLogger("school").warning("machines: %s could not be written (%s); it is kept in the memory", name, type(e).__name__)


def _reset() -> None:
    """Only for the tests."""
    import shutil
    with _lock:
        _unsaved.clear()
        shutil.rmtree(folder(), ignore_errors=True)
