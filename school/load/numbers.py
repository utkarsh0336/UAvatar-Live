"""The numbers of a run: for each call how often, the middle, 95 of 100, the slowest, the mistakes; as a table for people and as JSON."""
from __future__ import annotations

import math
from collections import Counter, defaultdict


def at(values: list[float], share: float) -> float:
    """The value that so many of the sorted values do not exceed: at(v, 0.95) of a hundred is the 95th."""
    return values[max(0, math.ceil(len(values) * share) - 1)] if values else 0.0


class Book:
    def __init__(self) -> None:
        self.times: dict[str, list[float]] = defaultdict(list)
        self.wrong: dict[str, Counter] = defaultdict(Counter)
        self.bytes: Counter = Counter()
        self.pictures: Counter = Counter()  # of his live face, as they came on the screens: "full", "half", and their bytes
        self.before: Counter = Counter()  # the same when the second class came
        self.second = False  # the second class came. A run that was stopped may have none
        self.lasted = 0.0  # seconds from the first call to the last: a run may be stopped long before its end
        self.accidents: list = []  # accidents.Told
        self.cuts = None  # cuts.Cuts

    def note(self, what: str, seconds: float, wrong: str = "", size: int = 0) -> None:
        """A call that failed has no time among the others: a quick "no" would make the middle look good."""
        if wrong:
            self.wrong[what][wrong] += 1
        else:
            self.times[what].append(seconds * 1000)
            self.bytes[what] += size

    def count(self) -> int:
        return sum(len(v) for v in self.times.values()) + sum(sum(w.values()) for w in self.wrong.values())

    def rows(self) -> list[dict]:
        out = []
        for what in sorted({*self.times, *self.wrong}):
            t = sorted(self.times.get(what, []))
            out.append({"what": what, "n": len(t) + sum(self.wrong[what].values()), "middle": round(at(t, 0.5), 1), "p95": round(at(t, 0.95), 1), "most": round(t[-1], 1) if t else 0.0,
                        "wrong": dict(self.wrong[what]), "kilobytes": round(self.bytes[what] / 1024, 1)})
        return out

    def all(self, *but: str) -> dict:
        """Every call together, without the lines that are no call."""
        t = sorted(x for what, v in self.times.items() if what not in but for x in v)
        wrong = sum(sum(w.values()) for what, w in self.wrong.items() if what not in but)
        return {"n": len(t) + wrong, "middle": round(at(t, 0.5), 1), "p95": round(at(t, 0.95), 1), "most": round(t[-1], 1) if t else 0.0, "wrong": wrong}


def table(rows: list[dict]) -> str:
    """Markdown, in milliseconds."""
    head = ["What", "Number", "Middle", "95 of 100", "Slowest", "Mistakes"]
    lines = [[r["what"], str(r["n"]), f"{r['middle']:.0f}", f"{r['p95']:.0f}", f"{r['most']:.0f}", ", ".join(f"{n}× {k}" for k, n in r["wrong"].items()) if isinstance(r["wrong"], dict) else str(r["wrong"] or "")] for r in rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in [head, ["---", *["---:"] * 4, "---"], *lines])
