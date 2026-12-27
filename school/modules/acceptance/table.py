"""Reads the table of the 83 lines of the requirements: `lines.md` in the private folder of this PC.

The lead keeps that file by hand (a Markdown table, one row for each line, the state of today in the column "Now"). It never goes into git:
the requirements and their wording are private. This module only reads it, fresh on every call, and invents nothing: a row that cannot be
read is left out and counted, a missing file is said as missing.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

NAME = "lines.md"
EXPECTED = 83  # the lines of the owner's list (papers/requirements.csv); the page says so when the table has another number
BIGGEST = 2_000_000  # bytes; the table has about 10 kB

# The words of the column "Now", as the lead writes them, and the short name the pages use.
STATES = {"works": "works", "first version": "first", "practice": "practice", "open": "open"}
ORDER = ["works", "first", "practice", "open", "unknown"]

_TASK = re.compile(r"\b(\d{1,2})\.(\d{1,2})\b")
_RULE = re.compile(r"^:?-+:?$")


def column(title: str) -> str | None:
    """Which column this is, by its title, so that the lead may reorder or rename them a little."""
    t = title.strip().lower()
    if t in ("no", "no.", "nr", "#", "number"):
        return "no"
    if "evidence" in t:
        return "evidence"
    if t.startswith("now") or "today" in t:
        return "state"
    if "dec" in t or "list" in t:
        return "before"
    if "task" in t:
        return "tasks"
    if "pdf" in t or "section" in t:
        return "section"
    if "want" in t or "words" in t:
        return "wanted"
    if t == "line" or "module" in t or "builds" in t:
        return "plan"
    return None


def state(said: str) -> str:
    """Only the exact words of the lead count; "works not yet" or "works?" is no state and is shown as it stands, never as done."""
    return STATES.get(said.strip().lower().rstrip("."), "unknown")


def cells(row: str) -> list[str]:
    """`| a | b \\| c |` -> ["a", "b | c"]."""
    inner = row.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]


def _rule(row: list[str]) -> bool:
    return all(_RULE.match(c) for c in row if c)


def parse(text: str) -> tuple[list[dict], int]:
    """The lines of every table in the text whose header has a column "Now", by number, and how many rows were left out because they
    could not be read. A blank line or words between rows do not end a table; a row followed by a line of dashes is a new header."""
    names: list[str | None] | None = None
    found: dict[int, dict] = {}
    skipped = 0
    rows = [line.strip() for line in text.splitlines()]
    for i, raw in enumerate(rows):
        if not raw.startswith("|"):
            continue
        row = cells(raw)
        if _rule(row):
            continue
        if i + 1 < len(rows) and rows[i + 1].startswith("|") and _rule(cells(rows[i + 1])):
            names = [column(c) for c in row]
            if "no" not in names:
                names[0] = "no"  # the first column holds the number, whatever its title
            continue
        if names is None or "state" not in names:
            continue  # a table that is not the list of the lines
        values: dict[str, str] = {}
        for k, n in enumerate(names):
            if n:
                values.setdefault(n, row[k] if k < len(row) else "")  # two columns of one kind: the first counts
        try:
            no = int(values.get("no", "").strip())
        except ValueError:
            skipped += 1
            continue
        if no in found or no < 1:
            skipped += 1
            continue
        said = values.get("state", "")
        tasks = [f"{a}.{b}" for a, b in _TASK.findall(values.get("tasks", ""))]
        found[no] = {
            "no": no,
            "section": values.get("section", ""),
            "wanted": values.get("wanted", ""),
            "before": values.get("before", ""),
            "tasks": tasks,
            "modules": sorted({int(t.split(".")[0]) for t in tasks}),
            "plan": values.get("plan", ""),
            "state": state(said),
            "said": said,
            "evidence": values.get("evidence", ""),
        }
    return [found[n] for n in sorted(found)], skipped


def read(folder: Path) -> dict:
    """Everything the page needs. `fault`: None, "missing", "unreadable" or "no_table"."""
    path = folder / NAME
    answer: dict = {"there": False, "fault": None, "folder": folder.name, "file": NAME, "changed_at": None, "lines": [], "skipped": 0,
                    "counts": {s: 0 for s in ORDER}, "total": 0, "expected": EXPECTED, "missing": [], "strange": []}
    try:
        if not path.is_file():
            return answer | {"fault": "missing"}
        if path.stat().st_size > BIGGEST:
            return answer | {"fault": "unreadable"}
        text = path.read_text(encoding="utf-8-sig")
        changed = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except (OSError, UnicodeDecodeError):
        return answer | {"fault": "unreadable"}
    lines, skipped = parse(text)
    if not lines:
        return answer | {"fault": "no_table", "changed_at": changed, "skipped": skipped}
    counts = {s: sum(1 for line in lines if line["state"] == s) for s in ORDER}
    here, wanted = {line["no"] for line in lines}, set(range(1, EXPECTED + 1))  # the number alone can be right by chance: one line missing, one too many
    return answer | {"there": True, "changed_at": changed, "lines": lines, "skipped": skipped, "counts": counts, "total": len(lines),
                     "missing": sorted(wanted - here), "strange": sorted(here - wanted)}
