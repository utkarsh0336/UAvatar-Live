"""The worker (trainer/jobs/worker.py) as the service sees it: one process that is started when there is work, and started again when it dies."""
from __future__ import annotations

import json
import subprocess
import threading
import time
from dataclasses import asdict

from ..files import this_python
from ..gpu.base import Machine, Order
from ..settings import REPO, no_window

SILENT_SECONDS = 60  # it says at least once a second that it is still here


class Watched:
    def __init__(self, news: threading.Event) -> None:
        self.news = news  # is set whenever it has said something
        self.process: subprocess.Popen | None = None
        self.number = 0  # of the last line that it was told
        self.wanted = ""
        self.heard, self.seen, self.when = 0, {}, 0.0  # the last line that it has heard, how its runs are, when it said so

    def want(self, orders: list[Order]) -> None:
        """Tells it everything that it should do from now on."""
        said = json.dumps([asdict(o) for o in orders])
        if said == self.wanted and self.process or not orders and not self.process:
            return
        if not self.process:
            command, variables = this_python("-X", "utf8", "-m", "trainer.jobs.worker")
            self.process = subprocess.Popen(command, cwd=REPO, env=variables, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", creationflags=no_window())
            self.when = time.monotonic()
            threading.Thread(target=self._listen, args=(self.process,), daemon=True).start()
        self.number, self.wanted = self.number + 1, said
        try:
            self.process.stdin.write(f"[{self.number}, {said}]\n")
            self.process.stdin.flush()
        except OSError:
            pass  # it has just died: died() finds out

    def _listen(self, process: subprocess.Popen) -> None:
        for line in process.stdout:
            heard, runs = json.loads(line)
            seen = {run: (seconds, [Machine(**m) for m in machines]) for run, (seconds, machines) in runs.items()}
            if process is self.process:
                self.heard, self.seen, self.when = heard, seen, time.monotonic()
                self.news.set()
        self.news.set()

    def run(self, name: str) -> tuple[float, list[Machine]]:
        """Seconds and machines of one run, as it last said."""
        return self.seen.get(name, (0.0, []))

    def died(self) -> bool:
        """It has ended by itself, or it does not answer any more."""
        return bool(self.process) and (self.process.poll() is not None or time.monotonic() > self.when + SILENT_SECONDS)

    def end(self, patience: float = 5) -> None:
        """The closed pipe tells it to end. All its machines on this PC end with it."""
        if process := self.process:
            self.process, self.wanted, self.heard, self.seen = None, "", 0, {}
            try:
                process.stdin.close()
            except OSError:
                pass
            try:
                process.wait(patience)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
