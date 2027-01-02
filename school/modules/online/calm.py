"""Too many calls of one person: counted in the memory of this copy of the service, never written down. A guessed code costs a try; after TRIES of them in a few minutes
this person waits. By the person and not by the address: a whole class sits behind one address, and one child who plays with codes must not lock the others out."""
from __future__ import annotations

import threading
import time
from collections import deque

from school.problems import Refused

MOST = 20_000  # people in the memory at the same time
TRIES, IN = 8, 300.0  # wrong codes, seconds
_lock = threading.Lock()
_seen: dict[tuple[str, str], deque[float]] = {}


def _kept(key: tuple[str, str], seconds: float, now: float) -> deque[float]:
    if key not in _seen and len(_seen) >= MOST:
        for old in [k for k, v in _seen.items() if not v or now - v[-1] > IN] or list(_seen):
            _seen.pop(old, None)
    times = _seen.setdefault(key, deque())
    while times and now - times[0] >= seconds:
        times.popleft()
    return times


def slower(wait: float) -> Refused:
    return Refused(429, "That was too often in a short time.", "Wait a little and try it again.", code="slow_down", wait=max(1, round(wait)))


def calm(who: str, what: str, most: int, seconds: float) -> None:
    """One call more of this kind; Refused with 429 when it is one too many."""
    now = time.monotonic()
    with _lock:
        times = _kept((who, what), seconds, now)
        if len(times) >= most:
            raise slower(seconds - (now - times[0]))
        times.append(now)


def code(who: str, wrong: bool = False) -> None:
    """Before a code is looked up: Refused, when this person guessed too often. wrong=True: note one more."""
    now = time.monotonic()
    with _lock:
        times = _kept((who, "code"), IN, now)
        if wrong:
            times.append(now)
        elif len(times) >= TRIES:
            raise slower(IN - (now - times[0]))


def forget() -> None:
    with _lock:
        _seen.clear()
