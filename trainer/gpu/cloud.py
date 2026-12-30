"""The place "modal" seen from this PC: the key, the walls in dollars, the steps a to f of prompt 14, and the proof that nothing runs afterwards.

Three nets, each enough by itself, so that no machine and no cost stays behind:
1. Here: a step that its wall cannot pay does not begin. After every step, also after an error or Ctrl+C, everything of ours at Modal is stopped and Modal's own lists
   must show that nothing runs (`proof`).
2. In the container (modal_app.Watch): the seconds that the wall pays are counted in the Volume, over every restart; before the end it saves and ends.
3. At Modal: every function has a time limit, at most one container, nothing warm.

The Python of envs/modal speaks with Modal; the key comes from the key store into its environment only, never into a file, onto the screen or into a log.
"""
from __future__ import annotations

import json
import math
import os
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

from ..settings import REPO, big, data
from . import keys

NAME = "uavatar-m01"  # our app at Modal; every other one is not ours
GPU = "RTX-PRO-6000"
APP = REPO / "trainer/gpu/modal_app.py"
GPU_RATE = "gpu_hour_cost_rtx6000"
CPU, MEMORY_GIB, SMALL_MEMORY_GIB = 4.0, 48.0, 12.0  # as in modal_app.py, where they are limits too: the walls count the most that a container may take
FILL_CPU, FILL_MEMORY_GIB = 2.0, 4.0
IDLE_CPU, IDLE_MEMORY_GIB = 0.25, 0.5
WALLS = ("MONTH", "STEPS", "PRACTICE")  # the owner's budget: only in <private>/rented/modal/walls.json, never in git (the repository is public)
SHARE = 0.85  # of a wall the work may use: the rest pays starting, loading and saving, and what the bill shows late
STORAGE_DAYS = 5  # the Volumes stay at most until 31 December
STORED = {  # GiB on the Volumes, and when each part is deleted at the latest: Wan right after d (`gpu clean wan`), the rest after e (`gpu clean all`)
    "wan": (117.5, "uavatar-models", "2026-12-28 00:00"),
    "rest": (22.5, "uavatar-models", "2027-01-01 00:00"),
    "work": (3.0, "uavatar-work", "2027-01-01 00:00"),
    "speaking": (51.1, "uavatar-models", "2027-01-01 00:00"),  # counted from its own fill on; `gpu clean speaking` when the films are fetched
    "apt": (50.8, "uavatar-models", "2027-01-01 00:00"),  # AptAvatar, to be tested: the same, `gpu clean apt`. After that day every day counts until it is deleted
}
OWN_FILL = {"speaking": "speaking", "apt": "speaking-films"}  # these came later than the others, each with a fill of its own: its id in trainer/store.py
A_MONTH_DAYS = 28  # a month of storage counted as 28 days: never less than Modal's own counting
LIVE_MINUTES = 20  # "Talk with Eitan" ends by itself after so many minutes
D_ROUNDS = 2
ESTIMATE = {"a": 760, "b": 4000, "c": 1450, "d": 2400, "e": 1440, "f": 900}  # seconds on the card of each step (the plan); not money
TESTS = {"apt_try": 700, "fast": 2300}  # the tests of 29 December 2026 (step "t"): seconds on the card of each, an estimate; nothing of them was measured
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
        numbers = [said["MONTH"], said["PRACTICE"], *said["STEPS"].values()]
        if not all(math.isfinite(n) and n >= 0 for n in numbers) or not set("abcdef") <= set(said["STEPS"]):  # JSON takes NaN, Infinity and 1e400: a wall of NaN would let a step through
            raise ValueError("a wall that is not a finite number of dollars")
        return said
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise NoWalls(f"The dollar walls are missing or broken ({type(e).__name__}): {file} with month, steps, up_to and practice, from the owner's plan. "
                      "They stay out of git; nothing starts without them.") from None


def __getattr__(name: str):  # cloud.MONTH and the others, from the private file
    if name in WALLS:
        return walls()[name]
    raise AttributeError(name)


# --- the Python and the key ---
def python() -> Path:
    """envs/modal of this device, else the one of the school setup."""
    for p in (os.environ.get("TRAINER_MODAL_PYTHON", ""), big("envs/modal") / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
              Path(os.environ.get("LOCALAPPDATA", "~")) / "UAvatar-school/envs/modal/Scripts/python.exe"):
        if p and Path(p).expanduser().is_file():
            return Path(p).expanduser()
    raise Refused("The Python for Modal is missing. It is made with: python -m trainer gpu setup")


def setup() -> str:
    """envs/modal from trainer/requirements-modal.txt."""
    env = big("envs/modal")
    exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        subprocess.run([sys.executable, "-m", "venv", env], check=True)
    subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", REPO / "trainer/requirements-modal.txt"], check=True)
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
    """`python -m modal <words>`. What it says is shown without any key."""
    done = subprocess.run([python(), "-m", "modal", *words], env=environment(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                          timeout=seconds)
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
        if box and str(c.get("app_id") or c.get("App ID") or "") in ids:
            try:
                cli("container", "stop", "--yes", box)
                stopped.append(box)
            except Refused as e:  # it may have ended in the meantime: the proof says whether it still runs
                problems.append(str(e))
    log(f"stopped: {', '.join(stopped) or 'nothing was running'}" + (f"; {' | '.join(problems)}" if problems else ""))
    return stopped


def proof(tries: int = 6, volumes: bool = True) -> dict:
    """Modal's own lists: no container, no app that is not stopped. A container that is ending gets some seconds."""
    for n in range(tries):
        running, boxes = [a for a in apps() if _running(a)], containers()
        if not running and not boxes:
            break
        time.sleep(5 * (n + 1) if n < tries - 1 else 0)
    said = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "nothing_runs": not running and not boxes, "apps_running": [f"{a.get('description')} {a.get('state')}" for a in running],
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
        gib = sum(size for part, (size, volume, _) in STORED.items() if volume == name and part not in gone and (part != "speaking" or part in there))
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


def storage(book: dict, rate_a_month: float, now: datetime | None = None) -> dict:
    """Dollars of the Volumes: stored from the first fill until now, and still to come until each part is deleted as planned (a day more for each day it is late)."""
    now = now or datetime.now()
    a_day, gone = rate_a_month / A_MONTH_DAYS, book.get("deleted", {})
    so_far = to_come = 0.0
    for part, since in stored_since(book).items():
        gib, _, until = STORED[part]
        end = datetime.strptime(gone[part], "%Y-%m-%d %H:%M:%S") if part in gone else None
        planned = datetime.strptime(until, "%Y-%m-%d %H:%M")
        so_far += gib * a_day * max(0.0, ((end or now) - since).total_seconds() / 86400)
        if end is None:
            to_come += gib * a_day * ((planned if planned > now else now + timedelta(days=1)) - now).total_seconds() / 86400
    return {"so_far": round(so_far, 3), "to_come": round(to_come, 3)}


def stored_dollars(book: dict, r: dict[str, float], parts: dict[str, float]) -> float:
    """What the Volumes cost in this month, all of it: what the bill shows (or more, it shows it late) and what is still to come.
    Nothing while the bill itself gives all of it back (the owner's word of 29 December 2026). A bill that gives back less, or says nothing of it, counts in full."""
    if parts["volumes"] > 0 and parts.get("volumes_given_back", 0.0) >= parts["volumes"] - 0.001:
        return 0.0
    st = storage(book, r["storage"])
    return round(max(parts["volumes"], st["so_far"]) + st["to_come"], 3)


def ledger(now: float | None = None) -> dict:
    """The book of this month. `start`: the bill when it was opened; what was there before is not ours, but counts for the wall of the month."""
    file = folder() / "ledger.json"
    book = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    month = f"{datetime.now():%Y-%m}"
    if book.get("month") != month:
        book = {"month": month, "start": bill() if now is None else now, "steps": [], "practice": [], "judged": {}}
        _save(book)
    return book


def _save(book: dict) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    part = folder() / "ledger.json.part"
    part.write_text(json.dumps(book, indent=1), "utf-8")
    os.replace(part, folder() / "ledger.json")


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


CHAIN = ("a", "b", "c", "d")  # ORDERS part 4: "a wall for each step; what is left over goes to the next one"; e and f stand apart, and so does t: a test of a model


def wall(step: str, so_far: float, book: dict, stored: float = 0.0, word: str = "") -> float:
    """Dollars that this step may use now; 0: it does not begin. In the owner's order (in_order) each of a to d has its own wall plus what the steps
    before it left over; never the other way. e has its own wall, kept for the owner the whole time: no other step touches what is left of it.
    f only if its wall is left of the month beyond e's reservation, and then what is left. t, the tests of models: each has the wall that the owner gives for it (steps.t_<word>
    in the private file), and nothing of the others. The month is the wall over all, with the Volumes
    (`stored`: all they cost this month, also what is still to come) and practice."""
    w = walls()
    keep = 0.0 if step == "e" else max(0.0, w["STEPS"]["e"] - of_step(book, "e"))
    left = w["MONTH"] - keep - so_far - stored
    if step == "f":
        return max(0.0, left) if left >= w["STEPS"]["f"] else 0.0
    if step == "d" and word == "jobs" and sum(s["step"] == "d" and s["word"] == "jobs" for s in book["steps"]) >= D_ROUNDS:
        return 0.0  # at most two rounds of new tries; the film again stays possible within d's wall
    if step == "e":
        if book.get("judged", {}).get("c") != "good":
            return 0.0
        own = w["STEPS"]["e"] - of_step(book, "e")
    elif step == "t":
        own = w["STEPS"].get(f"t_{word}", 0.0) - sum(s.get("dollars", 0.0) or 0.0 for s in book["steps"] if s.get("step") == "t" and s.get("word") == word)
    else:
        own = sum(w["STEPS"][s] - of_step(book, s) for s in CHAIN[:CHAIN.index(step) + 1])  # its own wall and what the steps before it left
    return max(0.0, min(own, left))


def ran(book: dict, step: str, word: str = "") -> bool:
    """A finished line of this step (and word) in the ledger."""
    return any(s.get("step") == step and not s.get("open") and (not word or s.get("word") == word) for s in book["steps"])


def in_order(book: dict, step: str, word: str = "") -> str:
    """The owner's order: a, then b (all twelve clips again), fetch, judge and choose from b's tries, then c; d, e and f after c. Empty: it may begin.
    A test (t) waits for no step, only for the owner: without its own wall it does not begin."""
    if step == "t":
        return "" if walls()["STEPS"].get(f"t_{word}") else f"The owner has given no limit for this test yet (steps.t_{word} in the private walls file): nothing starts without it."
    if step in CHAIN and (later := [s for s in CHAIN[CHAIN.index(step) + 1:] if any(e.get("step") == s for e in book["steps"])]):
        return f"Step {step} does not run again: step {later[0]} has begun, and what {step} left belongs to it."  # d's rounds and its film stay inside d
    if step == "b" and not ran(book, "a"):
        return "Step b waits for step a."
    if step == "c":
        if not ran(book, "b", "jobs"):
            return "Step c waits for step b: all twelve clips are made again first (none of prompt 10 is final)."
        if "b" not in book.get("judged", {}) or not book.get("chosen_from_b"):
            return ("Step c waits for the choice from b's tries: python -m trainer gpu fetch b-twelve, the judges look "
                    "(python -m trainer gpu judge b good|bad), then python -m trainer gpu choose up_2=b-twelve,...")
    if step in ("d", "e", "f") and not ran(book, "c"):
        return f"Step {step} waits for step c."
    if step == "d" and word == "measure" and not ran(book, "d", "jobs"):
        return "The film of d comes after new tries of d."
    return ""


def judge(step: str, verdict: str) -> dict:
    """What the judges said about a step: e begins only after "c good"."""
    if verdict not in ("good", "bad"):
        raise Refused("Say good or bad.")
    book = ledger()
    book.setdefault("judged", {})[step] = verdict
    _save(book)
    return book["judged"]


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


# --- the work of a step at Modal ---
RUNNING: dict[str, subprocess.Popen] = {}  # what runs now, by its word: "live" ends when its input is closed


def run_app(word: str, order: dict, seconds: float, shown: Callable[[str], None] = print, secret: bool = False) -> dict:
    """modal_app.py <word> <order>: its lines go into the log, and to `shown`, without any key. The last JSON line is the answer.
    It ends at the latest `seconds` + 5 minutes after it began: the container ended long before by its own watch.
    `secret`: the answer holds a key; then nothing is logged or shown, and only the answer comes back."""
    order = {"call": f"{datetime.now():%m%d-%H%M%S}"} | order  # one start: the watch in the container counts it anew
    env = environment() | ({"UAVATAR_FAST": "1"} if word == "fast" else {}) | {"UAVATAR_LIVE_GPU": GPU if order.get("gpu") else "", "UAVATAR_LIVE_TIMEOUT": str(int(order.get("deadline", 600)) + 60)}
    program = subprocess.Popen([python(), "-X", "utf8", APP, word, json.dumps(order)], cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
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
    if not seen["nothing_runs"]:
        same = [(k, e) for k, e in going if e.get("step") == step and e.get("word") == word and step]
        if same:
            return same[-1]
        raise Refused(f"Something still runs at Modal ({', '.join(seen['apps_running']) or str(seen['containers']) + ' containers'}). Nothing new begins. "
                      "The same step again follows it; else stop it with: python -m trainer gpu stop-all")
    for kind, e in going:
        _settle_lost(kind, e)
    return None


def _settle_lost(kind: str, e: dict) -> dict:
    """A run whose driver was lost, and that does not run any more: its seconds from the watch in the Volume, else its whole wall."""
    seconds = None
    if e.get("run") and e.get("call"):
        said = run_app("read", {"file": f"runs/{e['run']}/ledger-{e['call']}.json"}, 120, lambda _: None)
        try:
            seconds = float(json.loads(said.get("text") or "{}").get("seconds"))
        except (TypeError, ValueError):
            seconds = None
    reserved = float(e.get("reserved", e.get("dollars", 0)))
    dollars = reserved if seconds is None else min(reserved, (seconds + 180) / 3600 * float(e["hourly"]))  # 3 minutes for starting and loading
    log(f"settled after a lost driver: {e.get('id')}: {dollars:.3f} $ ({'watch' if seconds is not None else 'whole wall'})")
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
                while left() > 0 and not proof(tries=1, volumes=False)["nothing_runs"]:
                    time.sleep(min(30.0, max(1.0, left())))
    except KeyboardInterrupt:
        answer = {"problem": "broken off by hand"}
    except Exception as x:  # noqa: BLE001
        answer = {"problem": keys.hide(f"{type(x).__name__}: {x}")}
    used = (datetime.now() - began).total_seconds()
    runs = not end.get("proof", {}).get("nothing_runs", False)
    return _change(kind, e["id"], open=runs, followed=True, seconds=round(used), answer=answer, proof=end.get("proof"), nothing_runs=not runs,
                   dollars=round(float(e["reserved"]) if runs else min(float(e["reserved"]), used / 3600 * float(e["hourly"])), 3))


def _run(kind: str, entry: dict, word: str, order: dict, shown: Callable[[str], None], title: str) -> dict:
    """The ledger line with the whole wall before the start; after it, everything stopped, the proof, and the line settled. If the proof fails, the line stays open
    with its whole wall, and the next start must find that nothing runs."""
    entry |= {"open": True, "reserved": entry["dollars"]}
    _add(kind, entry)
    began, end = time.monotonic(), {}
    try:
        with afterwards_nothing_runs(title) as end:
            answer = run_app(word, order, order["deadline"], _heard(kind, entry["id"], shown))
    except KeyboardInterrupt:
        answer = {"problem": "broken off by hand"}
    except Exception as e:  # noqa: BLE001 - the line is settled by the proof, not left open with its whole wall
        answer = {"problem": keys.hide(f"{type(e).__name__}: {e}")}
    used = time.monotonic() - began
    runs = not end.get("proof", {}).get("nothing_runs", False)
    return _change(kind, entry["id"], open=runs, seconds=round(used), nothing_runs=not runs, proof=end.get("proof"), answer=answer,
                   dollars=round(entry["reserved"] if runs else min(entry["reserved"], used / 3600 * entry["hourly"]), 4))


def gpu_step(step: str, word: str, order: dict, shown: Callable[[str], None] = print, dollars: float | None = None) -> dict:
    """One piece of work on the card, within the wall of its step: one at a time, only when nothing runs at Modal, the whole wall in the ledger before the start.
    The same step again while it still runs (its driver was lost) follows it and never starts a second one."""
    with one_at_a_time():
        book = ledger()
        if going := _before_a_start(book, step, word):
            return _follow(*going, shown)
        book, parts, r = ledger(), bill_parts(), rates()
        stored = stored_dollars(book, r, parts)
        so_far = spent(book, parts["all"], parts["volumes"])
        hourly = per_hour(r, gpu=True)
        if why := in_order(book, step, word):
            raise Refused(why)
        most = wall(step, so_far, book, stored, word) if dollars is None else min(dollars, wall(step, so_far, book, stored, word))
        deadline = min(seconds_for(most, hourly), LONGEST * (TESTS[word] if step == "t" else ESTIMATE[step]))
        most = min(most, deadline / 3600 * hourly / SHARE)  # only what the time limit can cost is reserved
        if deadline < 120:
            raise Refused(f"Step {step} does not begin: its wall leaves {most:.2f} dollars; {so_far:.2f} of {walls()['MONTH']:.0f} are spent this month, the Volumes take {stored:.2f}.")
        call = f"{datetime.now():%m%d-%H%M%S}"
        order = order | {"gpu": True, "deadline": deadline, "call": call}
        entry = {"id": f"{step}-{word}-{call}", "step": step, "word": word, "run": order.get("run", ""), "call": call, "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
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
        book, r = ledger(), rates()
        hourly = (FILL_CPU * r["cpu"] + FILL_MEMORY_GIB * r["memory"]) if word == "fill" else per_hour(r, gpu=False)
        most = min(practice_wall(book), room(book))  # the month and e's wall too, not only the practice wall
        if most < 0.05:
            raise Refused(f"Practice does not begin: the practice wall and the month (e's wall kept aside) leave {max(0.0, most):.3f} dollars.")
        deadline = min(seconds_for(most, hourly), 3 * 3600 if word == "fill" else 1500, int(order.get("deadline", 10**9)))  # practice is short; the fill loads 140 GB
        call = f"{datetime.now():%m%d-%H%M%S}"
        order = order | {"gpu": False, "deadline": deadline, "call": call}
        entry = {"id": f"practice-{word}-{call}", "what": what, "word": word, "run": order.get("run", ""), "call": call, "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}",
                 "deadline_s": deadline, "hourly": round(hourly, 4), "dollars": round((deadline + 120) / 3600 * hourly, 4)}
        practice_may(book, entry["dollars"])
        return _run("practice", entry, word, order, shown, what)


def prove_stop(shown: Callable[[str], None] = print) -> dict:
    """A container that waits on a quarter of a core, stopped from here while it runs: the proof that stop_all finds and stops what really runs."""
    with one_at_a_time():
        book = ledger()
        if _before_a_start(book):
            raise Refused("Something still runs at Modal.")
        r = rates()
        hourly, deadline, call = IDLE_CPU * r["cpu"] + IDLE_MEMORY_GIB * r["memory"], 300, f"{datetime.now():%m%d-%H%M%S}"
        entry = {"id": f"practice-idle-{call}", "what": "proof that stop_all stops a running container", "word": "idle", "call": call,
                 "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "deadline_s": deadline, "hourly": round(hourly, 4), "dollars": round((deadline + 120) / 3600 * hourly, 4)}
        practice_may(book, entry["dollars"])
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
