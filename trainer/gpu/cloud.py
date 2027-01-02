"""The place "modal" seen from this PC: the key, the walls in dollars, the steps a to f of prompt 14, and the proof that nothing runs afterwards.

Three nets, each enough by itself, so that no machine and no cost stays behind:
1. Here: a step that its wall cannot pay does not begin. After every step, also after an error or Ctrl+C, everything of ours at Modal is stopped and Modal's own lists
   must show that nothing runs (`proof`).
2. In the container (modal_app.Watch): the seconds that the wall pays are counted in the Volume, over every restart; before the end it saves and ends.
3. At Modal: every function has a time limit, at most one container, nothing warm.

The Python of envs/modal speaks with Modal; the key comes from the key store into its environment only, never into a file, onto the screen or into a log.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from ..files import move, write
from ..settings import REPO, big, data, no_window
from . import keys

NAME = "uavatar-m01"  # our app at Modal; every other one is not ours
GPU = "RTX-PRO-6000"
APP = REPO / "trainer/gpu/modal_app.py"
CLASS_APP = REPO / "backend/modal_live/class_app.py"  # the card of a live class, for its trial and the load test: an app of its own, whose name also begins with NAME
OTHER_APPS = {"class": CLASS_APP, "load": CLASS_APP, "call": REPO / "backend/modal_live/live_app.py"}
FASTER = ("fast", "live", "beside")  # these words of modal_app.py need the Python of the faster live face
GPU_RATE = "gpu_hour_cost_rtx6000"
CPU, MEMORY_GIB, SMALL_MEMORY_GIB = 4.0, 48.0, 12.0  # as in modal_app.py, where they are limits too: the walls count the most that a container may take
FILL_CPU, FILL_MEMORY_GIB = 2.0, 4.0
IDLE_CPU, IDLE_MEMORY_GIB = 0.25, 0.5
WALLS = ("MONTH", "STEPS", "PRACTICE")  # the owner's budget: only in <private>/rented/modal/walls.json, never in git (the repository is public)
SHARE = 0.85  # of a wall the work may use: the rest pays starting, loading and saving, and what the bill shows late
STORAGE_DAYS = 5  # only for the example of `plan`
STAYS = ""  # no day is planned on which it is deleted: the deletion of 31 December was called off on 30 December 2026 (worklog/2026-12-30.md)
STORED = {  # GiB on the Volumes, and when each part is deleted at the latest (STAYS: the wall of a month keeps what it costs until the end of that month)
    "wan": (117.5, "uavatar-models", STAYS),
    "rest": (22.5, "uavatar-models", STAYS),
    "work": (3.0, "uavatar-work", STAYS),
    "speaking": (51.1, "uavatar-models", STAYS),  # counted from its own fill on
    "apt": (50.8, "uavatar-models", STAYS),  # AptAvatar, to be tested: the same
    "led": (64.6, "uavatar-models", STAYS),  # Wan2.2-VACE-Fun, never tried: the same
}
OWN_FILL = {"speaking": "speaking", "apt": "speaking-films", "led": "clips-led"}  # these came later than the others, each with a fill of its own: its id in trainer/store.py
A_MONTH_DAYS = 28  # a month of storage counted as 28 days: never less than Modal's own counting
LIVE_MINUTES = 20  # "Talk with Eitan" ends by itself after so many minutes
D_ROUNDS = 2
ESTIMATE = {"a": 760, "b": 4000, "c": 1450, "d": 2400, "e": 1440, "f": 900}  # seconds on the card of each step (the plan); not money
# Step "t": seconds on the card of each test, an estimate. class and beside: a first start compiles for 557 s (measured on 29 December 2026), then ten and six minutes at the pace of
# a lesson. load: the same for each card, and its price counts for all of them. tongues: twenty sentences in two languages, never measured. clip: one turn in one piece, with the loading; the same turn in two halves took 3.9 minutes
TESTS = {"call": 2800, "clip": 600, "apt_try": 700, "fast": 2300, "class": 1350, "beside": 1100, "load": 1350, "tongues": 900}
LONGEST = 2  # a step's function ends by itself after twice its estimate, long before a wall that is much larger than its job (f: what is left of the month)


class Refused(Exception):
    """In one sentence, why a step does not begin."""


class NoWalls(Refused):
    """The private file with the dollar walls is missing or broken."""


def walls() -> dict:
    """The dollar walls, read at every use from the private folder (or TRAINER_MODAL_WALLS): {"month": all on Modal this month, from its free credit only;
    "steps": the wall of each step a to f (what a to d leave goes to the next, e stays the owner's); "practice": all functions
    without a GPU together}. Without the file nothing starts."""
    file = Path(os.environ.get("TRAINER_MODAL_WALLS") or folder() / "walls.json")
    try:
        w = json.loads(file.read_text("utf-8"))
        said = {"MONTH": float(w["month"]), "STEPS": {k: float(v) for k, v in w["steps"].items()}, "PRACTICE": float(w["practice"])}
        given = str(w.get("for") or f"{datetime.fromtimestamp(file.stat().st_mtime):%Y-%m}")  # the month for which the owner gave them; without that word, the month in which the file was written
        numbers = [said["MONTH"], said["PRACTICE"], *said["STEPS"].values()]
        if not all(math.isfinite(n) and n >= 0 for n in numbers) or not set("abcdef") <= set(said["STEPS"]):  # JSON takes NaN, Infinity and 1e400: a wall of NaN would let a step through
            raise ValueError("a wall that is not a finite number of dollars")
        return said | {"FOR": given, "STORAGE_FREE": w.get("storage_free") is True}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise NoWalls(f"The dollar walls are missing or broken ({type(e).__name__}): {file} with month, steps, up_to and practice, from the owner's plan. "
                      "They stay out of git; nothing starts without them.") from None


def this_month() -> str:
    return f"{datetime.now():%Y-%m}"


def of_this_month() -> None:
    """A limit that the owner gave for December is not one for January: money is spent only inside limits that were given for the month that runs."""
    if (w := walls()).get("FOR", this_month()) != this_month():
        raise Refused(f"The limits in dollars were given for {w['FOR']}, and now it is {this_month()}. Nothing starts before they are given again: python -m trainer gpu limits")


def __getattr__(name: str):  # cloud.MONTH and the others, from the private file
    if name in WALLS:
        return walls()[name]
    raise AttributeError(name)


# --- the Python and the key ---
def python() -> Path:
    """envs/modal of this device, else the one of the school setup. TRAINER_MODAL_PYTHON: this one and no other."""
    if said := os.environ.get("TRAINER_MODAL_PYTHON", ""):
        if Path(said).is_file():
            return Path(said)
        raise Refused(f"The Python for Modal is not at {said} (TRAINER_MODAL_PYTHON).")
    for p in (big("envs/modal") / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
              Path(os.environ.get("LOCALAPPDATA", "~")) / "UAvatar-school/envs/modal/Scripts/python.exe"):
        if p.expanduser().is_file():
            return p.expanduser()
    raise Refused("The Python for Modal is missing. It is made with: python -m trainer gpu setup")


def setup() -> str:
    """envs/modal from trainer/requirements-modal.txt."""
    env = big("envs/modal")
    exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        subprocess.run([sys.executable, "-m", "venv", env], check=True, creationflags=no_window())
    subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", REPO / "trainer/requirements-modal.txt"], check=True, creationflags=no_window())
    return str(exe)


def environment() -> dict[str, str]:
    """For the Python of Modal: the key from the key store, and no config file, so that nothing else can stand in for it."""
    token, secret = keys.get("modal-token-id"), keys.get("modal-token-secret")
    if not (token and secret):
        raise Refused("The Modal token is not in the key store of this PC. Type it in with: python -m trainer gpu key modal")
    env = {k: v for k, v in os.environ.items() if not k.startswith("MODAL_")}
    folder().mkdir(parents=True, exist_ok=True)
    env |= {"MODAL_TOKEN_ID": token, "MODAL_TOKEN_SECRET": secret, "MODAL_CONFIG_PATH": str(folder() / "no-config.toml"), "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1", "UAVATAR_LIVE_GPU": "", "MODAL_LOGLEVEL": "WARNING"}
    if (proxy := keys.get("modal-proxy-key")) and (proxy_secret := keys.get("modal-proxy-secret")):
        env |= {"UAVATAR_PROXY_KEY": proxy, "UAVATAR_PROXY_SECRET": proxy_secret}
    return env


def folder() -> Path:
    """What this PC knows of Modal: the ledger, the logs, the results. In the private folder."""
    return data() / "rented/modal"


def log(line: str) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    with open(folder() / "log.txt", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {keys.hide(line)}\n")


def cli(*words: str, seconds: float = 120) -> str:
    """`python -m modal <words>`. What it says is shown without any key. It never gets the input of this program: in the worker that is the pipe of the service, and a Python
    that begins with a pipe on which another thread reads never comes back on Windows."""
    done = subprocess.run([python(), "-m", "modal", *words], env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                          timeout=seconds, creationflags=no_window())
    said = keys.hide(done.stdout)
    if done.returncode:
        raise Refused(f"modal {' '.join(words)} ended with {done.returncode}: {said.strip().splitlines()[-1] if said.strip() else 'no answer'}")
    return said


def _json(*words: str):
    said = cli(*words, "--json")
    return json.loads(said[said.index(next(c for c in said if c in "[{")):])


# --- what runs, and the proof that nothing does ---
def apps() -> list[dict]:
    return _json("app", "list")


def containers() -> list[dict]:
    return _json("container", "list")


def _running(a: dict) -> bool:
    return str(a.get("state", "")).lower() not in ("stopped", "stopping", "")


def ours(a: dict) -> bool:
    return str(a.get("description", a.get("name", ""))).startswith(NAME)


def _app_of(container: dict) -> str:
    return str(container.get("app_id") or container.get("App ID") or "")


def ours_run(said: dict) -> bool:
    """Whether something of this module runs, as a proof says it. One that says nothing proves nothing."""
    return bool(said.get("ours_run", not said.get("nothing_runs", False)))


def stop_all() -> list[str]:
    """Every app of ours that is not stopped, then every container of it that is still there. Others are not touched: `proof` names them.
    The app first: in modal 1.7.1 `container stop` alone cancels the running inputs and gives them to another container, so a fresh card could start."""
    stopped, problems = [], []
    every = [a for a in apps() if ours(a)]
    ids = {a["app_id"] for a in every}
    for a in every:
        if _running(a):
            try:
                cli("app", "stop", "--yes", a["app_id"])
                stopped.append(a["app_id"])
            except Refused as e:  # its containers are not stopped one by one: that would hand its input to a fresh card. Said, and the proof refuses the next start
                problems.append(f"app {a['app_id']} did not stop: {e}")
                ids.discard(a["app_id"])
    for c in containers():  # what is left of them: `modal container list --json` names them container_id and app_id (modal 1.7.1)
        box = str(c.get("container_id") or c.get("Container ID") or "")
        if box and _app_of(c) in ids:
            try:
                cli("container", "stop", "--yes", box)
                stopped.append(box)
            except Refused as e:  # it may have ended in the meantime: the proof says whether it still runs
                problems.append(str(e))
    log(f"stopped: {', '.join(stopped) or 'nothing was running'}" + (f"; {' | '.join(problems)}" if problems else ""))
    return stopped


def proof(tries: int = 6, volumes: bool = True) -> dict:
    """Modal's own lists. `nothing_runs`: no container and no app of the whole account. `ours_run`: one of this module; only that stops a new start, because a sales call or a
    class has an app of its own and may go on beside it (its cost is on the same bill, and the month counts the bill). A container of ours that is ending gets some seconds."""
    for n in range(tries):
        every, boxes = apps(), containers()
        running, mine = [a for a in every if _running(a)], {a.get("app_id") for a in every if ours(a)}
        ours_run = any(ours(a) for a in running) or any(_app_of(c) in mine for c in boxes)
        if not ours_run:
            break
        time.sleep(5 * (n + 1) if n < tries - 1 else 0)
    said = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "nothing_runs": not running and not boxes, "ours_run": ours_run, "apps_running": [f"{a.get('description')} {a.get('state')}" for a in running],
            "containers": len(boxes)}
    if volumes:
        said["volumes"] = stored_now()
    log(f"proof: {json.dumps(said)}")
    return said


def stored_now() -> list[dict]:
    """The Volumes in Modal's own list, with what this module put into them and what that costs a day (Modal's list has no sizes)."""
    try:
        names = [v.get("name") for v in _json("volume", "list")]
        a_day = rates()["storage"] / A_MONTH_DAYS
    except (Refused, ValueError, KeyError) as e:
        return [{"problem": f"The Volumes could not be listed: {e}"}]
    book = ledger()
    gone, there = book.get("deleted", {}), stored_since(book)
    out = []
    for name in names:
        gib = sum(size for part, (size, volume, _) in STORED.items() if volume == name and part not in gone and (part not in OWN_FILL or part in there))
        out.append({"name": name, "gib": gib, "dollars_a_day": round(gib * a_day, 3)} if gib else {"name": name, "gib": "not ours or empty"})
    return out


@contextmanager
def afterwards_nothing_runs(what: str) -> Iterator[dict]:
    """Whatever happens inside, also an error or Ctrl+C: stop everything of ours, then the proof."""
    end: dict = {}
    main = threading.current_thread() is threading.main_thread()  # signals only exist there: the page of e runs its step in a thread of its own
    old = signal.getsignal(signal.SIGINT) if main else None
    try:
        yield end
    finally:
        if main:
            signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl+C does not break off the stopping
        try:
            end["stopped"] = stop_all()
            end["proof"] = proof()
        except Exception as e:  # noqa: BLE001 - said loudly: the lead stops by hand then
            end["proof"] = {"nothing_runs": False, "problem": f"The proof failed: {e}. Look with: python -m trainer gpu proof"}
        finally:
            if main:
                signal.signal(signal.SIGINT, old)
        log(f"{what}: {json.dumps(end.get('proof'))}")


# --- dollars ---
def rates() -> dict[str, float]:
    said = _json("billing", "rates")
    return {"gpu": float(said[GPU_RATE]), "cpu": float(said["cpu_hour_cost"]), "memory": float(said["mem_gib_hour_cost"]), "storage": float(said["volume_storage_gib_month_cost"])}


def per_hour(r: dict[str, float], gpu: bool) -> float:
    """The most one container of ours can cost in an hour: Modal counts the larger of what is asked for and what is used, at most the limit."""
    return (r["gpu"] + CPU * r["cpu"] + MEMORY_GIB * r["memory"]) if gpu else (CPU * r["cpu"] + SMALL_MEMORY_GIB * r["memory"])


def bill() -> float:
    """What Modal counts for this month until now, before the credit."""
    return bill_parts()["all"]


def bill_parts() -> dict[str, float]:
    """The bill, its part for the Volumes (storage is counted on its own, see storage()), and what Modal gives back of it: some storage is free."""
    said = _json("billing", "summary")
    parts = said.get("metered_cost_breakdown") or {}
    free = float((said.get("adjustments") or {}).get("free_storage", 0) or 0)
    return {"all": float(said["metered_cost"]), "volumes": float(parts.get("volumes", 0) or 0), "volumes_given_back": max(0.0, -free)}


def stored_since(book: dict) -> dict[str, datetime]:
    """Each part of the Volumes that is there, and when it began to cost: from the first fill on, the speaking model from its own fill on."""
    fills = [p for p in book.get("practice", []) if p.get("word") == "fill" and p.get("began")]
    began = {part: [p["began"] for p in fills if part not in OWN_FILL or OWN_FILL[part] in p.get("what", "").removeprefix("fill ").split(", ")] for part in STORED}
    return {part: datetime.strptime(min(when), "%Y-%m-%d %H:%M:%S") for part, when in began.items() if when}


def filled(model: str) -> bool:
    """The book says that this model was put onto the Volume and not deleted: only for a model with a fill of its own. Asks nobody, and begins no new book:
    a page asks this also on a device that has never seen Modal."""
    part, book = next(part for part, own in OWN_FILL.items() if own == model), _read()
    fills = [p["began"] for p in book.get("practice", []) if p.get("word") == "fill" and p.get("began") and f"{model}: there" in str(p.get("answer"))]
    return bool(fills) and part not in book.get("deleted", {})


def storage(book: dict, rate_a_month: float, now: datetime | None = None) -> dict:
    """Dollars of the Volumes in the month of the book: stored until now, and still to come until the month ends, or until a part is deleted as planned (a day more for
    each day it is late)."""
    now = now or datetime.now()
    a_day, gone = rate_a_month / A_MONTH_DAYS, book.get("deleted", {})
    first = datetime.strptime(book["month"], "%Y-%m") if book.get("month") else datetime.min  # what was stored before this month stands on the bill of that month
    so_far = to_come = 0.0
    for part, since in stored_since(book).items():
        gib, _, until = STORED[part]
        end = datetime.strptime(gone[part], "%Y-%m-%d %H:%M:%S") if part in gone else None
        planned = datetime.strptime(until, "%Y-%m-%d %H:%M") if until else (now.replace(day=1) + timedelta(days=32)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        since = max(since, first)
        so_far += gib * a_day * max(0.0, ((end or now) - since).total_seconds() / 86400)
        if end is None:
            to_come += gib * a_day * ((planned if planned > now else now + timedelta(days=1)) - now).total_seconds() / 86400
    return {"so_far": round(so_far, 3), "to_come": round(to_come, 3)}


def stored_dollars(book: dict, r: dict[str, float], parts: dict[str, float]) -> float:
    """What the Volumes cost in this month, all of it: what the bill shows (or more, it shows it late) and what is still to come.
    Nothing while the bill itself gives all of it back (the owner's word of 29 December 2026). A bill that gives back less, or says nothing of it, counts in full.
    On the first days of a month the bill says nothing of the Volumes yet: then it counts as the month before ended (`storage_free` of the book, see carried()) or as the
    owner wrote it ("storage_free": true beside the walls). As soon as the bill shows a cost that it does not give back, that counts, whatever was written."""
    if parts["volumes"] > 0 and parts.get("volumes_given_back", 0.0) >= parts["volumes"] - 0.001:
        return 0.0
    if parts["volumes"] <= 0 and (book.get("storage_free") or walls().get("STORAGE_FREE")):
        return 0.0
    st = storage(book, r["storage"])
    return round(max(parts["volumes"], st["so_far"]) + st["to_come"], 3)


def ledger(now: float | None = None) -> dict:
    """The book of this month. `start`: the bill when it was opened; what was there before is not ours, but counts for the wall of the month.
    In a new month the old book stays byte for byte as ledger-<its month>.json. What was done, judged, chosen and stored goes on in the new one; only the money begins at zero."""
    book, month = _read(), this_month()
    if book.get("month") == month:
        return book
    if str(book.get("month", "")) > month:
        raise Refused(f"The clock of this PC says {month}, but the book of the card is already at {book['month']}. Nothing begins until the clock is right.")
    start = bill() if now is None else now  # asked before anything is written: without an answer the old book stays the book
    if (again := _read()).get("month") == month:  # another copy of the service opened it while the bill was asked, and a card may run in it already
        return again
    if book:
        _keep_old(book)
    book = {"month": month, "start": start} | carried(book)
    _save(book)
    return book


def _read() -> dict:
    """The book as it lies there, of whatever month; {}: there is none. A broken one is never replaced by an empty one."""
    file = folder() / "ledger.json"
    if not file.is_file():
        return {}
    try:
        book = json.loads(file.read_text("utf-8"))
        if not all(isinstance(book[k], list) for k in ("steps", "practice")):
            raise ValueError("no book")
        return book
    except (ValueError, KeyError, TypeError) as e:
        raise Refused(f"The book of the card cannot be read: {file} ({type(e).__name__}). It is not replaced; the older ones lie beside it as ledger-<month>.json.") from None


def _keep_old(book: dict) -> Path:
    """The old book under the name of its month, byte for byte. A book that already has this name is never written over."""
    whole, month = (folder() / "ledger.json").read_bytes(), str(book.get("month") or "without-month")
    for n in range(1, 100):
        file = folder() / (f"ledger-{month}.json" if n == 1 else f"ledger-{month}-{n}.json")
        if file.is_file() and file.read_bytes() == whole:
            return file
        if not file.exists():
            part = file.with_name(file.name + ".part")
            part.write_bytes(whole)
            if part.read_bytes() != whole:
                raise Refused(f"The old book could not be kept as {file}. Nothing was changed.")
            move(part, file)
            return file
    raise Refused(f"There are a hundred old books of {month} in {folder()}.")


def carried(old: dict) -> dict:
    """What a new month takes over from the book before: every line of a step with its run, its clips and its answer, the fills (what lies on the Volumes), the words of the judges,
    what was chosen and what was deleted. The dollars of a line go to `paid` and count no more. A run that is still open keeps its whole wall: it may end in this month."""
    def line(e: dict) -> dict:
        return dict(e) if e.get("open") else e | {"dollars": 0.0, "paid": round(float(e.get("paid", e.get("dollars")) or 0.0), 4), "month": e.get("month", old.get("month", ""))}

    last = next((e for e in reversed(old.get("steps", [])) if "stored" in e), {})  # `stored` 0 at the last start: the bill gave the Volumes back
    return {"steps": [line(e) for e in old.get("steps", [])],
            "practice": [line(e) for e in old.get("practice", []) if e.get("word") == "fill" or e.get("open")],
            "judged": dict(old.get("judged", {}))} | {k: old[k] for k in ("chosen", "chosen_from_b", "deleted", "people") if k in old} \
        | ({"storage_free": True} if old.get("storage_free") or (last and last["stored"] == 0) else {})


OF_JOBS = ("jobs", "pictures", "voices", "clip", "tongues")  # the words whose work is a list of job folders: what is done stays done, so a run that broke off goes on


def who() -> str:
    """Whose avatar this command is for (prompt14.who)."""
    return os.environ.get("TRAINER_WHO") or "eitan"


def own(book: dict) -> dict:
    """The part of the book that the order of the steps looks at: the lines of this avatar, and what was judged and chosen of it. The money is one for all of them."""
    steps = [e for e in book["steps"] if e.get("who", "eitan") == who()]
    return book | {"steps": steps} if who() == "eitan" else {"steps": steps} | book.get("people", {}).get(who(), {})


def keep_own(book: dict, **said) -> dict:
    """Writes what was judged or chosen of this avatar into the book."""
    here = book if who() == "eitan" else book.setdefault("people", {}).setdefault(who(), {})
    for name, value in said.items():
        here[name] = here.get(name, {}) | value if isinstance(value, dict) else value
    _save(book)
    return here


def run_name(base: str, step: str, word: str, clips: list[str] | None = None) -> str:
    """The name of the folder of a run, here and on the Volume: with its day, so what an older run left in done/ is never taken for a new one. The last run of this kind goes on
    under its own name while it is not finished, also on another day: what it has made is not made again."""
    book, day = ledger(), f"{datetime.now():%Y%m%d}"
    mine = [e for e in book.get("steps", []) if e.get("step") == step and e.get("word") == word
            and re.fullmatch(re.escape(base) + r"(\d*|-\d{8}(-\d+)?)", str(e.get("run", "")))]
    if mine and (mine[-1].get("open") or word in OF_JOBS and not finished(mine[-1]) and (clips is None or sorted(mine[-1].get("clips") or []) == sorted(clips))):
        return str(mine[-1]["run"])
    taken, n = {str(e.get("run", "")) for e in mine}, 1
    while (name := f"{base}-{day}" + (f"-{n}" if n > 1 else "")) in taken:
        n += 1
    return name


def finished(e: dict) -> bool:
    """Whether a run came to its end: nothing lost, no problem said, and with a list of jobs every one of them done. A picture of a middle that was not made before
    the clips counts for nothing here: the clip makes it itself, or it says why not in its own line (modal_app._middles_first)."""
    answer = e.get("answer") or {}
    said = answer.get("result", {})
    return not e.get("open") and not e.get("lost") and not answer.get("problem") and isinstance(said, dict) and not said.get("problem") \
        and all(str(v).startswith("done") for job, v in said.items() if e.get("word") in OF_JOBS and not job.endswith(" middle"))


def last_run(step: str, word: str = "jobs") -> str:
    """The run of this step that was made last, for the words that name it; "": none."""
    return next((str(e["run"]) for e in reversed(own(ledger())["steps"]) if e.get("step") == step and e.get("word") == word and e.get("run")), "")


def _save(book: dict) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    write(folder() / "ledger.json", json.dumps(book, indent=1).encode())  # all or nothing, each writer with a file of its own; it waits while a page or another copy of the service reads the book


def counted(book: dict) -> float:
    """The start, every step and every practice; a run that is still open counts with its whole wall."""
    return book.get("start", 0.0) + sum(s.get("dollars", 0) for s in book["steps"]) + sum(p.get("dollars", 0) for p in book["practice"])


def spent(book: dict | None = None, now: float | None = None, volumes: float = 0.0) -> float:
    """Work, without the Volumes: the larger of the bill and my own counting (the bill shows a run some minutes late)."""
    book = book or ledger()
    return max((bill() if now is None else now) - volumes, counted(book))


def of_step(book: dict, step: str) -> float:
    """What this step has used: every line of it, an open one with its whole reservation."""
    return sum(s.get("dollars", 0.0) or 0.0 for s in book["steps"] if s.get("step") == step)


def rounds(book: dict) -> set[str]:
    """The rounds of new tries of step d, one name for each: a run that goes on after a break is the same round."""
    return {str(e.get("run") or f"line {n}") for n, e in enumerate(book["steps"]) if e.get("step") == "d" and e.get("word") == "jobs"}


CHAIN = ("a", "b", "c", "d")  # ORDERS part 4: "a wall for each step; what is left over goes to the next one"; e and f stand apart, and so does t: a test of a model


def wall(step: str, so_far: float, book: dict, stored: float = 0.0, word: str = "", run: str = "") -> float:
    """Dollars that this step may use now; 0: it does not begin. In the owner's order (in_order) each of a to d has its own wall plus what the steps
    before it left over; never the other way. e has its own wall, kept for the owner the whole time: no other step touches what is left of it.
    f only if its wall is left of the month beyond e's reservation, and then what is left. t, the tests of models: each has the wall that the owner gives for it (steps.t_<word>
    in the private file), and nothing of the others. The month is the wall over all, with the Volumes
    (`stored`: all they cost this month, also what is still to come) and practice. A step that was done in an earlier month leaves nothing over: its wall was of that month."""
    w = walls()
    keep = 0.0 if step == "e" else max(0.0, w["STEPS"]["e"] - of_step(book, "e"))
    left = w["MONTH"] - keep - so_far - stored
    if step == "f":
        return max(0.0, left) if left >= w["STEPS"]["f"] else 0.0
    if step == "d" and word == "jobs" and len(rounds(book) - {run}) >= D_ROUNDS:
        return 0.0  # at most two rounds of new tries; one that was broken off goes on. The film again stays possible within d's wall
    if step == "e":
        if own(book).get("judged", {}).get("c") != "good":
            return 0.0
        most = w["STEPS"]["e"] - of_step(book, "e")
    elif step == "t":
        most = w["STEPS"].get(f"t_{word}", 0.0) - sum(s.get("dollars", 0.0) or 0.0 for s in book["steps"] if s.get("step") == "t" and s.get("word") == word)
    else:
        before = [s for s in CHAIN[:CHAIN.index(step)] if not any(e.get("step") == s and e.get("month") for e in book["steps"])]
        most = sum(w["STEPS"][s] - of_step(book, s) for s in (*before, step))  # its own wall and what the steps before it left
    return max(0.0, min(most, left))


def ran(book: dict, step: str, word: str = "") -> bool:
    """A finished line of this step (and word) in the ledger."""
    return any(s.get("step") == step and not s.get("open") and (not word or s.get("word") == word) for s in book["steps"])


def in_order(book: dict, step: str, word: str = "") -> str:
    """The owner's order: a, then b (all twelve clips again), fetch, judge and choose from b's tries, then c; d, e and f after c. Empty: it may begin.
    A test (t) waits for no step, only for the owner: without its own wall it does not begin. Each avatar has an order of its own."""
    book = own(book)
    if step == "t":
        return "" if walls()["STEPS"].get(f"t_{word}") else f"The owner has given no limit for this test yet (steps.t_{word} in the private walls file): nothing starts without it. The owner gives it: python -m trainer gpu limits --step t_{word}=<dollars>"
    if step in CHAIN and (later := [s for s in CHAIN[CHAIN.index(step) + 1:] if any(e.get("step") == s for e in book["steps"])]):
        return f"Step {step} does not run again: step {later[0]} has begun, and what {step} left belongs to it."  # d's rounds and its film stay inside d
    if step == "b" and not ran(book, "a"):
        return "Step b waits for step a."
    if step == "c":
        if not ran(book, "b", "jobs"):
            return "Step c waits for step b: all twelve clips are made again first (none of prompt 10 is final)."
        if "b" not in book.get("judged", {}) or not book.get("chosen_from_b"):
            name = next((str(s["run"]) for s in reversed(book["steps"]) if s.get("step") == "b" and s.get("run")), "<run>")
            return (f"Step c waits for the choice from b's tries: python -m trainer gpu fetch {name}, the judges look "
                    f"(python -m trainer gpu judge b good|bad), then python -m trainer gpu choose up_2={name},...")
    if step in ("d", "e", "f") and not ran(book, "c"):
        return f"Step {step} waits for step c."
    if step == "d" and word == "measure" and not ran(book, "d", "jobs"):
        return "The film of d comes after new tries of d."
    return ""


def judge(step: str, verdict: str) -> dict:
    """What the judges said about a step: e begins only after "c good"."""
    if verdict not in ("good", "bad"):
        raise Refused("Say good or bad.")
    return keep_own(ledger(), judged={step: verdict})["judged"]


def practice_wall(book: dict) -> float:
    return max(0.0, walls()["PRACTICE"] - sum(p.get("dollars", 0) for p in book["practice"]))


def room(book: dict) -> float:
    """What the month still allows for anything but e: the month wall minus all that is spent, the Volumes and what is left of e's wall, which stays the owner's."""
    parts, r = bill_parts(), rates()
    w = walls()
    keep = max(0.0, w["STEPS"]["e"] - of_step(book, "e"))
    return w["MONTH"] - keep - spent(book, parts["all"], parts["volumes"]) - stored_dollars(book, r, parts)


def practice_may(book: dict, dollars: float) -> float:
    """Practice and the proof of stopping: within the practice wall AND the month, never touching e's wall. Refused if `dollars` do not fit."""
    most = min(practice_wall(book), room(book))
    if dollars > most:
        raise Refused(f"Practice does not begin: it would reserve {dollars:.3f} dollars, but the practice wall and the month (e's wall kept aside) leave {max(0.0, most):.3f}.")
    return most


def seconds_for(dollars: float, hourly: float) -> int:
    return int(dollars * SHARE / hourly * 3600)


def longest(step: str, word: str, most: float, hourly: float) -> tuple[int, float]:
    """Seconds and dollars after which this run ends by itself, whatever it has done: `most` dollars of a limit, or so many times its estimate (LONGEST), whichever comes first."""
    seconds = min(seconds_for(min(most, 1e6), hourly), LONGEST * (TESTS[word] if step == "t" else ESTIMATE[step]))
    return seconds, min(most, seconds / 3600 * hourly / SHARE)  # only what the time limit can cost is reserved


def told(cost: dict, word: str, most: float = math.inf) -> dict[str, str]:
    """What a person reads before a trial. An estimate is no limit, so each of the two is called by its name. `cost`: expected() of the trial; `most`: what its limit still allows, if there is one."""
    seconds, dollars = longest("t", word, most, per_hour(rates(), gpu=True) * cost.get("cards", 1))
    return {"estimate": f"about {cost['seconds_on_the_card'] / 60:.0f} minutes of work and 1.5 for the start and the end: {cost['dollars']:.2f} dollars. It can be less or more. From: {cost['from']}",
            "at_most": f"{seconds / 60:.0f} minutes and {dollars:.2f} dollars{'' if most < math.inf else ', or your own limit when that is less'}. Then it ends by itself, finished or not"}


# --- the work of a step at Modal ---
RUNNING: dict[str, subprocess.Popen] = {}  # what runs now, by its word: "live" ends when its input is closed


def run_app(word: str, order: dict, seconds: float, shown: Callable[[str], None] = print, secret: bool = False) -> dict:
    """modal_app.py <word> <order>: its lines go into the log, and to `shown`, without any key. The last JSON line is the answer.
    It ends at the latest `seconds` + 5 minutes after it began: the container ended long before by its own watch.
    `secret`: the answer holds a key; then nothing is logged or shown, and only the answer comes back."""
    order = {"call": f"{datetime.now():%m%d-%H%M%S}"} | order  # one start: the watch in the container counts it anew
    env = environment() | ({"UAVATAR_FAST": "1"} if word in FASTER else {}) | {"UAVATAR_LIVE_GPU": GPU if order.get("gpu") else "", "UAVATAR_LIVE_TIMEOUT": str(int(order.get("deadline", 600)) + 60)}
    words = [word, json.dumps(order)]
    if word == "call":  # the container of the calls of Nancy and Jarvis, with its own words and settings
        from .call_try import as_live
        words, env = as_live(order, env)
    program = subprocess.Popen([python(), "-X", "utf8", OTHER_APPS.get(word, APP), *words], cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", creationflags=no_window())
    RUNNING[word] = program
    timer = threading.Timer(seconds + 300, program.kill)
    timer.start()
    last = ""
    try:
        for line in program.stdout:
            line = line.rstrip()
            if line.startswith("{"):
                last = line
            if secret:
                continue
            line = keys.hide(line)
            log(f"{word}: {line}")
            shown(line)
        program.wait()
    except BaseException:
        program.kill()
        raise
    finally:
        timer.cancel()
        RUNNING.pop(word, None)
    answer = json.loads(last if secret else keys.hide(last)) if last else {}
    if program.returncode:
        answer.setdefault("problem", f"modal_app.py {word} ended with {program.returncode}; the log: {folder() / 'log.txt'}")
    return answer


@contextmanager
def one_at_a_time() -> Iterator[None]:
    """Only one start at a time from this PC: a lock on a file that the system frees when this program ends, however it ends."""
    folder().mkdir(parents=True, exist_ok=True)
    f = open(folder() / "lock", "a+b")  # noqa: SIM115 - held for the whole run
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise Refused("Another step runs from this PC now. Wait until it has ended; look with: python -m trainer gpu proof") from None
    try:
        yield
    finally:
        try:
            f.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            f.close()


def _open(book: dict) -> list[tuple[str, dict]]:
    return [(kind, e) for kind in ("steps", "practice") for e in book[kind] if e.get("open")]


def _add(kind: str, entry: dict) -> None:
    book = ledger()
    book[kind].append(entry)
    _save(book)


def _change(kind: str, ident: str, **fields) -> dict:
    book = ledger()
    for e in book[kind]:
        if e.get("id") == ident:
            e.update(fields)
            _save(book)
            return e
    raise Refused(f"The ledger has no line {ident}.")


def measured(entry: dict, verdict: dict) -> dict:
    """What a trial measured about itself: whole in the answer, and its one sentence in the book, so that `all` knows it tomorrow."""
    _change("steps", entry["id"], verdict={k: verdict.get(k) for k in ("good", "why")})
    return entry | {"verdict": verdict}


def _heard(kind: str, ident: str, shown: Callable[[str], None]) -> Callable[[str], None]:
    """The lines of the run; the number of its call goes into the ledger at once, so that a lost driver can be followed."""
    def line(text: str) -> None:
        shown(text)
        if text.startswith('{"call": "fc-'):
            _change(kind, ident, call_id=json.loads(text)["call"])
    return line


def _before_a_start(book: dict, step: str = "", word: str = "") -> tuple[str, dict] | None:
    """Nothing may run at Modal before a start (its own lists). A step of ours that still runs is followed, if it is the same step; else the start is refused.
    A run whose driver was lost and that has ended since is settled first, from the watch in the Volume."""
    seen = proof(tries=1, volumes=False)
    going = _open(book)
    if ours_run(seen):
        same = [(k, e) for k, e in going if e.get("step") == step and e.get("word") == word and step]
        if same:
            return same[-1]
        raise Refused(f"Something still runs at Modal ({', '.join(seen['apps_running']) or str(seen['containers']) + ' containers'}). Nothing new begins. "
                      "The same step again follows it; else stop it with: python -m trainer gpu stop-all")
    for kind, e in going:
        _settle_lost(kind, e)
    return None


def settle(step: str, word: str) -> None:
    """Before what is left of a limit is counted: a run of this word whose program was lost and that has ended since is settled. One that still runs stays as it is."""
    if any(e.get("open") and e.get("step") == step and e.get("word") == word for e in ledger()["steps"]):
        with one_at_a_time():
            _before_a_start(ledger(), step, word)


def _settle_lost(kind: str, e: dict) -> dict:
    """A run whose driver was lost, and that does not run any more: its seconds from the watch in the Volume, else the most that it can have been: from its start until now, and never
    more than its whole wall."""
    seconds = None
    if e.get("run") and e.get("call"):
        said = run_app("read", {"file": f"runs/{e['run']}/ledger-{e['call']}.json"}, 120, lambda _: None)
        try:
            seconds = float(json.loads(said.get("text") or "{}").get("seconds"))
        except (TypeError, ValueError):
            seconds = None
    reserved = float(e.get("reserved", e.get("dollars", 0)))
    try:
        most = max(0.0, (datetime.now() - datetime.strptime(e["began"], "%Y-%m-%d %H:%M:%S")).total_seconds())
    except (KeyError, ValueError):
        most = math.inf
    dollars = min(reserved, (most if seconds is None else seconds + 180) / 3600 * float(e["hourly"]))  # 3 minutes for starting and loading
    log(f"settled after a lost driver: {e.get('id')}: {dollars:.3f} $ ({'watch' if seconds is not None else 'from its start until now, at most its wall'})")
    return _change(kind, e["id"], open=False, lost=True, seconds=seconds, dollars=round(dollars, 3))


def _follow(kind: str, e: dict, shown: Callable[[str], None]) -> dict:
    """Waits for a run that a lost driver started, never a second start; then everything stopped, the proof, and the ledger settled."""
    began = datetime.strptime(e["began"], "%Y-%m-%d %H:%M:%S")

    def left() -> float:
        return float(e.get("deadline_s", 0)) + 60 + 300 - (datetime.now() - began).total_seconds()

    shown(f"{e['id']} still runs: it is followed, nothing new begins.")
    end: dict = {}
    try:
        with afterwards_nothing_runs(f"follow {e['id']}") as end:
            if e.get("call_id") and left() > 0:
                answer = run_app("follow", {"call_id": e["call_id"], "deadline": max(30.0, left())}, max(30.0, left()), shown)
            else:
                answer = {"problem": "no call to follow (the live bridge, or its number never came back): waited for its wall"}
                while left() > 0 and ours_run(proof(tries=1, volumes=False)):
                    time.sleep(min(30.0, max(1.0, left())))
    except KeyboardInterrupt:
        answer = {"problem": "broken off by hand"}
    except Exception as x:  # noqa: BLE001
        answer = {"problem": keys.hide(f"{type(x).__name__}: {x}")}
    used = (datetime.now() - began).total_seconds()
    runs = ours_run(end.get("proof", {}))
    return _change(kind, e["id"], open=runs, followed=True, seconds=round(used), answer=answer, proof=end.get("proof"), nothing_runs=not runs,
                   dollars=round(float(e["reserved"]) if runs else min(float(e["reserved"]), used / 3600 * float(e["hourly"])), 3))


def _run(kind: str, entry: dict, word: str, order: dict, shown: Callable[[str], None], title: str) -> dict:
    """The ledger line with the whole wall before the start; after it, everything stopped, the proof, and the line settled. If the proof fails, the line stays open
    with its whole wall, and the next start must find that nothing runs."""
    entry |= {"open": True, "reserved": entry["dollars"]}
    _add(kind, entry)
    began, end = time.monotonic(), {}
    try:
        with awake(), afterwards_nothing_runs(title) as end:
            answer = run_app(word, order, order["deadline"], _heard(kind, entry["id"], shown))
    except KeyboardInterrupt:
        answer = {"problem": "broken off by hand"}
    except Exception as e:  # noqa: BLE001 - the line is settled by the proof, not left open with its whole wall
        answer = {"problem": keys.hide(f"{type(e).__name__}: {e}")}
    used = time.monotonic() - began
    runs = ours_run(end.get("proof", {}))
    return _change(kind, entry["id"], open=runs, seconds=round(used), nothing_runs=not runs, proof=end.get("proof"), answer=answer,
                   dollars=round(entry["reserved"] if runs else min(entry["reserved"], used / 3600 * entry["hourly"]), 4))


@contextmanager
def awake() -> Iterator[None]:
    """A laptop on its battery falls asleep after some minutes without a key, and the run is lost. Windows is asked to stay awake as long as this program runs it; no setting is changed. The lid still counts."""
    system = getattr(getattr(ctypes, "windll", None), "kernel32", None)
    if system:
        system.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    try:
        yield
    finally:
        if system:
            system.SetThreadExecutionState(0x80000000)


OLD = 120  # seconds: what was looked at before a question (nothing runs, what the month still allows) is old after that
ASKS: Callable[[str], bool] | None = None  # None: whoever starts has asked already (all_runs.py), or there was a button (talk.py)
_now = time.monotonic


@contextmanager
def asking(question: Callable[[str], bool]) -> Iterator[None]:
    """Meanwhile every start asks first. Here and not in front of the words of the command line: only here it is certain that something NEW begins (a run that still goes is followed, one
    that was lost and has ended is settled), and what it can cost at most."""
    global ASKS
    before, ASKS = ASKS, question
    try:
        yield
    finally:
        ASKS = before


def _yes(what: str) -> None:
    if ASKS is None:
        return
    asked = _now()
    if not ASKS(what):
        raise Refused("There was no yes. Nothing was started.")
    if _now() - asked > OLD:
        raise Refused("The yes came after more than two minutes, and what was looked at before it is old. Nothing was started. Give the same command again.")


def gpu_step(step: str, word: str, order: dict, shown: Callable[[str], None] = print, dollars: float | None = None, cards: int = 1) -> dict:
    """One piece of work on the card, within the wall of its step: one at a time, only when nothing runs at Modal, the whole wall in the ledger before the start.
    `cards`: only the load test rents several at once; then an hour costs so many times as much.
    The same step again while it still runs (its driver was lost) follows it and never starts a second one."""
    with one_at_a_time():
        book = ledger()
        if going := _before_a_start(book, step, word):  # it is followed to its end and stopped, whatever the limits say today
            return _follow(*going, shown)
        of_this_month()
        book, parts, r = ledger(), bill_parts(), rates()
        stored = stored_dollars(book, r, parts)
        so_far = spent(book, parts["all"], parts["volumes"])
        hourly = per_hour(r, gpu=True) * cards
        if why := in_order(book, step, word):
            raise Refused(why)
        most = min(wall(step, so_far, book, stored, word, order.get("run", "")), math.inf if dollars is None else dollars)
        deadline, most = longest(step, word, most, hourly)
        if deadline < 120:
            raise Refused(f"Step {step} does not begin: its wall leaves {most:.2f} dollars; {so_far:.2f} of {walls()['MONTH']:.0f} are spent this month, the Volumes take {stored:.2f}.")
        _yes(f"A card starts now (step {step}, {word}). It takes at most {most:.2f} dollars and {deadline / 60:.0f} minutes, and ends by itself.")
        call = f"{datetime.now():%m%d-%H%M%S}"
        order = order | {"gpu": True, "deadline": deadline, "call": call}
        entry = {"id": f"{step}-{word}-{call}", "step": step, "word": word, "who": who(), "run": order.get("run", ""), "call": call, "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
                 "wall": round(most, 2), "deadline_s": deadline, "hourly": round(hourly, 3), "bill_before": parts["all"], "stored": stored, "dollars": round(most, 3),
                 "clips": order.get("clips", [])}
        log(f"step {step} {word}: wall {most:.2f} $, {deadline} s at {hourly:.2f} $/h, {so_far:.2f} $ spent, the Volumes {stored:.2f} $")
        return _run("steps", entry, word, order, shown, f"step {step}")


def cpu_step(what: str, word: str, order: dict, shown: Callable[[str], None] = print) -> dict:
    """Work without a GPU: filling the Volume, practice with the stand-ins. Together at most PRACTICE dollars; one at a time, as the steps."""
    with one_at_a_time():
        book = ledger()
        if _before_a_start(book):
            raise Refused("Something still runs at Modal.")
        of_this_month()
        book, r = ledger(), rates()
        hourly = (FILL_CPU * r["cpu"] + FILL_MEMORY_GIB * r["memory"]) if word == "fill" else per_hour(r, gpu=False)
        most = min(practice_wall(book), room(book))  # the month and e's wall too, not only the practice wall
        if most < 0.05:
            raise Refused(f"Practice does not begin: the practice wall and the month (e's wall kept aside) leave {max(0.0, most):.3f} dollars.")
        deadline = min(seconds_for(most, hourly), 3 * 3600 if word == "fill" else 1500, int(order.get("deadline", 10**9)))  # practice is short; the fill loads 140 GB
        dollars = round((deadline + 120) / 3600 * hourly, 4)
        practice_may(book, dollars)
        _yes(f"A computer without a card starts now at Modal ({what}). It takes at most {dollars:.2f} dollars.")
        call = f"{datetime.now():%m%d-%H%M%S}"
        order = order | {"gpu": False, "deadline": deadline, "call": call}
        entry = {"id": f"practice-{word}-{call}", "what": what, "word": word, "run": order.get("run", ""), "call": call, "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
                 "deadline_s": deadline, "hourly": round(hourly, 4), "dollars": dollars}
        if word == "fill" and (again := [part for part in book.get("deleted", {}) if {"wan": "clips-full", **OWN_FILL}.get(part, "") in order.get("ids", [])]):
            _save(book | {"deleted": {part: at for part, at in book["deleted"].items() if part not in again}})  # it is stored again, so it costs again
        return _run("practice", entry, word, order, shown, what)


def prove_stop(shown: Callable[[str], None] = print) -> dict:
    """A container that waits on a quarter of a core, stopped from here while it runs: the proof that stop_all finds and stops what really runs."""
    with one_at_a_time():
        book = ledger()
        if _before_a_start(book):
            raise Refused("Something still runs at Modal.")
        r = rates()
        hourly, deadline = IDLE_CPU * r["cpu"] + IDLE_MEMORY_GIB * r["memory"], 300
        dollars = round((deadline + 120) / 3600 * hourly, 4)
        practice_may(book, dollars)
        _yes(f"A small computer starts now at Modal and is stopped from here. It takes at most {max(dollars, 0.01):.2f} dollars.")
        call = f"{datetime.now():%m%d-%H%M%S}"
        entry = {"id": f"practice-idle-{call}", "what": "proof that stop_all stops a running container", "word": "idle", "call": call,
                 "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "deadline_s": deadline, "hourly": round(hourly, 4), "dollars": dollars}
        entry |= {"open": True, "reserved": entry["dollars"]}
        _add("practice", entry)
        seen: dict = {}
        driver = threading.Thread(target=lambda: seen.update(answer=run_app("idle", {"deadline": deadline, "call": call}, deadline, lambda _: None)), daemon=True)
        began = time.monotonic()
        with afterwards_nothing_runs("proof of stopping") as end:
            driver.start()
            boxes: list[dict] = []
            while not boxes and time.monotonic() - began < 240:
                time.sleep(10)
                boxes = containers()
            seen["containers_seen"] = len(boxes)
            seen["fields"] = sorted(boxes[0]) if boxes else []
            seen["stopped"] = stop_all()
            seen["right_after"] = proof(volumes=False)
        driver.join(timeout=200)
        used = time.monotonic() - began
        shown(json.dumps(seen))
        return _change("practice", entry["id"], open=not end["proof"].get("nothing_runs", False), seconds=round(used), nothing_runs=end["proof"].get("nothing_runs", False),
                       answer=seen, proof=end["proof"], dollars=round(min(entry["reserved"], used / 3600 * hourly), 4))


def storage_dollars(gib: float, r: dict[str, float], days: float = STORAGE_DAYS) -> float:
    return gib * r["storage"] * days / A_MONTH_DAYS
