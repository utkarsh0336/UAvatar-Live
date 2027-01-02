"""How the picture of the AI teacher comes to the screens of a class: one small interface, and two ways behind it.

OWN      the service passes his pictures on itself, over the line that every screen has open anyway (school/modules/classroom/live.py). Nothing to install. It is the
         default, and what every screen falls back to by itself when the other way is silent.
LIVEKIT  a server of our own takes one picture and passes it on to all screens as a film, and carries the voice of a student whom the teacher lets speak.
         Only with SCHOOL_LINE=livekit and its four settings (livekit.py).

Board, his voice, the words and the questions never go this way: they stay where they are, so a lesson goes on when the line of the picture is gone.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Protocol

from . import livekit

log = logging.getLogger("school.online")
REST = 15.0  # seconds: so long a server that did not answer is not asked again, and every screen gets the own way at once
SURE = 12.0  # seconds: the round over the rooms asks it every five


class Line(Protocol):
    name: str
    voices: bool  # can a student speak to the class over it?

    def open(self, room: str) -> bool:
        """The room is there. False: this way is away now. Said twice it changes nothing."""

    def sure(self) -> bool:
        """It answered a moment ago, so a room that was made is not asked for again."""

    def seat(self, room: str, who: str, speaks: bool) -> dict | None:
        """What a browser needs to come in, {"url", "token", "seconds"}. None: it needs nothing, because it has the own line."""

    def let(self, room: str, who: str, speaks: bool) -> bool:
        """The right to speak. True when it is certain."""

    def close(self, room: str) -> bool:
        """Everybody is out and no pass opens it again. True when that is certain."""

    def rooms(self) -> set[str] | None:
        """The rooms that are there. None: nobody knows now."""

    def state(self) -> str:
        """"on", "away", or "own"."""


class Own:
    name, voices = "own", False

    def open(self, room: str) -> bool:
        return True

    def sure(self) -> bool:
        return True

    def seat(self, room: str, who: str, speaks: bool) -> dict | None:
        return None

    def let(self, room: str, who: str, speaks: bool) -> bool:
        return True

    def close(self, room: str) -> bool:
        return True

    def rooms(self) -> set[str] | None:
        return set()

    def state(self) -> str:
        return "own"


class LiveKit:
    name, voices = "livekit", True

    def __init__(self, k: livekit.Keys, server: livekit.Server | None = None) -> None:
        self.k, self.server = k, server or livekit.Server(k)
        self.until = 0.0  # so long it rests
        self.good = -SURE  # when it answered last

    def _ask(self, what, *args):  # noqa: ANN001, ANN002, ANN202
        """The answer, or None when the server is away: one waits for it, the others of the class do not."""
        if time.monotonic() < self.until:
            return None
        try:
            said = what(*args)
            self.good = time.monotonic()
            return said
        except livekit.Away as e:
            self.until, self.good = time.monotonic() + REST, -SURE
            log.warning("LiveKit is away, the classes have the own line: %s", e)
            return None

    def open(self, room: str) -> bool:
        return self._ask(lambda: (self.server.make(room), True)[1]) is True

    def sure(self) -> bool:
        return time.monotonic() - self.good < SURE

    def seat(self, room: str, who: str, speaks: bool) -> dict | None:
        return {"url": self.k.outside, "token": livekit.person_pass(self.k, room, who, speaks), "seconds": livekit.TO_COME_IN}

    def let(self, room: str, who: str, speaks: bool) -> bool:
        return self._ask(self.server.let, room, who, speaks) is not None

    def close(self, room: str) -> bool:
        return self._ask(lambda: (self.server.end(room), True)[1]) is True

    def rooms(self) -> set[str] | None:
        return self._ask(self.server.rooms)

    def state(self) -> str:
        return "away" if time.monotonic() < self.until else "on"


OWN = Own()
_lock = threading.Lock()
_made: tuple[livekit.Keys, LiveKit] | None = None
_said = False


def line() -> Line:
    """The way that the settings name now. Settings that are not whole never stop a class: it gets the own line, and the log and the page of UAvatar's admin say so."""
    global _made, _said
    if os.environ.get("SCHOOL_LINE", "own").strip().lower() != "livekit":
        return OWN
    if (k := livekit.keys()) is None:
        if not _said:
            _said = True
            log.error("SCHOOL_LINE is livekit, but its settings are not whole. The classes have the own line")
        return OWN
    with _lock:
        if _made is None or _made[0] != k:
            _made = (k, LiveKit(k))
        return _made[1]


def wanted() -> str:
    """What the settings ask for, also when it cannot be given."""
    return "livekit" if os.environ.get("SCHOOL_LINE", "own").strip().lower() == "livekit" else "own"
