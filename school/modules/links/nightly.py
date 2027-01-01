"""What this module does at night (school/keeper.py finds it by itself): the lists of the schools whose program gives them by itself."""
from __future__ import annotations

from datetime import datetime

from . import marks, runs


def run(at: datetime) -> dict:
    return {"lists": runs.night(at), "marks": marks.night(at)}
