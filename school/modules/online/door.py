"""The time at the door: what a class waits for, in one word for the page (docs/school/papers/ONLINE.md).

    soon      the lesson has not begun            full      every place for a live face is taken by other classes; this one comes as soon as a place is free
    starting  his face is being made ready        limit     the time for live faces that UAvatar allows is used up
    ready     his face is there                   none      this lesson has no live face: films, pictures and his voice, as planned
    over      the lesson has ended                waiting   it waits for a place, and nobody says why

None of these words ever holds a lesson up: board, voice and questions are there from the first second.

A card costs money, so nobody makes one start from the door but a teacher of this class: her page asks for it when the lesson begins within EARLY. A student who opens the
page early only reads what her page has heard. While the lesson runs, the class itself asks every few seconds (classroom/bridge.py), and the door says what it hears.
"""
from __future__ import annotations

import logging
import threading
import time

from school.offers import ask

log = logging.getLogger("school.online")
EARLY = 5 * 60.0  # seconds before the planned time in which the teacher's page asks for the place
LATE = 30 * 60.0  # and so long after it, when the teacher has not pressed "start" yet
KEPT = 3.0  # seconds: thirty students who ask at once are one question to the places
HEARD = 30.0  # seconds: so long a student at the door reads what the teacher's page heard last
WORDS = {"limit": "limit", "full": "full"}
_lock = threading.Lock()
_last: dict[str, tuple[float, dict]] = {}  # by session: when, and what the places said


def of(c, session: str, state: str, begins_in: float | None, leads: bool) -> dict:  # noqa: ANN001
    """{"face": one of the words above, "seconds": how long it still takes, or 0}."""
    if state == "ended":
        return {"face": "over", "seconds": 0}
    runs = state != "planned"
    early = begins_in is not None and -LATE <= begins_in <= EARLY
    said = _asked(c, session) if runs or (leads and early) else _heard(session)
    if said is None:
        return {"face": "soon", "seconds": 0}
    return said


def _asked(c, session: str) -> dict:  # noqa: ANN001
    now = time.monotonic()
    with _lock:
        if (kept := _last.get(session)) and now - kept[0] < KEPT:
            return kept[1]
        if len(_last) > 2_000:
            _last.clear()
        before = kept[1] if kept else {"face": "waiting", "seconds": 0}
        _last[session] = (now, before)  # whoever comes while this one asks gets the word from before, and does not wait
    said = word(ask("machines.face", c, session, stand_in={"state": "none"}))
    with _lock:
        _last[session] = (time.monotonic(), said)
    return said


def _heard(session: str) -> dict | None:
    with _lock:
        kept = _last.get(session)
    return kept[1] if kept and time.monotonic() - kept[0] < HEARD else None


def word(found: dict) -> dict:
    """From the answer of the machines (machines/offers.py). `why` says what a class waits for; where it is missing, the page says only that it waits."""
    state, why = found.get("state"), str(found.get("why") or "")
    if state == "ready":
        return {"face": "ready", "seconds": 0}
    if state == "starting":
        return {"face": "starting", "seconds": max(0, int(found.get("wait") or 0))}
    if state == "waiting":
        return {"face": WORDS.get(why, "waiting"), "seconds": 0}
    return {"face": "limit" if why.startswith("limit") else "none", "seconds": 0}


def forget() -> None:
    with _lock:
        _last.clear()
