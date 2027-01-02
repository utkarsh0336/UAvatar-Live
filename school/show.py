"""The show: the whole app, frozen, in a folder of its own, started with a double click on "UAvatar Show".

    python -m school.show make     takes what is committed here now: the code, its packages, the teacher of module 1 and a new practice database, and puts the shortcut on the desktop
    python -m school.show          starts the frozen copy and opens the browser; closing the window ends everything
    python -m school.show fresh    the same, but with a new practice database: nothing is left of what was clicked before
    python -m school.show look     puts the newest private page "His look" (the folder look/ beside show/) into the finished show, open or closed, without making the rest again

What the sessions change in the repository or in their databases never reaches the show, until somebody runs `make` again. It needs no internet.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from .settings import REPO, home

PLACE = home() / "show"
APP, DATA, TEACHER, PYTHON = PLACE / "app", PLACE / "data", PLACE / "teacher", PLACE / "python.txt"
SERVICE, PAGE, TRAINER = 8890, 5290, 8891  # beside the sessions, who have 8900 and 5300 and more
START = f"http://127.0.0.1:{PAGE}/school.html"
BUILD = "from school import db, demo; db.migrate(); demo.build(); demo.modules()"


def own() -> dict[str, str]:
    """What makes the frozen copy a world of its own. The large models of module 1 stay where they are; its avatars are a copy."""
    from trainer.settings import big
    return {"UAVATAR_SCHOOL_DATA": str(DATA), "SCHOOL_PORT": str(SERVICE), "SCHOOL_PAGE": str(PAGE),
            "UAVATAR_TRAINER_DATA": str(TEACHER), "UAVATAR_TRAINER_BIG": str(big("")), "TRAINER_PORT": str(TRAINER), "TRAINER_PAGE": str(PAGE), "VITE_TRAINER": "1",
            "TRAINER_KNOWLEDGE": f"http://127.0.0.1:{SERVICE}/knowledge/teacher", "TRAINER_UNTIL_CLOSED": "1", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}


def answers(address: str) -> bool:
    try:
        with urllib.request.urlopen(address, timeout=3) as a:
            return a.status == 200
    except (OSError, ValueError):
        return False


def forget(keep_look: bool = False) -> None:
    """The practice database of the show goes, also one that still runs. `fresh` keeps the private page "His look": nobody clicked it together."""
    from .__main__ import pg_ctl
    if (DATA / "database/postmaster.pid").is_file():
        subprocess.run([pg_ctl(), "-D", str(DATA / "database"), "-m", "fast", "-w", "stop"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for part in DATA.iterdir() if DATA.exists() else ():
        if not (keep_look and part.name == "look"):
            shutil.rmtree(part) if part.is_dir() else part.unlink()
    if DATA.exists() and not keep_look:
        DATA.rmdir()


def named(said) -> set[str]:
    """The files that look.json names."""
    inner = said.values() if isinstance(said, dict) else said if isinstance(said, list) else ()
    own = {said[key] for key in ("file", "poster") if isinstance(said.get(key), str) and said[key]} if isinstance(said, dict) else set()
    return own.union(*map(named, inner))


def take_look() -> str:
    """Copies look.json and only the files that it names, and says it in a sentence; "" when there is none. A page that is open meanwhile keeps working:
    each file changes places at one moment, look.json is the last one, and only then what it does not name any more goes."""
    source, there = home() / "look", DATA / "look"
    if not (source / "look.json").is_file():
        return ""
    names = named(json.loads((source / "look.json").read_text("utf-8-sig")))  # a broken one stops here, before anything has changed
    here = {n for n in names if source.resolve() in (source / n).resolve().parents and (source / n).is_file()}
    for name in [*sorted(here), "look.json"]:
        place = there / name
        place.parent.mkdir(parents=True, exist_ok=True)
        half = place.with_name(place.name + ".half")
        shutil.copy2(source / name, half)
        _again(lambda: half.replace(place))
    for old in [f for f in there.rglob("*") if f.is_file() and f.relative_to(there).as_posix() not in {*(Path(n).as_posix() for n in here), "look.json"}]:
        _again(old.unlink)
    missing = sorted(names - here)
    return f"The page \"His look\" is in the show: {len(here)} files." + (f" Not in the folder, so the page leaves them out: {', '.join(missing)}." if missing else "")


def _again(do) -> None:
    """Windows does not let go of a file while the show sends it to the browser: that is over in a moment."""
    for _ in range(50):
        try:
            return do()
        except PermissionError:
            time.sleep(0.2)
    do()


def _gone(folder: Path) -> None:
    """Also folders that were copied as read-only: Windows does not delete those, and then the old show was half deleted and no new one there (2 January 2027)."""
    def writable(do, path, _why) -> None:  # noqa: ANN001
        os.chmod(path, 0o700)
        do(path)

    _again(lambda: shutil.rmtree(folder, onexc=writable) if folder.exists() else None)


def look() -> int:
    if not APP.is_dir():
        sys.exit("There is no show yet. First run: python -m school.show make")
    try:
        said = take_look()
    except ValueError as e:
        sys.exit(f"{home() / 'look/look.json'} cannot be read, so the show stays as it is: {e}")
    print(said or f"There is no {home() / 'look/look.json'}: nothing was changed.")
    return 0 if said else 1


def make() -> int:
    if answers(START):
        sys.exit("The show is open. Close its window first, then run this again.")
    from trainer.settings import data as teacher
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    new = PLACE / "new"
    _gone(new)
    new.mkdir(parents=True)
    packed = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=REPO, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(new, filter="data")
    print(f"The code of {commit} is there. Its packages are copied ...", flush=True)
    for part in ("node_modules", "public/local-media"):  # what git does not hold. The caches of the sessions stay out
        if (REPO / "frontend" / part).is_dir():
            shutil.copytree(REPO / "frontend" / part, new / "frontend" / part, ignore=shutil.ignore_patterns(".vite*"), dirs_exist_ok=True)
    forget()
    for old in (APP, TEACHER):
        _gone(old)
    _again(lambda: new.rename(APP))
    for part in ("avatars", "classroom", "practice"):
        if (teacher() / part).is_dir():
            shutil.copytree(teacher() / part, TEACHER / part)
    PYTHON.write_text(sys.executable, "utf-8")
    subprocess.run([sys.executable, "-c", BUILD], cwd=APP, env=os.environ | own(), check=True)
    try:
        print(take_look() or "There is no page \"His look\" yet: python -m school.show look puts it in later.")
    except (OSError, ValueError) as e:
        print(f"The page \"His look\" is not in the show, the rest is: {e}")
    shortcut()
    (PLACE / "made.txt").write_text(f"{commit}, {time.strftime('%d %B %Y %H:%M')}\n", "utf-8")
    print(f"The show stands on {commit}. Double click: UAvatar Show, on the desktop.")
    return 0


def shortcut() -> None:
    if os.name != "nt":
        return
    script = """$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'UAvatar Show.lnk'))
$s.TargetPath = $env:SHOW_START; $s.WorkingDirectory = $env:SHOW_APP; $s.IconLocation = $env:SHOW_ICON; $s.WindowStyle = 7; $s.Description = 'UAvatar: the whole app, practice data'; $s.Save()"""
    there = {"SHOW_START": str(APP / "school/show.cmd"), "SHOW_APP": str(APP), "SHOW_ICON": str(APP / "school/show.ico")}
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=os.environ | there, check=True)


def start(fresh: bool) -> int:
    if answers(START):  # a second double click
        print("The show is already open: the browser shows it.")
        webbrowser.open(START)
        time.sleep(3)
        return 0
    if fresh:
        forget(keep_look=True)
    os.environ.update(own())
    print("UAvatar Show is starting, about half a minute.\nKeep this window open. Closing it ends the show.\n\nShow khul raha hai, lagbhag aadha minute.\nIs window ko band mat kijiye: band karte hi show band ho jaata hai.\n", flush=True)
    from trainer import prepare
    # It reads its input and ends when that closes, so nothing is left behind when this window is closed.
    teacher = subprocess.Popen([prepare.python(), "-m", "trainer.service"], cwd=REPO, stdin=subprocess.PIPE) if prepare.python().is_file() else None
    threading.Thread(target=_browser, daemon=True).start()
    from .__main__ import run
    try:
        return run()
    except OSError as e:
        if getattr(e, "winerror", None) != 4551:
            raise
        print("\nWindows (Smart App Control) refuses a program of the show, most likely its database. Nothing is broken and nothing is lost.\nWhat helps stands in school/README.md, \"Windows refuses a program\".\n"
              "\nWindows (Smart App Control) ne show ka ek program roka hai, shayad database. Kuch kharab nahi hua, data surakshit hai.\n", flush=True)
        return 1
    finally:
        if teacher:
            teacher.stdin.close()
            try:
                teacher.wait(8)
            except subprocess.TimeoutExpired:
                teacher.terminate()


def _browser() -> None:
    for _ in range(240):
        if answers(f"http://127.0.0.1:{SERVICE}/health") and answers(START):
            webbrowser.open(START)
            return
        time.sleep(0.5)
    print("The show did not start within two minutes. Close this window and try again.", flush=True)


if __name__ == "__main__":
    word = sys.argv[1] if len(sys.argv) > 1 else ""
    if word not in ("", "make", "fresh", "look"):
        sys.exit(__doc__)
    sys.exit(make() if word == "make" else look() if word == "look" else start(word == "fresh"))
