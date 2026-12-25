"""The one command of the module. In the folder of the repository:

    python -m trainer            starts the service and the website, and opens the pages
    python -m trainer try        the same with a copy of the sample files, on other ports; everything is deleted at the end
    python -m trainer test       runs all tests, under half a minute
    python -m trainer practice   shows one practice run in this window, about a minute

The first time it makes a Python environment of its own in the private data folder, with free packages only.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import venv
from pathlib import Path

from .home import REPO, big, home, write

# YuNet finds faces; it is in trainer/data/models.json (MIT licence).
FACES = ("face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
         "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/")
UTF8 = {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
UNTIL_CLOSED = "TRAINER_UNTIL_CLOSED"  # a program with this in its environment ends when its input is closed


def python() -> Path:
    """The Python of the module's own environment, with the packages of requirements.txt."""
    env = big("env")
    exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    wanted, mark = REPO / "trainer/requirements.txt", env / "requirements-loaded.txt"
    if not mark.is_file() or mark.read_bytes() != wanted.read_bytes():
        print(f"The free Python packages of the module are loaded once, about 130 MB, into {env}", flush=True)
        if not exe.is_file():
            venv.create(env, with_pip=True)
        subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", wanted], check=True)
        mark.write_bytes(wanted.read_bytes())
    return exe


def face_finder() -> None:
    """Without it the service still works, but it cannot count the people in a photo, and says so."""
    name, sha, address = FACES
    file = big("models") / name
    if file.is_file():
        return
    print("The face finder YuNet is loaded once, 0.2 MB.", flush=True)
    try:
        data = urllib.request.urlopen(address + name, timeout=30).read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise OSError("the file is not the one that was expected")
        write(file, data)
    except OSError as e:
        print(f"It could not be loaded: {e}. The check “one person” is left out until the next start.")


def pages(exe: Path, env: dict[str, str], port: str, page: str, show: bool) -> int:
    """The service and the website together, until one of them ends or Ctrl+C is pressed."""
    node, npm, front = shutil.which("node"), shutil.which("npm"), REPO / "frontend"
    if not node or not npm:
        sys.exit("The pages need Node.js: https://nodejs.org")
    if not (front / "node_modules/vite").is_dir():
        print("The free packages of the website are loaded once.", flush=True)
        subprocess.run([npm, "ci"], cwd=front, check=True)
    closed = threading.Event()
    if os.environ.get(UNTIL_CLOSED):  # a test started this, and it ends with the test
        threading.Thread(target=lambda: (sys.stdin.read(), closed.set()), daemon=True).start()
    env = os.environ | UTF8 | env | {"VITE_TRAINER": "1", "TRAINER_PORT": port, "TRAINER_PAGE": page, UNTIL_CLOSED: "1"}
    listens = ["--import", "data:text/javascript,process.stdin.resume()"]  # Vite ends with its input, but only if somebody reads it
    vite = [node, *listens, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", page, "--strictPort", "--logLevel", "silent"]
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
        for part in ("avatars/eitan", "classroom"):
            if (home() / part).is_dir():
                shutil.copytree(home() / part, Path(folder) / part)
        env = {"UAVATAR_TRAINER_BIG": str(big("")), "UAVATAR_TRAINER_DATA": folder}
        return pages(exe, env, os.environ.get("TRAINER_PORT", "8798"), os.environ.get("TRAINER_PAGE", "5183"), False)


def main() -> None:
    if sys.version_info < (3, 12):
        sys.exit("The module needs Python 3.12 or newer: https://www.python.org/downloads/")
    in_window = {"test": ["-m", "unittest", "discover", "-t", ".", "-s", "trainer/tests"], "practice": ["-m", "trainer.tests.practice_run"]}
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    if word not in ("", "try", *in_window):
        sys.exit(__doc__)
    exe = python()
    face_finder()
    if word in in_window:
        try:
            sys.exit(subprocess.call([exe, *in_window[word], *sys.argv[2:]], cwd=REPO, env=os.environ | UTF8))
        except KeyboardInterrupt:
            sys.exit(1)
    sys.exit(attempt(exe) if word else pages(exe, {}, os.environ.get("TRAINER_PORT", "8788"), os.environ.get("TRAINER_PAGE", "5173"), True))


if __name__ == "__main__":
    main()
