"""The avatars on the disk. One avatar is one folder, and this folder is the truth:

    avatars/<id>/avatar.json     the avatar, in the form of the contract. Only the service writes it
    avatars/<id>/events.jsonl    what happened, one line each
    avatars/<id>/photos/ ...     its files. A file that is there is complete
    work/now/                    everything unfinished: uploads, imports, files that are just being written or deleted. Every start empties it
    work/jobs/                   the jobs of the runs that are at work (trainer/service/runs.py)
    index.sqlite                 a fast index for lists and events. Every start builds it again from the folders, so it can be deleted, and a folder that
                                 was copied here from my other device is simply there
"""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import tempfile
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ..contract import Avatar, Event, Short, ValidationError
from ..files import gone, move, safe, write
from ..settings import data
from . import kit
from .overview import complete
from .problems import Refused

DELETED = "deleted.txt"  # one line for each avatar that was deleted

GONE = "This avatar does not exist any more."
NO_FILE = "There is no such file."
NO_ROOM = "There is not enough room on this disk. Delete something and try again."


class Store:
    def __init__(self) -> None:
        self.home = data()
        self.avatars, self.now = self.home / "avatars", self.home / "work/now"
        for folder in (self.avatars, self.now):
            folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()  # every change happens under it, so two at the same moment come one after the other
        self.version: Counter[str] = Counter()  # counts up with every news of an avatar: who listens looks here first
        self.leaving: Counter[str] = Counter()  # exports that are on their way out
        self.then: list[Callable] = []  # what has to wait until the avatar that is being changed is saved
        self.db: sqlite3.Connection | None = None

    def begin(self) -> None:
        """Before the first call: throws away what an earlier service did not finish. Uploads wait in the same folder until they are complete."""
        gone(self.now)
        self.now.mkdir(parents=True, exist_ok=True)
        tempfile.tempdir = str(self.now)

    def close(self) -> None:
        tempfile.tempdir = None
        with self.lock:
            self.db.close()

    @contextmanager
    def unfinished(self, what: str) -> Iterator[Path]:
        """A folder for something that is not complete yet. What is still in it at the end goes."""
        folder = Path(tempfile.mkdtemp(prefix=f"{what}-", dir=self.now))
        try:
            yield folder
        finally:
            gone(folder)

    # --- the index ---
    def build(self) -> tuple[int, int]:
        """Reads every folder again. Tells how many avatars and events there are."""
        with self.lock:
            try:
                return self._build()
            except sqlite3.DatabaseError:  # the file is damaged, and it is only an index
                self.db.close()
                for ending in ("", "-wal", "-shm"):
                    (self.home / f"index.sqlite{ending}").unlink(missing_ok=True)
                return self._build()

    def _build(self) -> tuple[int, int]:
        self.db = db = sqlite3.connect(self.home / "index.sqlite", check_same_thread=False, isolation_level=None, timeout=30)
        for setting in ("journal_mode = wal", "synchronous = normal", "secure_delete = on"):  # a deleted name is gone from this file too
            db.execute(f"pragma {setting}")
        db.execute("begin immediate")
        for (table,) in db.execute("select name from sqlite_master where type = 'table'").fetchall():  # also those of an older version
            db.execute(f'drop table "{table}"')
        db.execute("create table avatars (id text primary key, created text, short text)")
        db.execute("create table events (avatar text, id integer, data text, primary key (avatar, id)) without rowid")
        for folder in sorted(f for f in self.avatars.iterdir() if f.is_dir()):
            try:
                self._index(self._read(folder))
            except (OSError, ValueError) as e:
                print(f"{folder} is left out: {str(e).splitlines()[0]}")
        db.execute("commit")
        return tuple(db.execute(f"select count(*) from {table}").fetchone()[0] for table in ("avatars", "events"))

    def _read(self, folder: Path) -> Avatar:
        if not re.fullmatch("[a-z0-9-]{1,40}", folder.name):
            raise ValueError("the name of its folder may only have small letters, digits and hyphens")
        text = (folder / "avatar.json").read_bytes()
        try:
            avatar = Avatar.model_validate_json(text)
        except ValidationError:
            if not kit.is_kit(old := json.loads(text)):
                raise
            avatar = kit.avatar(old, folder)
            write(folder / kit.KEPT, text, self.now)  # the points of the stylus in the cut-outs stand only there
        before = avatar.model_copy(deep=True)
        avatar.id = folder.name  # it may have been copied by hand
        if avatar.consent and not (folder / avatar.consent.file).is_file():
            avatar.consent = None  # no form, no consent
        if complete(avatar) != before:  # an older version of this program did not know everything that an avatar has today
            write(folder / "avatar.json", _json(avatar), self.now)
        return avatar

    def _index(self, a: Avatar) -> None:
        """A whole folder: the avatar and its events."""
        self._list(a)
        self.db.executemany("insert or replace into events values (?, ?, ?)", [(a.id, e.id, e.model_dump_json()) for e in _events(self.avatars / a.id / "events.jsonl")])

    def _list(self, a: Avatar) -> None:
        short = Short(**{name: getattr(a, name) for name in Short.model_fields})
        self.db.execute("insert or replace into avatars values (?, ?, ?)", (a.id, a.created.isoformat(), short.model_dump_json()))

    # --- avatars ---
    def list(self) -> list[Short]:
        with self.lock:
            return [Short.model_validate_json(row[0]) for row in self.db.execute("select short from avatars order by created, id")]

    def avatar(self, id: str) -> Avatar:
        with self.lock:
            try:
                return Avatar.model_validate_json((self.avatars / id / "avatar.json").read_bytes())
            except FileNotFoundError:
                raise Refused(404, GONE) from None

    @contextmanager
    def edit(self, id: str, quiet: bool = False) -> Iterator[tuple[Avatar, Callable]]:
        """The avatar to change, and `tell(kind, say, item)` for what the pages should hear. It is saved when the block ends without an error.

        `quiet`: when there is nothing to tell, the pages only hear about the progress, and no event is kept."""
        with self.lock:
            avatar, news, self.then = self.avatar(id), [], []
            yield avatar, lambda kind, say="", item="": news.append((kind, say, item))
            avatar.changed = datetime.now(timezone.utc)
            write(self.avatars / id / "avatar.json", _json(complete(avatar)), self.now)
            self._list(avatar)
            for kind, say, item in news or [("state", "", "")] * (not quiet):
                self.tell(avatar, kind, say, item)
            self.version[id] += 1
            for do in self.then:
                do()

    def free(self, id: str) -> None:
        if (self.avatars / id).exists():
            raise Refused(409, "This avatar is on this device already. Delete it here first if you want the one from the file.")

    def take_in(self, folder: Path, avatar: Avatar) -> None:
        """A complete folder moves in, in one go. It never takes the place of an avatar that is there."""
        with self.lock:
            self.free(avatar.id)
            write(folder / "avatar.json", _json(complete(avatar)), self.now)  # the other device may have an older version
            move(folder, self.avatars / avatar.id)
            self._index(avatar)
            self.version[avatar.id] += 1

    def delete(self, id: str) -> None:
        """Everything of it goes: photos, results, the signed form. One line with the date stays in deleted.txt, without a name."""
        with self.lock:
            person = "a real person" if self.avatar(id).person == "real" else "a person made by AI"
            self._away(id, self.avatars / id)
            with open(self.home / DELETED, "a", encoding="utf-8") as book:
                book.write(f"{datetime.now().astimezone():%Y-%m-%d %H:%M %z}  An avatar of {person} was deleted with its photos, results and signed form.\n")
            self.db.execute("delete from avatars where id = ?", (id,))
            self.db.execute("delete from events where avatar = ?", (id,))
            self.db.execute("pragma wal_checkpoint(truncate)")  # secure_delete clears the pages of the file; the write-ahead log still holds them until it is emptied
            self.version[id] += 1

    def remove(self, id: str, name: str) -> None:
        """One file goes from the disk, not only from the page."""
        with self.lock:
            self._away(id, self.file(id, name))

    def _away(self, id: str, path: Path) -> None:
        """First out of sight in one go, then from the disk. What a virus scanner still holds goes at the next start."""
        if self.leaving[id]:
            raise Refused(409, "This avatar is being exported right now. Wait until the file is complete.")
        old = self.now / f"deleted-{secrets.token_hex(4)}"
        try:
            move(path, old)
        except FileNotFoundError:
            return
        except PermissionError:
            raise Refused(409, "Another program has a file of this avatar open. Close it and try again.") from None
        gone(old)

    def file(self, id: str, name: str) -> Path:
        """A file of this avatar. A path that leads out of its folder is refused."""
        folder = (self.avatars / id).resolve()
        if not safe(name) or folder not in (path := (folder / name).resolve()).parents:
            raise Refused(404, NO_FILE)
        return path

    # --- events ---
    def tell(self, a: Avatar, kind: str, say: str = "", item: str = "") -> None:
        """Keeps one event in the folder and in the index, and wakes the pages that listen."""
        with self.lock:
            event = Event(id=self.last(a.id) + 1, at=datetime.now(timezone.utc), kind=kind, say=say, state=a.state, progress=a.progress, item=item)
            with open(self.avatars / a.id / "events.jsonl", "ab") as f:
                f.write(event.model_dump_json().encode() + b"\n")
            self.db.execute("insert into events values (?, ?, ?)", (a.id, event.id, event.model_dump_json()))
            self.version[a.id] += 1

    def last(self, id: str) -> int:
        with self.lock:
            return self.db.execute("select coalesce(max(id), 0) from events where avatar = ?", (id,)).fetchone()[0]

    def said(self, id: str, many: int) -> list[Event]:
        """The last events that have a sentence."""
        with self.lock:
            rows = self.db.execute("select data from events where avatar = ? and json_extract(data, '$.say') != '' order by id desc limit ?", (id, many)).fetchall()
            return [Event.model_validate_json(row[0]) for row in reversed(rows)]

    def events(self, id: str, after: int) -> list[Event]:
        with self.lock:
            return [Event.model_validate_json(row[0]) for row in self.db.execute("select data from events where avatar = ? and id > ? order by id", (id, after))]


def _json(a: Avatar) -> bytes:
    return a.model_dump_json(indent=1).encode()


def _events(file: Path) -> list[Event]:
    """All events of a folder. A power cut can leave half a line at the end: it is cut off, so that the next event begins on a line of its own."""
    if not file.is_file():
        return []
    text = file.read_bytes()
    whole = text[: text.rfind(b"\n") + 1]
    if whole != text:
        with open(file, "r+b") as f:
            f.truncate(len(whole))
    events = []
    for line in whole.splitlines():
        try:
            events.append(Event.model_validate_json(line))
        except ValidationError:
            continue
    return events
