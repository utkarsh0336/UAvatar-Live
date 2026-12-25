"""The avatars on the disk. One avatar is one folder, and this folder is the truth:

    avatars/<id>/avatar.json      name, photos, state, yes, runs with their costs
    avatars/<id>/jobs/*.json      every job with all its tries and checks
    avatars/<id>/<step>/          every result, for example movements/write2_1-1.jpg

SQLite is only a fast index. It is built again from the folders at every start, so a folder that was copied here from my other device is simply there.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..files import now, write
from ..settings import data

NEW = {"id": "", "name": "", "person": "ai", "look": "man", "about": "", "created": "", "changed": "", "state": "draft", "reason": "", "before": "",
       "voice_words": "", "consent": "", "pictures": [], "voices": [], "voice": "", "yes": {}, "runs": [], "notes": []}
NOTES = 40


class Store:
    def __init__(self) -> None:
        self.home = data()
        self.folder = self.home / "avatars"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Condition()  # everything here happens under this lock; it also wakes those who wait for a change
        self.version: dict[str, int] = {}
        self.build()

    def build(self) -> None:
        """Forgets the index and reads every folder again."""
        with self.lock:
            index = self.home / "index.sqlite"
            index.unlink(missing_ok=True)
            self.db = sqlite3.connect(index, check_same_thread=False, isolation_level=None)
            self.db.executescript("""
                pragma journal_mode = off; pragma synchronous = off;
                create table avatars (id text primary key, created text, data text);
                create table jobs (avatar text, id text, n integer, data text, primary key (avatar, id));""")
            for file in sorted(self.folder.glob("*/avatar.json")):
                try:
                    avatar = {**NEW, **json.loads(file.read_text("utf-8")), "id": file.parent.name}
                    jobs = [json.loads(f.read_text("utf-8")) for f in (file.parent / "jobs").glob("*.json")]
                except (OSError, ValueError) as e:
                    print(f"{file.parent} cannot be read and is left out: {e}")
                    continue
                self._index(avatar)
                for job in jobs:
                    self._index_job(avatar["id"], job)

    def close(self) -> None:
        with self.lock:
            self.db.close()

    # --- avatars ---
    def ids(self) -> list[str]:
        with self.lock:
            return [r[0] for r in self.db.execute("select id from avatars order by created, id")]

    def avatar(self, id: str) -> dict | None:
        with self.lock:
            row = self.db.execute("select data from avatars where id = ?", (id,)).fetchone()
        return json.loads(row[0]) if row else None

    @contextmanager
    def edit(self, id: str) -> Iterator[dict]:
        """The avatar to change. It is saved when the block ends without an error."""
        with self.lock:
            avatar = self.avatar(id)
            yield avatar
            self.save(avatar)

    def save(self, avatar: dict) -> None:
        with self.lock:
            avatar["changed"] = now()
            avatar["notes"] = avatar["notes"][-NOTES:]
            write(self.folder / avatar["id"] / "avatar.json", avatar)
            self._index(avatar)
            self._tell(avatar["id"])

    def remove(self, id: str) -> None:
        with self.lock:
            for pause in (0.1, 0.5, 2, 0):  # Windows: a page may still be reading a file
                try:
                    shutil.rmtree(self.folder / id)
                    break
                except FileNotFoundError:
                    break
                except PermissionError:
                    if not pause:
                        raise
                    time.sleep(pause)
            self.db.execute("delete from avatars where id = ?", (id,))
            self.db.execute("delete from jobs where avatar = ?", (id,))
            self._tell(id)

    # --- jobs ---
    def jobs(self, id: str) -> list[dict]:
        with self.lock:
            return [json.loads(r[0]) for r in self.db.execute("select data from jobs where avatar = ? order by n", (id,))]

    def save_job(self, id: str, job: dict) -> None:
        with self.lock:
            write(self.folder / id / "jobs" / f"{job['id']}.json", job)
            self._index_job(id, job)

    # --- files ---
    def file(self, id: str, name: str) -> Path:
        """A file of this avatar. A path that leads out of its folder is refused."""
        folder = (self.folder / id).resolve()
        path = (folder / name).resolve()
        if folder not in path.parents or set(name) & set(":\\"):  # C:/x or a hidden stream of a file on Windows; refused on every device
            raise ValueError("outside of the folder")
        return path

    # --- waiting for a change ---
    def wait(self, id: str, seen: int, seconds: float) -> int:
        """Comes back when the avatar has changed since version `seen`, or after some seconds."""
        with self.lock:
            self.lock.wait_for(lambda: self.version.get(id, 0) != seen, seconds)
            return self.version.get(id, 0)

    def _tell(self, id: str) -> None:
        self.version[id] = self.version.get(id, 0) + 1
        self.lock.notify_all()

    def _index(self, a: dict) -> None:
        self.db.execute("insert or replace into avatars values (?, ?, ?)", (a["id"], a["created"], json.dumps(a)))

    def _index_job(self, id: str, job: dict) -> None:
        self.db.execute("insert or replace into jobs values (?, ?, ?, ?)", (id, job["id"], job["n"], json.dumps(job)))
