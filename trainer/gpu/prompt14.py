"""Prompt 14 on Modal: the steps a to f of part 4 of the owner's orders. The lead session starts every GPU step by hand; nothing here starts one by itself.

    a  one very short run of each kind: the clip up_2 (17 pictures) and the live face for half a minute     1 dollar
    b  all twelve clips of the first test, with the whole Wan 2.2 model, 20 steps with guidance, in one run 8 dollars
    c  the live face for ten minutes in his own voice, the first word of ten answers, the same face, the film; then the live bridge for the recording   9 dollars
    d  new tries for the clips that the judges sent back, with a better sentence or pose, at most two rounds   6 dollars
    e  "Talk with Eitan": the live lesson on the card for the owner, at most 20 minutes                     3 dollars
    f  100 steps of the look and the voice add-on, only if 1.50 dollars are left                              1.50 dollars

The twelve new clips do not go into the avatar: they wait in <private>/rented/modal/runs/<run>/, beside the old ones, until the owner chooses.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from ..contract import Avatar, Job
from ..jobs import plan
from ..lists import load
from ..settings import data
from . import cloud

FILL = ["clips-full", "pictures", "cutout", "between", "tip", "live-face", "live-face-ear", "voice", "small", "speech", "answers"]
SHORT = "up_2"
SAMPLE = ("practice", "classroom")  # into /work/data, and from there into the data folder of the container  # the shortest of the twelve: 17 pictures


def avatar(name: str = "eitan") -> tuple[Avatar, Path]:
    folder = data() / "avatars" / name
    a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
    if a.person == "real" and not (a.consent and a.consent.rented):
        raise cloud.Refused(f"{a.name} is a real person, and the consent form does not allow rented machines: nothing of him leaves this PC.")
    return a, folder


def twelve() -> list[str]:
    """The movements of the first test, every turn before the one that plays it backwards."""
    ids = list(load("movements")["first_test"])
    backwards = {m["id"]: m["backwards"] for m in load("movements")["movements"] if m.get("backwards")}
    for later, first in backwards.items():
        if later in ids and first in ids and ids.index(later) < ids.index(first):
            ids.remove(later)
            ids.insert(ids.index(first) + 1, later)
    return ids


def clip_jobs(a: Avatar, folder: Path, ids: list[str], run: str, changes: dict | None = None) -> Path:
    """The folders of the jobs, as trainer/service/runs.py makes them, in <private>/rented/modal/runs/<run>/jobs. `changes`: {clip: {"text": ..., "first": file, "last": file}}
    for a new try with a better sentence or pose picture."""
    rows = {r.id: (step, kind, r, needs, inputs, settings) for step, kind, r, needs, inputs, settings in plan._training(a, "modal") if kind == "clip.make" and step == "movements"}
    moves = {m["id"]: m for m in load("movements")["movements"]}
    root = cloud.folder() / "runs" / run / "jobs"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    names = {id: f"{n:02d}-{id}" for n, id in enumerate(ids, 1)}
    for id in ids:
        step, kind, r, needs, inputs, settings = rows[id]
        inputs, settings, wanted = dict(inputs), dict(settings), (changes or {}).get(id, {})
        if wanted.get("text"):
            settings["text"] = wanted["text"]
        settings["seed"] = int(wanted.get("seed", settings.get("seed", 1)))
        later = {}
        if (first := moves[id].get("backwards")) in names and not wanted:  # the same turn as one in this run, backwards: no picture is made for it
            for name in ("half", "writing"):
                inputs.pop(name, None)
            settings.pop("half_way", None)
            inputs["turn"] = ""
            later["turn.mkv"] = f"{names[first]}/out/raw.mkv"
        job = Job(id=f"{a.id}.{step}.{id}.{run}", avatar=a.id, place="modal", kind=kind, step=step, item=id, name=r.name, attempt=r.tries + 1, needs=[], inputs={},
                  settings=settings, memory_gb=80, minutes=round(plan.seconds(kind, "modal") / 60, 2))
        to = root / names[id]
        (to / "in").mkdir(parents=True)
        for name, file in inputs.items():
            if name == "turn":
                job.inputs[name] = "turn.mkv"
                continue
            source = Path(wanted[name]) if name in ("first", "last") and wanted.get(name) else folder / file
            if not file and name not in wanted or not source.is_file():
                raise cloud.Refused(f"A file for the clip {id} is missing: {name}.")
            job.inputs[name] = f"{name}{source.suffix}"
            shutil.copyfile(source, to / "in" / job.inputs[name])
        (to / "job.json").write_text(job.model_dump_json(indent=1), "utf-8")
        if later:
            (to / "needs.json").write_text(json.dumps(later), "utf-8")
    return root


def upload_jobs(run: str, shown: Callable[[str], None] = print) -> None:
    said = cloud.run_app("upload", {"from": str(cloud.folder() / "runs" / run / "jobs"), "to": f"runs/{run}/jobs"}, 1800, shown)
    if "problem" in said:
        raise cloud.Refused(said["problem"])


def upload_avatar(folder: Path, shown: Callable[[str], None] = print) -> None:
    """Everything of the avatar that the live lesson needs, without the photos that it does not need: into /work/avatars/<id>."""
    with tempfile.TemporaryDirectory(prefix="trainer-modal-") as room:
        copy = Path(room) / folder.name
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("events.jsonl", "*.part", "raw.mkv", "try-*.mkv"))
        said = cloud.run_app("upload", {"from": str(copy), "to": f"avatars/{folder.name}"}, 1800, shown)
        if "problem" in said:
            raise cloud.Refused(said["problem"])
        for name in SAMPLE:  # the sample files of the kit that the service checks when it starts: no photo of a person
            if (data() / name).is_dir():
                said = cloud.run_app("upload", {"from": str(data() / name), "to": f"data/{name}"}, 600, shown)
    if "problem" in said:
        raise cloud.Refused(said["problem"])


def fetch(run: str, shown: Callable[[str], None] = print) -> dict:
    """Everything of the run into <private>/rented/modal/runs/<run>/, and whether every file opens."""
    to = cloud.folder() / "runs" / run / "came"
    said = cloud.run_app("download", {"from": f"runs/{run}", "to": str(to)}, 3600, shown)
    bad = [str(f.relative_to(to)) for f in to.rglob("*") if f.is_file() and not opens(f)]
    return {"folder": str(to), "files": said.get("files", 0), "do_not_open": bad}


def opens(file: Path) -> bool:
    """A film is decoded to the end, a picture is read, a JSON is parsed."""
    try:
        if file.suffix in (".mp4", ".mkv", ".wav"):
            import imageio_ffmpeg

            done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(file), "-f", "null", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  encoding="utf-8", errors="replace", timeout=600)
            return done.returncode == 0 and not done.stderr.strip()
        if file.suffix in (".png", ".jpg", ".webp"):
            from PIL import Image

            with Image.open(file) as picture:
                picture.load()
            return True
        if file.suffix == ".json":
            json.loads(file.read_text("utf-8"))
        return True
    except Exception:  # noqa: BLE001 - it does not open, that is the answer
        return False


# --- the steps ---
def fill(ids: list[str] | None = None, shown: Callable[[str], None] = print) -> dict:
    """The models into the Volume, by a function without a GPU."""
    return cloud.cpu_step("fill " + ", ".join(ids or FILL), "fill", {"ids": ids or FILL}, shown)


def practise(shown: Callable[[str], None] = print, parts: tuple[str, ...] = ("clips", "measure", "live")) -> list[dict]:
    """The way of every step without a GPU, with the stand-ins: a clip from a tiny random model, the drawn face, the live bridge. Nothing of it is a result."""
    a, folder = avatar()
    done = []
    if "clips" in parts:
        clip_jobs(a, folder, [SHORT, "down_2"], "practice-clips")  # the turns need the picture model, too large for a processor
        upload_jobs("practice-clips", shown)
        done.append(cloud.cpu_step("practice: two clips with the stand-in", "jobs", {"run": "practice-clips"}, shown))
    if "measure" in parts or "live" in parts:
        upload_avatar(folder, shown)
    if "measure" in parts:
        done.append(cloud.cpu_step("practice: the drawn face for half a minute", "measure", {"run": "practice-measure", "minutes": 0.5}, shown))
    if "live" in parts:
        done.append(practise_live(shown))
    return done


def practise_live(shown: Callable[[str], None] = print, minutes: float = 4) -> dict:
    """The live bridge without a GPU: the service in the container answers through the tunnel on this PC."""
    ports = {"service": free_port(), "face": free_port()}
    checked: dict = {}

    def looked(line: str) -> None:
        shown(line)
        if '"live": "open"' in line:  # asked beside, so that the lines of the tunnel go on being read
            threading.Thread(target=lambda: checked.update(service=_ask_through(ports["service"], minutes * 60 - 30)), daemon=True).start()

    entry = cloud.cpu_step("practice: the live bridge and the tunnel", "live", {"run": "practice-live", "ports": ports, "deadline": minutes * 60}, looked)
    entry["through_the_tunnel"] = checked.get("service", "not reached")
    return entry


def _ask_through(port: int, seconds: float) -> str:
    """The first page of the service in the container, through the tunnel. Then the tunnel is closed."""
    import time
    import urllib.request

    said, end = "no answer", time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/avatars", timeout=20) as r:
                said = f"{r.status} {r.read(200).decode('utf-8', 'replace')}"
                break
        except OSError as e:
            said = type(e).__name__
            time.sleep(5)
    if (program := cloud.RUNNING.get("live")) and program.stdin:
        program.stdin.close()
    return said


def free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def step(name: str, shown: Callable[[str], None] = print, clips: list[str] | None = None, changes: dict | None = None, minutes: float = 10,
         command: list[str] | None = None) -> list[dict]:
    """One step of the lead session. Each piece runs in its wall and ends with everything stopped and the proof."""
    a, folder = avatar()
    if name == "a":
        clip_jobs(a, folder, [SHORT], "a-clip")
        upload_jobs("a-clip", shown)
        upload_avatar(folder, shown)
        return [cloud.gpu_step("a", "jobs", {"run": "a-clip"}, shown, dollars=0.6),
                cloud.gpu_step("a", "measure", {"run": "a-live", "minutes": 0.5, "quick": True}, shown)]
    if name == "b":
        clip_jobs(a, folder, twelve(), "b-twelve")
        upload_jobs("b-twelve", shown)
        return [cloud.gpu_step("b", "jobs", {"run": "b-twelve"}, shown)]
    if name == "c":
        upload_avatar(folder, shown)
        done = [cloud.gpu_step("c", "measure", {"run": "c-live", "minutes": minutes}, shown, dollars=4.0)]
        if command:
            done.append(live("c", command, shown, minutes=12))
        return done
    if name == "d":
        book = cloud.ledger()
        rounds = sum(s["step"] == "d" for s in book["steps"] if s["word"] == "jobs")
        if not clips:
            raise cloud.Refused("Step d needs the clips that the judges sent back: --clips wait_1,ask_1")
        run = f"d{rounds + 1}-again"
        clip_jobs(a, folder, clips, run, changes)
        upload_jobs(run, shown)
        return [cloud.gpu_step("d", "jobs", {"run": run}, shown)]
    if name == "e":
        return [live("e", command, shown, minutes=cloud.LIVE_MINUTES)]
    if name == "f":
        raise cloud.Refused("Step f waits: the look add-on has no trainer yet (prompt 15), and the voice add-on needs the voice text of step 6, which Eitan does not have.")
    raise cloud.Refused(f"There is no step {name}: a to f.")


def live(name: str, command: list[str] | None, shown: Callable[[str], None] = print, minutes: float = 20, wait: Callable[[], None] | None = None) -> dict:
    """The live bridge on the card and the tunnel on this PC. `command` runs while it is open, with TRAINER_FACE and TRAINER_REMOTE pointing through the tunnel;
    without one it stays open until Enter is pressed, the minutes are over, or the wall is reached."""
    import os
    import threading

    ports = {"service": free_port(), "face": free_port()}
    done: dict = {}

    def looked(line: str) -> None:
        shown(line)
        if '"live": "open"' in line and "began" not in done:
            done["began"] = True
            threading.Thread(target=use, daemon=True).start()

    def use() -> None:
        env = os.environ | {"TRAINER_FACE": f"127.0.0.1:{ports['face']}", "TRAINER_REMOTE": f"http://127.0.0.1:{ports['service']}"}
        shown(f"Open: the service on the card answers at http://127.0.0.1:{ports['service']}, the face at 127.0.0.1:{ports['face']}.")
        try:
            if command:
                done["command"] = subprocess.run(command, env=env).returncode
            elif wait:
                wait()
            else:
                shown("Press Enter to end it.")
                sys.stdin.readline()
        finally:
            if (program := cloud.RUNNING.get("live")) and program.stdin:
                program.stdin.close()

    seconds = minutes * 60
    book = cloud.ledger()
    parts, r = cloud.bill_parts(), cloud.rates()
    so_far = cloud.spent(book, parts["all"], parts["volumes"])
    most = cloud.wall(name, so_far, book, cloud.stored_dollars(book, r, parts))
    hourly = cloud.per_hour(cloud.rates(), gpu=True)
    dollars = min(most, (seconds + 240) / 3600 * hourly / cloud.SHARE)  # the minutes, and four for starting
    entry = cloud.gpu_step(name, "live", {"run": f"{name}-live", "ports": ports}, looked, dollars=dollars)
    return entry | ({"command": done["command"]} if "command" in done else {})
