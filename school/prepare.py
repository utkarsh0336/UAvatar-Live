"""Makes this PC ready for the school part. school/setup.ps1 (Windows) and school/setup.sh (Linux) find or load Python 3.12 and start this.

The packages lie in an environment of their own, named after the package list. So all sessions on a PC share one, and a session that needs a new package gets a new one
without disturbing the others.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
import venv
from pathlib import Path

from .settings import REPO, home

WANTED = REPO / "school/requirements.txt"


def folder() -> Path:
    lines = [line.strip() for line in WANTED.read_text("utf-8").splitlines() if line.strip() and not line.startswith("#")]
    return home() / "envs" / hashlib.sha256("\n".join(sorted(lines)).encode()).hexdigest()[:12]


def python() -> Path:
    return folder() / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def ready() -> bool:
    return (folder() / "complete").is_file()


def packages() -> str:
    if ready():
        return "are there"
    lock = folder().with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    while True:  # two sessions at the same moment: the second one waits for the first
        try:
            lock.touch(exist_ok=False)
            break
        except FileExistsError:
            if time.time() - lock.stat().st_mtime > 900:
                lock.unlink(missing_ok=True)
                continue
            time.sleep(2)
            if ready():
                return "are there"
    try:
        print("The free Python packages are loaded, about 90 MB ...", flush=True)
        shutil.rmtree(folder(), ignore_errors=True)
        venv.create(folder(), with_pip=True, symlinks=os.name != "nt")
        subprocess.run([python(), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", WANTED], check=True)
        (folder() / "complete").write_text("yes", "utf-8")
    finally:
        lock.unlink(missing_ok=True)
    return "loaded"


def website() -> str:
    if (REPO / "frontend/node_modules/vite").is_dir():
        return "are there"
    npm = shutil.which("npm")
    if not npm:
        return "are missing: the pages need Node.js 22 or newer, https://nodejs.org"
    print("The free packages of the website are loaded ...", flush=True)
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=REPO / "frontend", check=True, stdout=subprocess.DEVNULL)
    return "loaded"


def main() -> None:
    if sys.version_info[:2] != (3, 12):
        sys.exit("The school part is tried out with Python 3.12 only. Use school/setup.ps1 or school/setup.sh: they find it or load it.")
    print(f"  Python packages          {packages()}")
    if "--without-pages" not in sys.argv:
        print(f"  Packages of the website  {website()}")
    print("Ready. In the folder of the repository: python -m school")


if __name__ == "__main__":
    main()
