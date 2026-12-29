"""The private cost log: one line (JSON) for each day (IST, as the ledger of the GPU). Counts, minutes and dollars; no word, no name, no address.

  python -m uav_backend.costs                       the last 30 days
  python -m uav_backend.costs bill 2026-12-29 1.25  Modal's own bill of that day, by hand; it is empty until then

It is kept with PUBLIC_CALLS=1 or a live GPU, in COSTS_FILE; without that name beside VISITORS_FILE, or in LIVE_GPU_KEY_DIR.
The dollars and GPU minutes come from the ledger: a container that still runs, or is not proven ended, counts with its whole reservation; the line
is corrected when it is settled.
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

EMPTY = {"calls": 0, "video_min": 0.0, "gpu_min": 0.0, "ledger_usd": 0.0, "usd_per_call": None, "llm_requests": 0, "modal_bill_usd": None}
DAYS = 30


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
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text("".join(json.dumps({"day": day, **{k: days[day][k] for k in EMPTY}}) + "\n" for day in sorted(days)), "utf-8")
    os.chmod(new, 0o600)
    os.replace(new, path)


class Costs:
    def __init__(self, file: str, ledger=None, clock=time.time, log=print):
        self.file, self.ledger, self.clock, self.log = file, ledger, clock, log
        self.lock = threading.Lock()
        self.asked = llm.requests_sent
        self.waiting: dict[str, dict] = {}  # what is not in the file yet

    def day(self, t: float | None = None) -> str:
        return datetime.fromtimestamp(self.clock() if t is None else t, IST).strftime("%Y-%m-%d")

    def call(self, video_s: float = 0.0) -> None:
        """A call has ended."""
        with self.lock:
            w = self._today()
            w["calls"] += 1
            w["video_min"] += video_s / 60
        self.flush()

    def _today(self) -> dict:
        return self.waiting.setdefault(self.day(), {"calls": 0, "video_min": 0.0, "llm_requests": 0})

    def flush(self) -> None:
        with self.lock:
            sent, self.asked = llm.requests_sent - self.asked, llm.requests_sent
            if sent:
                self._today()["llm_requests"] += sent
            try:
                days = read(self.file)  # each time anew: the bill may have been filled in meanwhile
                before = json.dumps(days, sort_keys=True)
                for day, more in self.waiting.items():
                    line = days.setdefault(day, dict(EMPTY))
                    for k, v in more.items():
                        line[k] = round(line[k] + v, 2)
                for day, (minutes, usd) in self._gpu().items():
                    days.setdefault(day, dict(EMPTY)).update(gpu_min=round(minutes, 2), ledger_usd=round(usd, 4))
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


def main(argv: list[str]) -> int:
    from .config import load_settings
    file = where(load_settings())
    if not file:
        print("No cost log is kept: it needs PUBLIC_CALLS=1 or LIVE_GPU, and with PUBLIC_CALLS alone COSTS_FILE or VISITORS_FILE.")
        return 2
    days = read(file)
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
