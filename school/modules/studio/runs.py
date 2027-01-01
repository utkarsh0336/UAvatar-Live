"""A real training of one avatar: which approval is open, what of its limit is left, and how it begins or goes on in module 1.

The limit belongs to the approval, not to one run: pictures and voices, the training, a part that is made again and a run that goes on after a break all take from the same rupees.
Module 1 holds the rest as the wall of each run and ends it there (trainer/jobs/ledger.py). Without an open approval everything of the studio runs in practice, for free.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from school.problems import Refused

from . import trainer

WORKING = ("checking", "training")
OPEN = "state = 'yes' and limit_inr is not null and ended_at is null"


def used(a: dict | None, r: dict) -> float:
    """Rupees that module 1 counted at this place since the yes, also of a run that broke off."""
    if not a or not r.get("began_at"):
        return 0.0
    since = r["began_at"] - timedelta(seconds=1)
    return sum(float(c.get("inr") or 0) for c in a.get("costs", []) if c.get("place") == r["place"] and datetime.fromisoformat(str(c["began"]).replace("Z", "+00:00")) >= since)


def left(a: dict | None, r: dict) -> float:
    return r["limit_inr"] - used(a, r)


def where(a: dict, r: dict | None) -> dict:
    """Where the next run of this avatar works, and what it may cost. Without an open approval it is always practice, whatever module 1 did the last time."""
    if not r:
        if a.get("state") in ("second_yes", "ready") and not a.get("practice"):  # practice would put a stand-in in the place of something real
            raise Refused(409, "This avatar was really trained. A part of it is made again only with UAvatar's yes.", "Ask for the real training again.", code="yes_needed")
        return {"place": "practice"}
    rest = int(left(a, r))
    if rest < 1:
        raise Refused(409, "The limit that UAvatar gave for this avatar is used up.", "Ask for the real training again.", code="limit_used")
    return {"place": r["place"], "limit_inr": rest}


def begin(t: trainer.Trainer, trainer_id: str, r: dict) -> bool:
    """Whatever is next for this avatar at the place of the approval. False: nothing can work now, because the maker has to look at the pictures and choose the voice first."""
    a = t.avatar(trainer_id)
    if a["state"] in WORKING:
        raise Refused(409, "This avatar is being made already.", "Wait until it is finished, or stop it.", code="run_going")
    how, broken = where(a, r), a["state"] in ("stopped", "failed")
    try:  # first the pictures and the four voices: what practice made does not count at a real place
        t.run(trainer_id, "check", how)
        return True
    except Refused as no:
        if no.problem.code not in ("all_checked", "trainer_state", "first_stopped"):
            raise
    if broken:
        t.run(trainer_id, "go-on", how | {"gpus": 1})
        return True
    if not (a.get("yes") or {}).get("first"):
        return False
    try:
        t.run(trainer_id, "train", how | {"gpus": 1})
    except Refused as no:
        if no.problem.code != "all_made" or r["place"] != "practice":
            raise
        part = next((p for p in a["parts"] if p["at"] == "second" and p.get("again", 0) < p.get("most_again", 3)), None)
        if not part:  # a try of the whole way on an avatar that is finished in practice: one part is made again
            raise
        t.run(trainer_id, "verdict", {"part": part["id"], "word": "again", "wrong": "", "start": False})
        t.run(trainer_id, "train", how | {"gpus": 1})
    return True
