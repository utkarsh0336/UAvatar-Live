"""The private cost log: one line (JSON) for each day (IST, as the ledger of the GPU). Counts, minutes and dollars; no word, no name of a caller, no address.

  python -m uav_backend.costs                       the last 30 days
  python -m uav_backend.costs bill 2026-12-29 1.25  Modal's own bill of that day, by hand; it is empty until then
  python -m uav_backend.costs morning [2026-12-29]  the report of a day (without a date: of yesterday) as a text file in the folder "reports" beside the log

It is kept with PUBLIC_CALLS=1 or a live GPU, in COSTS_FILE; without that name beside VISITORS_FILE, or in LIVE_GPU_KEY_DIR.
The dollars and GPU minutes come from the ledger: a container that still runs, or is not proven ended, counts with its whole reservation; the line
is corrected when it is settled. The names of products are those of the approved cards, never what a caller said.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import llm
from .gpu_manager import IST, GpuConfig
from .private_file import write_private

EMPTY = {"calls": 0, "video_min": 0.0, "gpu_min": 0.0, "ledger_usd": 0.0, "usd_per_call": None, "llm_requests": 0, "modal_bill_usd": None,
         "refused": {}, "voice_only": {}, "queue_s": [], "picture_s": [], "starts": 0, "cold_s": [], "turns": {}, "products": {}}
DAYS = 30
MOST_TIMES = 1000  # measured times of one kind that a day keeps
# What an avatar does not answer: the `why` of brain.py and safety.py
NOT_ANSWERED = {"price", "stock", "delivery", "approval", "comparison", "patient", "no_card", "report", "care", "urgent", "not_this", "advice"}
LIMITS = {"day": "calls of the day used up", "gap": "less than a minute after a call", "busy": "already in a call or in the queue", "full": "queue full", "taken": "place not free",
          "near": "one waits already at this connection", "unused": "place not used before", "cookie": "no cookie"}  # the codes of visitors.py


def where(settings, env=os.environ) -> str:
    """The file of the log; "": it is not kept."""
    gpu = settings.live_gpu in ("runpod", "modal")
    if not (settings.public_calls or gpu):
        return ""
    if settings.costs_file:
        return settings.costs_file
    if settings.public_calls and settings.visitors_file:
        return str(Path(settings.visitors_file).with_name("costs.jsonl"))
    return str(Path(env.get("LIVE_GPU_KEY_DIR") or GpuConfig.key_dir) / "costs.jsonl") if gpu else ""


def read(file) -> dict[str, dict]:
    try:
        text = Path(file).read_text("utf-8")
    except FileNotFoundError:
        return {}
    return {d["day"]: {**EMPTY, **d} for d in map(json.loads, filter(str.strip, text.splitlines()))}


def write(file, days: dict[str, dict]) -> None:
    write_private(file, "".join(json.dumps({"day": day, **{k: days[day][k] for k in EMPTY}}) + "\n" for day in sorted(days)))


def answered(brain, said, text: str, failed: bool = False) -> list[tuple[str, str]]:
    """What is counted of a turn that was heard: its lane, and the product it was about. `failed`: the language model gave nothing."""
    from .knowledge import plain
    lane = "refused" if said.why in NOT_ANSWERED else {"card": "card", "free": "open"}.get(said.lane, "fixed")
    out = [("turns", lane)] + ([("turns", "no_model")] if failed else [])
    product = next((c.product for c in said.cards if c.product != "company"), "")
    if not product:
        named = {x for p in brain.packs for x in p.products(plain(brain.meant(text)), sure=True)}
        product = named.pop() if len(named) == 1 else ""
    return out + ([("products", product)] if product else [])


def more(a, b):
    """Two values of one field together: numbers, counts by name, or lists of times."""
    if isinstance(a, dict):
        return {k: a.get(k, 0) + b.get(k, 0) for k in {**a, **b}}
    return (a + b)[:MOST_TIMES] if isinstance(a, list) else round(a + b, 2)


class Costs:
    def __init__(self, file: str, ledger=None, clock=time.time, log=print):
        self.file, self.ledger, self.clock, self.log = file, ledger, clock, log
        self.lock = threading.Lock()
        self.asked = llm.requests_sent
        self.waiting: dict[str, dict] = {}  # what is not in the file yet

    def day(self, t: float | None = None) -> str:
        return datetime.fromtimestamp(self.clock() if t is None else t, IST).strftime("%Y-%m-%d")

    def call(self, video_s: float = 0.0, pictures_s=(), asked: dict | None = None, full: str = "") -> None:
        """A call has ended. `full`: the limit that let it have no video."""
        with self.lock:
            self._add(calls=1, video_min=video_s / 60, picture_s=[round(s) for s in pictures_s], **{k: dict(v) for k, v in (asked or {}).items()})
            if full and not pictures_s:
                self._add(voice_only={full: 1})
        self.flush()

    def count(self, field: str, what: str | float) -> None:
        """One more of a group ("refused"), or one more measured time ("queue_s")."""
        with self.lock:
            self._add(**{field: {what: 1} if isinstance(what, str) else [round(what)]})

    def _add(self, **new) -> None:
        w = self.waiting.setdefault(self.day(), {})
        for k, v in new.items():
            w[k] = more(w.get(k, type(EMPTY[k])()), v)

    def flush(self) -> None:
        with self.lock:
            sent, self.asked = llm.requests_sent - self.asked, llm.requests_sent
            if sent:
                self._add(llm_requests=sent)
            try:
                days = read(self.file)  # each time anew: the bill may have been filled in meanwhile
                before = json.dumps(days, sort_keys=True)
                for day, new in self.waiting.items():
                    line = days.setdefault(day, dict(EMPTY))
                    for k, v in new.items():
                        line[k] = more(line[k], v)
                for day, (minutes, usd) in self._gpu().items():
                    cold = [p.get("ready_s") for p in self.ledger.pods if self.day(p["start"]) == day]
                    days.setdefault(day, dict(EMPTY)).update(gpu_min=round(minutes, 2), ledger_usd=round(usd, 4), starts=len(cold), cold_s=[s for s in cold if s is not None])
                for line in days.values():
                    line["usd_per_call"] = round(line["ledger_usd"] / line["calls"], 4) if line["calls"] else None
                if json.dumps(days, sort_keys=True) != before:
                    write(self.file, days)
                self.waiting = {}
            except (OSError, ValueError, KeyError, TypeError) as e:  # a file that cannot be read is never written over
                self.log(f"costs: the log could not be written ({type(e).__name__})")

    def _gpu(self) -> dict[str, tuple[float, float]]:
        """Minutes and dollars of each day, from the ledger. A container over midnight counts on both days."""
        out: dict[str, tuple[float, float]] = {}
        if self.ledger is None:
            return out
        now = self.clock()
        for p in list(self.ledger.pods):
            start, end = p["start"], p["end"] or now
            if end < now - (DAYS + 1) * 86400:
                continue
            a = start
            while a < end or a == start:
                midnight = (datetime.fromtimestamp(a, IST).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
                b = min(end, midnight)
                usd = max(0.0, b - a) / 3600 * p["price_per_hr"]
                if p["end"] is None and a == start:  # the whole reservation stands on the day of the start
                    usd = max(usd, p.get("reserved_usd", 0.0))
                m, u = out.get(self.day(a), (0.0, 0.0))
                out[self.day(a)] = (m + max(0.0, b - a) / 60, u + usd)
                if b <= a:
                    break
                a = b
        return out

    def run(self) -> None:
        def loop() -> None:
            while True:
                self.flush()
                time.sleep(60)
        threading.Thread(target=loop, daemon=True, name="costs").start()


def table(days: dict[str, dict], today: str) -> str:
    first = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=DAYS - 1)).strftime("%Y-%m-%d")
    rows = [("day", "calls", "video min", "GPU min", "ledger $", "$ a call", "LLM requests", "Modal bill $")]
    for day in sorted(d for d in days if d >= first):
        x = days[day]
        rows.append((day, str(x["calls"]), f"{x['video_min']:.1f}", f"{x['gpu_min']:.1f}", f"{x['ledger_usd']:.2f}",
                     "-" if x["usd_per_call"] is None else f"{x['usd_per_call']:.3f}", str(x["llm_requests"]),
                     "" if x["modal_bill_usd"] is None else f"{x['modal_bill_usd']:.2f}"))
    wide = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.rjust(w) for c, w in zip(r, wide)).rstrip() for r in rows)


def times(s: list[float]) -> str:
    s = sorted(s)
    return f"middle {s[len(s) // 2]:.0f} s, longest {s[-1]:.0f} s" if s else ""


def report(days: dict[str, dict], day: str) -> str:
    """The text of the morning: only counts, times and dollars."""
    x = days.get(day, EMPTY)
    month = [d for k, d in days.items() if k[:7] == day[:7] and k <= day]
    waited, turns, calls = [s for s in x["queue_s"] if s >= 1], x["turns"], x["calls"]

    def named(counts: dict, names=LIMITS) -> str:
        return ", ".join(f"{names.get(k, k)} {n}" for k, n in sorted(counts.items(), key=lambda c: (-c[1], c[0])))
    lines = [("Calls", f"{calls}, {len(x['picture_s'])} with video ({x['video_min']:.1f} minutes)"),
             ("Visitors refused", f"{sum(x['refused'].values())}" + (f": {named(x['refused'])}" if x["refused"] else "")),
             ("Voice only, video full", f"{sum(x['voice_only'].values())}" + (f": {named(x['voice_only'])}" if x["voice_only"] else "")),
             ("Wait in the queue", f"{len(waited)} of {len(x['queue_s'])} waited" + (f": {times(waited)}" if waited else "")),
             ("Wait for the picture", times(x["picture_s"]) or "-"),
             ("Cold starts of the GPU", f"{x['starts']}" + (f", ready after {', '.join(f'{s:.0f}' for s in x['cold_s'])} s" if x["cold_s"] else "")
              + (f"; {n} never ready, or nobody waited for it" if (n := x["starts"] - len(x["cold_s"])) else "")),
             ("GPU minutes", f"{x['gpu_min']:.1f}"),
             ("Dollars of the day", f"{x['ledger_usd']:.2f}" + (f"; for one call {x['ledger_usd'] / calls:.3f}" if calls else "")
              + (f"; for one with video {x['ledger_usd'] / n:.3f}" if (n := len(x["picture_s"])) else "")),
             ("Dollars of the month", f"{sum(d['ledger_usd'] for d in month):.2f}"),
             ("Modal's own bill", "not filled in" if x["modal_bill_usd"] is None else f"{x['modal_bill_usd']:.2f}"),
             ("Turns", f"{sum(turns.get(k, 0) for k in ('card', 'fixed', 'open', 'refused'))}: approved card {turns.get('card', 0)}, fixed answer {turns.get('fixed', 0)}, "
                       f"open talk {turns.get('open', 0)}, refused {turns.get('refused', 0)}"),
             ("Language model", f"{x['llm_requests']} requests, {turns.get('no_model', 0)} turns without its answer")]
    top = sorted(x["products"].items(), key=lambda c: (-c[1], c[0]))[:10]
    return "\n".join([f"Report of {day} (day in IST). Counts only.", "", *(f"{a:<24}{b}" for a, b in lines), "", "Products asked for most",
                      *([f"{i:>3}. {name.replace('-', ' ')}  {n}" for i, (name, n) in enumerate(top, 1)] or ["  none"]), ""])


def main(argv: list[str]) -> int:
    from .config import load_settings
    file = where(load_settings())
    if not file:
        print("No cost log is kept: it needs PUBLIC_CALLS=1 or LIVE_GPU, and with PUBLIC_CALLS alone COSTS_FILE or VISITORS_FILE.")
        return 2
    days = read(file)
    if argv[:1] == ["morning"] and len(argv) <= 2:
        try:
            day = datetime.strptime(argv[1], "%Y-%m-%d").strftime("%Y-%m-%d") if len(argv) == 2 else (datetime.now(IST) - timedelta(days=1)).strftime("%Y-%m-%d")
        except ValueError:
            print(__doc__)
            return 2
        out = Path(file).parent / "reports" / f"{day}.txt"
        write_private(out, report(days, day))
        print(out)
        return 0
    if len(argv) == 3 and argv[0] == "bill":
        try:
            day, usd = datetime.strptime(argv[1], "%Y-%m-%d").strftime("%Y-%m-%d"), float(argv[2])
        except ValueError:
            print(__doc__)
            return 2
        days.setdefault(day, dict(EMPTY))["modal_bill_usd"] = usd
        write(file, days)
    elif argv:
        print(__doc__)
        return 2
    print(table(days, datetime.now(IST).strftime("%Y-%m-%d")) if days else "The cost log is still empty.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
