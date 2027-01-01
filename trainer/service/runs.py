"""The runs: the service plans, keeps the books and watches my limit. The worker only does the jobs.

After every result, every start and every stop: first what is finished moves into the folder of the avatar and into avatar.json, then the rest is planned again.
So nothing is lost and nothing is done twice, whenever service and worker end.

    work/jobs/<job>/     job.json, in/, out/, result.json (trainer/run_job.py)
        lease            the worker has it now
        lost-1 ...       it was begun, and a machine or the worker dropped out in the middle of it
        error-1 ...      it was begun, and something broke. After the third time it is given up
"""
from __future__ import annotations

import errno
import math
import secrets
import shutil
import threading
import time
import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..checks import problem
from ..contract import Avatar, Cost, Job, JobResult, Phase, Problem, Progress, Result
from ..files import copy, gone, move, write
from ..gpu import PLACES
from ..gpu.base import Machine, Order, Place
from ..jobs import ledger
from ..jobs.plan import LISTS, MOST_TRIES, home, is_there, plan, seconds, there
from ..jobs.worker import LEASE, RESULT
from ..names import NOT_YET
from ..settings import settings
from . import leads, states
from .overview import of_part, of_phase
from .problems import Refused
from .store import NO_ROOM, Store
from .watch import Watched

ERRORS = 3  # so often the same job may break off
LOST = 5  # so many machines of one run may drop out
STARTS = 0.25  # this part of the money at most goes into the start of machines
OVER = ("lost", "ended")
NEW_LIMIT = "Go on with a new limit"


@dataclass
class Run:
    """A run that is at work. What has to outlive a power cut stands in the costs of the avatar and in work/jobs, the rest is here."""

    avatar: str
    number: int  # its place in the costs of the avatar
    phase: Phase
    place: type[Place]
    gpus: int  # at the same time, at most
    most: float  # seconds of machines that my limit pays
    before: tuple[float, float]  # what it had cost before the present worker: seconds, and seconds of machines
    expected: float  # seconds of the work that was open at the beginning, and in how many jobs
    many: int
    hand: dict[str, Job] = field(default_factory=dict)  # jobs that the worker may do now
    machines: int = 0  # so many has the present worker been told to start
    idle: float = 0  # so long a machine may wait for work
    stop: bool = False
    said: str = ""  # why a machine waits, as I was told last
    told: set[str] = field(default_factory=set)  # machines of which I know that they dropped out
    picture: list = field(default_factory=list)  # how its machines were at the last look
    next: float = 0  # then the costs are written down again, also if nothing happened

    @property
    def name(self) -> str:
        return f"{self.avatar}/{self.number}"


class Runs:
    """Everything here happens under store.lock: in a call of a page, or in the thread that keeps the books."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.jobs = store.home / "work/jobs"
        self.jobs.mkdir(parents=True, exist_ok=True)
        self.runs: dict[str, Run] = {}  # by the avatar
        self.news = threading.Event()
        self.worker = Watched(self.news)
        self.deaths = 0  # of the worker, without a good result between them
        self.ending = False
        self._go_on_after_a_start()
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def close(self) -> None:
        """The service ends. What is at work goes on at its next start."""
        self.ending = True
        self.news.set()
        self.thread.join()
        with self.store.lock:
            for run in self.runs.values():
                with self.store.edit(run.avatar, quiet=True) as (a, _):
                    self._count(a, run)
        self.worker.end()

    # --- for the calls ---
    def start(self, a: Avatar, tell: Callable, phase: Phase, place: type[Place], gpus: int, limit_inr: float | None) -> None:
        """Begins a run. The call has looked at everything else already, only the money is looked at here."""
        made = of_phase(a, phase)
        for r in made:
            if not is_there(r, place.id):
                r.state, r.refused, r.problem = "waiting", 0, ""
        for part in a.parts:  # what is made now for the first time, or for real after practice, is not judged yet
            if part.word == "good" and any(r.state == "waiting" for r in of_part(a, part.id)):
                part.word = ""
        open_, done, most = plan(a, phase, place.id), there(a, place.id), ledger.most_seconds(place, gpus, limit_inr)
        first = min((60 * job.minutes for job in open_ if done.issuperset(job.needs)), default=0)
        if open_ and not ledger.Purse(most).take(place.start_seconds, then=first):
            least = ledger.rupees(place, (place.start_seconds + first) * ledger.RESERVE + ledger.LAST_SECONDS * gpus)
            raise Refused(409, f"₹{limit_inr:,.0f} is too little. Until the first part is finished it can cost ₹{math.ceil(least):,}.", "go_on", NEW_LIMIT)
        self._clear(a.id)
        a.costs.append(Cost(phase=phase, place=place.id, gpus=gpus, limit_inr=limit_inr, began=datetime.now(timezone.utc), example=place.example))
        run = self._add(a)
        a.progress = Progress(percent=0, seconds_left=round(run.expected / run.gpus))
        tell("state", f"{'The check' if phase == 'checking' else 'The training'} begins{f' on {gpus} GPUs' if gpus > 1 else ''}: {run.many} part{'s' * (run.many != 1)} to make.")

    def stop(self, a: Avatar, tell: Callable) -> None:
        """I said stop."""
        if run := self.runs.get(a.id):
            self._end(a, tell, run, "me")
        else:
            states.change(a, "stop")

    def at_work(self, place: str) -> int:
        """So many machines of this place are at work now."""
        return sum(m.state not in OVER for run in self.runs.values() if run.place.id == place for m in self.worker.run(run.name)[1])

    # --- the thread that keeps the books ---
    def _work(self) -> None:
        while not self.ending:
            self.news.wait(0.25)
            self.news.clear()
            with self.store.lock:
                for run in list(self.runs.values()):
                    self._safely([run], lambda run=run: self._look(run))
                self._safely(self.runs.values(), self._look_at_the_worker)
            time.sleep(0.02)  # the calls of the pages want the lock too

    def _safely(self, runs: Iterable[Run], do: Callable) -> None:
        """A run never hangs in "training" for ever: after a mistake it is over, with a sentence."""
        try:
            do()
        except Exception as e:
            traceback.print_exc()
            for run in list(runs):
                self._broke_off(run, NO_ROOM if getattr(e, "errno", 0) == errno.ENOSPC else "The service made a mistake. The window in which it runs shows more.")

    def _look_at_the_worker(self) -> None:
        if self.worker.died():
            self._worker_died()
        self._tell_worker()

    def _go_on_after_a_start(self) -> None:
        """The service ended in the middle of a run, for example in a power cut."""
        for short in self.store.list():
            if short.state in LISTS:
                with self.store.edit(short.id) as (a, tell):
                    if not a.costs or a.costs[-1].ended:
                        states.change(a, "failed")
                        a.problem = Problem(say="This run broke off. Everything that is finished is kept.", do="go_on", button="Go on")
                    elif why := self._add(a).place.closed():
                        self._end(a, tell, self.runs[a.id], "failed", f"It cannot go on here. {why}")
                    else:
                        tell("info", "The service was started again. The run goes on where it was.")
        for folder in self.jobs.iterdir():
            if folder.name.split(".")[0] not in self.runs:
                self._away(folder)
        for place in PLACES.values():
            place.tidy({run.avatar for run in self.runs.values() if run.place is place})

    def _add(self, a: Avatar) -> Run:
        """The newest entry in the costs is at work, with the jobs that were given out for it before."""
        cost, place = a.costs[-1], PLACES[a.costs[-1].place]
        open_, most = plan(a, cost.phase, place.id), _most(place, cost)
        few = cost.gpus if math.isinf(most) else max(1, int(most * STARTS / max(1, place.start_seconds)))
        run = self.runs[a.id] = Run(a.id, len(a.costs) - 1, cost.phase, place, min(cost.gpus, few), most, (cost.seconds, cost.gpu_seconds),
                                    sum(seconds(job.kind, place.id) for job in open_), len(open_))
        for folder in self.jobs.glob(f"{a.id}.*"):
            run.hand[folder.name] = Job.model_validate_json((folder / "job.json").read_bytes())
        self.news.set()
        return run

    def _worker_died(self) -> None:
        """Its machines are gone with it. The next worker frees the jobs that it had. The third time without a good result in between: the job is the reason."""
        self.deaths += 1
        for run in self.runs.values():
            took, machines = self.worker.run(run.name)
            run.before = run.before[0] + took, run.before[1] + sum(m.paid for m in machines)
            run.machines, run.told, run.picture, run.next = 0, set(), [], 0
        self.worker.end(0)
        if self.deaths < ERRORS:
            return
        self.deaths = 0
        began = [(run, self.jobs / id) for run in self.runs.values() for id in run.hand if (self.jobs / id / LEASE).exists() and not (self.jobs / id / RESULT).exists()]
        for run, folder in began:
            for n in range(1, ERRORS):
                (folder / f"error-{n}").touch()
            broken = JobResult(job=folder.name, error="The program that does the jobs ended in the middle of it.", place=run.place.id, seconds=0)
            write(folder / RESULT, broken.model_dump_json().encode())
        for run in [] if began else list(self.runs.values()):
            self._broke_off(run, "The program that does the jobs does not start. The window in which the service runs shows why.")

    def _tell_worker(self) -> None:
        orders = [Order(r.name, r.place.id, list(r.hand), r.machines, r.most - r.before[1], r.idle, r.expected, r.many, r.stop) for r in self.runs.values()]
        if self.deaths:  # one job at a time, until there is a good result again: so the one that ends the worker is found
            first = next((o for o in orders if o.jobs), None)
            for o in orders:
                o.jobs = o.jobs[:1] if o is first else []
        self.worker.want(orders)

    def _look(self, run: Run) -> None:
        """Enters what is finished, counts the money, gives out the next jobs, or ends the run."""
        machines = self.worker.run(run.name)[1]
        picture = [(m.name, m.state, m.job, m.waits) for m in machines]
        if picture == run.picture and time.monotonic() < run.next and not any((self.jobs / id / RESULT).is_file() for id in run.hand):
            return
        run.picture, run.next = picture, time.monotonic() + 2
        with self.store.edit(run.avatar, quiet=True) as (a, tell):
            if a.state != run.phase:  # its beginning could not be saved
                self.runs.pop(run.avatar)
                return
            for m in machines:
                if m.state == "lost" and m.name not in run.told:
                    run.told.add(m.name)
                    tell("lost", f"{m.name} dropped out." + (f" “{run.hand[m.job].name}” goes to another one." if m.job in run.hand else ""))
            if (waits := next((m.waits for m in machines if m.waits), "")) != run.said:
                run.said = waits
                if waits:
                    tell("info", waits)
            self._take_over(a, tell, run)
            how, say = self._give_out(a, tell, run, machines)
            if how:
                self._end(a, tell, run, how, say)
            else:
                self._count(a, run)
                self._progress(a, run, machines)

    # --- the books ---
    def _take_over(self, a: Avatar, tell: Callable, run: Run) -> None:
        """Everything that is finished: first the files, then the books, and only after that the folder of the job goes."""
        for id in list(run.hand):
            if (self.jobs / id / RESULT).is_file() and self._enter(a, tell, run.hand[id], self.jobs / id):
                del run.hand[id]
                self.store.then.append(lambda folder=self.jobs / id: self._away(folder))

    def _enter(self, a: Avatar, tell: Callable, job: Job, folder: Path) -> bool:
        """False: it broke off, is free again and has to be done once more."""
        result, (name, where) = JobResult.model_validate_json((folder / RESULT).read_bytes()), home(job)
        r, item = _of(a, name, job.item), f"{name}/{job.item}"
        if job.attempt <= r.tries:
            return True  # it stood in the books already when the service ended
        if result.error:
            many = 1 + len(list(folder.glob("error-*")))
            if many < ERRORS:
                move(folder / RESULT, folder / f"error-{many}")
                (folder / LEASE).unlink(missing_ok=True)
                return False
            r.state, r.problem = "failed", f"It broke off {ERRORS} times: {result.error}"
            tell("info", f"“{r.name}” broke off {ERRORS} times: {result.error} Everything else goes on.", item)
            return True
        self.deaths = 0
        this = f"{where}/try-{job.attempt:02d}"
        to = self.store.file(a.id, this)
        if (folder / "out").is_dir():  # otherwise it has moved already
            for paper in ("job.json", RESULT):
                shutil.copyfile(folder / paper, folder / "out" / paper)
            self._away(to)
            to.parent.mkdir(parents=True, exist_ok=True)
            move(folder / "out", to)
        r.tries = job.attempt
        if wrong := problem(result.checks):  # normal work, no error. This try stays on the disk and is never chosen
            r.refused, r.again, r.state = r.refused + 1, wrong, "waiting"
            if r.refused < MOST_TRIES.get(job.kind, 4):
                tell("again", f"“{r.name}” is made again: {wrong}.", item)
            else:
                r.state, r.problem = "failed", f"No good result after {r.refused} tries: {wrong}."
                tell("info", f"“{r.name}”: no good result after {r.refused} tries, {wrong}. Everything else goes on.", item)
            return True
        files = {key: f"{this}/{file}" for key, file in result.files.items()}
        r.preview = files.pop("preview", "")
        r.state, r.file, r.at, r.practice, r.checks, r.closer = "done", next(iter(files.values())), datetime.now(timezone.utc), result.practice, result.checks, result.closer
        r.problem, r.refused, r.word = "", 0, ""
        tell("result", "", item)
        return True

    def _give_out(self, a: Avatar, tell: Callable, run: Run, machines: list[Machine]) -> tuple[str, str]:
        """Starts machines and gives out jobs, as many as my limit covers. Says how the run ends, if it ends now."""
        if len(run.told) > LOST:
            return "failed", f"{len(run.told)} machines dropped out one after the other. Everything that is finished is kept. Try it again later."
        if over := next((m for m in machines if m.end), None):
            return over.end, over.problem
        open_, done = plan(a, run.phase, run.place.id), there(a, run.place.id)
        if never := [job for job in open_ if not run.place.can(job.kind)]:
            for job in never:
                r = _of(a, home(job)[0], job.item)
                r.state, r.problem = "failed", NOT_YET
            tell("info", f"{len(never)} part{'s' * (len(never) > 1)} cannot be made there yet. The others are made now.")
            open_ = [job for job in open_ if run.place.can(job.kind)]
        ready = [job for job in open_ if job.id not in run.hand and done.issuperset(job.needs)]
        purse, short, living = self._purse(run, machines), False, run.machines - sum(m.state in OVER for m in machines)
        cheapest = min((60 * job.minutes for job in ready), default=0)
        for _ in range(min(run.gpus, len(run.hand) + len(ready)) - living):
            if not purse.take(run.place.start_seconds, then=cheapest):
                short = True
                break
            run.machines, living = run.machines + 1, living + 1
        for job in ready if living else ():
            if len(run.hand) >= 2 * run.gpus:
                break
            if not purse.take(60 * job.minutes):
                short = True
            elif self._release(a, tell, job):
                run.hand[job.id] = job
        run.idle = 0 if short or len(run.hand) == len(open_) else 60 * settings().limits.idle_minutes
        used_up = run.before[1] + sum(m.paid for m in machines) >= run.most - 1
        if open_ and (used_up or short and not (run.hand and living)):
            return "limit", ""
        if run.hand:
            return "", ""
        return "failed" if any(r.state != "done" for r in of_phase(a, run.phase)) else "done", ""

    def _purse(self, run: Run, machines: list[Machine]) -> ledger.Purse:
        """What is left of my limit after everything that is at work already."""
        start, worked = run.place.start_seconds * ledger.RESERVE, {m.job: m.worked for m in machines if m.state == "busy"}
        starting = [start - m.paid for m in machines if m.state == "starting"] + [start] * (run.machines - len(machines))
        jobs = [60 * job.minutes * ledger.RESERVE - worked.get(job.id, 0) for job in run.hand.values()]
        return ledger.Purse(run.most - run.before[1] - sum(m.paid for m in machines) - sum(max(0, left) for left in (*starting, *jobs)))

    def _release(self, a: Avatar, tell: Callable, job: Job) -> bool:
        """The folder of a job, complete and in one go. False: a file for it is missing."""
        files, job.inputs = job.inputs, {name: f"{name}{Path(file).suffix}" for name, file in job.inputs.items()}
        if job.kind == "clip.make" and "turn" not in files and (shown := leads.for_clip(job.item)):  # a large movement that a real adult has shown: only the points of the joints travel
            job.settings["lead"] = shown
        with self.store.unfinished("job") as work:
            (work / "in").mkdir()
            for name, file in files.items():
                try:
                    copy(self.store.file(a.id, file), work / "in" / job.inputs[name])
                except (FileNotFoundError, Refused):
                    r = _of(a, home(job)[0], job.item)
                    r.state, r.problem = "failed", f"A file for it is missing: {file or name}."
                    tell("info", f"“{r.name}” cannot be made. {r.problem} Everything else goes on.", f"{home(job)[0]}/{r.id}")
                    return False
            write(work / "job.json", job.model_dump_json(indent=1).encode())
            move(work, self.jobs / job.id)
        return True

    def _count(self, a: Avatar, run: Run) -> None:
        """The money until now, as the worker last said."""
        took, machines = self.worker.run(run.name)
        cost, paid = a.costs[run.number], run.before[1] + sum(m.paid for m in machines)
        cost.seconds, cost.gpu_seconds, cost.inr = round(run.before[0] + took, 1), round(paid, 3), max(cost.inr, round(ledger.rupees(run.place, paid), 2))

    def _progress(self, a: Avatar, run: Run, machines: list[Machine]) -> None:
        busy = [(run.hand[m.job], m.worked) for m in machines if m.state == "busy" and m.job in run.hand]
        doing = {(home(job)[0], job.item) for job, _ in busy}
        for name in LISTS[run.phase]:
            for r in getattr(a, name):
                if r.state in ("waiting", "running"):
                    r.state = "running" if (name, r.id) in doing else "waiting"
        left = sum(seconds(job.kind, run.place.id) for job in plan(a, run.phase, run.place.id)) - sum(worked for _, worked in busy)
        a.progress = Progress(percent=0, seconds_left=round(max(0, left) / max(1, sum(m.state not in OVER for m in machines))), now=[job.name for job, _ in busy])

    # --- the end of a run ---
    def _halt(self, run: Run) -> None:
        """All its machines end now. Comes back as soon as the worker says that they have."""
        if not run.machines or not self.worker.process:
            return
        run.stop, until = True, time.monotonic() + 10
        self._tell_worker()
        while self.worker.heard < self.worker.number and not self.worker.died():
            if time.monotonic() > until:  # it does not answer: they end together with it
                return self._worker_died()
            time.sleep(0.01)

    def _end(self, a: Avatar, tell: Callable, run: Run, how: str, say: str = "") -> None:
        self._halt(run)
        self._take_over(a, tell, run)  # what was finished in the last moment
        self._count(a, run)
        self._close(a, tell, run, how, say)

    def _close(self, a: Avatar, tell: Callable, run: Run, how: str, say: str) -> None:
        """Closes the books of this run. Everything that is finished stays."""
        made, cost = of_phase(a, run.phase), a.costs[run.number]
        for r in made:
            if r.state == "running":
                r.state = "waiting"
        kept, button = f"{sum(r.state == 'done' for r in made)} of {len(made)} parts are finished and kept.", "Go on"
        for part in a.parts:
            if part.word == "again":  # what was made waits for my new word, the rest stays marked
                part.items = [r.id for r in of_part(a, part.id) if r.word == "again"]
                if not part.items:
                    part.word, part.wrong, part.new = "", "", True
        if how == "done":
            say = "Everything is made. Judge the six parts and say yes."
            if run.phase == "checking":
                say = "The pictures and voices are ready. Look at them, choose a voice and say yes."
        elif how == "me":
            say = f"You stopped it. {kept}"
        elif how == "limit":
            hours = settings().limits.run_hours
            long = run.place.needs_limit and cost.gpu_seconds >= 3600 * hours - 2 * ledger.LAST_SECONDS
            say, button = f"{say or (f'The longest run of {hours:g} hours is over.' if long else f'The limit of ₹{cost.limit_inr:,.0f} is reached.')} {kept}", NEW_LIMIT
        elif not say:
            wrong = [f"“{r.name}”" for r in made if r.state == "failed" and r.problem != NOT_YET]
            say = f"{', '.join(wrong[:3])}{f' and {len(wrong) - 3} more' if len(wrong) > 3 else ''} did not succeed. {kept}" if wrong else f"What this place can make is made. {kept} The rest comes with the next prompts."
        cost.ended, cost.end, a.progress = datetime.now(timezone.utc), how, None
        states.change(a, {"done": "everything is made", "me": "stop"}.get(how, how))
        a.problem = None if how == "done" else Problem(say=say, do="go_on", button=button)
        tell("state", say)
        self.runs.pop(a.id, None)
        self.store.then.append(lambda: self._clear(a.id))

    def _broke_off(self, run: Run, say: str) -> None:
        self.runs.pop(run.avatar, None)
        try:
            self._halt(run)
            with self.store.edit(run.avatar) as (a, tell):
                self._count(a, run)
                self._close(a, tell, run, "failed", say)
        except Exception:  # not even that can be written, for example on a full disk: it goes on at the next start
            traceback.print_exc()

    def _clear(self, id: str) -> None:
        """The jobs of this avatar go. They are planned again when they are needed."""
        for folder in self.jobs.glob(f"{id}.*"):
            self._away(folder)

    def _away(self, folder: Path) -> None:
        """First out of sight in one go: half a folder could look like a job that is not done yet. What a virus scanner still holds goes at the next start."""
        old = self.store.now / f"old-{secrets.token_hex(4)}"
        try:
            move(folder, old)
        except (FileNotFoundError, PermissionError):
            return
        gone(old)


def _most(place: type[Place], cost: Cost) -> float:
    """Seconds of machines that my limit pays, and on a rented place never more than the longest run (run_hours in trainer.toml)."""
    most = ledger.most_seconds(place, cost.gpus, cost.limit_inr)
    return min(most, 3600 * settings().limits.run_hours * cost.gpus - ledger.LAST_SECONDS) if place.needs_limit else most


def _of(a: Avatar, name: str, id: str) -> Result:
    return next(r for r in getattr(a, name) if r.id == id)
