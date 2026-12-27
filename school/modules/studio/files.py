"""What the studio checks itself before a file goes on to module 1, and the signed form that UAvatar's admin looks at before a yes.

Sizes are one number on every side: 25,000,000 bytes for one photo or one form, as module 1 (trainer/settings.py photo_mb = 25, 1 MB = 1,000,000 bytes there).
The pixels of a picture are read from its header, never by decoding it: a small file of 12,000 × 12,000 pixels would need more than 400 MB.
"""
from __future__ import annotations

import io
import os
import struct
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from school import settings

MOST_BYTES = 25_000_000  # one photo, one signed form
MOST_PIXELS = 100_000_000  # one photo: width × height, as module 1 (trainer/checks/photos.py MAX_IMAGE_PIXELS); 10,000 × 10,000 at most
HEAD = 512 * 1024  # where a header ends at the latest: a JPEG may carry a large EXIF block before its size


def size(f: BinaryIO) -> int:
    f.seek(0, io.SEEK_END)
    n = f.tell()
    f.seek(0)
    return n


def pixels(head: bytes) -> tuple[int, int] | None:
    """Width and height from the header of a PNG, JPEG, GIF, WebP or HEIC, without decoding a single pixel. None: not found."""
    try:
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            return struct.unpack(">II", head[16:24])
        if head[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", head[6:10])
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            kind = head[12:16]
            if kind == b"VP8X":
                return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
            if kind == b"VP8L":
                bits = int.from_bytes(head[21:25], "little")
                return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
            if kind == b"VP8 ":
                w, h = struct.unpack("<HH", head[26:30])
                return w & 0x3FFF, h & 0x3FFF
        if head[:2] == b"\xff\xd8":
            at = 2
            while at + 9 < len(head):
                if head[at] != 0xFF:
                    at += 1
                    continue
                marker = head[at + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                    at += 1 if marker == 0xFF else 2
                    continue
                length = struct.unpack(">H", head[at + 2:at + 4])[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", head[at + 5:at + 9])
                    return w, h
                at += 2 + length
            return None
        if head[4:8] == b"ftyp":  # HEIC/HEIF: the largest 'ispe' box is the picture itself
            found, at = None, head.find(b"ispe")
            while at != -1:
                w, h = struct.unpack(">II", head[at + 8:at + 16])
                found = max(found or (0, 0), (w, h), key=lambda s: s[0] * s[1])
                at = head.find(b"ispe", at + 4)
            return found
    except struct.error:
        return None
    return None


def too_many_pixels(f: BinaryIO) -> tuple[int, int] | None:
    """The size of the picture, if it has more pixels than may be decoded."""
    head = f.read(HEAD)
    f.seek(0)
    found = pixels(head)
    return found if found and found[0] * found[1] > MOST_PIXELS else None


def a_form(data: bytes) -> bool:
    """At least a real PDF with a page, or a picture of the form that can be read. Whether it is signed by the person in the pictures, UAvatar's admin sees before a yes."""
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        from pypdf.errors import PdfReadError

        try:
            return len(PdfReader(io.BytesIO(data)).pages) >= 1
        except (PdfReadError, ValueError, KeyError, TypeError, OSError, RecursionError):
            return False
    found = pixels(data[:HEAD])
    return bool(found and min(found) >= 300 and found[0] * found[1] <= MOST_PIXELS)


# --- the copy of the signed form for UAvatar's admin; it goes with the avatar ---
def _folder() -> Path:
    return settings.data() / "studio" / "forms"


def keep(studio_id: UUID | str, data: bytes) -> None:
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{studio_id}.form").write_bytes(data)


def form(studio_id: UUID | str) -> bytes | None:
    path = _folder() / f"{studio_id}.form"
    return path.read_bytes() if path.is_file() else None


def forget(studio_id: UUID | str) -> None:
    """Overwritten first, then away: the form is not left on the disk."""
    path = _folder() / f"{studio_id}.form"
    if path.is_file():
        with open(path, "r+b") as f:
            f.write(b"\0" * path.stat().st_size)
            f.flush()
            os.fsync(f.fileno())
        path.unlink()


def kind(data: bytes) -> str:
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:2] == b"\xff\xd8":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"
