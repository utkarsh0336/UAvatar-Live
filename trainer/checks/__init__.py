"""The checks: one function for each line of trainer/data/checks.json. The limits come from there."""
from __future__ import annotations

from functools import cache

from ..contract import Check, Limit
from ..lists import load


@cache
def limit(what: str, name: str) -> Limit:
    return Limit(**next(c["limit"] for c in load("checks")["checks"] if (c["what"], c["name"]) == (what, name)))


def result(what: str, name: str, ok: bool | None, value: float | None = None, say: str = "") -> Check:
    """`ok` is None when it could not be made on this device. `say` is one sentence for me, and empty when all is well."""
    return Check(name=name, ok=None if ok is None else bool(ok), value=None if value is None else round(float(value), 3), limit=limit(what, name), say=say)


def problem(checks: list[Check]) -> str:
    """What is wrong, in the words of the first check that failed. "": nothing."""
    return next((c.say for c in checks if c.ok is False), "")
