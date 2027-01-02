"""The card of the button: what runs in the container at Modal while a run of the trainer is at work there, and the few words that both sides use.

The PC (modal_place.py) puts one folder for each job onto the Volume and says at the end, with `ready.json`, that it is complete. The container does one job after the other,
puts each result into done/ with a list of its files and their checksums, and writes its state every few seconds. Nothing is asked over a line of its own: if the PC is away,
the container goes on with what it has, waits a little, and ends by itself.

    runs/<run>/jobs/<key>/        job.json, in/, and last ready.json: {file: sha256}
    runs/<run>/done/<key>/        out/, result.json, and last ready.json. What is here is never made again
    runs/<run>/state-<call>.json  what it does now
    runs/<run>/ledger-<call>.json the seconds (modal_app.Watch)

`key`: the number of the job and a print of everything that goes into it. So the same job is found again whoever asks for it, and another one under the same number is another one.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..files import move

LIST, ORDER = "ready.json", "order.txt"
TAKES = {  # which image of modal_app.py does which jobs. tests/test_images.py compares it with the Pythons in each image
    "card": ("picture.make", "pose.make", "clip.make"),
    "voice_card": ("voice.make", "voice.read", "voice.train", "voice.prove", "face.film", "lesson.make"),
}
PACE = float(os.environ.get("TRAINER_CARD_PACE", "1"))  # the tests have less time
LOOK = 2.0 * PACE  # seconds between two looks for a new job
SAY = 5.0 * PACE  # seconds between two states


def machine_for(kind: str) -> str:
    """The function of modal_app.py for this kind of job; "": none has the Python for it."""
    return next((name for name, kinds in TAKES.items() if kind in kinds), "")


def checksum(file: Path) -> str:
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def print_of(folder: Path) -> str:
    """Of everything that decides what a job makes: its kind, its settings and the files that go in. Not its place, its minutes or the number of the try."""
    job = json.loads((folder / "job.json").read_text("utf-8"))
    files = {f.name: checksum(f) for f in sorted((folder / "in").iterdir()) if f.is_file()} if (folder / "in").is_dir() else {}
    later = json.loads((folder / "needs.json").read_text("utf-8")) if (folder / "needs.json").is_file() else {}
    said = json.dumps([job.get("kind"), job.get("item"), job.get("settings"), job.get("inputs"), files, later], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(said.encode()).hexdigest()


def key_of(folder: Path) -> str:
    return f"{json.loads((folder / 'job.json').read_text('utf-8'))['id']}-{print_of(folder)[:12]}"


def all_of(folder: Path) -> dict[str, str]:
    return {f.relative_to(folder).as_posix(): checksum(f) for f in sorted(folder.rglob("*")) if f.is_file() and f.name != LIST}


def complete(folder: Path) -> bool:
    """Its list is there, and every file is what the list says. Half a file is never used, on either side."""
    try:
        said = json.loads((folder / LIST).read_text("utf-8"))
        return bool(said) and all((folder / name).is_file() and checksum(folder / name) == sum_ for name, sum_ in said.items())
    except (OSError, ValueError, AttributeError):
        return False


def put(file: Path, said: dict) -> None:
    part = file.with_name(f"{file.name}.{os.getpid()}-{threading.get_ident()}.part")  # one for each who writes: two in the same one made a file of both
    part.write_text(json.dumps(said), "utf-8")
    move(part, file)


def same_as_done(job: Path, done: Path) -> bool:
    """Whether what lies in done/ was made from this very job. An old one without a print was made before there were any: the name of its run has no day, and it counts."""
    if not (job / ORDER).is_file() or not (done / ORDER).is_file():
        return True
    return (job / ORDER).read_text("utf-8") == (done / ORDER).read_text("utf-8")


def aside(done: Path) -> Path:
    """What was made from another order stays, under another name."""
    n = 1
    while (to := done.with_name(f"{done.name}.before-{n}")).exists():
        n += 1
    os.replace(done, to)
    return to


def serve(root: Path, call: str, machine: str, idle: float, over: Callable[[], bool], used: Callable[[], float], commit: Callable[[], None], reload: Callable[[], None],
          say: Callable[[str], None]) -> dict:
    """Does every job of this run for which this machine has the Python, until nothing comes any more or the limit is reached. Whoever
    wants the end before that stops the container: what is in done/ is safe."""
    from .. import run_job
    from ..tools import HAND

    room = Path(tempfile.gettempdir()) / "jobs"
    jobs, results, state = root / "jobs", root / "done", root / f"state-{call}.json"
    jobs.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    now = {"state": "free", "job": "", "worked": 0.0, "done": [], "call_id": os.environ.get("TRAINER_CALL_ID", "")}  # Modal's number of this call: the PC may have lost it
    began, ended, one = [time.monotonic()], threading.Event(), threading.Lock()

    def tell() -> None:
        """Its state, and everything that is finished, onto the Volume. If that fails once, the work goes on and the next time takes it along."""
        try:
            with one:  # the thread beside the work tells it too, and the later word is the one that stays
                put(state, now | {"worked": round(time.monotonic() - began[0], 1) if now["job"] else 0.0, "seconds": round(used(), 1), "at": time.time(), "machine": machine})
            commit()
        except Exception as e:  # noqa: BLE001
            print(f"The Volume was not written: {type(e).__name__}", flush=True)

    def beside() -> None:
        """While a job works the state goes on, and at the limit the tool is put down in the middle of it."""
        while not ended.wait(SAY):
            tell()
            if now["job"] and over():
                HAND.put_down()

    threading.Thread(target=beside, daemon=True).start()
    last, why = time.monotonic(), ""
    tell()
    try:
        while not why:
            _quietly(reload)
            if over():
                why = "ended by the wall"
            elif job := next((j for j in sorted(_folders(jobs), key=_when) if _open(j, results, machine, now["done"])), None):
                here = room / job.name
                shutil.rmtree(here, ignore_errors=True)
                try:
                    shutil.copytree(job, here)
                except OSError:  # the PC took it away in this moment
                    continue
                now["state"], now["job"], began[0] = "busy", job.name, time.monotonic()
                tell()
                result = run_job.run(here)
                if result.error and over():  # it was broken off from here: that is no fault of the job
                    now["job"] = ""
                    continue
                part = results / (job.name + ".part")
                shutil.rmtree(part, ignore_errors=True)
                shutil.copytree(here, part, ignore=shutil.ignore_patterns("in"))
                put(part / LIST, all_of(part))
                shutil.rmtree(results / job.name, ignore_errors=True)
                move(part, results / job.name)
                shutil.rmtree(here, ignore_errors=True)
                now["done"].append(job.name)
                say(f"{job.name}: {result.error or f'done in {time.monotonic() - began[0]:.0f} s'}")
                now["state"], now["job"], last = "free", "", time.monotonic()
                tell()
            elif time.monotonic() - last > idle:
                why = "nothing to do"
            else:
                time.sleep(LOOK)
    finally:
        ended.set()
        HAND.put_down()
        now["state"], now["job"], now["why"] = "ended", "", why or "broke off"
        tell()
    return {"why": now["why"], "done": now["done"], "seconds": round(used(), 1)}


def _folders(jobs: Path) -> list[Path]:
    """Nothing, if the last one was just taken away with its folder."""
    try:
        return list(jobs.iterdir())
    except OSError:
        return []


def _when(job: Path) -> tuple[float, str]:
    """The one that was sent first is done first."""
    try:
        return (job / LIST).stat().st_mtime, job.name
    except OSError:
        return float("inf"), job.name


def _open(job: Path, results: Path, machine: str, tried: list[str]) -> bool:
    """Complete, for this machine, and not made yet. What broke is tried again only when the PC sends it again (it takes the broken result away first)."""
    if job.name in tried and (results / job.name).is_dir() or (results / job.name / LIST).is_file() or not (job / LIST).is_file() or not complete(job):
        return False
    try:
        return machine_for(json.loads((job / "job.json").read_text("utf-8")).get("kind", "")) == machine
    except (OSError, ValueError):
        return False


def _quietly(do: Callable[[], None]) -> None:
    try:
        do()
    except Exception as e:  # noqa: BLE001 - a file is open, or the Volume does not answer now: the next look sees it
        print(f"The Volume was not read again: {type(e).__name__}", flush=True)
