"""Modal behind the button: the place "modal" as the worker sees it. One card at a time.

The worker asks for a machine, gives it a job, looks and fetches, as at every other place. Everything that takes time happens in a thread of its own here:
it speaks with Modal through modal_app.py, the card in the container is trainer/gpu/card.py, and the books are those of trainer/gpu/cloud.py.

What keeps the money safe, each by itself:
- A card starts only when there is a job for it, inside the limit that was typed for this run, inside the month of the private walls, and only when nothing of ours runs.
- It ends by itself: at the limit, and when nobody has given it work for some minutes. So also when this PC is off.
- card.json says in the private folder which card was started. Whoever finds one that nobody needs stops it: this place, the next start of the service (`tidy`), or the
  small program that outlives the worker (`python -m trainer.gpu.modal_place close`).
What is finished lies in done/ on the Volume until this PC has it and has entered it in its books. So nothing that was paid is paid again, whoever breaks off in between.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from ..contract import JobResult
from ..files import gone, move, this_python, write
from ..settings import REPO, no_window, settings
from . import card, cloud, keys
from .base import Machine, Order, Rented, of_costs

LOOK = float(os.environ.get("TRAINER_MODAL_LOOK", "5"))  # seconds between two looks; the tests look more often
HOLD = 8  # so many looks a card that is free waits for another job of its own kind before it is changed for another card
START = 120  # seconds that are counted for the start of each card, before its own clock runs. Modal's bill counts them exactly
STALE = max(3.0, 9 * LOOK)  # so long its state may stay the same before Modal is asked whether it still works
SHORTEST = 120  # a card that could work for less than this does not start
NO_CARD = 20 * 60  # so long it waits for a free card; waiting costs nothing
NO_LINE = 15 * 60  # so long it tries to reach Modal before the run ends with a sentence
ABSENT = ("FileNotFoundError", "NotFoundError")
AGAIN = 3  # so often a file may arrive incomplete, or a start may fail


class Away(Exception):
    """Modal does not answer now. It is tried again."""


class Never(Exception):
    """It does not begin, and trying again does not help. `end`: how the run ends."""

    def __init__(self, say: str, end: str = "failed") -> None:
        super().__init__(say)
        self.end = end


def stand_in() -> bool:
    """A container without a card in which every job is done by its stand-in: for the tests, and for one try of the whole way for cents."""
    return os.environ.get("TRAINER_STAND_IN") == "1"


# --- which card was started: one file, so that it is found after a power cut ---
def record_file() -> Path:
    return cloud.folder() / "card.json"


def record() -> dict:
    try:
        return json.loads(record_file().read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def keep(said: dict) -> None:
    write(record_file(), said)


def end_program(program: subprocess.Popen) -> None:
    """With everything that it started: the python.exe of an environment on Windows only starts the real one, and killed alone it leaves that one behind."""
    if os.name == "nt" and program.poll() is None:
        subprocess.run(["taskkill", "/pid", str(program.pid), "/t", "/f"], stdin=subprocess.DEVNULL, capture_output=True, creationflags=no_window())
    else:
        program.kill()
    try:
        program.stdin.close()
    except (OSError, AttributeError):
        pass
    program.wait()


class Line:
    """One program of Modal's Python that stays open and answers one question after the other (modal_app.py lines)."""

    def __init__(self) -> None:
        self.program: subprocess.Popen | None = None
        self.said: queue.Queue = queue.Queue()
        self.n = 0

    def ask(self, word: str, order: dict, seconds: float = 120) -> dict:
        self.n += 1
        try:
            if not self.program or self.program.poll() is not None:
                self._open()
            self.program.stdin.write(json.dumps({"n": self.n, "word": word, "order": order}) + "\n")
            self.program.stdin.flush()
        except OSError as e:
            self.close()
            raise Away(f"The line to Modal broke ({type(e).__name__})") from None
        end = time.monotonic() + seconds
        while True:
            try:
                said = self.said.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                self.close()
                raise Away(f"Modal did not answer within {seconds:.0f} seconds") from None
            if said is None:
                self.close()
                raise Away("The line to Modal ended")
            if said.get("n") == self.n:
                return said["said"]

    def _open(self) -> None:
        self.said = queue.Queue()
        self.program = subprocess.Popen([cloud.python(), "-X", "utf8", cloud.APP, "lines", "{}"], cwd=REPO, env=cloud.environment(), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", creationflags=no_window())
        threading.Thread(target=self._hear, args=(self.program, self.said), daemon=True).start()

    @staticmethod
    def _hear(program: subprocess.Popen, said: queue.Queue) -> None:
        for line in program.stdout:
            if line.startswith('{"n"'):
                try:
                    said.put(json.loads(line))
                except ValueError:
                    pass
        said.put(None)

    def text(self, file: str) -> str:
        """What stands in a file of the Volume; "": it is not there."""
        said = self.ask("read", {"file": file})
        if said.get("problem") and said["problem"] not in ABSENT:
            raise Away(f"Modal did not give a file ({said['problem']})")
        return said.get("text", "")

    def do(self, word: str, order: dict, seconds: float = 1800) -> dict:
        said = self.ask(word, order, seconds)
        if said.get("problem") and said["problem"] not in ABSENT:
            raise Away(f"Modal did not do it ({said['problem']})")
        return said

    def close(self) -> None:
        program, self.program = self.program, None
        if program:
            end_program(program)


class Modal(Rented):
    id, name, usd_per_hour = "modal", of_costs("modal")["name"], of_costs("modal")["usd_per_hour"]
    about = "Rented. A card runs only while it works, one at a time, and ends at your limit by itself."
    most_gpus = best_gpus = 1
    start_seconds = START
    kinds = tuple(kind for kinds in card.TAKES.values() for kind in kinds)

    @classmethod
    def why_not(cls) -> str:
        """Only what this PC knows, in no time. `python -m trainer gpu ready` also asks Modal."""
        try:
            cloud.python()
            if not (keys.get("modal-token-id") and keys.get("modal-token-secret")):
                return "The key of Modal is not on this PC yet. It is typed in with: python -m trainer gpu key modal."
            cloud.of_this_month()
        except (cloud.Refused, keys.NoKeyStore) as e:
            return f"{str(e).rstrip('.')}."
        return "" if settings().limits.rupees else "No limit in rupees was given on this PC yet. It is typed in with: python -m trainer gpu limits."

    @classmethod
    def tidy(cls, at_work: set[str]) -> None:
        """The service has started: a card of a run that does not go on is stopped now. Without card.json nothing is asked and nothing is started."""
        if (said := record()) and said.get("avatar") not in at_work:
            keep(said | {"state": "closing"})
            close_beside()

    @classmethod
    def forget(cls, avatar: str) -> None:
        """The avatar was deleted: what lies on the Volume for it goes too, if anything ever went there."""
        if (cloud.folder() / "there" / run_of(avatar)).is_file():
            beside("forget", avatar)

    def __init__(self, order: Order) -> None:
        super().__init__(order)
        self.avatar = order.run.rsplit("/", 1)[0]
        self.run = run_of(self.avatar)
        self.lock = threading.RLock()
        self.began = self.last = time.monotonic()
        self.line = Line()
        self.thread: threading.Thread | None = None
        self.news, self.over = threading.Event(), False
        self.held = None  # the lock of cloud.one_at_a_time
        self.opened = False
        self.job: Path | None = None  # the folder of the job that the machine has
        self.brought: Path | None = None  # what it made, here and complete
        self.card: dict = {}  # as in card.json
        self.state: dict = {}  # what the card said last, and when that was
        self.fresh = self.asked = 0.0
        self.before = 0.0  # seconds of the cards of this machine that have ended
        self.sent: dict[str, int] = {}  # the jobs that lie there, and how often this card had done each of them when it was sent: one that broke may come a second time
        self.taken: list[tuple[str, Path, bool]] = []  # fetched: it goes from the Volume as soon as it stands in the books
        self.answer: dict = {}  # how the driver of the card ended
        self.failed = 0  # starts and files, one after the other
        self.silent = 0.0  # since when Modal does not answer

    # --- what the worker calls: nothing here waits ---
    def start(self) -> None:
        with self.lock:
            self.machines.append(Machine(f"GPU {len(self.machines) + 1}"))
            self.before = 0.0
        if not self.thread:
            self.thread = threading.Thread(target=self._work, daemon=True)
            self.thread.start()
        self.news.set()

    def look(self) -> list[Machine]:
        with self.lock:
            now, step = time.monotonic(), time.monotonic() - self.last
            self.seconds, self.last = now - self.began, now
            if m := self._machine():
                m.paid = max(m.paid, self._paid(now))
                m.idle = m.idle + step if m.state == "free" else 0
                if m.state == "busy":
                    m.worked = self._worked(now)
            return self.machines

    def next(self, jobs: list[str], folder: Path) -> list[str]:
        """First what the card that runs now can do: every change of the card is a start that is paid. And what was just finished may open the next job for
        this very card (the base picture opens the poses): so it is not changed in the same moment, only when nothing has come for a while."""
        with self.lock:
            had, m = self.card.get("machine"), self._machine()
        if not had:
            return jobs
        from ..jobs.worker import is_open
        jobs = [id for id in jobs if is_open(folder / id)]  # the order also names those that are done
        mine = [id for id in jobs if _machine_of(folder / id) == had]
        return mine + [id for id in jobs if id not in mine] if mine or not m or m.idle > HOLD * LOOK else []

    def give(self, machine: Machine, folder: Path) -> None:
        with self.lock:
            machine.state, machine.job, machine.worked, machine.idle = "busy", folder.name, 0, 0
            self.job, self.brought = folder, None
        self.news.set()

    def fetch(self, machine: Machine, folder: Path) -> JobResult:
        with self.lock:
            here, self.brought, self.job = self.brought, None, None
            machine.state, machine.idle = "free", 0
            result = JobResult.model_validate_json((here / "result.json").read_bytes())
            gone(folder / "out")
            if (here / "out").is_dir():
                move(here / "out", folder / "out")
            self.taken.append((here.name, folder, bool(result.error)))
            gone(here)
        self.news.set()
        return result

    def stop(self, machine: Machine) -> None:
        """The card ends, also if this worker ends the next moment: a small program of its own stops it and closes the books."""
        with self.lock:
            machine.state, self.job = "ended", None
            self._let_go()

    def close(self) -> None:
        with self.lock:
            self.over = True
            if self.card or self.taken:
                self._let_go()
        self.line.close()
        self.news.set()
        if self.thread:
            self.thread.join(20)

    def _let_go(self) -> None:
        """Under the lock: from now on the card belongs to the small program."""
        had, self.card, self.state, self.opened = self.card, {}, {}, False
        taken = [[key, str(folder)] for key, folder, _ in self.taken]
        if not had and taken and not record():  # no card works any more, but something that is here now lies there still
            had = {"run": self.run, "avatar": self.avatar, "machine": "", "id": ""}
        if had:
            self.taken = []
            keep(had | {"state": "closing", "taken": taken})
            if had["id"] and (program := cloud.RUNNING.get(had["machine"])):
                end_program(program)  # first this one, so that it cannot ask for a card after everything was stopped
            close_beside()
        self.news.set()

    def _machine(self) -> Machine | None:
        return next((m for m in reversed(self.machines) if m.state not in ("lost", "ended")), None)

    def _paid(self, now: float) -> float:
        """Seconds of this machine: the cards that have ended, and the one that works, by its own clock and by ours since it last spoke."""
        if not self.card or not self.state:
            return self.before
        until = self.state["seconds"] + (0 if self.state.get("state") == "ended" else now - self.fresh)
        return self.before + max(0.0, min(until, self.card["deadline"]) + START - self.card["counted"])

    def _worked(self, now: float) -> float:
        return self.state["worked"] + now - self.fresh if self.job and self.state.get("job", "").startswith(f"{self.job.name}-") else 0

    # --- the thread ---
    def _work(self) -> None:
        while not self.over:
            try:
                wait = self._turn()
                self.silent = 0.0
            except Never as e:
                self._end(str(e), e.end)
                wait = LOOK
            except (Away, cloud.Refused, subprocess.TimeoutExpired) as e:
                wait = self._does_not_answer(keys.hide(str(e)))
            except (OSError, ValueError, KeyError) as e:  # a file here: said, and the run ends with it
                cloud.log(f"button: {type(e).__name__}: {e}")
                self._end(f"This PC could not go on with the rented card: {type(e).__name__}.", "failed")
                wait = LOOK
            self._release()
            self.news.wait(wait)
            self.news.clear()
        self._release(always=True)

    def _release(self, always: bool = False) -> None:
        """The lock goes as soon as no card belongs to this place: whoever comes next gets it."""
        if self.held and (always or not self.card and not self.opened):
            held, self.held = self.held, None
            held.__exit__(None, None, None)

    def _end(self, say: str, how: str) -> None:
        with self.lock:
            if m := self._machine():
                m.problem, m.end = say, how
            self._let_go()

    def _does_not_answer(self, why: str) -> float:
        now = time.monotonic()
        self.silent = self.silent or now
        cloud.log(f"button: {why}")
        m = self._machine()
        if not m:
            return LOOK
        if now - self.silent > NO_LINE and not self.card:
            self._end(f"Modal did not answer for {NO_LINE // 60} minutes: {why.rstrip('.')}. Nothing runs there from this PC.", "failed")
        elif now - self.silent > 4 * LOOK:
            m.waits = f"Modal does not answer now. {'What is made there is kept. ' if self.card else ''}It is tried again."
        return min(60.0, max(LOOK, (now - self.silent) / 4))

    def _turn(self) -> float:
        """One look at everything. How long to wait until the next one."""
        with self.lock:
            m, job = self._machine(), self.job
        if not m or m.end:
            self._clean_up()
            return LOOK
        if not self.opened and not self._open(m):
            return LOOK
        if self.card:
            self._look_at_the_card(m)
        if job and not self.brought and m.state == "busy":
            return self._one(m, job)
        self._clean_up()
        return LOOK / 2

    def _open(self, m: Machine) -> bool:
        """The lock of this PC, and what an earlier worker left: its card goes on here, or it is stopped."""
        if not self.held:
            held = cloud.one_at_a_time()
            try:
                held.__enter__()
            except cloud.Refused:
                m.waits = "The rented card works for another avatar or another command, or it is just being stopped. This one comes after it."
                return False
            self.held = held
        said = record()
        if said and (said.get("run") != self.run or said.get("state") == "closing"):
            close_card(said, self.line)
            said = {}
        if said and not said.get("call_id") and not self.line.text(f"runs/{self.run}/state-{said['call']}.json"):
            close_card(said, self.line)  # the worker went while it asked for the card: whether one was given is not known, and none has spoken. It begins again
            said = {}
        if said:
            said["counted"] = said.get("seen", 0.0)  # the worker before this one has told the service so many seconds already
        with self.lock:
            if m is not self._machine():
                return False
            self.card, self.state, self.opened, m.waits, m.state = said, {}, True, "", "free"
            self.fresh = self.asked = time.monotonic()
        return True

    def _look_at_the_card(self, m: Machine) -> None:
        """Its state from the Volume. A card that does not speak any more: Modal is asked for it."""
        had, now = self.card, time.monotonic()
        text = self.line.text(f"runs/{self.run}/state-{had['call']}.json")
        try:
            said = json.loads(text) if text else {}
        except ValueError:  # not whole: no reason to end a card that works. The next look reads it anew, and if it stays so, Modal is asked
            said = {}
        with self.lock:
            if self.card is not had and self.card.get("call") != had["call"]:
                return  # stopped in the meantime
            if said and said.get("at") != self.state.get("at"):
                self.state, self.fresh, m.waits, self.failed = said, now, "", 0
                self.card["call_id"] = self.card.get("call_id") or said.get("call_id", "")
                if (paid := self.state["seconds"] + START) > self.card.get("seen", 0):
                    self.card["seen"] = paid
                    keep(self.card)
        if said.get("state") == "ended":
            return self._card_ended(m, said.get("why", ""))
        if not self.card.get("call_id"):
            if self.answer.get("problem"):
                return self._did_not_start(m, self.answer["problem"])
            if now - self.asked > 90 and not self.state:
                m.waits = "The program for the card is made ready at Modal. The first time this takes some minutes, and no card runs while it does."
            return
        if now - self.fresh < STALE:
            return
        how = self.line.ask("status", {"call_id": self.card["call_id"]})
        if how.get("state") != "works":
            return self._card_ended(m, "broke off")
        if not self.state:
            m.waits = "No card is free at Modal now. It begins by itself as soon as one is, and waiting costs nothing."
            if now - self.asked > NO_CARD:
                self._card_ended(m, "broke off")

    def _did_not_start(self, m: Machine, why: str) -> None:
        self.failed += 1
        self._close_the_card()
        if self.failed >= AGAIN:
            raise Never(f"The card did not start at Modal: {keys.hide(why).rstrip('.')}.")

    def _close_the_card(self) -> None:
        """In this thread, before the next one may begin."""
        had = self.card
        paid = close_card(had, self.line)
        with self.lock:
            self.before += max(0.0, paid - had["counted"]) if paid else 0.0
            self.card, self.state, self.answer = {}, {}, {}

    def _card_ended(self, m: Machine, why: str) -> None:
        self._close_the_card()
        if self.job and not self.brought and self._bring(m, self.job):  # it was finished in the last moment
            return
        if why == "ended by the wall":
            raise Never("", "limit")
        if why in ("broke off", "") and m.state in ("busy", "free"):
            with self.lock:
                m.paid, m.state, self.job = max(m.paid, self.before), "lost", None
                self.opened = False  # the machine after it begins from the start, also with the lock

    # --- one job ---
    def _one(self, m: Machine, folder: Path) -> float:
        key = card.key_of(folder)
        kind = json.loads((folder / "job.json").read_text("utf-8"))["kind"]
        if key not in self.sent or not self.card:  # first whether it is there already, also from a card that died in the meantime: then no new one is needed for it
            if self._bring(m, folder):
                return 0
            self._send(folder, key)
        machine = card.machine_for(kind)
        if self.card and self.card["machine"] != machine:  # another image: one card at a time
            self._close_the_card()
        if not self.card:
            self._spawn(m, machine)
            return LOOK / 2
        if self._times(key) > (before := self.sent.get(key, 0)):
            if self._bring(m, folder):
                return 0
            self._send(folder, key)  # it says that it is done, and it is not there: it was the time before, and the job has to lie there again,
            self.sent[key] = before  # or its files come with the next writing of the Volume: so the next look asks again, and the card does not stand idle
        self._one_ahead(machine)
        self._clean_up()
        return LOOK

    def _one_ahead(self, machine: str) -> None:
        """The next job is sent while this one works: the card has no pause while this PC fetches a film."""
        from ..jobs.worker import is_open
        for id in self.order.jobs:
            folder = self.job and self.job.parent / id
            if not folder or folder == self.job or not (folder / "job.json").is_file() or not is_open(folder):
                continue
            if card.machine_for(json.loads((folder / "job.json").read_text("utf-8"))["kind"]) == machine and (key := card.key_of(folder)) not in self.sent:
                if not self._done(key):
                    self._send(folder, key)
            return

    def _times(self, key: str) -> int:
        """So often this card has done this job, as far as it has said so."""
        return self.state.get("done", []).count(key)

    def _done(self, key: str) -> bool:
        return bool(self.line.text(f"runs/{self.run}/done/{key}/{card.LIST}"))

    def _send(self, folder: Path, key: str) -> None:
        """The whole folder, and last the list that says that it is complete. The mark that something of this avatar lies at Modal comes before it."""
        (cloud.folder() / "there").mkdir(parents=True, exist_ok=True)
        (cloud.folder() / "there" / self.run).touch()
        to = f"runs/{self.run}/jobs/{key}"
        if not self.line.text(f"{to}/{card.LIST}"):
            here = cloud.folder() / "runs" / self.run / "going" / key
            gone(here)
            (here / "all").mkdir(parents=True)
            (here / "list").mkdir()
            import shutil
            shutil.copytree(folder / "in", here / "all/in")
            shutil.copyfile(folder / "job.json", here / "all/job.json")
            (here / "all" / card.ORDER).write_text(card.print_of(folder), "utf-8")
            card.put(here / "list" / card.LIST, card.all_of(here / "all"))
            self.line.do("upload", {"from": str(here / "all"), "to": to})
            self.line.do("upload", {"from": str(here / "list"), "to": to})
            gone(here)
        self.sent[key] = self._times(key)

    def _bring(self, m: Machine, folder: Path) -> bool:
        """What was made from this job, if it is there: complete, or not at all. A result that broke off is not taken twice: it is made again."""
        key = card.key_of(folder)
        if not self._done(key):
            return False
        here = cloud.folder() / "runs" / self.run / "came" / key
        for n in range(AGAIN):
            gone(here)
            self.line.do("download", {"from": f"runs/{self.run}/done/{key}", "to": str(here)}, 3600)
            if card.complete(here):
                break
            cloud.log(f"button: {key} did not arrive complete, {n + 1}")
        else:
            gone(here)
            raise Away("A result did not arrive complete")
        broke = json.loads((here / "result.json").read_text("utf-8")).get("error")
        if broke and key not in self.sent:  # of an earlier try, and entered in the books then
            remove(self.line, self.run, key)
            self.sent.pop(key, None)
            gone(here)
            return False
        with self.lock:
            if self.job is not folder:  # stopped in the meantime: it stays on the Volume for the next time
                gone(here)
                return False
            self.brought, m.state = here, "finished"
        return True

    def _clean_up(self) -> None:
        """What was fetched goes from the Volume as soon as it stands in the books here, never before."""
        from ..jobs.worker import RESULT
        with self.lock:
            entered = [t for t in self.taken if (t[1] / RESULT).is_file() or not t[1].exists()]
            self.taken = [t for t in self.taken if t not in entered]
        for key, _, _ in entered:
            remove(self.line, self.run, key)
            self.sent.pop(key, None)

    # --- a card ---
    def _spawn(self, m: Machine, machine: str) -> None:
        """Every condition of the money, then the line in the ledger and card.json, and only then the start."""
        try:
            cloud.of_this_month()
        except cloud.Refused as e:
            raise Never(str(e)) from None
        cloud._before_a_start(cloud.ledger())  # nothing of ours runs; what was lost before is settled
        book, rates = cloud.ledger(), cloud.rates()
        hourly = cloud.per_hour(rates, gpu=not stand_in())
        mine = (self.order.most - sum(x.paid for x in self.machines) - START) * min(1.0, self.usd_per_hour / hourly if not stand_in() else 1.0)
        month = cloud.seconds_for(max(0.0, cloud.room(book)), hourly)
        seconds = int(min(mine, month))
        if seconds < SHORTEST:
            raise Never("" if mine <= month else "The limit of this month for the rented card is reached. It stands in the private walls of this PC.", "limit")
        now, call = f"{datetime.now():%Y-%m-%d %H:%M:%S}", f"{datetime.now():%m%d-%H%M%S}-{os.getpid() % 1000:03d}"
        dollars = round((seconds + START) / 3600 * hourly, 4)
        said = {"avatar": self.avatar, "run": self.run, "machine": machine, "call": call, "call_id": "", "id": f"button-{machine}-{call}", "began": now, "deadline": seconds,
                "hourly": hourly, "counted": 0.0, "state": "asked", "stand_in": stand_in()}
        with self.lock:
            if m is not self._machine() or self.over or m.state != "busy":
                return
            keep(said)
            self.card, self.state, self.answer, self.asked = said, {}, {}, time.monotonic()
            self.sent = dict.fromkeys(self.sent, 0)  # a new card has done nothing yet
            self.fresh = self.asked
        cloud._add("steps", {"id": said["id"], "step": "button", "word": machine, "who": self.avatar, "run": self.run, "call": call, "began": now, "deadline_s": seconds,
                             "hourly": round(hourly, 4), "wall": dollars, "dollars": dollars, "reserved": dollars, "open": True})
        cloud.log(f"button: {machine} for {self.run}: {seconds} s at {hourly:.2f} $/h")
        order = {"run": self.run, "call": call, "deadline": seconds, "gpu": not stand_in(), "stand_in": stand_in(), "idle": 60 * settings().limits.idle_minutes}
        threading.Thread(target=self._drive, args=(machine, order, said), daemon=True).start()

    def _drive(self, machine: str, order: dict, mine: dict) -> None:
        """The program that started the card waits for its end. If it dies, the card goes on: card.json and Modal's own number of the call are enough to find it again."""
        def heard(line: str) -> None:
            if line.startswith('{"call": "'):
                with self.lock:
                    if self.card is mine:
                        mine["call_id"], mine["state"] = json.loads(line)["call"], "works"
                        keep(mine)
        try:
            answer = cloud.run_app(machine, order, order["deadline"] + NO_CARD + 1800, heard)  # the first time the image is made before it starts
        except Exception as e:  # noqa: BLE001 - said by the thread that looks at the card
            answer = {"problem": f"{type(e).__name__}: {e}"}
        if self.card is mine:
            self.answer = answer
            self.news.set()


def remove(line: Line, run: str, key: str) -> None:
    """One job from the Volume. First the job, then the result: in the other order the card could begin it once more."""
    for part in ("jobs", "done"):
        line.do("remove", {"path": f"runs/{run}/{part}/{key}"})


def _machine_of(folder: Path) -> str:
    try:
        return card.machine_for(json.loads((folder / "job.json").read_text("utf-8"))["kind"])
    except (OSError, ValueError, KeyError):
        return ""  # it is done and gone


def run_of(avatar: str) -> str:
    """One folder on the Volume for each avatar, for all its runs: what one run made is there for the next one."""
    return f"button-{avatar}"


# --- the end of a card: here, or in a small program that outlives the worker ---
def close_card(said: dict, line: Line | None = None) -> float:
    """Everything of ours at Modal stopped, Modal's own lists as the proof, the seconds from the clock of the card, the line in the ledger settled, card.json gone.
    Gives back the seconds that were paid. Whoever calls this has the lock."""
    from ..jobs.worker import RESULT
    mine, line = line is None, line or Line()
    try:
        paid = _stopped(said, line) if said["id"] else 0.0
        for key, folder in said.get("taken", []):  # only what stands in the books of this PC: everything else stays there for the next time
            if (Path(folder) / RESULT).is_file() or not Path(folder).exists():
                remove(line, said["run"], key)
        record_file().unlink(missing_ok=True)
        return paid
    finally:
        if mine:
            line.close()


def _stopped(said: dict, line: Line) -> float:
    """Everything of ours, with the proof and the line in the ledger."""
    cloud.stop_all()
    proof = cloud.proof(volumes=False)
    if proof["ours_run"]:
        raise Away("The card does not stop yet")
    paid = max(_seconds(line, said), float(said.get("seen", 0)))
    dollars = round(min(paid, said["deadline"] + START) / 3600 * said["hourly"], 4)
    try:
        cloud._change("steps", said["id"], open=False, seconds=round(paid, 1), dollars=dollars, nothing_runs=True, proof=proof)
    except cloud.Refused:
        pass  # it ended before its line was written
    cloud.log(f"button: {said['id']} closed: {paid:.0f} s, {dollars:.3f} $, nothing of ours runs")
    return paid


def _seconds(line: Line, said: dict) -> float:
    """By the clock of the card, which is written every few seconds. 0: it never began, so it cost nothing that we know of."""
    most = 0.0
    for file in (f"state-{said['call']}.json", f"ledger-{said['call']}.json"):
        if text := line.text(f"runs/{said['run']}/{file}"):
            most = max(most, float(json.loads(text).get("seconds", 0)) + START)
    return most


def beside(*words: str) -> None:
    """A small program of its own that goes on when this one ends."""
    command, variables = this_python("-X", "utf8", "-m", "trainer.gpu.modal_place", *words)
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    subprocess.Popen(command, cwd=REPO, env=variables, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, start_new_session=os.name != "nt")


def close_beside() -> None:
    beside("close")


def patiently(do, hours: float = 6.0) -> bool:
    """Again and again until it has worked: the line may be down. The card ends by itself long before this gives up."""
    began, pause = time.monotonic(), 1.0
    while time.monotonic() - began < hours * 3600:
        if not cloud.folder().is_dir():  # with the private folder everything has gone that could still be closed; only a test takes it away
            return True
        try:
            with cloud.one_at_a_time():
                do()
            return True
        except (Away, cloud.Refused, subprocess.TimeoutExpired, OSError) as e:
            cloud.log(f"button, {do.__name__}: {keys.hide(str(e))}")
            time.sleep(pause)
            pause = min(60.0, 1.5 * pause)
    return False


def main(words: list[str]) -> int:
    def close() -> None:
        said = record()
        if said.get("state") == "closing":  # otherwise a new run has taken it, or it is stopped already
            close_card(said)

    def forget() -> None:
        line, run = Line(), run_of(words[1])
        try:
            line.do("remove", {"path": f"runs/{run}"})
            (cloud.folder() / "there" / run).unlink(missing_ok=True)
            gone(cloud.folder() / "runs" / run)
        finally:
            line.close()

    return 0 if patiently({"close": close, "forget": forget}[words[0]]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
