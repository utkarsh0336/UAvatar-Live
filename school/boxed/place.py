"""The folder of a box, its key, and its own PostgreSQL. Nothing readable lies there while the box does not run.

    <folder>/box.json            which centre, which box, which port: no secret
    <folder>/key                 the one key, kept by Windows for this account (seal.py)
    <folder>/secret              the key of this device for the centre, sealed
    <folder>/database.sealed     the whole database while the box does not run
    <folder>/store/<sha256>      the files of the lessons, sealed, always
    <folder>/database, open      only while it runs; `close` seals and deletes them, also when the program was killed or the window was closed

After a power cut the two open folders lie there until the next start. Against that only an encrypted drive helps (BitLocker): `disk()` looks whether it is on, and the office sees it.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tarfile
import time
from pathlib import Path

from school.settings import home, postgres

from . import seal

EXE = ".exe" if os.name == "nt" else ""
QUIET = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} | ({"creationflags": 0x08000000} if os.name == "nt" else {})  # no window
NAME = "database.sealed"


class Place:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    @property
    def about(self) -> Path:
        return self.folder / "box.json"

    def read(self) -> dict:
        return json.loads(self.about.read_text("utf-8"))

    def write(self, about: dict) -> None:
        self.about.write_text(json.dumps(about, indent=1, ensure_ascii=False), "utf-8")

    def key(self) -> seal.Key:
        return seal.Key.read(self.folder / "key")

    # ---- is it running?

    @property
    def running(self) -> Path:
        return self.folder / "running"

    def pid(self) -> int:
        """The number of the program that runs this box now; 0: none."""
        try:
            number = int(self.running.read_text("ascii").split()[0])
        except (OSError, ValueError, IndexError):
            return 0
        import psutil
        return number if psutil.pid_exists(number) else 0

    # ---- the database

    @property
    def database(self) -> Path:
        return self.folder / "database"

    def open(self, key: seal.Key) -> None:
        """Takes the database out of its sealed file. A folder that is still there is newer: the PC lost its power, or the last end was not finished."""
        sealed, part = self.folder / NAME, self.folder / "database.part"
        shutil.rmtree(part, ignore_errors=True)
        if (self.database / "PG_VERSION").exists() or not sealed.exists():
            return
        part.mkdir()
        with tarfile.open(fileobj=seal.Reader(sealed, key, NAME), mode="r|") as tar:
            tar.extractall(part, filter="data")
        for empty in ("pg_notify", "pg_tblspc", "pg_twophase", "pg_replslot", "pg_commit_ts", "pg_dynshmem", "pg_serial", "pg_snapshots", "pg_stat_tmp", "pg_wal/archive_status"):
            (part / empty).mkdir(parents=True, exist_ok=True)
        part.replace(self.database)

    def close(self, key: seal.Key) -> None:
        """Stops the database, seals it into one file, and only then deletes the open folders."""
        self.stop_database()
        if (self.database / "PG_VERSION").exists():
            new = self.folder / (NAME + ".new")
            out = seal.Writer(new, key, NAME)
            with tarfile.open(fileobj=out, mode="w|") as tar:
                tar.add(self.database, arcname=".", filter=lambda t: None if t.name.split("/")[-1] in ("postmaster.pid", "log.txt") else t)
            out.finish()
            os.replace(new, self.folder / NAME)
            gone(self.database)
        gone(self.folder / "open")

    def start_database(self, key: seal.Key) -> str:
        """Starts PostgreSQL for this PC only, with a password that nobody has to know. Gives back its address."""
        word = key.part("database").hex()
        if not (self.database / "PG_VERSION").exists():
            given = self.folder / "word"
            given.write_text(word, "ascii")
            try:
                subprocess.run([str(postgres() / f"initdb{EXE}"), "-D", str(self.database), "-U", "postgres", "-E", "UTF8", "--no-locale", "--auth=scram-sha-256", f"--pwfile={given}", "--no-instructions", "-N"],
                               check=True, timeout=180, **QUIET)
            finally:
                given.unlink()
        port = free()
        settings = {"port": port, "listen_addresses": "127.0.0.1", "shared_buffers": "64MB", "max_connections": 60, "unix_socket_directories": "" if os.name == "nt" else str(self.folder)}
        (self.database / "postgresql.auto.conf").write_text("".join(f"{k} = '{v}'\n" for k, v in settings.items()), "ascii")
        subprocess.run([str(postgres() / f"pg_ctl{EXE}"), "-D", str(self.database), "-w", "-t", "120", "-l", str(self.database / "log.txt"), "start"], check=True, timeout=150, **QUIET)
        (self.folder / NAME).unlink(missing_ok=True)  # the open folder is the newer one from now on
        return f"postgresql://postgres:{word}@127.0.0.1:{port}/postgres"

    def stop_database(self) -> None:
        if (self.database / "postmaster.pid").exists():
            subprocess.run([str(postgres() / f"pg_ctl{EXE}"), "-D", str(self.database), "-m", "fast", "-w", "-t", "60", "stop"], check=False, timeout=90, **QUIET)

    # ---- the end

    def wipe(self) -> None:
        """The school has blocked this box: the key goes first, so what is left for a moment can be read by nobody."""
        (self.folder / "key").unlink(missing_ok=True)
        self.stop_database()
        for what in ("secret", NAME, NAME + ".new", "database", "database.part", "store", "open"):
            gone(self.folder / what)


def gone(what: Path) -> None:
    """Deletes it, and looks whether it is gone: a virus scanner may hold a file for a moment."""
    for _ in range(20):
        if what.is_dir():
            shutil.rmtree(what, ignore_errors=True)
        else:
            what.unlink(missing_ok=True)
        if not what.exists():
            return
        time.sleep(0.3)
    raise OSError(f"{what.name} could not be deleted")


def free() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def usual() -> Path:
    return Path(os.environ.get("UAVATAR_BOX") or home() / "box")


def disk(folder: Path) -> str:
    """Whether Windows encrypts the drive of this folder (BitLocker or device encryption): yes, no or unknown. It only looks; it changes nothing and asks for no rights."""
    if os.name != "nt":
        return "unknown"
    drive = folder.resolve().drive + "\\"
    ask = f"(New-Object -ComObject Shell.Application).NameSpace('{drive}').Self.ExtendedProperty('System.Volume.BitLockerProtection')"
    try:
        said = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ask], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, creationflags=0x08000000).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return {"1": "yes", "2": "no", "3": "yes", "5": "no"}.get(said, "unknown")  # 3: it is being encrypted now
