""""Look at Modal's lists" for the rented GPU: module 1's own proof, which only reads Modal's lists (apps, containers, volumes) and says whether anything runs.

    python -m trainer.gpu proof     (trainer/gpu/__main__.py of module 1; nothing is started, stopped or changed)
    python -m trainer.gpu spent     (the same way: Modal's bill of this month beside the ledger, so that the money counter is module 1's own sum)

That is the one thing of this module that reaches a cloud, and only when our admin with the second factor asks for it on the page. One at a time, at most once a
minute, ended after ten minutes. An end without a clear "nothing runs" counts as "something may still run" (modal.py). What the proof prints is never logged or kept: only "nothing runs" yes or no, how many apps and containers, and when.
The bill stays in the memory of this service and goes nowhere but into the counter of our admin (money.py).

A stand-in on a PC gets a practice look instead, marked as practice. PRACTICE and REAL are two separate things: what one finds never reaches the other.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from school.settings import REPO

from . import modal, money

LONGEST = 600  # seconds: when something runs, module 1 asks up to six times, and on a busy PC one call of Modal's command alone can take half a minute
AGAIN_AFTER = 60  # seconds between two looks


def trainer_python() -> Path:
    """The Python of module 1's service (trainer/prepare.py: big("envs/service"))."""
    return money.big() / "envs/service" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def command(word: str = "proof") -> list[str] | None:
    """The command of module 1, or None while its rented GPU is not on this copy yet. MACHINES_PROOF and MACHINES_SPENT: another command, only for the tests."""
    if own := os.environ.get(f"MACHINES_{word.upper()}"):
        return json.loads(own)
    if os.environ.get("MACHINES_PROOF"):  # one is a stand-in: then nothing else reaches the cloud either
        return None
    if not (REPO / "trainer/gpu/__main__.py").is_file() or not trainer_python().is_file():
        return None
    return [str(trainer_python()), "-m", "trainer.gpu", word]


class Looker:
    """One world: the real one of our admin, or the practice of a stand-in."""

    def __init__(self, real: bool) -> None:
        self.real, self._lock = real, threading.Lock()
        self._reset()

    def _reset(self) -> None:
        self.began = ""  # while it looks
        self.last: dict | None = None
        self.bill: dict | None = None
        self.ended = 0.0

    def state(self) -> dict:
        """What the page shows: running, or the last result."""
        last = self.last or ({**kept, "practice": False} if self.real and (kept := modal.keep.read(modal.FILE).get("asked")) else None)
        return {"running": bool(self.began), "practice": not self.real, "last": last}

    def start(self, after: Callable[[], object] = lambda: None) -> str:
        """Begins to look in the background and comes back at once. Not begun: says why. `after`: what follows when it has ended."""
        with self._lock:
            if self.began:
                return ""
            if self.last is not None and time.monotonic() - self.ended < AGAIN_AFTER:
                return "too_often"
            if self.real and command() is None:
                return "proof_not_there"
            self.began = datetime.now().isoformat(timespec="seconds")
        threading.Thread(target=self._run, args=(after,), name="machines-proof", daemon=True).start()
        return ""

    def _run(self, after: Callable[[], object]) -> None:
        said: dict = {"at": _now(), "nothing_runs": None, "why": "proof_failed", "practice": not self.real}
        bill = None
        try:
            if self.real:
                said = _real(command() or [])
                modal.remember({k: v for k, v in said.items() if k != "practice"})
                bill = _bill() if said["nothing_runs"] is not None else None
            else:  # Modal's lists as they would look when nothing runs; invented, and said so
                time.sleep(1.5)
                said = {"at": _now(), "nothing_runs": True, "apps": 0, "containers": 0, "practice": True}
        finally:
            with self._lock:
                self.last, self.bill, self.ended = said, bill or self.bill, time.monotonic()
            try:
                after()  # the page learns the new state together with the result, not half a minute later
            finally:
                self.began = ""


REAL, PRACTICE = Looker(True), Looker(False)


def of(real: bool) -> Looker:
    return REAL if real else PRACTICE


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def _copy() -> Iterator[dict[str, str]]:
    """Module 1's command gets a copy of its ledger and its limits: in a new month its proof begins a new, empty ledger over the old one, and this page only looks."""
    with tempfile.TemporaryDirectory(prefix="machines-look-", ignore_cleanup_errors=True) as place:
        there = Path(place) / "rented/modal"
        there.mkdir(parents=True)
        for name in ("ledger.json", "walls.json"):
            if (own := money.folder() / name).is_file():
                shutil.copyfile(own, there / name)
        yield {"UAVATAR_TRAINER_DATA": place, "UAVATAR_TRAINER_BIG": str(money.big())}


def _ask(words: list[str], seconds: float) -> object:
    """The JSON that a command of module 1 prints. Its input is closed: the service itself waits on its own input for the end of the app, and on Windows a child
    that inherits it hangs until then."""
    with _copy() as place:
        done = subprocess.run(words, cwd=REPO, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds,
                              env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"} | place, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return _json(done.stdout)


def _real(words: list[str]) -> dict:
    at = _now()
    try:
        found = _ask(words, LONGEST)
    except subprocess.TimeoutExpired:
        return {"at": at, "nothing_runs": None, "why": "proof_too_long", "practice": False}
    except (OSError, ValueError, IndexError):
        return {"at": at, "nothing_runs": None, "why": "proof_failed", "practice": False}
    if not isinstance(found, dict) or not isinstance(found.get("nothing_runs"), bool):
        return {"at": at, "nothing_runs": None, "why": "proof_failed", "practice": False}
    apps, boxes = found.get("apps_running"), found.get("containers")
    return {"at": str(found.get("at") or at)[:19], "nothing_runs": found["nothing_runs"], "apps": len(apps) if isinstance(apps, list) else 0,
            "containers": boxes if isinstance(boxes, int) else 0, "practice": False}


def _bill() -> dict | None:
    """Modal's bill of this month as module 1 reads it. Without an answer the counter goes on with the ledger alone."""
    if not (words := command("spent")):
        return None
    try:
        found = _ask(words, 90)
        return {"at": _now(), "month": f"{datetime.now():%Y-%m}", "all": float(found["bill_this_month"]), "volumes": float(found["of_it_volumes"])}  # type: ignore[index]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError):
        return None


def _json(text: str) -> object:
    """The JSON that the command prints last; nothing else of its output is kept."""
    start = text.find("{")
    while start >= 0:
        try:
            return json.loads(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
    return None


def _reset() -> None:
    """Only for the tests."""
    for looker in (REAL, PRACTICE):
        with looker._lock:
            looker._reset()
