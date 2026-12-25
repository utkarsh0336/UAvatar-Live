"""Makes this device ready: Python packages in an environment of their own, the private part of the kit, the small models of the checks, the packages of the website.

trainer/setup.ps1 (Windows) and trainer/setup.sh (Linux) find or load Python 3.12 and start this. Everything is free, and nothing is installed into the
system. It adds only what is missing, so it can run as often as you like.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

from . import small_models
from .files import write
from .settings import REPO, big, data

WANTED = REPO / "trainer/requirements.txt"
def python() -> Path:
    """The Python of the module's own environment, whether it is there or not."""
    return big("envs/service") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def packages() -> str:
    """Exactly the packages of requirements.txt. After a `git pull` that changed the file they are loaded again."""
    exe, mark = python(), big("envs/service/packages.txt")
    if exe.is_file() and mark.is_file() and mark.read_bytes() == WANTED.read_bytes():
        return "are there"
    print("The free Python packages are loaded, about 180 MB ...", flush=True)
    if not exe.is_file():
        venv.create(exe.parent.parent, with_pip=True)
    subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", WANTED], check=True)
    mark.write_bytes(WANTED.read_bytes())
    return "loaded"


def downloads() -> Path:
    if os.name == "nt":  # the folder may have been moved to another disk
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                return Path(os.path.expandvars(winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
        except OSError:
            pass
    return Path.home() / "Downloads"


def kit(folder: Path | None = None) -> str:
    """The private part of the newest kit in Downloads: Eitan, the classroom, the sounds of the sample lesson, the pictures of the studio pages.

    Each of these is one folder and moves in when it is complete. A folder that is there already is not touched: it may hold my own work.
    """
    zips = sorted((folder or downloads()).glob("avatar-trainer-kit*.zip"), key=lambda f: f.stat().st_mtime)
    if not zips:
        ready = all((data() / part).is_dir() for part in ("avatars/eitan", "practice"))
        return "is there" if ready else f"IS MISSING. Put avatar-trainer-kit.zip into {folder or downloads()} and run this command again"
    new = set()
    data().mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zips[-1]) as z, tempfile.TemporaryDirectory(dir=data(), prefix="kit-") as work:
        for file in z.namelist():
            name = re.fullmatch(r"(?:[^/]+/)?private/((?:avatars/)?[\w-]+)(/.+)?", file)
            if not name or file.endswith("/") or not name[2]:
                continue
            if ".." in file or set(file) & set(":\\"):
                raise ValueError(f"The kit {zips[-1].name} holds a file with a strange name: {file}")
            if not (data() / name[1]).exists():
                new.add(name[1])
                target = Path(work) / f"{name[1]}{name[2]}"
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(file) as a, open(target, "wb") as b:
                    shutil.copyfileobj(a, b)
        for part in sorted(new):
            (data() / part).parent.mkdir(parents=True, exist_ok=True)
            os.replace(Path(work) / part, data() / part)
    return f"{', '.join(sorted(new))} taken from {zips[-1].name}" if new else "is there"


def studio_pictures() -> str:
    """The pictures and sounds of the preview pages. They are private too, so git leaves them out."""
    here, there = data() / "site-media/studio", REPO / "frontend/public/local-media/studio"
    if there.is_dir():
        return "are there"
    if not here.is_dir():
        return "are missing: they come with the kit"
    shutil.copytree(here, there)
    return "copied"


def website() -> str:
    """The packages of the website, exactly those of package-lock.json."""
    if (REPO / "frontend/node_modules/vite").is_dir():
        return "are there"
    npm = shutil.which("npm")
    if not npm:
        return "are missing: the pages need Node.js 22 or newer, https://nodejs.org"
    print("The free packages of the website are loaded ...", flush=True)
    subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=REPO / "frontend", check=True, stdout=subprocess.DEVNULL)
    return "loaded"


def switch(file: Path = REPO / "frontend/.env.local") -> str:
    """With VITE_TRAINER=1 the studio pages use the service. Everything else in the file stays, also when I set the switch to something else."""
    lines = file.read_text("utf-8").splitlines() if file.is_file() else []
    if mine := next((line for line in lines if line.replace(" ", "").startswith("VITE_TRAINER=")), ""):
        return f"is there: {mine}"
    write(file, "\n".join([*lines, "VITE_TRAINER=1", ""]).encode())
    return "written: VITE_TRAINER=1"


def main() -> None:
    if sys.version_info[:2] != (3, 12):
        sys.exit("The module is tried out with Python 3.12 only. Use trainer/setup.ps1 or trainer/setup.sh: they find it or load it.")
    print(f"The private data of this device: {data()}")
    done = {"Python packages": packages(), "Private part of the kit": kit(), "Pictures of the pages": studio_pictures(), "Models of the checks": small_models.load()}
    if "--without-pages" not in sys.argv:
        done |= {"Packages of the website": website(), "Switch of the pages": switch()}
    for name, say in done.items():
        print(f"  {name:24} {say}")
    if "MISSING" in done["Private part of the kit"]:
        return print("Not complete yet. The tests run already: python -m trainer test")
    if subprocess.call([python(), "-m", "trainer.lists"], cwd=REPO, env=os.environ | {"PYTHONIOENCODING": "utf-8"}):
        sys.exit(1)
    known = shutil.which("python")
    print(f"Ready. In the folder of the repository: {'python' if known and 'WindowsApps' not in known else sys.executable} -m trainer")


if __name__ == "__main__":
    main()
