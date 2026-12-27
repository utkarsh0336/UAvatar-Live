""""Check now" for the rented GPU: module 1's own proof, which only reads Modal's lists (apps, containers, volumes) and says whether anything runs.

    python -m trainer gpu proof     (trainer/gpu/__main__.py of module 1; nothing is started, stopped or changed)

That is the one thing of this module that reaches a cloud, and only when our admin with the second factor asks for it on the page. A stand-in on a PC
gets a practice proof instead, marked as practice. One at a time, at most once a minute, ended after three minutes. What the proof prints is never logged
or kept: only "nothing runs" yes or no, how many apps and containers, and when.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from school.settings import REPO

from . import money

LONGEST = 180  # seconds
AGAIN_AFTER = 60  # seconds between two proofs
_lock = threading.Lock()
_now: dict = {"running": False}
_last: dict | None = None
_ended_at = 0.0


def trainer_python() -> Path:
    """The Python of module 1's service (trainer/prepare.py: big("envs/service"))."""
    big = Path(os.environ.get("UAVATAR_TRAINER_BIG") or money.trainer_data())
    return big / "envs/service" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def command() -> list[str] | None:
    """The command of module 1, or None while its rented GPU is not on this copy yet. MACHINES_PROOF: another command, only for the tests."""
    if own := os.environ.get("MACHINES_PROOF"):
        return json.loads(own)
    if not (REPO / "trainer/gpu/__main__.py").is_file() or not trainer_python().is_file():
        return None
    return [str(trainer_python()), "-m", "trainer.gpu", "proof"]


def state() -> dict:
    """What the page shows: running, or the last result."""
    return dict(_now) | {"last": _last}


def last() -> dict | None:
    return _last


def start(real: bool) -> dict:
    """Begins a proof in the background and comes back at once. `real` False: the practice proof of a stand-in, no cloud at all."""
    global _now
    with _lock:
        if _now["running"]:
            return state()
        if time.monotonic() - _ended_at < AGAIN_AFTER and _last is not None:
            return state() | {"why": "too_often"}
        words = command() if real else None
        if real and words is None:
            return state() | {"why": "proof_not_there"}
        _now = {"running": True, "practice": not real, "began": datetime.now().isoformat(timespec="seconds")}
    threading.Thread(target=_run, args=(words,), name="machines-proof", daemon=True).start()
    return state()


def _run(words: list[str] | None) -> None:
    global _now, _last, _ended_at
    if words is None:  # practice: Modal's lists as they would look when nothing runs; invented, and said so
        time.sleep(1.5)
        said = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "nothing_runs": True, "apps": 0, "containers": 0, "practice": True}
    else:
        said = _real(words)
    with _lock:
        _last, _now, _ended_at = said, {"running": False}, time.monotonic()


def _real(words: list[str]) -> dict:
    at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        done = subprocess.run(words, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=LONGEST,
                              env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return {"at": at, "nothing_runs": None, "why": "proof_too_long", "practice": False}
    except OSError:
        return {"at": at, "nothing_runs": None, "why": "proof_failed", "practice": False}
    found = _json(done.stdout)
    if not isinstance(found, dict) or "nothing_runs" not in found:
        return {"at": at, "nothing_runs": None, "why": "proof_failed", "practice": False}
    return {"at": str(found.get("at") or at), "nothing_runs": bool(found["nothing_runs"]), "apps": len(found.get("apps_running") or []),
            "containers": int(found.get("containers") or 0), "practice": False}


def _json(text: str) -> object:
    """The JSON that the proof prints last; nothing else of its output is kept."""
    start = text.find("{")
    while start >= 0:
        try:
            return json.loads(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
    return None


def _reset() -> None:
    """Only for the tests."""
    global _now, _last, _ended_at
    with _lock:
        _now, _last, _ended_at = {"running": False}, None, 0.0
