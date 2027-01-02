"""The one command of the module. In the folder of the repository:

    python -m trainer            starts the service and the website, and opens the pages
    python -m trainer index      builds the index again from the folders of the avatars
    python -m trainer try        a practice run in the pages, with a copy of the sample files; everything is deleted at the end.
                                 `try <data folder>` shows the real clips of that folder instead, in a copy too
    python -m trainer test       runs all tests, about three minutes; `test -k export` only those with this word in their name
    python -m trainer practice   shows one practice run in this window, about a minute
    python -m trainer voice      loads the voice and the ear for questions in the live lesson, 1.3 GB, once: for the desktop
    python -m trainer lips       `lips <recording of the page>` measures how far the lips are from the voice
    python -m trainer gpu        the rented card of Modal for prompt 14: `gpu plan`, `gpu step a`, `gpu proof`; all words: `gpu help`
    python -m trainer.store      the large free models: list, get, check. `get pictures` is what the graphics card of this PC needs for pictures and poses
    python -m trainer contract   writes openapi.json, the examples and the types of the pages again, after a change in trainer/contract

A new device first needs the setup command of trainer/README.md, once.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import prepare
from .settings import REPO, Wrong, big, data, settings

UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
UNTIL_CLOSED = "TRAINER_UNTIL_CLOSED"  # a program with this in its environment ends when its input is closed


def pages(exe: Path, env: dict[str, str], port: int, page: int, show: bool) -> int:
    """The service and the website together, until one of them ends or Ctrl+C is pressed."""
    node, front = shutil.which("node"), REPO / "frontend"
    if "missing" in (say := prepare.website()) or not node:
        sys.exit(f"The packages of the website {say}.")
    closed = threading.Event()
    if os.environ.get(UNTIL_CLOSED):  # a test started this, and it ends with the test
        threading.Thread(target=lambda: (sys.stdin.read(), closed.set()), daemon=True).start()
    env = os.environ | UTF8 | env | {"VITE_TRAINER": "1", "TRAINER_PORT": str(port), "TRAINER_PAGE": str(page), UNTIL_CLOSED: "1"}
    listens = ["--import", "data:text/javascript,process.stdin.resume()"]  # Vite ends with its input, but only if somebody reads it
    vite = [node, *listens, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(page), "--strictPort", "--logLevel", "silent"]
    # Both hold a pipe from here and end when it closes: nothing stays behind, whatever happens to this program.
    both = [subprocess.Popen([exe, "-m", "trainer.service"], cwd=REPO, env=env, stdin=subprocess.PIPE),
            subprocess.Popen(vite + ["--open", "/#create"] * show, cwd=front, env=env, stdin=subprocess.PIPE)]
    print(f"The pages: http://127.0.0.1:{page}/#create", flush=True)
    try:
        while all(p.poll() is None for p in both) and not closed.wait(0.2):
            pass
    except KeyboardInterrupt:  # both have got it too
        closed.set()
    if both[1].poll():
        print(f"The website did not start. Perhaps another program uses the port {page}, for example `npm run dev`: close it and try again.")
    for p in both:
        p.stdin.close()
    for p in both:
        try:
            p.wait(8)  # the service first saves what it does
        except subprocess.TimeoutExpired:
            p.terminate()
            p.wait()
    return 0 if closed.is_set() else max(abs(p.returncode) for p in both)


def attempt(exe: Path, real: str = "") -> int:
    """A place to try everything out, with a copy of the sample files: my own avatars are not touched. `real`: a data folder in which Eitan has real clips."""
    with tempfile.TemporaryDirectory(prefix="trainer-try-", ignore_cleanup_errors=True) as folder:
        env = {"UAVATAR_TRAINER_BIG": str(big("")), "UAVATAR_TRAINER_DATA": folder}
        if real:
            subprocess.run([exe, "-m", "trainer.tests.real", Path(real).resolve(), folder], cwd=REPO, env=os.environ | UTF8 | env, check=True)
        for part in ("avatars/eitan", "classroom", "practice"):
            if not real and (data() / part).is_dir():
                shutil.copytree(data() / part, Path(folder) / part, ignore=as_it_came if part == "avatars/eitan" else None)
        first = Path(folder) / "avatars/eitan/kit.json"
        if first.is_file() and not real:
            first.replace(first.with_name("avatar.json"))
        return pages(exe, env, int(os.environ.get("TRAINER_PORT", 8798)), int(os.environ.get("TRAINER_PAGE", 5183)), False)


def as_it_came(folder: str, names: list[str]) -> list[str]:
    """Only what the kit brought. What was made of the sample avatar since then stays out of the copy."""
    return [name for name in names if Path(folder).name == "eitan" and name not in ("avatar.json", "kit.json", "photos", "voices", "cutouts")]


def note(file: str, name: str, said: str) -> str:
    """One line for a class of tests that failed, in the form that GitHub shows beside the run: its log opens only for somebody who is signed in, these notes for everybody."""
    lines = said.splitlines()
    failed = [x.removeprefix("FAILED ").split(" - ")[0].split("::")[-1] for x in lines if x.startswith(("FAILED ", "ERROR "))]
    why = [x[1:].strip() for x in lines if x.startswith("E  ")][:12] or lines[-3:]
    safe = lambda text: text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    return f"::error title={safe(f'{file} {name} ' + ' '.join(failed[:4])).replace(':', ' ').replace(',', ' ')}::{safe(chr(10).join(why)[:1500])}"


def tests(exe: Path, more: list[str]) -> int:
    """Every class with tests is a program of its own, and as many run at the same time as this PC has processors. The one that counts seconds runs first, alone."""
    run, how = [exe, "-m", "pytest", "-q", "-p", "no:cacheprovider"], {"cwd": REPO, "env": os.environ | UTF8}
    if more:
        return subprocess.call([*run, "trainer/tests", *more], **how)
    files = sorted((REPO / "trainer/tests").glob("test_*.py"))
    classes = r"^class (\w+)\((.*?)(?=^class |\Z)"
    parts = [(f, name) for f in files for name, text in re.findall(classes, f.read_text("utf-8"), re.M | re.S) if "def test_" in text]
    heavy = {("test_checks", "Photos"), ("test_checks", "Clips"), ("test_service", "PhotosAndFiles"), ("test_service", "Eitan")}  # the models on Eitan's and Noa's pictures
    parts.sort(key=lambda part: (part[0].stem, part[1]) in heavy)  # they keep the processors busy: they come last, beside fewer tests that count seconds
    timed = [part for part in parts if (part[0].stem, part[1]) == ("test_runs", "FromThePhotoToReady")]  # it measures the seconds of a whole run: first, alone

    def one(part: tuple[Path, str]) -> subprocess.CompletedProcess:
        return subprocess.run([*run, "::".join(map(str, part))], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", **how)

    def told(some: list, ends) -> int:
        worst = 0
        for (file, name), end in zip(some, ends):
            said, worst = end.stdout.strip(), max(worst, end.returncode)
            print(f"{file.stem} {name}: {said.splitlines()[-1]}" if not end.returncode else said, flush=True)
            if end.returncode and os.environ.get("GITHUB_ACTIONS"):
                print(note(file.stem, name, said), flush=True)
        return worst

    worst = told(timed, map(one, timed))
    rest = [part for part in parts if part not in timed]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        worst = max(worst, told(rest, pool.map(one, rest)))
    return worst


def main() -> None:
    in_window = {"practice": ["-m", "trainer.service.practice_run"], "contract": ["-m", "trainer.contract"], "voice": ["-m", "trainer.voice_models"], "index": ["-m", "trainer.service", "index"], "lips": ["-m", "trainer.checks.lips"], "gpu": ["-m", "trainer.gpu"]}
    sys.stdout.reconfigure(errors="replace")  # a window that cannot show ₹ or an accent gets a sign in its place, not a crash
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    if word not in ("", "try", "test", *in_window):
        sys.exit(__doc__)
    exe = prepare.python()
    if not exe.is_file():
        setup = r"powershell -ExecutionPolicy Bypass -File trainer\setup.ps1" if os.name == "nt" else "bash trainer/setup.sh"
        sys.exit(f"This device is not ready yet. Run once, in the folder of the repository: {setup}")
    prepare.packages()
    try:
        if word == "test":
            sys.exit(tests(exe, sys.argv[2:]))
        if word in in_window:
            sys.exit(subprocess.call([exe, *in_window[word], *sys.argv[2:]], cwd=REPO, env=os.environ | UTF8))
    except KeyboardInterrupt:
        sys.exit(1)
    if word:
        sys.exit(attempt(exe, *sys.argv[2:3]))
    try:
        mine = settings()
    except Wrong as e:
        sys.exit(str(e))
    sys.exit(pages(exe, {}, mine.port, mine.page, True))


if __name__ == "__main__":
    main()
