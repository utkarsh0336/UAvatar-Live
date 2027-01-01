"""A Modal of the tests, on this PC. It is no copy of the real one: only the words that trainer/gpu/modal_app.py and cloud.py use, as modal 1.7.1 answers them.

Everything is files in the folder FAKE_MODAL: volumes/<name>/, apps/<id>.json, calls/<id>.json. A container is a process of its own that sees its own copy of a Volume:
what it does not commit is lost when it dies, and what others wrote it sees only after a reload. Nothing here ever speaks with a network.
faults.json makes it fail on purpose: {"full": true} no card is free; {"offline": true} no answer; {"late": 2} seconds before every answer; {"half": 3} the next three files
arrive only half; {"start": 1} seconds until a container works.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

HOME = Path(os.environ["FAKE_MODAL"])
MAIN = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0].endswith("modal_app.py") else None
RATES = {"gpu_hour_cost_rtx6000": "3.03", "cpu_hour_cost": "0.0473", "mem_gib_hour_cost": "0.00800", "volume_storage_gib_month_cost": "0.0"}


def _read(file: Path) -> dict:
    for _ in range(200):
        try:
            return json.loads(file.read_text("utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            time.sleep(0.005)
    return {}


def _write(file: Path, said: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(f"{file.name}.{secrets.token_hex(3)}.part")
    part.write_text(json.dumps(said), "utf-8")
    for _ in range(200):
        try:
            return os.replace(part, file)
        except PermissionError:
            time.sleep(0.005)


def _change(file: Path, **more) -> dict:
    said = _read(file) | more
    _write(file, said)
    return said


def faults() -> dict:
    return _read(HOME / "faults.json")


def _answer() -> None:
    """Every call over the network passes here."""
    said = faults()
    time.sleep(said.get("late", 0))
    if said.get("offline"):
        raise ConnectionError("could not connect to the Modal server")


def calls() -> list[dict]:
    return [c for f in sorted((HOME / "calls").glob("fc-*.json")) if (c := _read(f))]


def alive(pid: int) -> bool:
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(handle)
    return code.value == 259


def seen(call: dict) -> dict:
    """A container that was killed is seen as gone."""
    if call["state"] == "running" and not alive(call["pid"]):
        return _change(HOME / f"calls/{call['id']}.json", state="failed", problem="The container died", ended=time.time())
    return call


# --- what modal_app.py builds when it is read ---
class Image:
    @classmethod
    def debian_slim(cls, **_):
        return cls()

    def __getattr__(self, name):
        return lambda *a, **k: self


class exception:  # noqa: N801
    class NotFoundError(Exception):
        pass


class _Batch:
    def __init__(self, root: Path) -> None:
        self.root, self.todo = root, []

    def put_directory(self, here, to) -> None:
        self.todo.append((Path(here), to, True))

    def put_file(self, here, to) -> None:
        self.todo.append((Path(here), to, False))


class volume:  # noqa: N801
    class FileEntryType:
        FILE, DIRECTORY = 1, 2


class _Said:
    """A file of 50 GB is not written for a test: sizes.json says its name and its size, {volume: {path: size}}."""

    def __init__(self, path: str, size: int) -> None:
        self.path, self.type, self.size, self.mtime = path, volume.FileEntryType.FILE, size, 0


class _Entry:
    def __init__(self, path: str, file: Path) -> None:
        self.path, self.type, self.size, self.mtime = path, volume.FileEntryType.FILE if file.is_file() else volume.FileEntryType.DIRECTORY, file.stat().st_size, file.stat().st_mtime


class Volume:
    def __init__(self, name: str) -> None:
        self.name, self.root, self.mount, self.known, self.lock = name, HOME / "volumes" / name, None, {}, threading.Lock()

    @classmethod
    def from_name(cls, name, **_):
        return cls(name)

    @contextmanager
    def batch_upload(self, force=False):
        batch = _Batch(self.root)
        yield batch
        _answer()
        for here, to, folder in batch.todo:
            at = self.root / to.strip("/")
            if folder:
                for f in here.rglob("*"):
                    if f.is_file():
                        _put(f, at / f.relative_to(here))
            else:
                _put(here, at)

    def listdir(self, path, recursive=False):
        _answer()
        at, under = self.root / path.strip("/"), path.strip("/") + "/"
        out = [_Said(name, size) for name, size in _read(HOME / "sizes.json").get(self.name, {}).items() if under == "/" or name.startswith(under)]
        if not at.exists() and not out:
            raise FileNotFoundError(path)
        if at.is_file():
            return [_Entry(path.strip("/"), at)]
        for f in sorted(at.rglob("*") if recursive else at.iterdir()):
            try:
                out += [] if f.name.endswith(".part") else [_Entry(f.relative_to(self.root).as_posix(), f)]
            except OSError:  # another one took it away in this moment
                pass
        return out

    def read_file(self, path):
        _answer()
        at = self.root / path.strip("/")
        if not at.is_file():
            raise FileNotFoundError(path)
        whole, said = at.read_bytes(), faults()
        if said.get("half") and "/done/" in path and len(whole) > 2000:
            _write(HOME / "faults.json", said | {"half": said["half"] - 1})
            whole = whole[:len(whole) // 2]
        yield whole

    def remove_file(self, path, recursive=False):
        _answer()
        at = self.root / path.strip("/")
        if not at.exists():
            raise FileNotFoundError(path)
        shutil.rmtree(at) if at.is_dir() else at.unlink()

    # in a container
    def _files(self) -> dict[str, tuple]:
        out = {}
        for f in self.mount.rglob("*"):
            try:
                out |= {f.relative_to(self.mount).as_posix(): (f.stat().st_mtime_ns, f.stat().st_size)} if f.is_file() else {}
            except OSError:  # it went while the list was made
                pass
        return out

    def commit(self):
        with self.lock:
            self._commit()

    def _commit(self):
        if not self.mount:
            return
        now = self._files()
        for name in sorted(now, key=lambda n: (n.endswith("ready.json"), n)):  # the real one shows a commit whole or not at all
            if self.known.get(name) != now[name] and (self.mount / name).is_file() and _put(self.mount / name, self.root / name):
                self.known[name] = now[name]  # one by one: what breaks off in between is never written a second time, when the other side has taken it away already
        for name in set(self.known) - set(now):
            (self.root / name).unlink(missing_ok=True)
            self.known.pop(name)

    def reload(self):
        with self.lock:
            self._reload()

    def _reload(self):
        self._commit()
        there = {f.relative_to(self.root).as_posix(): f for f in self.root.rglob("*") if f.is_file() and not f.name.endswith(".part")}
        for name, f in there.items():
            mine = self.mount / name
            try:
                new = not mine.is_file() or mine.stat().st_size != f.stat().st_size or mine.stat().st_mtime < f.stat().st_mtime
            except OSError:  # it was taken away in this moment
                continue
            if new:
                _put(f, mine)
        for name in set(self.known) - set(there):
            (self.mount / name).unlink(missing_ok=True)
            for up in (self.mount / name).parents:
                if up == self.mount or (self.root / up.relative_to(self.mount)).exists():
                    break
                shutil.rmtree(up, ignore_errors=True)  # with the empty folders in it
        self.known = self._files()


def _put(old: Path, new: Path) -> bool:
    part = new.with_name(f"{new.name}.{secrets.token_hex(3)}.part")
    for _ in range(50):  # on Windows a file that somebody reads in this moment cannot be replaced
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, part)
            os.replace(part, new)
            return True
        except FileNotFoundError:  # it went while it was read: the next look sees it
            break
        except OSError:
            time.sleep(0.01)
    try:
        part.unlink(missing_ok=True)
    except OSError:
        pass
    return False


class FunctionCall:
    def __init__(self, id: str) -> None:
        self.object_id = id

    @classmethod
    def from_id(cls, id):
        return cls(id)

    def get(self, timeout=None):
        end = None if timeout is None else time.monotonic() + timeout
        while True:
            _answer()
            call = seen(_read(HOME / f"calls/{self.object_id}.json"))
            if call["state"] == "done":
                return call["result"]
            if call["state"] in ("failed", "stopped"):
                raise RuntimeError(call.get("problem") or "cancelled")
            if end is not None and time.monotonic() >= end:
                raise TimeoutError()
            time.sleep(0.05)


class Function:
    def __init__(self, app: App, name: str, run, options: dict) -> None:
        self.app, self.name, self.run, self.options = app, name, run, options

    def with_options(self, **more):
        return Function(self.app, self.name, self.run, self.options | more)

    def spawn(self, *args):
        _answer()
        id = f"fc-{secrets.token_hex(8)}"
        said = {k: v for k, v in self.options.items() if k in ("timeout", "gpu", "env")}
        _write(HOME / f"calls/{id}.json", {"id": id, "app": self.app.id, "function": self.name, "args": args, "options": said, "file": str(MAIN), "state": "waiting", "pid": 0, "asked": time.time()})
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        # over a program that ends at once: a machine at Modal does not end with the program on this PC that asked for it, nor with everything below that one
        subprocess.run([sys.executable, "-X", "utf8", "-m", "modal.container", "start", id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        return FunctionCall(id)

    def remote(self, *args):
        return self.spawn(*args).get()


class App:
    def __init__(self, name) -> None:
        self.name, self.id, self.functions = name, "", {}

    def function(self, **options):
        def made(run):
            self.functions[run.__name__] = Function(self, run.__name__, run, options)
            return self.functions[run.__name__]
        return made

    def cls(self, **_):
        return lambda kind: kind

    @contextmanager
    def run(self, detach=False):
        _answer()
        self.id = f"ap-{secrets.token_hex(8)}"
        file = HOME / f"apps/{self.id}.json"
        _write(file, {"app_id": self.id, "description": self.name, "state": "ephemeral (detached)" if detach else "ephemeral", "driver": os.getpid()})
        try:
            yield self
        finally:
            if not any(c["app"] == self.id and c["state"] in ("waiting", "running") for c in calls()):
                _change(file, state="stopped")


def current_function_call_id():
    return os.environ.get("FAKE_MODAL_CALL")


def enable_output():
    return nullcontext()


def concurrent(**_):
    return lambda kind: kind


def enter(**_):
    return lambda f: f


def exit(**_):  # noqa: A001
    return lambda f: f


def asgi_app(**_):
    return lambda f: f
