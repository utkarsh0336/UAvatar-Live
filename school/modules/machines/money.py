"""The rented GPU of module 1, read from its private files on this PC: which runs are open, and the money counter.

Only read, at the moment of the question: never written, never sent, never logged, never kept in the database. Module 1 writes the ledger
(trainer/gpu/cloud.py: `ledger.json` and the owner's dollar walls in `walls.json`, both in <private>/rented/modal, outside git).

The sum is the one that module 1 counts against its wall (its page "Talk with Eitan" shows the same): the work, and the storage of the Volumes until now and
still to come until they are deleted as planned. It is counted by module 1's own functions (module1.py), with the price of storage out of its own newest proof.
Modal's bill, when our admin had it looked at (proof.py), counts as module 1 counts it: the larger of the bill and the ledger.

The numbers go only to UAvatar's admin with the second factor. A stand-in on a PC sees the practice numbers below, invented and marked as practice.
"""
from __future__ import annotations

import json
import math
import os
import time
from datetime import datetime
from pathlib import Path

from . import module1

GRACE = 360  # seconds after its deadline before a run counts as too long: module 1 itself waits 60 + 300 for a run to end (cloud._follow)
NEAR, VERY_NEAR = 0.80, 0.95  # of the month's wall: an alarm, then an urgent one
# Invented, for the stand-in in practice: never the owner's numbers.
PRACTICE = {"work": 4.8, "storage": 0.9, "storage_to_come": 0.3, "wall": 40.0}


def trainer_data() -> Path:
    """The private folder of module 1 on this PC (trainer/settings.py: data)."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def big() -> Path:
    """Where module 1 keeps its models and Python environments (trainer/settings.py: big)."""
    if here := os.environ.get("UAVATAR_TRAINER_BIG"):
        return Path(here)
    own = trainer_data()
    return Path.home() / "UAvatar-trainer" if "onedrive" in str(own).lower() else own


def folder() -> Path:
    return trainer_data() / "rented/modal"


def _number(value: object) -> float:
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    return n if math.isfinite(n) and n >= 0 else 0.0


def ledger() -> tuple[str, dict | None]:
    """("none", None): module 1 has rented nothing yet. ("ok", the book). ("broken", None): there is one, and it cannot be read; then nothing is guessed."""
    file = folder() / "ledger.json"
    for wait in (0.05, 0.2, 0):  # module 1 may exchange the file at this moment
        try:
            book = json.loads(file.read_text("utf-8"))
        except FileNotFoundError:
            return "none", None
        except (OSError, ValueError):
            time.sleep(wait)
            continue
        fits = isinstance(book, dict) and all(isinstance(book.get(kind), list) and all(isinstance(e, dict) for e in book[kind]) for kind in ("steps", "practice"))
        return ("ok", book) if fits else ("broken", None)
    return "broken", None


def _lines(book: dict | None) -> list[dict]:
    return [e for kind in ("steps", "practice") for e in book[kind]] if book else []


def runs(book: dict | None, now: datetime | None = None) -> list[dict]:
    """The lines that are still open: a run at work, or one whose end was never proven. `over`: longer than its deadline. Never an amount."""
    now = now or datetime.now()
    out = []
    for n, e in enumerate(_lines(book)):
        if not e.get("open"):
            continue
        try:
            began = datetime.strptime(str(e.get("began", "")), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            began = None
        limit = _number(e.get("deadline_s"))
        seconds = (now - began).total_seconds() if began else None
        out.append({"id": str(e.get("id") or n), "step": str(e.get("step") or e.get("word") or ""), "began": began.isoformat() if began else None,
                    "seconds": round(seconds) if seconds is not None else None, "limit": round(limit), "over": seconds is None or seconds > limit + GRACE})
    return out


def proven_ended(book: dict | None) -> set[str]:
    """The lines that module 1 has closed. It does so only after Modal's own lists showed that nothing runs (cloud._run, _follow, _settle_lost)."""
    return {str(e.get("id")) for e in _lines(book) if not e.get("open") and (e.get("nothing_runs") is True or e.get("lost") is True or (e.get("proof") or {}).get("nothing_runs") is True)}


def last_proof(book: dict | None) -> dict | None:
    """The newest proof that module 1 wrote after a run and that got an answer: did Modal's own lists show that nothing runs?"""
    proofs = [p for e in _lines(book) if isinstance(p := e.get("proof"), dict) and p.get("at") and isinstance(p.get("nothing_runs"), bool)]
    best = max(proofs, key=lambda p: str(p["at"]), default=None)
    return {"at": str(best["at"]), "nothing_runs": best["nothing_runs"], "apps": len(best.get("apps_running") or []), "containers": int(_number(best.get("containers")))} if best else None


def _storage_price(book: dict, days: int) -> float | None:
    """Dollars for a GiB in a month, out of module 1's newest proof: it wrote there what each Volume holds and costs a day."""
    for e in sorted((e for e in _lines(book) if isinstance(e.get("proof"), dict)), key=lambda e: str(e["proof"].get("at", "")), reverse=True):
        volumes = [v for v in e["proof"].get("volumes") or [] if isinstance(v, dict) and _number(v.get("gib")) and _number(v.get("dollars_a_day"))]
        if volumes:
            return sum(_number(v["dollars_a_day"]) for v in volumes) / sum(_number(v["gib"]) for v in volumes) * days
    return None


def _wall(cloud: object) -> float | None:
    """The owner's wall for the month, read at every use as module 1 does; without a readable file nothing of module 1 starts."""
    try:
        wall = cloud.walls()["MONTH"]  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - cloud.NoWalls, in one word: there is no limit to count against
        return None
    return wall if wall > 0 else None


def money(practice_numbers: bool, now: datetime | None = None, bill: dict | None = None) -> dict:
    """Spent and left this month, and how near the wall that is. `practice_numbers`: the invented ones of a stand-in, never the owner's.
    `bill`: what Modal's own bill said when our admin had it looked at: {"at", "month", "all", "volumes"}."""
    now = now or datetime.now()
    month = f"{now:%Y-%m}"
    if practice_numbers:
        work, stored, to_come, wall = (PRACTICE[k] for k in ("work", "storage", "storage_to_come", "wall"))
        return _sum({"practice": True, "month": month, "open": 0}, work, stored, to_come, wall)
    said: dict = {"practice": False, "month": month, "open": 0}
    state, book = ledger()
    if book is None:
        return said | {"there": False, "why": "no_ledger" if state == "none" else "ledger_broken"}
    if book.get("month") != month:  # module 1 opens a new book with its next run; the old one says nothing about this month
        return said | {"there": False, "why": "other_month", "month": str(book.get("month", ""))[:7]}
    try:
        cloud = module1.cloud()
        work, volumes = float(cloud.counted(book)), 0.0
        there = cloud.stored_since(book)
        price = _storage_price(book, cloud.A_MONTH_DAYS)
        storage = cloud.storage(book, price, now) if there and price is not None else {"so_far": 0.0, "to_come": 0.0}
        if bill and bill.get("month") == month:
            volumes = _number(bill.get("volumes"))
            work = max(_number(bill.get("all")) - volumes, work)  # as cloud.spent
        if not all(math.isfinite(n) and n >= 0 for n in (work, *storage.values())):
            raise ValueError
    except ImportError:
        return said | {"there": False, "why": "no_module1"}
    except Exception:  # noqa: BLE001 - a line that module 1's own functions cannot count: said, never guessed
        return said | {"there": False, "why": "ledger_broken"}
    said |= {"open": len(runs(book, now)), "bill_at": bill["at"] if bill and bill.get("month") == month else None}
    if there and price is None:  # the Volumes cost something, and nobody here knows how much: then no "left" that is too high
        return _sum(said, work, None, None, None) | {"why": "no_storage_price"}
    return _sum(said, work, max(volumes, storage["so_far"]), storage["to_come"], _wall(cloud))  # as cloud.stored_dollars


def _sum(said: dict, work: float, stored: float | None, to_come: float | None, wall: float | None) -> dict:
    spent = work + (stored or 0) + (to_come or 0)
    said = {"there": True, "this_month": True} | said | {"work": round(work, 2), "storage": None if stored is None else round(stored, 2),
                                                         "storage_to_come": None if to_come is None else round(to_come, 2), "spent": round(spent, 2)}
    if wall is None:
        return said | {"left": None, "share": None, "why": "no_walls"}
    share = min(1.0, spent / wall)
    return said | {"left": round(max(0.0, wall - spent), 2), "share": round(share, 3), "why": "very_near" if share >= VERY_NEAR else "near" if share >= NEAR else ""}


def nearness(now: datetime | None = None, bill: dict | None = None) -> str | None:
    """For the watch, without a person: "", "near" or "very_near"; None: nobody can say it now. No number leaves this function."""
    why = money(False, now, bill)["why"]
    return why if why in ("", "near", "very_near") else "" if why == "other_month" else None
