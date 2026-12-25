"""One avatar as one zip, for the other device. Both ways go piece by piece, so 500 MB need no more memory than one photo.

In the zip lies the folder of the avatar, and at the end checksums.json with the size and the SHA-256 of each file.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import zipfile
from collections.abc import Iterator
from typing import BinaryIO

from ..contract import Avatar
from ..files import safe
from .problems import Refused
from .states import may
from .store import NO_ROOM, Store

LIST = "checksums.json"
PIECE = 1 << 20
DAMAGED = "A file in it is damaged. Export the avatar once more."
TRIES = ("pictures", "poses", "voices", "clips", "expressions")  # folders in which refused tries lie beside the chosen one


class _Pipe(io.RawIOBase):
    """zipfile writes into it, and take() gives away what has come so far."""

    def __init__(self) -> None:
        self.pieces: list[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, piece) -> int:
        self.pieces.append(bytes(piece))
        return len(piece)

    def take(self) -> bytes:
        out = b"".join(self.pieces)
        self.pieces.clear()
        return out


def send(store: Store, id: str, what: str) -> Iterator[bytes]:
    """`what`: "everything", or "chosen" without the tries that were not taken."""
    may(store.avatar(id), "export")
    return _pieces(store, id, what)


def _pieces(store: Store, id: str, what: str) -> Iterator[bytes]:
    pipe, sums = _Pipe(), {}
    with store.lock:
        avatar, folder = store.avatar(id), store.avatars / id
        files = sorted(f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file())
        if what == "chosen":
            files = [f for f in files if _chosen(f, avatar)]
        now = {name: (folder / name).read_bytes() for name in ("avatar.json", "events.jsonl") if name in files}  # these two may change while the rest goes out
        store.leaving[id] += 1  # from now on no file of it may go
    try:
        with zipfile.ZipFile(pipe, "w", zipfile.ZIP_STORED) as z:  # pictures, sounds and clips do not get smaller
            for name in files:
                info, sha, size = zipfile.ZipInfo.from_file(folder / name, f"{id}/{name}", strict_timestamps=False), hashlib.sha256(), 0
                with z.open(info, "w") as out, io.BytesIO(now[name]) if name in now else open(folder / name, "rb") as f:
                    while piece := f.read(PIECE):
                        out.write(piece)
                        sha.update(piece)
                        size += len(piece)
                        yield pipe.take()
                sums[name] = {"size": size, "sha256": sha.hexdigest()}
            z.writestr(LIST, json.dumps({"avatar": id, "what": what, "files": sums}, indent=1))
        yield pipe.take()
    finally:
        with store.lock:
            store.leaving[id] -= 1


def _chosen(name: str, avatar: Avatar) -> bool:
    """A clip has a folder for each try, with everything that belongs to it. Of the others each try is one file."""
    kind, *rest = name.split("/")
    if kind not in TRIES or name.endswith("/chosen.json"):
        return True
    named = {f for r in (*avatar.pictures, *avatar.voices, *avatar.poses, *avatar.movements, *avatar.expressions) for f in (r.file, r.preview) if f}
    return name in named or len(rest) > 2 and any(f.startswith(f"{kind}/{rest[0]}/{rest[1]}/") for f in named)


def take(store: Store, file: BinaryIO) -> Avatar:
    """Checks every file before the avatar moves in."""
    try:
        with store.unfinished("import") as work, zipfile.ZipFile(file) as z:
            if z.getinfo(LIST).file_size > 50 * PIECE:
                raise ValueError("a list that is far too long")
            told = json.loads(z.read(LIST))
            id, files = told["avatar"], told["files"]
            strange = [name for name in (id, *files) if not safe(name)]
            if strange or not re.fullmatch("[a-z0-9-]{1,40}", id) or len({name.lower() for name in files}) < len(files):  # Windows takes a.png and A.png for one
                raise ValueError("strange names")
            store.free(id)
            if {f"{id}/{name}" for name in files} | {LIST} != set(z.namelist()):
                raise Refused(422, "This file is not complete. Export the avatar once more.")
            if sum(f["size"] for f in files.values()) > shutil.disk_usage(work).free - (1 << 30):
                raise Refused(507, NO_ROOM)
            for name, told in files.items():
                (work / id / name).parent.mkdir(parents=True, exist_ok=True)
                sha, size = hashlib.sha256(), 0
                with z.open(f"{id}/{name}") as f, open(work / id / name, "wb") as out:
                    while size <= told["size"] and (piece := f.read(PIECE)):
                        out.write(piece)
                        sha.update(piece)
                        size += len(piece)
                if (size, sha.hexdigest()) != (told["size"], told["sha256"]):
                    raise Refused(422, DAMAGED)
            avatar = Avatar.model_validate_json((work / id / "avatar.json").read_bytes())
            if avatar.id != id:
                raise ValueError("two names")
            may(avatar, "export")  # one that was exported while it was running would never go on
            store.take_in(work / id, avatar)
            return avatar
    except zipfile.BadZipFile as e:
        raise Refused(422, DAMAGED if "CRC" in str(e) else "This is not an exported avatar.") from None
    except (KeyError, TypeError, AttributeError, ValueError, RuntimeError, NotImplementedError, FileNotFoundError):
        raise Refused(422, "This is not an exported avatar.") from None
