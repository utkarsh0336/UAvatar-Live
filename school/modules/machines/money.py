"""The rented GPU of module 1, read from its private ledger on this PC: what runs, since when, and the money counter.

Only read, at the moment of the question: never written, never sent, never logged, never kept in the database. Module 1 writes the ledger
(trainer/gpu/cloud.py: `ledger.json` and the owner's dollar walls in `walls.json`, both in <private>/rented/modal, outside git).
No call to Modal: what Modal's own bill says is shown by module 1 itself (`python -m trainer gpu spent`).

The numbers go only to UAvatar's admin with the second factor. A stand-in on a PC sees the practice numbers below, invented and marked as practice.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
from pathlib import Path

GRACE = 360  # seconds after its deadline before a run counts as too long: module 1 itself waits 60 + 300 for a run to end (cloud._follow)
NEAR, VERY_NEAR = 0.80, 0.95  # of the month's wall: an alarm, then an urgent one
# Invented, for the stand-in in practice: never the owner's numbers.
PRACTICE = {"month": "", "start": 0.0, "steps": [{"id": "practice-a", "step": "a", "dollars": 4.2, "began": "", "deadline_s": 900, "open": False}],
            "practice": [{"id": "practice-fill", "dollars": 0.6, "open": False}]}
PRACTICE_WALL = 40.0


def trainer_data() -> Path:
    """The private folder of module 1 on this PC (trainer/settings.py: data)."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def folder() -> Path:
    return Path(os.environ.get("MACHINES_MODAL_FOLDER") or trainer_data() / "rented/modal")


def _number(value: object) -> float:
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    return n if math.isfinite(n) and n >= 0 else 0.0


def ledger(place: Path | None = None) -> dict | None:
    """The book of module 1, or None when there is none (or it cannot be read: then nothing is guessed)."""
    try:
        book = json.loads(((place or folder()) / "ledger.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(book, dict):
        return None
    book.setdefault("steps", [])
    book.setdefault("practice", [])
    return book if isinstance(book["steps"], list) and isinstance(book["practice"], list) else None


def month_wall(place: Path | None = None) -> float | None:
    """The owner's wall for the month, read at every use and given to nobody but money() below."""
    file = Path(os.environ.get("TRAINER_MODAL_WALLS") or (place or folder()) / "walls.json")
    try:
        wall = float(json.loads(file.read_text("utf-8"))["month"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return wall if math.isfinite(wall) and wall > 0 else None


def _lines(book: dict) -> list[dict]:
    return [e for kind in ("steps", "practice") for e in book.get(kind, []) if isinstance(e, dict)]


def counted(book: dict) -> float:
    """As module 1 counts (cloud.counted): the bill when the book was opened, every step and every practice; an open line with its whole reservation."""
    return _number(book.get("start")) + sum(_number(e.get("reserved", e.get("dollars")) if e.get("open") else e.get("dollars")) for e in _lines(book))


def runs(book: dict | None, now: datetime | None = None) -> list[dict]:
    """The lines that are still open: a run at work, or one whose end was never proven. `over`: longer than its deadline."""
    now = now or datetime.now()
    out = []
    for e in _lines(book or {}):
        if not e.get("open"):
            continue
        try:
            began = datetime.strptime(str(e.get("began", "")), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            began = None
        limit = _number(e.get("deadline_s"))
        seconds = (now - began).total_seconds() if began else None
        out.append({"step": str(e.get("step") or e.get("word") or ""), "began": began.isoformat() if began else None, "seconds": round(seconds) if seconds is not None else None,
                    "limit": round(limit), "over": seconds is None or seconds > limit + GRACE})
    return out


def last_proof(book: dict | None) -> dict | None:
    """The newest proof that module 1 wrote after a run: did Modal's own lists show that nothing runs?"""
    best = None
    for e in _lines(book or {}):
        proof = e.get("proof")
        if isinstance(proof, dict) and "nothing_runs" in proof and (best is None or str(proof.get("at", "")) > str(best.get("at", ""))):
            best = proof
    return {"at": str(best.get("at", "")), "nothing_runs": bool(best["nothing_runs"])} if best else None


def money(practice_numbers: bool, now: datetime | None = None) -> dict:
    """Spent and left this month, and how near the wall that is. `practice_numbers`: the invented ones of a stand-in, never the owner's."""
    now = now or datetime.now()
    if practice_numbers:
        book, wall = PRACTICE | {"month": f"{now:%Y-%m}"}, PRACTICE_WALL
    else:
        book, wall = ledger(), month_wall()
    if book is None:
        return {"there": False, "practice": practice_numbers, "why": "no_ledger"}
    spent = round(counted(book), 2)
    said = {"there": True, "practice": practice_numbers, "month": str(book.get("month", "")), "this_month": str(book.get("month", "")) == f"{now:%Y-%m}", "spent": spent,
            "open": len(runs(book, now))}
    if wall is None:
        return said | {"left": None, "share": None, "why": "no_walls"}
    share = min(1.0, spent / wall)
    return said | {"left": round(max(0.0, wall - spent), 2), "share": round(share, 3), "why": "very_near" if share >= VERY_NEAR else "near" if share >= NEAR else ""}


def nearness(now: datetime | None = None) -> str:
    """For the watch, without a person: "", "near" or "very_near". No number leaves this function."""
    book, wall = ledger(), month_wall()
    if book is None or wall is None or str(book.get("month", "")) != f"{(now or datetime.now()):%Y-%m}":
        return ""
    share = counted(book) / wall
    return "very_near" if share >= VERY_NEAR else "near" if share >= NEAR else ""
