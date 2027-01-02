"""The cards of Modal for the live faces of the classes: the provider "modal" of places.py.

This service has no key and no program of Modal. It asks a program of module 1 (trainer/gpu/class_card.py), which runs in module 1's own Python and only as long as this
service: when this one ends or dies, its input closes, and every card that it started ends. Nothing starts here without the switch and the limits of places.py, and the program asks
on its side for the owner's limit of the month and for a trial of a live class that has passed.

The address of a ready card is a port on this computer. So module 1's service, which draws the class with it, has to run on the same computer as this one.

Tried only with the made-up Modal of module 1's tests (trainer/tests/fake_modal), never with a card.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from school.settings import REPO

from . import money
from .proof import trainer_python

PATIENCE = 100  # seconds for one answer: Modal's own list can take half a minute on a busy computer


def command() -> list[str]:
    """MACHINES_CARDS: another program, only for the tests."""
    if own := os.environ.get("MACHINES_CARDS"):
        return json.loads(own)
    return [str(trainer_python()), "-X", "utf8", "-m", "trainer.gpu.class_card", "serve"]


class Modal:
    practice, start_s = False, 240  # the face was ready after 192 to 217 seconds in a call of the website with what was compiled before; a first start compiles for ten minutes

    def __init__(self) -> None:
        self._lock, self._program, self._said = threading.Lock(), None, queue.Queue()

    # --- whether there is anything to ask ---
    @staticmethod
    def _folder() -> Path:
        return money.trainer_data() / "rented/modal"

    def can(self) -> bool:
        """Module 1 is on this computer, and a trial of ten minutes was good. Without it the admin cannot choose this provider."""
        try:
            good = json.loads((self._folder() / "class-trial.json").read_text("utf-8")).get("good") is True
        except (OSError, ValueError, AttributeError):
            good = False
        return good and (bool(os.environ.get("MACHINES_CARDS")) or trainer_python().is_file() and (REPO / "trainer/gpu/class_card.py").is_file())

    def _unfinished(self) -> bool:
        """A card of which nobody has confirmed the end: also one of an earlier run of this service."""
        for file in (self._folder() / "classes").glob("*.json"):
            try:
                if not json.loads(file.read_text("utf-8")).get("confirmed"):
                    return True
            except (OSError, ValueError, AttributeError):
                return True
        return False

    # --- the four words ---
    def start(self, place: str, longest_s: int, silent_s: int) -> None:
        self._ask({"start": place, "longest_s": longest_s, "silent_s": silent_s})

    def stop(self, place: str) -> None:
        self._ask({"stop": place})

    def running(self) -> "dict[str, Card]":
        from .places import Card  # not above: places.py takes this file in, whichever of the two is asked for first

        if not (self._program and self._program.poll() is None) and not self._unfinished():
            return {}  # nothing was ever started, or everything has ended: no program is needed to say so
        return {n: Card(c["state"], c["address"]) for n, c in self._ask({"running": True})["cards"].items()}

    # --- the program of module 1 ---
    def _ask(self, what: dict) -> dict:
        """Raises OSError with its reason, so that a round over the places ends and the next one tries again."""
        with self._lock:
            if not (self._program and self._program.poll() is None):
                self._begin()
            try:
                self._program.stdin.write(json.dumps(what) + "\n")
                self._program.stdin.flush()
                said = self._said.get(timeout=PATIENCE)
            except (OSError, ValueError, queue.Empty) as e:
                self._end()
                raise OSError(f"the program for the cards did not answer ({type(e).__name__})") from None
            if said is None:
                self._end()
                raise OSError("the program for the cards has ended")
        if "problem" in said:
            raise OSError(said["problem"])
        return said

    def _begin(self) -> None:
        self._said = said = queue.Queue()
        self._program = program = subprocess.Popen(command(), cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        def reads() -> None:
            for line in program.stdout:
                if line.startswith("{"):
                    said.put(json.loads(line))
            said.put(None)

        threading.Thread(target=reads, name="machines-cards", daemon=True).start()

    def _end(self) -> None:
        """Its input closes, so its cards end. One that does not go is ended."""
        program, self._program = self._program, None
        if program is None:
            return
        try:
            program.stdin.close()
        except OSError:
            pass

        def later() -> None:
            end = time.monotonic() + 60
            while program.poll() is None and time.monotonic() < end:
                time.sleep(0.5)
            if program.poll() is None:
                program.kill()

        threading.Thread(target=later, daemon=True).start()
