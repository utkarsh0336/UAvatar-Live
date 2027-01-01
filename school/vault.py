"""The files that people bring (books, papers, signed forms) lie on the disk sealed: who takes the disk, or the database, has nothing without the key (keys.py, "files").

    vault.write(path, content)     sealed, whole or not at all
    vault.read(path)               the content again; on a PC a file from before is read as it is, until take_over() has sealed it too. A server never takes an open one

How: a key of its own for each file, from the one key and 16 random bytes; the content hidden with a stream from SHAKE-256; every piece of 1 MB with a seal (HMAC-SHA256) over its
place, whether it is the last one, and the name of the file. A changed, cut or exchanged file does not open. All of it is in Python's own hashlib: about 130 MB in a second
on the laptop, so a book of 10 MB costs less than a tenth of a second. The first bytes name the way, so that AES-GCM of a package can take its place later without a pause.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import os
import struct
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

from . import keys
from .settings import data, practice

FIRST = b"UAVS1\0"
HEAD = struct.Struct(">6s8s16sI")  # the way, the name of the key, random bytes, the size of a piece
PIECE, SEAL = 1024 * 1024, 32
# Where the modules keep what people bring, under data(): the copies and the end of a contract go through these.
PLACES = ("knowledge/files", "library", "studio/forms")
# Those whose module opens its files with read(): only there an old file is sealed. Where a module still opens them by itself, it could not read a sealed one.
# logs: the old end of the audit logs (modules/safety/marks.py).
SEALED: tuple[str, ...] = (*PLACES, "logs")


class Locked(ValueError):
    """It cannot be opened: another key, or somebody changed it."""


def _stream(key: bytes, i: int, n: int) -> bytes:
    return hashlib.shake_256(key + i.to_bytes(8, "big")).digest(n)


def _mix(a: bytes, b: bytes) -> bytes:
    return (int.from_bytes(a, "little") ^ int.from_bytes(b, "little")).to_bytes(len(a), "little")


def _seal_of(key: bytes, head: bytes, about: bytes, i: int, last: bool, hidden: bytes) -> bytes:
    h = hmac.new(key, head + len(about).to_bytes(4, "big") + about + i.to_bytes(8, "big") + bytes([last]), "sha256")
    h.update(hidden)
    return h.digest()


def _keys(key: bytes, head: bytes) -> tuple[bytes, bytes]:
    own = keys.part(key, b"file\0" + head)
    return keys.part(own, b"stream"), keys.part(own, b"seal")


def seal(read: Callable[[int], bytes], out: BinaryIO, key: bytes, about: str) -> int:
    """From `read(n)` into `out`, piece by piece, so that a large stream never lies in the memory or anywhere in plain. Gives the number of plain bytes."""
    head = HEAD.pack(FIRST, keys.ident(key), os.urandom(16), PIECE)
    stream, mac = _keys(key, head)
    out.write(head)
    i, n, piece = 0, 0, _full(read, PIECE)
    while True:
        after = _full(read, PIECE) if len(piece) == PIECE else b""
        hidden = _mix(piece, _stream(stream, i, len(piece)))
        out.write(hidden + _seal_of(mac, head, about.encode(), i, not after, hidden))
        n += len(piece)
        if not after:
            return n
        i, piece = i + 1, after


def _full(read: Callable[[int], bytes], n: int) -> bytes:
    """A pipe gives what it has: read until the piece is full or the end is there."""
    parts, got = [], 0
    while got < n and (more := read(n - got)):
        parts.append(more)
        got += len(more)
    return b"".join(parts)


def unseal(read: Callable[[int], bytes], ring: list[bytes], about: str) -> Iterator[bytes]:
    """Piece by piece; a piece comes out only after its seal was checked. Locked: nothing more comes."""
    head = _full(read, HEAD.size)
    if len(head) != HEAD.size or not head.startswith(FIRST):
        raise Locked("This is not a sealed file.")
    _, name, _, piece = HEAD.unpack(head)
    key = next((k for k in ring if keys.ident(k) == name), None)
    if key is None:
        raise Locked("The key of this file is not here.")
    if not 0 < piece <= 16 * PIECE:
        raise Locked("This file was changed.")
    stream, mac = _keys(key, head)
    i, now = 0, _full(read, piece + SEAL)
    while True:
        after = _full(read, piece + SEAL) if len(now) == piece + SEAL else b""
        hidden, said = now[:-SEAL], now[-SEAL:]
        if len(now) < SEAL or not hmac.compare_digest(said, _seal_of(mac, head, about.encode(), i, not after, hidden)):
            raise Locked("This file was changed.")
        yield _mix(hidden, _stream(stream, i, len(hidden)))
        if not after:
            return
        i, now = i + 1, after


# ---- the files of the modules

def write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    half = path.with_name(f"{path.name}.{os.getpid()}-{time.monotonic_ns()}.half")
    try:
        with open(half, "wb") as out:
            seal(io.BytesIO(content).read, out, keys.ring("files")[0], path.name)
            out.flush()
            os.fsync(out.fileno())
        again(lambda: os.replace(half, path))
    finally:
        half.unlink(missing_ok=True)


def read(path: Path, old: bool = False) -> bytes:
    """OSError when it is not there, Locked when it cannot be opened. `old`: one from before may lie open; otherwise a server refuses it, because somebody
    who can write on the disk could put an open file in the place of a sealed one."""
    with open(path, "rb") as f:
        begins = f.read(len(FIRST))
        f.seek(0)
        if begins == FIRST:
            return b"".join(unseal(f.read, keys.ring("files"), path.name))
        if not old and not practice():
            raise Locked("This file lies there open. `python -m school seal` seals it, if it really is one of yours.")
        return f.read()


def forget(path: Path) -> None:
    """Overwritten first, then away."""
    if path.is_file():
        with open(path, "r+b") as f:
            f.write(b"\0" * path.stat().st_size)
            f.flush()
            os.fsync(f.fileno())
        again(path.unlink)


def again(do: Callable[[], None]) -> None:
    """Windows does not exchange a file while somebody reads it: that is over in a moment."""
    for _ in range(40):
        try:
            return do()
        except PermissionError:
            time.sleep(0.05)
    do()


def files(places: tuple[str, ...] = PLACES) -> list[Path]:
    return sorted(f for place in places for f in (data() / place).rglob("*") if f.is_file() and f.suffix != ".half")


def key_of(path: Path) -> bytes | None:
    """The name of the key it was sealed with; None: it still lies there in plain."""
    with open(path, "rb") as f:
        head = f.read(HEAD.size)
    return HEAD.unpack(head)[1] if len(head) == HEAD.size and head.startswith(FIRST) else None


def take_over() -> int:
    """Seals what still lies there in plain, or under an older key. Each file changes places at one moment, so the service goes on meanwhile. Gives how many it was."""
    newest, n = keys.ident(keys.ring("files")[0]), 0
    for path in files(SEALED):
        try:
            if key_of(path) != newest:
                write(path, read(path, old=True))
                n += 1
        except FileNotFoundError:  # deleted meanwhile
            pass
    return n


def new_key() -> int:
    """Another key, without a pause: it seals from now on, every file is sealed again with it, and only then the old key goes."""
    keys.add("files")
    n = take_over()
    if any(key_of(f) != keys.ident(keys.ring("files")[0]) for f in files(SEALED)):
        raise Locked("Some files are still under the old key, so it stays. Run it again.")
    keys.only_newest("files")
    return n
