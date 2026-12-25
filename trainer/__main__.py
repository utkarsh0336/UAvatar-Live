"""The one command of the module. In the folder of the repository:

    python -m trainer            starts the service and the website, and opens the pages
    python -m trainer try        the same with a copy of the sample files, on other ports; everything is deleted at the end
    python -m trainer test       runs all tests, about half a minute
    python -m trainer practice   shows one practice run in this window, about a minute
    python -m trainer contract   writes openapi.json and the examples again, after a change in trainer/contract

A new device first needs the setup command of trainer/README.md, once.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import threading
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
    patience = 0.0
    try:
        while all(p.poll() is None for p in both) and not closed.wait(0.2):
            pass
    except KeyboardInterrupt:  # both have got it too, and the service saves what it does
        patience = 5
    if both[1].poll():
        print(f"The website did not start. Perhaps another program uses the port {page}, for example `npm run dev`: close it and try again.")
    for p in both:
        try:
            p.wait(patience)
        except subprocess.TimeoutExpired:
            p.terminate()
            p.wait()
    return max(abs(p.returncode) for p in both) if not patience and not closed.is_set() else 0


def attempt(exe: Path) -> int:
    """A place to try everything out: my own avatars are not touched."""
    with tempfile.TemporaryDirectory(prefix="trainer-try-", ignore_cleanup_errors=True) as folder:
        for part in ("avatars/eitan", "classroom", "practice"):
            if (data() / part).is_dir():
                shutil.copytree(data() / part, Path(folder) / part)
        env = {"UAVATAR_TRAINER_BIG": str(big("")), "UAVATAR_TRAINER_DATA": folder}
        return pages(exe, env, int(os.environ.get("TRAINER_PORT", 8798)), int(os.environ.get("TRAINER_PAGE", 5183)), False)


def main() -> None:
    in_window = {"test": ["-m", "pytest", "-q", "-p", "no:cacheprovider", "trainer/tests"], "practice": ["-m", "trainer.tests.practice_run"],
                 "contract": ["-m", "trainer.contract"]}
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    if word not in ("", "try", *in_window):
        sys.exit(__doc__)
    exe = prepare.python()
    if not exe.is_file():
        setup = r"powershell -ExecutionPolicy Bypass -File trainer\setup.ps1" if os.name == "nt" else "bash trainer/setup.sh"
        sys.exit(f"This device is not ready yet. Run once, in the folder of the repository: {setup}")
    prepare.packages()
    if word in in_window:
        try:
            sys.exit(subprocess.call([exe, *in_window[word], *sys.argv[2:]], cwd=REPO, env=os.environ | UTF8))
        except KeyboardInterrupt:
            sys.exit(1)
    if word:
        sys.exit(attempt(exe))
    try:
        mine = settings()
    except Wrong as e:
        sys.exit(str(e))
    sys.exit(pages(exe, {}, mine.port, mine.page, True))


if __name__ == "__main__":
    main()
