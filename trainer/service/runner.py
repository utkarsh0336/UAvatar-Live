"""One run: gives the open jobs of one avatar to one place, checks every result and saves it the moment it is there.

A job is saved before it starts. So after a stop, a power cut or a lost GPU the run goes on with the next open job, and finished work stays finished.
Only the runner counts the money. It gives no job that my limit does not cover, and it ends everything when the limit is reached.
"""
from __future__ import annotations

import os
import threading
import time
import traceback
from typing import Callable

from .. import steps
from ..gpu import Lost, NoGpu, Place, rupees
from ..files import now, write
from ..steps import checks
from .store import Store

PAUSE = float(os.environ.get("TRAINER_PAUSE", "0.05"))  # seconds between two looks at the GPUs; the tests do not wait


class Run(threading.Thread):
    def __init__(self, store: Store, id: str, place: Place, done: Callable[["Run", str, str], None]) -> None:
        super().__init__(daemon=True, name=f"run of {id}")
        self.store, self.id, self.place, self.done = store, id, place, done
        self.ending = ""  # "you": I pressed stop. "closing": the service ends, the run goes on at its next start.
        self.wake = threading.Event()
        self.jobs: list[dict] = []
        self.before: dict | None = None  # what this run had cost before the service was started again
        self.saved = 0.0

    def end(self, why: str) -> None:
        self.ending = why
        self.wake.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(15)

    def run(self) -> None:
        try:
            how, say = self._work()
        except NoGpu as e:
            how, say = "stopped", str(e)
        except Exception as e:  # a run never hangs in "training" for ever
            traceback.print_exc()
            how, say = "failed", f"The run broke off: {type(e).__name__}: {e}"
        try:
            self.place.stop()
        finally:
            self._reopen_running()
            self._count(save=True)
            self.done(self, how, say)

    def _work(self) -> tuple[str, str]:
        run = self.store.avatar(self.id)["runs"][-1]
        first = run["for"] == "check"  # the run before the first yes, or the training after it
        self.jobs = [j for j in self.store.jobs(self.id) if (j["step"] == "check") == first]
        self._reopen_running()
        self.place.start(run["gpus"], [j for j in self.jobs if j["state"] == "open"])
        self.before = {k: run[k] for k in ("seconds", "gpu_seconds", "inr")}
        folder, busy, replaced = self.store.folder / self.id, {}, 0
        # One minute of all GPUs is held back: so much it may take to stop them. `left` is what may still be spent.
        limit = float("inf") if run["limit_inr"] is None else run["limit_inr"] - rupees(self.place, 60 * run["gpus"])
        while not self.ending:
            for gpu, job in list(busy.items()):
                try:
                    result = self.place.result(gpu)
                except Lost:
                    del busy[gpu]
                    replaced += 1
                    job["tries"][-1]["lost"] = True
                    job["state"] = "open"
                    self.store.save_job(self.id, job)
                    self._note(f"{gpu} dropped out. “{job['name']}” goes to another one, and a new GPU takes its place.", "lost")
                    if replaced > 5:
                        raise NoGpu("Too many GPUs dropped out. Everything that was finished is kept. Try again later.")
                    self.place.start(1, [])
                    continue
                if result:
                    del busy[gpu]
                    self._keep(job, result)
            left = limit - self._count()
            if left <= 0:
                return "limit", ""
            ready = self.place.gpus()
            seconds = left / rupees(self.place, run["gpus"]) if self.place.usd_per_hour else left  # so long all GPUs can still be paid
            for gpu in ready:
                if gpu not in busy and (job := self._next(seconds)):
                    self._begin(gpu, job)
                    self.place.give(gpu, job, folder)
                    busy[gpu] = job
            if not busy and (ready or not self._next()):
                if all(j["state"] == "done" for j in self.jobs):
                    return "done", ""
                if self._next():  # there is work, but the rest of the money does not cover it
                    return "limit", ""
                names = ", ".join(f"“{j['name']}”" for j in self.jobs if j["state"] == "failed")
                return "failed", f"No good result after {steps.CLIP_TRIES} tries: {names}. Everything else is kept."
            self.wake.wait(PAUSE) if PAUSE else time.sleep(0)
        return self.ending, ""

    def _next(self, seconds: float = float("inf")) -> dict | None:
        """The next open job whose needs are ready and that ends within so many seconds."""
        done = {j["id"] for j in self.jobs if j["state"] == "done"}
        return next((j for j in self.jobs if j["state"] == "open" and j["seconds"] <= seconds and done.issuperset(j["needs"])), None)

    def _begin(self, gpu: str, job: dict) -> None:
        job["state"] = "running"
        job["tries"].append({"n": len(job["tries"]) + 1, "place": self.place.id, "gpu": gpu, "from": now(), "lost": False, "ok": None, "files": [], "checks": []})
        self.store.save_job(self.id, job)

    def _keep(self, job: dict, result) -> None:
        """Files first, then the job: a job that is done always has its files."""
        this, files = job["tries"][-1], []
        for ending, data in result.files.items():
            name = f"{job['step']}/{job['item']}-{this['n']}{ending}"
            write(self.store.file(self.id, name), data)
            files.append(name)
        found = result.measured + checks.check(job, [self.store.file(self.id, f) for f in files])
        this.update(files=files, checks=found, ok=checks.passed(found), to=now())
        if this["ok"]:
            job.update(state="done", chosen=this["n"])
        else:
            tried = sum(not t["lost"] for t in job["tries"][job["round"]:])
            job["state"] = "open" if tried < steps.CLIP_TRIES else "failed"
        self.store.save_job(self.id, job)
        if not this["ok"]:
            self._note(f"“{job['name']}” {'is made again' if job['state'] == 'open' else 'did not succeed'}: {checks.problem(found)}.", "again")
        self._count(save=True)

    def _count(self, save: bool = False) -> float:
        """Counts the money. It is saved with every result and every few seconds, and that also tells the page about the progress."""
        if not self.before:
            return 0.0
        seconds, paid = self.place.used()
        spent = self.before["inr"] + rupees(self.place, paid)
        if save or spent - self.saved > 0.02 * max(spent, 50):
            self.saved = spent
            with self.store.edit(self.id) as a:
                a["runs"][-1].update(seconds=round(self.before["seconds"] + seconds), gpu_seconds=round(self.before["gpu_seconds"] + paid), inr=round(spent, 2))
        return spent

    def _reopen_running(self) -> None:
        """Jobs in the middle of which the run ended are open again. That try does not count."""
        for job in self.jobs:
            if job["state"] == "running":
                job["state"] = "open"
                job["tries"][-1]["lost"] = True
                self.store.save_job(self.id, job)

    def _note(self, say: str, kind: str) -> None:
        with self.store.edit(self.id) as a:
            a["notes"].append({"at": now(), "kind": kind, "say": say})
        print(f"{a['name'] or a['id']}: {say}")
