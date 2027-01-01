"""What lies on the disk of a box is encrypted: AES-256-GCM, with a key that Windows itself keeps for the account that set the box up (DPAPI).

Two ways to do the same: the package `cryptography` if it is there, else the encryption that is part of Windows (CNG, bcrypt.dll). No package has to be installed for it.
Anybody who takes the disk out, or signs in to Windows as somebody else, reads nothing. Without the key file nothing can be read at all: a box that is blocked deletes the key first.
"""
from __future__ import annotations

import ctypes
import hashlib
import hmac
import io
import os
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO, Protocol

PIECE = 1024 * 1024  # a file is sealed piece by piece: it never lies in the memory as a whole, and a download goes on where it stopped
MAGIC = b"UABOX1\n"
NONCE, TAG = 12, 16
OVER = 5 + NONCE + TAG  # bytes more for each piece: its length, whether it is the last one, nonce and tag


class Broken(Exception):
    """This was changed, cut off, or belongs to another box."""


class Cipher(Protocol):
    def seal(self, nonce: bytes, plain: bytes, about: bytes) -> bytes: ...
    def open(self, nonce: bytes, sealed: bytes, about: bytes) -> bytes: ...


class _Package:
    def __init__(self, key: bytes) -> None:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.aes = AESGCM(key)

    def seal(self, nonce: bytes, plain: bytes, about: bytes) -> bytes:
        return self.aes.encrypt(nonce, plain, about)

    def open(self, nonce: bytes, sealed: bytes, about: bytes) -> bytes:
        from cryptography.exceptions import InvalidTag
        try:
            return self.aes.decrypt(nonce, sealed, about)
        except InvalidTag as e:
            raise Broken from e


class _Info(ctypes.Structure):  # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO
    _fields_ = [("size", ctypes.c_ulong), ("version", ctypes.c_ulong), ("nonce", ctypes.c_void_p), ("nonce_size", ctypes.c_ulong), ("about", ctypes.c_void_p), ("about_size", ctypes.c_ulong),
                ("tag", ctypes.c_void_p), ("tag_size", ctypes.c_ulong), ("mac", ctypes.c_void_p), ("mac_size", ctypes.c_ulong), ("aad", ctypes.c_ulong), ("data", ctypes.c_ulonglong), ("flags", ctypes.c_ulong)]


class _Windows:
    """AES-GCM of Windows (Cryptography API: Next Generation)."""

    def __init__(self, key: bytes) -> None:
        self.dll, self.way, self.key = ctypes.WinDLL("bcrypt"), ctypes.c_void_p(), ctypes.c_void_p()
        for name in ("BCryptOpenAlgorithmProvider", "BCryptSetProperty", "BCryptGenerateSymmetricKey", "BCryptEncrypt", "BCryptDecrypt"):
            getattr(self.dll, name).restype = ctypes.c_ulong
        self._ok(self.dll.BCryptOpenAlgorithmProvider(ctypes.byref(self.way), ctypes.c_wchar_p("AES"), None, 0))
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        self._ok(self.dll.BCryptSetProperty(self.way, ctypes.c_wchar_p("ChainingMode"), mode, ctypes.sizeof(mode), 0))
        self._ok(self.dll.BCryptGenerateSymmetricKey(self.way, ctypes.byref(self.key), None, 0, ctypes.c_char_p(key), len(key), 0))

    @staticmethod
    def _ok(status: int) -> None:
        if status:
            raise OSError(f"The encryption of Windows said no: 0x{status:08x}")

    def _do(self, what, nonce: bytes, data: bytes, about: bytes, tag) -> tuple[int, bytes]:
        n, a = ctypes.create_string_buffer(nonce, len(nonce)), ctypes.create_string_buffer(about, len(about) or 1)
        at = lambda b: ctypes.cast(b, ctypes.c_void_p)
        info = _Info(ctypes.sizeof(_Info), 1, at(n), len(nonce), at(a) if about else None, len(about), at(tag), TAG, None, 0, 0, 0, 0)
        out, size = ctypes.create_string_buffer(len(data) or 1), ctypes.c_ulong()
        status = what(self.key, ctypes.c_char_p(data), len(data), ctypes.byref(info), None, 0, out, len(data), ctypes.byref(size), 0)
        return status, out.raw[:size.value]

    def seal(self, nonce: bytes, plain: bytes, about: bytes) -> bytes:
        tag = ctypes.create_string_buffer(TAG)
        status, out = self._do(self.dll.BCryptEncrypt, nonce, plain, about, tag)
        self._ok(status)
        return out + tag.raw

    def open(self, nonce: bytes, sealed: bytes, about: bytes) -> bytes:
        if len(sealed) < TAG:
            raise Broken
        status, out = self._do(self.dll.BCryptDecrypt, nonce, sealed[:-TAG], about, ctypes.create_string_buffer(sealed[-TAG:], TAG))
        if status == 0xC000A002:  # STATUS_AUTH_TAG_MISMATCH
            raise Broken
        self._ok(status)
        return out


def cipher(key: bytes) -> Cipher:
    try:
        return _Package(key)
    except ImportError:
        if os.name == "nt":
            return _Windows(key)
        raise RuntimeError("A box on a PC without Windows needs the package `cryptography`.") from None


# ---- the key


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.c_void_p)]


def _windows_keeps(data: bytes, back: bool) -> bytes:
    """DPAPI: only the same account of the same Windows gets it back."""
    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buffer, extra = ctypes.create_string_buffer(data, len(data)), ctypes.create_string_buffer(b"UAvatar classroom box", 21)
    given, more, out = _Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p)), _Blob(21, ctypes.cast(extra, ctypes.c_void_p)), _Blob()
    what = crypt.CryptUnprotectData if back else crypt.CryptProtectData
    if not what(ctypes.byref(given), None, ctypes.byref(more), None, None, 1, ctypes.byref(out)):  # 1: never ask anybody
        raise Broken("Windows does not give the key to this account. The box belongs to the account that set it up.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel.LocalFree(out.data)


class Key:
    """The one key of a box. Everything else is made from it, so that only this one has to be kept and only this one has to be deleted."""

    def __init__(self, raw: bytes) -> None:
        self.raw = raw

    @classmethod
    def new(cls, file: Path) -> Key:
        raw = os.urandom(32)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(_windows_keeps(raw, False) if os.name == "nt" else raw)
        if os.name != "nt":
            file.chmod(0o600)
        return cls(raw)

    @classmethod
    def read(cls, file: Path) -> Key:
        data = file.read_bytes()
        return cls(_windows_keeps(data, True) if os.name == "nt" else data)

    def part(self, name: str) -> bytes:
        return hmac.new(self.raw, name.encode(), hashlib.sha256).digest()

    def cipher(self, name: str) -> Cipher:
        return cipher(self.part(f"seal {name}"))


# ---- files


class Writer(io.RawIOBase):
    """Writes a sealed file, piece by piece. `name` is bound to it: a file that is moved to another place does not open there. go_on: behind the whole pieces that lie there already."""

    def __init__(self, file: Path, key: Key, name: str, go_on: bool = False) -> None:
        self.name, self.c, self.n, self.rest = name, key.cipher("files"), 0, bytearray()
        size = file.stat().st_size if go_on and file.exists() else 0
        whole = max(0, size - len(MAGIC)) // (PIECE + OVER)
        self.out = open(file, "r+b" if size else "wb")  # noqa: SIM115 - closed in close()
        if size:
            self.out.truncate(len(MAGIC) + whole * (PIECE + OVER))
            self.out.seek(0, os.SEEK_END)
            self.n = whole
        else:
            self.out.write(MAGIC)

    @property
    def have(self) -> int:
        """So many bytes of the plain file are safely in it: a download goes on from here."""
        return self.n * PIECE

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:  # noqa: ANN001
        self.rest += data
        while len(self.rest) > PIECE:  # the last piece waits for close(): only then it is known that it is the last
            self._piece(bytes(self.rest[:PIECE]), False)
            del self.rest[:PIECE]
        return len(data)

    def _piece(self, plain: bytes, last: bool) -> None:
        nonce = os.urandom(NONCE)
        self.out.write(struct.pack(">I?", len(plain), last) + nonce + self.c.seal(nonce, plain, _about(self.name, self.n, last)))
        self.n += 1

    def stop(self) -> None:
        """Interrupted: what is there stays, to go on with later."""
        if not self.out.closed:
            self.out.close()

    def finish(self) -> None:
        self._piece(bytes(self.rest), True)
        self.rest.clear()
        self.out.flush()
        os.fsync(self.out.fileno())
        self.out.close()


def _about(name: str, n: int, last: bool) -> bytes:
    return f"{name}|{n}|{last}".encode()


def pieces(file: Path, key: Key, name: str) -> Iterator[bytes]:
    """The plain pieces of a sealed file. Broken: changed, cut off, or another file."""
    c, n, last = key.cipher("files"), 0, False
    with open(file, "rb") as f:
        if f.read(len(MAGIC)) != MAGIC:
            raise Broken(file.name)
        while not last:
            head = f.read(5 + NONCE)
            if len(head) < 5 + NONCE:
                raise Broken(f"{file.name} ends too early")
            size, last = struct.unpack(">I?", head[:5])
            if size > PIECE:
                raise Broken(file.name)
            yield c.open(head[5:], f.read(size + TAG), _about(name, n, last))
            n += 1


class Reader(io.RawIOBase):
    def __init__(self, file: Path, key: Key, name: str) -> None:
        self.more, self.rest = pieces(file, key, name), b""

    def readable(self) -> bool:
        return True

    def readinto(self, into) -> int:  # noqa: ANN001
        while not self.rest:
            if (piece := next(self.more, None)) is None:
                return 0
            self.rest = piece
        n = min(len(into), len(self.rest))
        into[:n], self.rest = self.rest[:n], self.rest[n:]
        return n


def write(file: Path, key: Key, name: str, data: bytes) -> None:
    part = file.with_name(file.name + ".new")
    out = Writer(part, key, name)
    out.write(data)
    out.finish()
    os.replace(part, file)


def read(file: Path, key: Key, name: str) -> bytes:
    return b"".join(pieces(file, key, name))


def copy(source: BinaryIO, file: Path, key: Key, name: str) -> None:
    out = Writer(file, key, name)
    while data := source.read(PIECE):
        out.write(data)
    out.finish()
