"""What one module does for another, without waiting for each other.

    if not ask("licences.allows", c, me.school_id, "session", stand_in=True): ...

A module puts these functions into its offers.py; the list with all of them is docs/school/CONTRACTS.md. As long as a function is not there yet, the caller gets
its stand-in. That is only for practice: on a server a missing part is a mistake and never a silent yes. Import nothing else from another module.
"""
from __future__ import annotations

import importlib
import importlib.util
from typing import Any

from .problems import Refused
from .settings import practice


class NotReady(Refused, RuntimeError):
    """An offer that is not there yet, on a server: a clean answer 503, never 500."""


def _function(what: str) -> Any:
    module, _, name = what.partition(".")
    place = f"school.modules.{module}"
    found = importlib.import_module(f"{place}.offers") if importlib.util.find_spec(place) and importlib.util.find_spec(f"{place}.offers") else None
    return getattr(found, name, None)


def there(what: str) -> bool:
    """Is this offer built, or would `ask` take the stand-in? For a page that must say so."""
    return _function(what) is not None


def ask(what: str, *args: Any, stand_in: Any, **kwargs: Any) -> Any:
    if function := _function(what):
        return function(*args, **kwargs)
    if practice():
        return stand_in
    raise NotReady(503, f"{what} is not there. A server does not go on with a stand-in.", "This part of the school is not ready yet.", code="not_ready")
