"""What a test of the rented card needs: the Modal of tests/fake_modal on this PC, limits of its own, and every job done by its stand-in. No key, no network, no card."""
from __future__ import annotations

import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path

from ..files import gone
from ..settings import REPO
from .helper import QUICK, TEMP, private_folder

FAKE = REPO / "trainer/tests/fake_modal"
KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


class ModalHere:
    """Beside a test class: `self.modal_env(data)` gives the variables, the rest looks at what the made-up Modal saw."""

    def modal_env(self, data: Path, rupees: float = 500, month: float = 30.0, idle: float = 5, **walls) -> dict[str, str]:
        self.home = Path(tempfile.mkdtemp(prefix="trainer-modal-here-", dir=TEMP))
        self.addCleanup(self.end_everything)
        (self.home / "calls").mkdir()
        private_folder(self.home / "data")
        self.private = data / "rented/modal"
        self.private.mkdir(parents=True, exist_ok=True)
        said = {"for": f"{time.strftime('%Y-%m')}", "month": month, "practice": 1.0, "steps": dict.fromkeys("abcdef", 0.0), "storage_free": True} | walls
        (self.private / "walls.json").write_text(json.dumps(said), "utf-8")
        (data / "trainer.toml").write_text(f"[limits]\nrupees = {rupees}\nidle_minutes = {idle}\n", "utf-8")
        path = os.pathsep.join([str(FAKE), str(REPO), *(p for p in sys.path if p)])
        return QUICK | {"FAKE_MODAL": str(self.home), "FAKE_MODAL_DATA": str(self.home / "data"), "TRAINER_MODAL_PYTHON": sys.executable, "TRAINER_KEYS": "made-up", "PYTHONPATH": path,
                        "TRAINER_STAND_IN": "1", "TRAINER_MODAL_LOOK": "0.1", "TRAINER_CARD_PACE": "0.1", "TRAINER_PRACTICE_MISHAPS": "0"}

    def end_everything(self) -> None:
        for c in self.calls():
            if c["state"] in ("waiting", "running"):
                self.kill(c)
        gone(self.home)

    def faults(self, **said) -> None:
        part = self.home / "faults.new"
        part.write_text(json.dumps(said), "utf-8")
        os.replace(part, self.home / "faults.json")

    def calls(self) -> list[dict]:
        out = []
        for f in sorted((self.home / "calls").glob("fc-*.json"), key=lambda f: f.stat().st_ctime):
            for _ in range(100):
                try:
                    out.append(json.loads(f.read_text("utf-8")))
                    break
                except (OSError, ValueError):
                    time.sleep(0.01)
        return out

    def working(self) -> list[dict]:
        return [c for c in self.calls() if c["state"] in ("waiting", "running")]

    def kill(self, call: dict) -> None:
        """The container dies, as if Modal's machine had lost its power."""
        for pid in (call.get("pid"), *call.get("children", ())):
            try:
                if pid:
                    os.kill(pid, KILL)
            except OSError:
                pass

    def volume(self) -> list[str]:
        root = self.home / "volumes/uavatar-work"
        return sorted(f.relative_to(root).as_posix() for f in root.rglob("*") if f.is_file())

    def book(self) -> list[dict]:
        file = self.private / "ledger.json"
        return json.loads(file.read_text("utf-8"))["steps"] if file.is_file() else []

    def wait(self, true, seconds: float = 40, say: str = "") -> None:
        end = time.monotonic() + seconds
        while not true():
            assert time.monotonic() < end, f"{say} {self.calls()} {self.logs()}"
            time.sleep(0.02)

    def logs(self) -> str:
        log = self.private / "log.txt"
        logs = "".join(f.read_text("utf-8", "replace")[-1500:] for f in (self.home / "calls").glob("*.log"))
        return (log.read_text("utf-8")[-3000:] if log.is_file() else "no log") + logs

    def made(self) -> list[str]:
        """Every job that a container has done, in all of them together: twice in it means paid twice. From what it printed: what it wrote last may not lie on the Volume when it dies."""
        return [line.split(":")[0].split(" ")[-1] for f in (self.home / "calls").glob("*.log") for line in f.read_text("utf-8", "replace").splitlines() if ": done in " in line]

    def twice(self) -> str:
        """Which card made what a second time, and how each of them ended: only for the sentence of a test that failed."""
        by = {f.stem: [line.split(":")[0].split(" ")[-1] for line in f.read_text("utf-8", "replace").splitlines() if ": done in " in line] for f in (self.home / "calls").glob("*.log")}
        said = {c["id"]: (c["state"], c.get("problem", ""), round(c.get("began", 0) - self.calls()[0]["asked"], 1), round(c.get("ended", 0) - self.calls()[0]["asked"], 1)) for c in self.calls()}
        again = {job: [(call, jobs.index(job), len(jobs)) for call, jobs in by.items() if job in jobs] for job in self.made() if self.made().count(job) > 1}
        odd = [line for f in (self.home / "calls").glob("*.log") for line in f.read_text("utf-8", "replace").splitlines() if "Volume was not" in line]
        return f"{json.dumps(again, indent=1)} {json.dumps(said, indent=1)} {odd} {self.logs()}"

    def quiet(self) -> None:
        """Nothing runs at Modal, no card is on the books, and no line of the ledger is open."""
        self.wait(lambda: not self.working() and not (self.private / "card.json").exists() and not any(e.get("open") for e in self.book()), say="something still runs")
