"""What is known about our rented machines at Modal. It only looks: into module 1's ledger on this PC, and at the answers of Modal's own lists that our admin
asked for (proof.py). One rule stands above all others here, because a forgotten machine costs money every minute:

    "Something may still run" stays, urgent, until a REAL look at Modal's lists says that nothing runs.

A real look is one of our admin (proof.py), or module 1's own proof after a run (its ledger). A look that failed, a ledger that cannot be read any more, a new
ledger of a new month and the practice of a stand-in never clear it. What is known is kept in modal.json (keep.py), so that a new start does not forget it either.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import keep, money

FILE = "modal.json"
LATELY = 15 * 60  # seconds: so long an answer of Modal's lists counts as "asked a short while ago"
_lock = threading.Lock()


@dataclass
class Facts:
    ledger: str  # none, ok, broken
    runs: list[dict] = field(default_factory=list)  # the open lines of the ledger, without an amount
    may_run: dict | None = None  # {"why": run_too_long | something_runs | end_not_proven | look_unclear, "since": when it was first known, "at", "ids": the lines of the ledger}
    answered: dict | None = None  # the newest real look that got an answer
    asked: dict | None = None  # the newest real look of our admin, also one that failed


def _when(text: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(text)).replace(tzinfo=None, microsecond=0)
    except ValueError:
        return None


def remember(look: dict) -> None:
    """A real look at Modal's lists has ended (proof.py). One without a clear answer says nothing good: until a clear one comes, something may still run."""
    with _lock:
        kept = keep.read(FILE)
        kept["asked"] = look
        if look.get("nothing_runs") is not None:
            kept["answered"] = look
        elif not kept.get("may_run"):
            kept["may_run"] = {"why": "look_unclear", "since": datetime.now().replace(microsecond=0).isoformat(), "at": look["at"], "ids": []}
        keep.write(FILE, kept)


def facts(now: datetime | None = None) -> Facts:
    now = (now or datetime.now()).replace(microsecond=0)
    with _lock:
        kept = keep.read(FILE)
        state, book = money.ledger()
        said = Facts(ledger=state, runs=money.runs(book, now), asked=kept.get("asked"))
        looks = [p for p in (kept.get("answered"), money.last_proof(book)) if p and p.get("nothing_runs") is not None and _when(p.get("at"))]
        # the newest one counts; of two in the same second the one that saw something
        said.answered = max(looks, key=lambda p: (_when(p["at"]), not p["nothing_runs"]), default=None)
        nothing = _when(said.answered["at"]) if said.answered and said.answered["nothing_runs"] else None

        before, open_before = kept.get("may_run") or {}, kept.get("open") or {}
        ended = money.proven_ended(book)  # module 1 closes a line only after its own proof
        known = {"why": "", "at": now, "ids": []}  # `at`: a look that clears this has to come after it
        for run in said.runs:
            end = _when(run["began"]) + timedelta(seconds=run["limit"]) if run["began"] else _when(before.get("since")) or now
            if run["over"] and not (nothing and nothing >= end):  # a look after its limit found nothing: then only its line is still open
                known = {"why": "run_too_long", "at": max(end, known["at"]) if known["why"] else end, "ids": [*known["ids"], run["id"]]}
        if not known["why"] and said.answered and not said.answered["nothing_runs"] and all(run["over"] for run in said.runs):  # no run within its limit explains it
            known = {"why": "something_runs", "at": _when(said.answered["at"]), "ids": []}
        here = {run["id"] for run in said.runs}
        for old in (before, {"why": "end_not_proven"} | open_before if open_before else {}):  # the sign is gone; is there a proof that the run is gone too?
            left = [i for i in old.get("ids", []) if i not in ended and i not in here]
            if not known["why"] and old and not (nothing and nothing >= (_when(old.get("at")) or now)) and (left or not old.get("ids")):
                known = {"why": old["why"], "at": _when(old.get("at")) or now, "ids": left}
        if known["why"]:
            said.may_run = {"why": known["why"], "since": before.get("since") or now.isoformat(), "at": known["at"].isoformat(), "ids": known["ids"]}

        after = {k: v for k, v in kept.items() if k not in ("may_run", "open")}
        if said.may_run:
            after["may_run"] = said.may_run
        if said.runs:
            after["open"] = {"at": now.isoformat(), "ids": sorted(here)}
        if {**after, "open": after.get("open", {}).get("ids")} != {**kept, "open": (kept.get("open") or {}).get("ids")} or said.runs:
            keep.write(FILE, after)
        return said


def lately(look: dict | None, now: datetime | None = None) -> bool:
    at = _when((look or {}).get("at"))
    return at is not None and abs(((now or datetime.now()) - at).total_seconds()) <= LATELY
