"""The places that the owner makes by hand in a portal, reached by SSH: "amd" (MI300X on AMD Developer Cloud, ROCm: pictures, clips and voice, no live face) and
"acecloud" (an NVIDIA RTX PRO 6000 or H200). The module makes the SSH key, gets the address, sets the machine up and starts the jobs.

Nothing listens on the machine but SSH. A job goes as one zip, runs as `python -m trainer.run_job` under `nohup`, and comes back as one zip. Its PID stands in a file,
so only our own program is ever stopped. Three nets: the service (limit, idle end, longest run), the machine (`timeout` around every job, and `shutdown` when the
longest run is over), the provider: the owner deletes the machine with its volumes in the portal after every run, because a stopped machine still costs. The module
asks for it and proves afterwards that the address no longer answers.

The private key of SSH stays in the key store; for each connection it is written into a file that only this user may read, and deleted afterwards.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from ..contract import JobResult
from ..settings import REPO, data, no_window
from . import keys
from .base import Machine, Order, Place, of_costs

HOME = "uavatar"  # the folder on the machine
IDLE_MINUTES = 5
HERE_SECONDS = 30  # so often a free machine is asked "are you still here"


class Unreachable(Exception):
    """In one sentence."""


@dataclass
class Address:
    host: str
    user: str = "root"
    port: int = 22


def addresses() -> Path:
    return data() / "rented/byhand.json"  # the addresses that the owner gave: private, never in git


def address(place: str) -> Address | None:
    file = addresses()
    said = json.loads(file.read_text("utf-8")).get(place) if file.is_file() else None
    return Address(**said) if said else None


def set_address(place: str, host: str, user: str = "root", port: int = 22) -> None:
    file = addresses()
    book = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    book[place] = {"host": host, "user": user, "port": port}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(book, indent=1), "utf-8")


def make_key(place: str) -> str:
    """A new key pair: the private half into the key store, the public half back, for the portal."""
    with tempfile.TemporaryDirectory(prefix="trainer-key-") as room:
        file = Path(room) / "id"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"uavatar-{place}", "-f", str(file)], check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, creationflags=no_window())
        keys.put(f"{place}-ssh", file.read_text("utf-8").replace("\n", "|"))
        return file.with_suffix(".pub").read_text("utf-8").strip()


@contextmanager
def key_file(place: str) -> Iterator[Path]:
    text = keys.get(f"{place}-ssh").replace("|", "\n")
    if not text:
        raise Unreachable(f"There is no SSH key for {place} yet: python -m trainer gpu key ssh {place}")
    folder = Path(tempfile.mkdtemp(prefix="trainer-ssh-"))
    file = folder / "id"
    try:
        file.write_text(text, "utf-8", newline="\n")
        if os.name == "nt":  # ssh refuses a key that others may read
            subprocess.run(["icacls", str(file), "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME', '')}:R"], check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, creationflags=no_window())
        else:
            file.chmod(0o600)
        yield file
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class Ssh:
    """ssh and scp of the system. `Local` stands in for it in the tests. Never with the input of the worker: that is a pipe on which it listens, and on Windows a program that looks at
    it then waits for ever."""

    def __init__(self, place: str, at: Address) -> None:
        self.place, self.at = place, at
        self.known = data() / f"rented/{place}-known_hosts"

    def _options(self, key: Path) -> list[str]:
        return ["-i", str(key), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={self.known}",
                "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]

    def run(self, command: str, seconds: float = 120) -> str:
        with key_file(self.place) as key:
            done = subprocess.run(["ssh", *self._options(key), "-p", str(self.at.port), f"{self.at.user}@{self.at.host}", command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", timeout=seconds, creationflags=no_window())
        if done.returncode == 255:
            raise Unreachable(f"The machine at {self.at.host} does not answer.")
        if done.returncode:
            raise RuntimeError(keys.hide(done.stdout.strip().splitlines()[-1] if done.stdout.strip() else f"exit {done.returncode}"))
        return done.stdout

    def put(self, local: Path, remote: str) -> None:
        with key_file(self.place) as key:
            subprocess.run(["scp", *self._options(key), "-P", str(self.at.port), "-q", str(local), f"{self.at.user}@{self.at.host}:{remote}"], check=True, stdin=subprocess.DEVNULL, timeout=3600, creationflags=no_window())

    def get(self, remote: str, local: Path) -> None:
        with key_file(self.place) as key:
            subprocess.run(["scp", *self._options(key), "-P", str(self.at.port), "-q", f"{self.at.user}@{self.at.host}:{remote}", str(local)], check=True, stdin=subprocess.DEVNULL, timeout=3600, creationflags=no_window())


GIT_BASH = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe"
BASH = str(GIT_BASH) if os.name == "nt" and GIT_BASH.is_file() else "bash"  # on Windows "bash" may be the one of WSL, which does not see C:/


class Local:
    """A stand-in machine in a folder of this PC: the same commands through bash, the same files. For the tests and for practice."""

    def __init__(self, root: Path, dies: Callable[[], bool] = lambda: False) -> None:
        self.root, self.dies = root, dies

    def run(self, command: str, seconds: float = 120) -> str:
        if self.dies():
            raise Unreachable("The machine does not answer.")
        done = subprocess.run([BASH, "-c", command.replace("~/", f"{self.root.as_posix()}/")], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                              timeout=seconds, env=os.environ | {"PYTHONPATH": str(REPO)}, creationflags=no_window())
        if done.returncode:
            raise RuntimeError(done.stdout.strip()[-300:])
        return done.stdout

    def put(self, local: Path, remote: str) -> None:
        shutil.copyfile(local, self.root / remote.removeprefix("~/"))

    def get(self, remote: str, local: Path) -> None:
        shutil.copyfile(self.root / remote.removeprefix("~/"), local)


@dataclass
class Box:
    machine: Machine
    began: float = field(default_factory=time.monotonic)
    job_began: float = 0.0
    job: str = ""
    seen: float = field(default_factory=time.monotonic)


class ByHand(Place):
    """One machine, made by the owner. `shell` is Ssh on a real machine."""

    needs_limit, start_seconds, most_gpus, best_gpus = True, 1200, 1, 1
    ends = False  # at the limit our job ends; the machine is paid until the owner deletes it in the portal. So no button starts it
    python = "python3"
    runner = f"envs/service/bin/python -m trainer.run_job"  # in ~/uavatar, after setup_command

    def __init__(self, order: Order, shell=None) -> None:
        super().__init__(order)
        at = address(self.id)
        self.shell = shell or (Ssh(self.id, at) if at else None)
        self.box: Box | None = None

    @classmethod
    def why_not(cls) -> str:
        if not address(cls.id):
            return "The address of a machine is not known on this PC. It is made and deleted by hand in the portal."
        return ""

    def start(self) -> None:
        if self.shell is None:
            raise Unreachable(self.why_not())
        machine = Machine(name=self.name)
        self.machines.append(machine)
        self.box = Box(machine)
        self.shell.run(f"mkdir -p ~/{HOME}/jobs && echo ready")
        machine.state = "free"

    def look(self) -> list[Machine]:
        box = self.box
        if box and box.machine.state not in ("ended", "lost"):
            m, now = box.machine, time.monotonic()
            m.paid = now - box.began
            try:
                if m.state == "busy":
                    m.worked = now - box.job_began
                    # finished also when the program has ended without a result: then fetch says so, and the job is tried again instead of a card that waits until my limit
                    at = f"~/{HOME}/jobs/{box.job}"
                    if self.shell.run(f"test -f {at}/result.json && echo yes || (kill -0 $(cat {at}.pid) 2>/dev/null && echo no || echo yes)").strip() == "yes":
                        m.state = "finished"
                elif m.state == "free":
                    if now - box.seen >= HERE_SECONDS:
                        self.shell.run("echo here", seconds=30)
                        box.seen = now
                    m.idle = now - (box.job_began or box.began)
                    if m.idle > IDLE_MINUTES * 60:
                        self.stop(m)
            except Unreachable:
                m.state = "lost"
            if m.paid > self.order.most:
                self.stop(m)
        return self.machines

    def give(self, machine: Machine, folder: Path) -> None:
        box = self.box
        name = folder.name
        with tempfile.TemporaryDirectory(prefix="trainer-give-") as room:
            pack = Path(room) / f"{name}.zip"
            with zipfile.ZipFile(pack, "w", zipfile.ZIP_STORED) as z:
                for f in folder.rglob("*"):
                    if f.is_file() and "out" not in f.relative_to(folder).parts:
                        z.write(f, f.relative_to(folder).as_posix())
            self.shell.put(pack, f"~/{HOME}/jobs/{name}.zip")
        longest = int(max(60, self.order.most - machine.paid))
        self.shell.run(f"cd ~/{HOME}/jobs && rm -rf {name} && mkdir {name} && cd {name} && {self.python} -m zipfile -e ../{name}.zip . && cd ~/{HOME} && "
                       f"(nohup timeout {longest} {self.runner} jobs/{name} > jobs/{name}.log 2>&1 & echo $! > jobs/{name}.pid)")
        box.job, box.job_began, machine.job, machine.state = name, time.monotonic(), name, "busy"

    def fetch(self, machine: Machine, folder: Path) -> JobResult:
        name = self.box.job
        if self.shell.run(f"test -f ~/{HOME}/jobs/{name}/result.json && echo yes || echo no").strip() != "yes":
            machine.state, machine.job, self.box.job_began = "free", "", time.monotonic()
            raise ValueError("the program on the machine ended without one")
        self.shell.run(f"cd ~/{HOME}/jobs/{name} && rm -f ../{name}-out.zip && {self.python} -m zipfile -c ../{name}-out.zip out result.json")
        with tempfile.TemporaryDirectory(prefix="trainer-fetch-") as room:
            pack = Path(room) / "out.zip"
            self.shell.get(f"~/{HOME}/jobs/{name}-out.zip", pack)
            shutil.rmtree(folder / "out", ignore_errors=True)
            with zipfile.ZipFile(pack) as z:
                z.extractall(folder)
        machine.state, machine.job = "free", ""
        self.box.job_began = time.monotonic()
        return JobResult.model_validate_json((folder / "result.json").read_bytes())

    def stop(self, machine: Machine) -> None:
        """Our job ends by its PID; the machine itself is ended by the owner in the portal (close)."""
        try:
            if self.box and self.box.job:
                self.shell.run(f"cd ~/{HOME}/jobs && test -f {self.box.job}.pid && kill $(cat {self.box.job}.pid) 2>/dev/null; true")
        except (Unreachable, RuntimeError):
            pass
        machine.state = "ended"

    def close(self) -> None:
        for m in self.machines:
            if m.state != "ended":
                self.stop(m)

    def gone(self) -> bool:
        """The proof after the owner deleted the machine: its address no longer answers."""
        try:
            self.shell.run("echo here", seconds=30)
        except Unreachable:
            return True
        return False


class Amd(ByHand):
    id, name, usd_per_hour = "amd", of_costs("amd")["name"], of_costs("amd")["usd_per_hour"]
    about = "Rented. You make the machine by hand. For pictures, clips and voice, not for the live face."
    kinds = ("picture.make", "pose.make", "clip.make", "voice.make", "voice.read", "voice.train", "voice.prove", "lesson.make")


class AceCloud(ByHand):
    id, name = "acecloud", "AceCloud, NVIDIA RTX PRO 6000 or H200"
    about = "Rented. You make the machine by hand in the portal and delete it with its volumes after the run: a stopped machine still costs."
    usd_per_hour = 0.0  # no price is known here: also for this reason it cannot be chosen (Place.closed)


def setup_command(envs: list[str]) -> str:
    """One script on a fresh machine: the module, its Pythons in exact versions, then a test job. It needs `rsync` of the folder trainer/ first."""
    lines = [f"cd ~/{HOME}", "python3 -m venv envs/service", "envs/service/bin/python -m pip install --quiet -r trainer/requirements.txt"]
    for name in envs:
        lines += [f"python3 -m venv envs/{name}", f"envs/{name}/bin/python -m pip install --quiet -r trainer/requirements-{name}.txt",
                  f"sed -n 's/^# alone: //p' trainer/requirements-{name}.txt | xargs -r envs/{name}/bin/python -m pip install --quiet --no-deps",
                  f"cp trainer/requirements-{name}.txt envs/{name}/packages.txt"]
    return " && ".join(lines) + " && echo ready"


def repo_files() -> list[Path]:
    return [f for f in (REPO / "trainer").rglob("*") if f.is_file() and "__pycache__" not in f.parts and "tests" not in f.parts]
