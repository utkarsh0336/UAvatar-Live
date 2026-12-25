"""The one command of the module. In the folder of the repository:

    python -m trainer            starts the service
    python -m trainer test       runs all tests, under half a minute
    python -m trainer practice   shows one practice run in this window, about a minute

The first time it makes a Python environment of its own in the private data folder, with free packages only.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import urllib.request
import venv
from pathlib import Path

from .home import REPO, big, write

# YuNet finds faces; it is in trainer/data/models.json (MIT licence).
FACES = ("face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
         "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/")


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


def main() -> None:
    if sys.version_info < (3, 12):
        sys.exit("The module needs Python 3.12 or newer: https://www.python.org/downloads/")
    what = {"": ["-m", "trainer.service"], "test": ["-m", "unittest", "discover", "-t", ".", "-s", "trainer/tests"], "practice": ["-m", "trainer.tests.practice_run"]}
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    if word not in what:
        sys.exit(__doc__)
    exe = python()
    face_finder()
    try:
        sys.exit(subprocess.call([exe, *what[word], *sys.argv[2:]], cwd=REPO, env=os.environ | {"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}))
    except KeyboardInterrupt:  # Ctrl+C goes to the service too: it saves and ends by itself
        pass


if __name__ == "__main__":
    main()
