"""The keys of this service. They lie outside the repository and outside the database, and no command and no page ever shows one.

    files    SCHOOL_FILE_KEY     seals the files that people bring: books, papers, signed forms (vault.py)
    copies   SCHOOL_BACKUP_KEY   seals the nightly copies (backup.py): who has the second place without this key has nothing
    marks    SCHOOL_MARK_KEY     signs the daily mark of the audit logs (module safety)

A server gives each as base64 of 32 random bytes from its key store: `python -m school keys <new file>` makes such a file once. A PC makes its own in the folder keys/ of
its data. Several keys in one place, with a comma between them: the first one seals, the others only open what is older. So a key is changed without a pause.
SCHOOL_KEY, for the codes of the phone apps, belongs to the sign-in (modules/people/guard.py).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re
import threading
from pathlib import Path

from .settings import data, practice

NAMES = {"files": "SCHOOL_FILE_KEY", "copies": "SCHOOL_BACKUP_KEY", "marks": "SCHOOL_MARK_KEY"}
SIGN_IN = "SCHOOL_KEY"


class NoKey(RuntimeError):
    """A key is missing or is none."""


def folder() -> Path:
    return data() / "keys"


def _read(text: str, where: str) -> list[bytes]:
    found = []
    for word in filter(None, re.split(r"[\s,]+", text)):
        try:
            key = base64.b64decode(word, validate=True)
        except binascii.Error:
            key = b""
        if len(key) < 32:
            raise NoKey(f"{where} has to be 32 random bytes as base64.")
        found.append(key)
    return found


def ring(name: str) -> list[bytes]:
    """The keys of this purpose, the one that seals first."""
    setting = NAMES[name]
    if given := os.environ.get(setting, "").strip():
        return _read(given, setting)
    if not practice():
        raise NoKey(f"A server needs {setting}: 32 random bytes as base64, from its key store (docs/school/security/SERVER.md).")
    file = folder() / f"{name}.key"
    if not file.exists():
        _write(file, [os.urandom(32)], first=True)
    return _read(file.read_text("ascii"), str(file))


def _write(file: Path, keys: list[bytes], first: bool = False) -> None:
    """Whole or not at all, readable only for this user. `first`: of two programs that make the first key at the same moment, the faster one counts for both."""
    file.parent.mkdir(parents=True, exist_ok=True)
    half = file.with_suffix(f".{os.getpid()}-{threading.get_ident()}.half")
    with open(os.open(half, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as f:
        f.write("\n".join(base64.b64encode(k).decode() for k in keys) + "\n")
        f.flush()
        os.fsync(f.fileno())
    if not first:
        os.replace(half, file)
        return
    try:
        os.link(half, file)
    except FileExistsError:
        pass
    half.unlink()


def add(name: str) -> None:
    """A new key in front, on a PC. On a server the key store does it: a new one before the old one, with a comma."""
    if os.environ.get(NAMES[name], "").strip() or not practice():
        raise NoKey(f"The key comes from {NAMES[name]}. Write a new one in front of the old one there, with a comma between them, and start the service again.")
    _write(folder() / f"{name}.key", [os.urandom(32), *ring(name)])


def only_newest(name: str) -> None:
    """The old keys go, when nothing is sealed with them any more."""
    _write(folder() / f"{name}.key", ring(name)[:1])


def ident(key: bytes) -> bytes:
    """A short name of a key that tells nothing about it: it stands in front of what was sealed."""
    return hashlib.sha256(b"uavatar key name\0" + key).digest()[:8]


def part(key: bytes, what: bytes) -> bytes:
    """A key of its own for each purpose, made from the one key."""
    return hmac.digest(key, b"uavatar\0" + what, "sha256")


def make(file: Path) -> None:
    """For a new server: a file with all keys as settings, readable only for its owner. It never overwrites one, and it says nothing about what it wrote."""
    new = lambda: base64.b64encode(os.urandom(32)).decode()
    with open(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
        f.writelines(f"{name}={new()}\n" for name in (SIGN_IN, *NAMES.values()))
