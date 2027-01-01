"""Keys and secrets of other programs (a client secret, a refresh token, our own private key for LTI): kept sealed, opened only for the moment of use, shown to nobody.

They are sealed like the files that people bring (school/vault.py, with the key SCHOOL_FILE_KEY outside the database). In the seal stands what it is for and of which row: a
sealed text that somebody copies into the row of another school does not open there.

Until vault.py is in this copy, a PC in practice mode keeps them in a folder of its data, outside the database, and the row holds only the name of the file. A server never does.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import importlib
import io
import re
import secrets

from school.problems import Refused
from school.settings import data, practice

_FILE = re.compile(r"practice:[0-9a-f]{32}")


class Locked(ValueError):
    """It cannot be opened: another key, another row, or somebody changed it."""


def _vault():
    try:
        return importlib.import_module("school.vault"), importlib.import_module("school.keys")
    except ImportError:
        if practice():
            return None, None
        raise Refused(503, "This server cannot keep a secret yet.", "Tell UAvatar.", code="not_ready") from None


def close(text: str, about: str) -> str:
    """`about`: what it is for and of which row, such as "source/<school>"."""
    if not text:
        return ""
    vault, keys = _vault()
    if vault is None:
        name = secrets.token_hex(16)
        folder = data() / "links-practice"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(f"{hashlib.sha256(about.encode()).hexdigest()}\n{text}", "utf-8", newline="")
        return f"practice:{name}"
    out = io.BytesIO()
    vault.seal(io.BytesIO(text.encode()).read, out, keys.ring("files")[0], f"links/{about}")
    return base64.b64encode(out.getvalue()).decode("ascii")


def open_(sealed: str, about: str) -> str:
    if not sealed:
        return ""
    if _FILE.fullmatch(sealed):
        try:
            whose, _, text = (data() / "links-practice" / sealed.partition(":")[2]).read_text("utf-8").partition("\n")
        except OSError:
            raise Locked("The practice secret is not there.") from None
        if not practice() or whose != hashlib.sha256(about.encode()).hexdigest():
            raise Locked("This secret belongs to something else.")
        return text
    vault, keys = _vault()
    if vault is None:
        raise Locked("It was sealed by a service with a key.")
    try:
        return b"".join(vault.unseal(io.BytesIO(base64.b64decode(sealed, validate=True)).read, keys.ring("files"), f"links/{about}")).decode()
    except (vault.Locked, binascii.Error, UnicodeDecodeError) as e:
        raise Locked(str(e)) from None


def forget(sealed: str) -> None:
    """A practice file goes with its row; a sealed text is gone with the row itself."""
    if _FILE.fullmatch(sealed or ""):
        (data() / "links-practice" / sealed.partition(":")[2]).unlink(missing_ok=True)


def old(sealed: str) -> bool:
    """Was it sealed with a key that is not the newest, or does it still lie in a practice file although there is a key now?"""
    vault, keys = _vault()
    if vault is None or not sealed:
        return False
    return bool(_FILE.fullmatch(sealed)) or vault.HEAD.unpack(base64.b64decode(sealed)[:vault.HEAD.size])[1] != keys.ident(keys.ring("files")[0])
