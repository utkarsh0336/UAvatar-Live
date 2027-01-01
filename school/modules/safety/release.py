"""May this version go to a server? (task 14.3) `python -m school release` says yes or no for each line and ends with 1 as soon as one of them is a no.

Only what a program can know stands here. The known holes in the packages are looked for at GitHub (pip-audit and npm audit need the internet), and a person decides in the end:
docs/school/security/README.md, "Before a version goes to a server".
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from school import backup, keeper, settings

from . import secrets

FAULTS = settings.REPO / "docs/school/security/faults.md"
SERIOUS = ("high", "medium")
PROVEN = 2 * keeper.PROOF_EVERY  # the keeper of a server does it by itself; once it may have failed


def faults(text: str) -> list[tuple[str, str, str]]:
    """(number, danger, state) of every line of the tables in faults.md. "accepted": the owner knows it and said yes to it for now, with a day; nobody else can. A line that cannot be read counts as a serious open fault: nothing slips through by a slip of the pen."""
    found = []
    for line in re.findall(r"^\| *(F\d+) *\|(.*)\|\s*$", text, re.M):
        cells = [c.strip().lower() for c in re.split(r"(?<!\\)\|", line[1])]
        danger, state = (cells[-2], cells[-1]) if len(cells) >= 3 else ("", "")
        found.append((line[0], danger if danger in (*SERIOUS, "low") else "high", next((s for s in ("closed", "accepted") if state.startswith(s)), "open")))
    return found


def lines(faults_file: Path = FAULTS, server: bool | None = None) -> list[tuple[bool, str]]:
    open_ones = [(n, danger) for n, danger, state in faults(faults_file.read_text("utf-8")) if state == "open"]
    serious = [n for n, danger in open_ones if danger in SERIOUS]
    small = f"Small ones that are open: {len(open_ones) - len(serious)}."
    known = [n for n, _, state in faults(faults_file.read_text("utf-8")) if state == "accepted"]
    small += f" Accepted by the owner: {', '.join(known)}." if known else ""
    said = [(not serious, f"Serious faults are open: {', '.join(serious)}. {small}" if serious else f"No serious fault is open. {small}")]
    _, found = secrets.history(here=True)
    said.append((not found, "No key and no password lies in the files of this version." if not found else f"{len(found)} places look like a key: python -m school release secrets"))
    if settings.practice() if server is None else not server:
        return said
    lacks = settings.missing()
    said.append((not lacks, "This server has every setting." if not lacks else f"This server lacks {len(lacks)} settings: python -m school server"))
    proof = backup.proof()
    at = datetime.fromisoformat(proof["proven_at"]) if proof else None
    said.append((bool(at and datetime.now(UTC) - at < PROVEN), f"A copy was brought back and compared on {at:%d.%m.%Y}." if at else "No copy was ever brought back: python -m school backup prove"))
    return said


def command() -> int:
    said = lines()
    for good, what in said:
        print(f"  {'yes' if good else 'NO ':3}  {what}")
    print("It may go." if all(good for good, _ in said) else "It must not go to a server.")
    return 0 if all(good for good, _ in said) else 1
