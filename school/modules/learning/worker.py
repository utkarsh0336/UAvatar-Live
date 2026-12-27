"""Marking by calculation runs in processes of their own, each with a hard limit of time and of memory. Nothing a student types can hold the
service, or the calls of another school: the service only waits on a pipe, and a calculation that takes too long is ended with its process.

The answer is bounded before (mark.plain, in the service: no tower of powers, small numbers); this is the second wall. A process is started when it is first needed
(SymPy takes a few seconds to load) and stays for the next answers; one that was ended is started again.
"""
from __future__ import annotations

import os
import pickle
import queue
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

SECONDS = float(os.environ.get("LEARNING_MARK_SECONDS", "3"))  # for one calculation
MEGABYTES = int(os.environ.get("LEARNING_MARK_MEGABYTES", "400"))  # for one marking process, SymPy included
WORKERS = int(os.environ.get("LEARNING_MARK_WORKERS", "2"))
STARTING = 60.0  # seconds for a new process to load SymPy
ROOT = Path(__file__).resolve().parents[3]  # the folder that holds school/
WAIT = 3.0  # seconds that an answer waits for a free marking process before the teacher gets it
# A fair share: one school holds at most all processes but one, and at most WAITING of its answers wait; the rest go to the teacher at once.
# So a class that sends heavy formulas never takes the calculation (or the threads of the service) of another school.
SHARE = max(1, WORKERS - 1)
WAITING = 6
# What a marking process gets of the environment: enough to start Python, never the keys and addresses of the service.
KEEP = ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL", "PYTHONPATH", "PYTHONHOME",
        "PYTHONIOENCODING", "PYTHONUTF8", "VIRTUAL_ENV", "LEARNING_MARK_SECONDS", "LEARNING_MARK_MEGABYTES")


def _limit_memory(megabytes: int) -> None:
    """The process can never take more than this: on Linux by an address-space limit, on Windows by a job object."""
    size = megabytes * 1024 * 1024
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (size, size))
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class Counters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("Read", "Write", "Other", "ReadBytes", "WriteBytes", "OtherBytes")]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Counters), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    info = Extended()
    info.BasicLimitInformation.LimitFlags = 0x100 | 0x2000  # the memory of the process; the process ends when the job is closed
    info.ProcessMemoryLimit = size
    if not (job and kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)) and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())):
        raise OSError(ctypes.get_last_error(), "The marking process could not be limited.")


def _send(out: Any, thing: Any) -> None:
    data = pickle.dumps(thing)
    out.write(struct.pack("<I", len(data)) + data)
    out.flush()


def _receive(into: Any) -> Any:
    size = into.read(4)
    if len(size) < 4:
        raise EOFError
    data = into.read(struct.unpack("<I", size)[0])
    return pickle.loads(data)


def serve() -> None:
    """The marking process: loads SymPy, limits itself, says it is ready, then answers one call after the other on its stdin and stdout."""
    into, out = sys.stdin.buffer, os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    sys.stdout = sys.stderr  # nothing else may write into the answers
    from school.modules.learning import mark
    tools = {"judge": mark.judge, "check_question": mark.check_question, "sleep": time.sleep, "grow": lambda n: len(bytearray(n))}
    try:
        _limit_memory(MEGABYTES)
    except OSError:
        _send(out, ("no", "limit"))
        return
    _send(out, ("ready", None))
    while True:
        try:
            what, args = _receive(into)
        except (EOFError, OSError):
            return
        try:
            _send(out, ("ok", tools[what](*args)))
        except MemoryError:
            _send(out, ("no", "memory"))
        except Exception as e:  # noqa: BLE001 - whatever it is, the service gets "not marked", never an error of SymPy
            _send(out, ("no", type(e).__name__))


def _command() -> tuple[list[str], dict[str, str]]:
    """The interpreter of this program. In a Windows venv straight the real one, as multiprocessing does, so that killing it ends the calculation."""
    exe, env = sys.executable, {k: v for k, v in os.environ.items() if k.upper() in KEEP}
    base = getattr(sys, "_base_executable", exe)
    if sys.platform == "win32" and base and os.path.normcase(os.path.abspath(base)) != os.path.normcase(os.path.abspath(exe)):
        env["__PYVENV_LAUNCHER__"] = exe
        exe = base
    return [exe, "-c", "from school.modules.learning.worker import serve; serve()"], env


class _Worker:
    """One marking process. It has pipes of its own (never the stdin of the service, which the service reads) and a thread that reads its answers."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.process: subprocess.Popen | None = None
        self.said: queue.Queue = queue.Queue()

    def _start(self) -> bool:
        command, env = _command()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.process = subprocess.Popen(command, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=flags)
        self.said = queue.Queue()
        threading.Thread(target=self._listen, args=(self.process, self.said), daemon=True, name="uav-learning-marking").start()
        try:
            if self.said.get(timeout=STARTING) == ("ready", None):
                return True
        except queue.Empty:
            pass
        self.stop()
        return False

    @staticmethod
    def _listen(process: subprocess.Popen, said: queue.Queue) -> None:
        while True:
            try:
                said.put(_receive(process.stdout))
            except Exception:  # noqa: BLE001 - the process ended or was killed
                said.put(("no", "ended"))
                return

    def stop(self) -> None:
        if self.process is not None:
            try:
                self.process.kill()
                self.process.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                pass
            for pipe in (self.process.stdin, self.process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
        self.process = None

    def call(self, what: str, args: tuple, seconds: float) -> tuple[bool, Any]:
        """(True, result), or (False, why): "time", "memory", "start", "ended" or the kind of error."""
        if self.process is None or self.process.poll() is not None:
            self.stop()
            if not self._start():
                return False, "start"
        try:
            _send(self.process.stdin, (what, args))
            said, out = self.said.get(timeout=seconds)
        except queue.Empty:
            self.stop()  # too long: the process ends, with whatever it was calculating
            return False, "time"
        except OSError:
            self.stop()
            return False, "ended"
        if said != "ok" and out in ("memory", "ended"):
            self.stop()  # a fresh process for the next answer
        return (True, out) if said == "ok" else (False, out)


_workers = [_Worker() for _ in range(max(1, WORKERS))]


_held: dict[str, list[int]] = {}  # per school: [processes it holds, answers of it that wait]
_fair = threading.Lock()


def call(what: str, *args: Any, seconds: float = SECONDS, who: str | None = None) -> tuple[bool, Any]:
    """Runs mark.<what>(*args) in a marking process: (True, what it returned) or (False, why not: "time", "memory", "busy", ...). A free process is
    taken; when all stay busy for WAIT seconds the caller gives up ("busy") and the answer goes to the teacher, so that nobody waits in a queue.
    who: the school; it gets its fair share (SHARE, WAITING) and never the share of another one."""
    held = None
    with _fair:
        held = _held.setdefault(who or "", [0, 0])
        if who and held[1] >= WAITING:
            return False, "busy"
        held[1] += 1
    try:
        until = time.monotonic() + WAIT
        while True:
            taken = None
            with _fair:
                if not who or held[0] < SHARE:
                    taken = next((w for w in _workers if w.lock.acquire(blocking=False)), None)
                    if taken:
                        held[0] += 1
            if taken:
                try:
                    return taken.call(what, args, seconds)
                finally:
                    taken.lock.release()
                    with _fair:
                        held[0] -= 1
            if time.monotonic() > until:
                return False, "busy"
            time.sleep(0.02)
    finally:
        with _fair:
            held[1] -= 1


def stop() -> None:
    for w in _workers:
        with w.lock:
            w.stop()
