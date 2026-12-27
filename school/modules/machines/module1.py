"""Module 1's own functions for the money at Modal (trainer/gpu/cloud.py), so that this page counts exactly as its walls do and never in a second way.

Its package loads the picture tools of the avatar, which this service does not have. So only the one file is loaded, under a name of its own; importing it does
nothing. Used are only the functions that work with a ledger already read: counted, stored_since, storage, walls. Never one that asks Modal or writes.
"""
from __future__ import annotations

import importlib
import sys
import threading
import types

from school.settings import REPO

NAME = "uavatar_module1"
_lock = threading.Lock()


def cloud() -> types.ModuleType:
    """Raises ImportError when module 1 is not in this copy."""
    with _lock:
        if f"{NAME}.gpu.cloud" not in sys.modules:
            for name, folder in ((NAME, REPO / "trainer"), (f"{NAME}.gpu", REPO / "trainer/gpu")):
                package = types.ModuleType(name)
                package.__path__ = [str(folder)]
                sys.modules[name] = package
        return importlib.import_module(f"{NAME}.gpu.cloud")
