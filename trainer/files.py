"""How private files are named, written, moved and deleted."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def safe(name: str) -> bool:
    """A path that stays in its folder and means the same file on Windows and on Linux. Not ../x, C:/x, a hidden stream like x.jpg:y, or a device like nul."""
    return 0 < len(name) < 1000 and not set(name) & set(':\\<>"|?*') and min(name) >= " " and all(
        part not in ("", ".", "..") and part[-1] not in ". " and len(os.fsencode(part)) < 256 and not PureWindowsPath(part).is_reserved() for part in name.split("/"))


def write(path: Path, data: bytes | dict, work: Path | None = None) -> None:
    """All or nothing: after a power cut the old file is there or the new one, never half of one. `work`: where the unfinished file lies, on the same disk."""
    if isinstance(data, dict):
        data = json.dumps(data, ensure_ascii=False, indent=1).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    new = (work or path.parent) / f"{path.name}.{secrets.token_hex(4)}.new"
    with open(new, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    move(new, path)


def keep(path: Path) -> None:
    """Comes back when this file is really on the disk, not only in the memory of the system: a power cut cannot empty it any more."""
    with open(path, "r+b") as f:
        os.fsync(f.fileno())


def copy(old: Path, new: Path) -> None:
    shutil.copyfile(old, new)
    keep(new)


def move(old: Path, new: Path) -> None:
    """A file or a whole folder, in one go."""
    for pause in (0.01, 0.05, 0.2, 0.5, 1, 2, 0):
        try:
            return os.replace(old, new)
        except PermissionError:  # Windows: a virus scanner or a page still holds a file for a moment
            if not pause:
                raise
            time.sleep(pause)


def gone(path: Path) -> None:
    """Deletes a file or a whole folder, also what is read-only: Windows marks the folders in Documents that way. What another program still holds stays."""
    def again(delete, name, _) -> None:
        try:
            os.chmod(name, stat.S_IRWXU)
            delete(name)
        except OSError:
            pass
    if path.is_dir():
        shutil.rmtree(path, onexc=again)
    elif path.exists():
        try:
            path.unlink()
        except OSError:
            again(os.unlink, path, None)


@contextmanager
def alone(path: Path) -> Iterator[None]:
    """Waits until no other process has this file. The system gives it free when its process ends, however it ends."""
    with open(path, "a+b") as f:
        while True:
            try:
                if os.name == "nt":
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.05)
        yield


def this_python(*arguments: str) -> tuple[list[str], dict[str, str]]:
    """Command and variables for one more process with the same Python. On Windows the python.exe of an environment only starts the real one: who kills it
    would leave the real one behind."""
    if os.name == "nt" and sys.executable != sys._base_executable:
        return [sys._base_executable, *arguments], os.environ | {"__PYVENV_LAUNCHER__": sys.executable}
    return [sys.executable, *arguments], dict(os.environ)
