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
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from ..settings import REPO, big, data
from . import keys

NAME = "uavatar-m01"  # our app at Modal; every other one is not ours
GPU = "RTX-PRO-6000"
APP = REPO / "trainer/gpu/modal_app.py"
GPU_RATE = "gpu_hour_cost_rtx6000"
CPU, MEMORY_GIB, SMALL_MEMORY_GIB = 4.0, 48.0, 12.0  # as in modal_app.py: the walls count the most that a container may take
MONTH = 27.0  # dollars for everything on Modal in December, from its free credit only
STEPS = {"a": 1.0, "b": 8.0, "c": 9.0, "d": 6.0, "e": 3.0, "f": 1.5}  # the wall of each step; what is left over goes to the next one
UP_TO = {"a": 1.0, "b": 9.0, "c": 18.0, "d": 24.0, "e": 27.0}  # what may be spent in all when the step ends
PRACTICE = 1.0  # all functions without a GPU together, before the first GPU second
SHARE = 0.85  # of a wall the work may use: the rest pays starting, loading and saving, and what the bill shows late
STORAGE_DAYS = 5  # the Volumes stay at most until 31 December
LIVE_MINUTES = 20  # "Talk with Eitan" ends by itself after so many minutes
D_ROUNDS = 2


class Refused(Exception):
    """In one sentence, why a step does not begin."""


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
    """Every app of ours that is not stopped, and every container of it. Others are not touched: `proof` names them."""
    stopped = []
    mine = [a for a in apps() if ours(a) and _running(a)]
    for a in mine:
        cli("app", "stop", "--yes", a["app_id"])
        stopped.append(a["app_id"])
    ids = {a["app_id"] for a in mine}
    for c in containers():
        if str(c.get("app_id", c.get("App ID", ""))) in ids:
            cli("container", "stop", "--yes", str(c.get("task_id", c.get("Container ID", ""))))
            stopped.append(str(c.get("task_id", c.get("Container ID", ""))))
    log(f"stopped: {', '.join(stopped) or 'nothing was running'}")
    return stopped


def proof(tries: int = 6) -> dict:
    """Modal's own lists: no container, no app that is not stopped. A container that is ending gets some seconds."""
    for n in range(tries):
        running, boxes = [a for a in apps() if _running(a)], containers()
        if not running and not boxes:
            break
        time.sleep(5 * (n + 1) if n < tries - 1 else 0)
    said = {"at": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "nothing_runs": not running and not boxes, "apps_running": [f"{a.get('description')} {a.get('state')}" for a in running],
            "containers": len(boxes)}
    log(f"proof: {json.dumps(said)}")
    return said


@contextmanager
def afterwards_nothing_runs(what: str) -> Iterator[dict]:
    """Whatever happens inside, also an error or Ctrl+C: stop everything of ours, then the proof."""
    end: dict = {}
    old = signal.getsignal(signal.SIGINT)
    try:
        yield end
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl+C does not break off the stopping
        try:
            end["stopped"] = stop_all()
            end["proof"] = proof()
        except Exception as e:  # noqa: BLE001 - said loudly: the lead stops by hand then
            end["proof"] = {"nothing_runs": False, "problem": f"The proof failed: {e}. Look with: python -m trainer gpu proof"}
        finally:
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
    return float(_json("billing", "summary")["metered_cost"])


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
    return book.get("start", 0.0) + sum(s.get("dollars", 0) for s in book["steps"]) + sum(p.get("dollars", 0) for p in book["practice"])


def spent(book: dict | None = None, now: float | None = None) -> float:
    """The larger of the bill and my own counting: the bill shows a run some minutes late."""
    book = book or ledger()
    return max(bill() if now is None else now, counted(book))


def wall(step: str, so_far: float, book: dict) -> float:
    """Dollars that this step may use now; 0: it does not begin. The steps count from what was spent before them and on practice, the month counts everything.
    Three dollars always stay for e, the owner's "Talk with Eitan"."""
    before = book.get("start", 0.0) + sum(p.get("dollars", 0) for p in book["practice"])
    steps = max(0.0, so_far - before)
    keep = 0.0 if step == "e" else STEPS["e"]
    left = MONTH - keep - so_far
    if step == "f":
        return STEPS["f"] if left >= STEPS["f"] else 0.0
    if step == "d" and sum(s["step"] == "d" and s["word"] == "jobs" for s in book["steps"]) >= D_ROUNDS:
        return 0.0
    if step == "e" and book.get("judged", {}).get("c") != "good":
        return 0.0
    return max(0.0, min(UP_TO[step] - steps, left))


def judge(step: str, verdict: str) -> dict:
    """What the judges said about a step: e begins only after "c good"."""
    if verdict not in ("good", "bad"):
        raise Refused("Say good or bad.")
    book = ledger()
    book.setdefault("judged", {})[step] = verdict
    _save(book)
    return book["judged"]


def practice_wall(book: dict) -> float:
    return max(0.0, PRACTICE - sum(p.get("dollars", 0) for p in book["practice"]))


def seconds_for(dollars: float, hourly: float) -> int:
    return int(dollars * SHARE / hourly * 3600)


# --- the work of a step at Modal ---
RUNNING: dict[str, subprocess.Popen] = {}  # what runs now, by its word: "live" ends when its input is closed


def run_app(word: str, order: dict, seconds: float, shown: Callable[[str], None] = print, secret: bool = False) -> dict:
    """modal_app.py <word> <order>: its lines go into the log, and to `shown`, without any key. The last JSON line is the answer.
    It ends at the latest `seconds` + 5 minutes after it began: the container ended long before by its own watch.
    `secret`: the answer holds a key; then nothing is logged or shown, and only the answer comes back."""
    order = {"call": f"{datetime.now():%m%d-%H%M%S}"} | order  # one start: the watch in the container counts it anew
    env = environment() | {"UAVATAR_LIVE_GPU": GPU if order.get("gpu") else "", "UAVATAR_LIVE_TIMEOUT": str(int(order.get("deadline", 600)) + 60)}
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


def gpu_step(step: str, word: str, order: dict, shown: Callable[[str], None] = print, dollars: float | None = None) -> dict:
    """One piece of work on the card, within the wall of its step. Afterwards: everything stopped and the proof, the cost in the ledger."""
    book = ledger()
    before = bill()
    so_far = spent(book, before)
    r = rates()
    hourly = per_hour(r, gpu=True)
    most = wall(step, so_far, book) if dollars is None else min(dollars, wall(step, so_far, book))
    deadline = seconds_for(most, hourly)
    if deadline < 120:
        raise Refused(f"Step {step} does not begin: its wall leaves {most:.2f} dollars, {so_far:.2f} of {MONTH:.0f} are spent this month.")
    order = order | {"gpu": True, "deadline": deadline}
    entry = {"step": step, "word": word, "run": order.get("run", ""), "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "wall": round(most, 2), "deadline_s": deadline,
             "hourly": round(hourly, 3), "bill_before": before}
    log(f"step {step} {word}: wall {most:.2f} $, {deadline} s at {hourly:.2f} $/h, {so_far:.2f} $ spent")
    began = time.monotonic()
    with afterwards_nothing_runs(f"step {step}") as end:
        try:
            answer = run_app(word, order, deadline, shown)
        except KeyboardInterrupt:
            answer = {"problem": "broken off by hand"}
    used = (time.monotonic() - began)
    entry |= {"seconds": round(used), "dollars": round(min(most, used / 3600 * hourly), 3), "nothing_runs": end["proof"].get("nothing_runs", False), "proof": end["proof"],
              "answer": answer}
    book = ledger()
    book["steps"].append(entry)
    _save(book)
    return entry


def cpu_step(what: str, word: str, order: dict, shown: Callable[[str], None] = print) -> dict:
    """Work without a GPU: filling the Volume, practice with the stand-ins. Together at most PRACTICE dollars."""
    book = ledger()
    hourly, most = per_hour(rates(), gpu=False), practice_wall(book)
    deadline = min(seconds_for(most, hourly), 1500) if word != "fill" else 3 * 3600  # practice is short; the fill loads 140 GB
    if most < 0.05:
        raise Refused(f"The dollar for practice without a GPU is used up: {PRACTICE - most:.2f} of {PRACTICE:.2f}.")
    order = order | {"gpu": False, "deadline": min(deadline, order.get("deadline", deadline))}
    at = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    began = time.monotonic()
    with afterwards_nothing_runs(what) as end:
        answer = run_app(word, order, order["deadline"], shown)
    used = time.monotonic() - began
    fill_hourly = 2 * rates()["cpu"] + 4 * rates()["memory"] if word == "fill" else hourly
    entry = {"what": what, "word": word, "began": at, "seconds": round(used), "hourly": round(fill_hourly, 4),
             "dollars": round(used / 3600 * fill_hourly, 4), "nothing_runs": end["proof"].get("nothing_runs", False), "answer": answer}
    book = ledger()
    book["practice"].append(entry)
    _save(book)
    return entry


def storage_dollars(gib: float, r: dict[str, float], days: int = STORAGE_DAYS) -> float:
    return gib * r["storage"] * days / 30
