"""What keeps a sign-in safe, without any package beyond Python itself: passwords, the codes of a phone app, spare codes, start codes and the cookie.

- Passwords: scrypt (RFC 7914, in Python's hashlib), a salt of its own for each, the cost stands in the hash so it can grow later.
  A server uses the cost OWASP names for scrypt (2^17, r 8, p 1); a PC a quarter of it, because sixteen sessions share one laptop.
- The second factor: time-based codes as in RFC 6238 (6 digits, 30 seconds, SHA-1), which every phone app makes without an account.
  Its key is kept encrypted with SCHOOL_KEY, a key that is not in the database: a stolen database alone gives no code.
- Spare codes, start codes and what was typed as a name are kept as keyed hashes; the cookie as a plain SHA-256 of 32 random bytes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import struct
import time
from functools import cache
from pathlib import Path
from urllib.parse import quote

from school.ids import SIGNS
from school.settings import data, practice

STEP = 30  # seconds of one code of the phone app
DIGITS = 6
SHORTEST = 12  # signs of a password
LIVE_COST, PC_COST = 2**17, 2**15


def cost() -> int:
    return LIVE_COST if not practice() else PC_COST


# ---- passwords

def hash_password(password: str) -> str:
    salt, n = os.urandom(16), cost()
    made = hashlib.scrypt(password.encode(), salt=salt, n=n, r=8, p=1, maxmem=2 * 128 * n * 8 + 2**20, dklen=32)
    return f"scrypt${n}$8$1${_b64(salt)}${_b64(made)}"


def check_password(password: str, kept: str) -> bool:
    """Also when nothing is kept, the same work is done: the time of the answer tells nobody whether the person exists."""
    try:
        _, n, r, p, salt, made = kept.split("$")
        n, r, p, salt, made = int(n), int(r), int(p), _unb64(salt), _unb64(made)
    except ValueError:
        n, r, p, salt, made = cost(), 8, 1, b"\0" * 16, b""
    found = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=2 * 128 * n * r + 2**20, dklen=32)
    return bool(made) and hmac.compare_digest(found, made)


def weaker(kept: str) -> bool:
    """A hash made with less work than today's: it is made again at the next sign-in."""
    try:
        return int(kept.split("$")[1]) < cost()
    except (IndexError, ValueError):
        return False


@cache
def _common() -> frozenset[str]:
    lines = (Path(__file__).parent / "common-passwords.txt").read_text("utf-8").splitlines()[1:]
    return frozenset(lines)


def password_problem(password: str, *about: str, shortest: int = SHORTEST) -> str:
    """The code of what is wrong with a new password, or "" if it is good. No rules about special signs: length and not being common is what counts.
    about: the name, e-mail and U Avatar ID of the person and the name of the school, which a password may not be made of.
    shortest: what the office of the school asks for (um.sign_rule); it can only be more than ours."""
    plain = password.strip().lower()
    if len(password) < max(SHORTEST, shortest):
        return "password_short"
    if len(password) > 200:
        return "password_long"
    if plain in _common() or re.sub(r"[\d\W_]+$", "", plain) in _common():
        return "password_common"
    if len(set(plain)) < 5 or _sequence(plain):
        return "password_simple"
    words = {w for a in about for w in re.split(r"[\s@.\-_]+", (a or "").lower()) if len(w) >= 4} | {"uavatar"}
    rest = plain
    for w in sorted(words, key=len, reverse=True):
        rest = rest.replace(w, "")
    if len(re.sub(r"[\s.,;:_-]", "", rest)) < 8:  # what is left beside the name, the e-mail and the school is too little
        return "password_personal"
    return ""


def _sequence(text: str) -> bool:
    """1234567890ab, abcdefghijkl, qwertyuiopas: one step after the other."""
    rows = "abcdefghijklmnopqrstuvwxyz 01234567890 qwertyuiop asdfghjkl zxcvbnm"
    steps = sum(1 for a, b in zip(text, text[1:]) if a + b in rows or b + a in rows)
    return steps >= len(text) - 3


# ---- the key that is not in the database

@cache
def _key() -> bytes:
    """SCHOOL_KEY: 32 random bytes as base64, from the place where a server keeps its keys. On a PC it is made once in the data folder of the session."""
    if given := os.environ.get("SCHOOL_KEY"):
        key = base64.b64decode(given)
        if len(key) < 32:
            raise RuntimeError("SCHOOL_KEY has to be 32 random bytes as base64.")
        return key
    if not practice():
        raise RuntimeError("A server needs SCHOOL_KEY: 32 random bytes as base64, kept outside the database.")
    file = data() / "people.key"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(base64.b64encode(os.urandom(32)))
    return base64.b64decode(file.read_bytes())


def _part(name: str) -> bytes:
    return hmac.new(_key(), name.encode(), hashlib.sha256).digest()


def keyed(*parts: str) -> str:
    """A keyed hash: for spare codes, start codes and what was typed as a name. Without the key it cannot be guessed back."""
    return hmac.new(_part("keyed"), "\x1f".join(parts).encode(), hashlib.sha256).hexdigest()


def seal(secret: bytes, owner: str) -> str:
    """Encrypts the key of a phone app for one person: a stream from HMAC-SHA256 and a seal over all of it (encrypt, then MAC). Copied to another person it does not open."""
    nonce = os.urandom(16)
    stream = b"".join(hmac.new(_part("stream"), nonce + struct.pack(">I", i), hashlib.sha256).digest() for i in range(len(secret) // 32 + 1))
    hidden = bytes(a ^ b for a, b in zip(secret, stream))
    tag = hmac.new(_part("seal"), nonce + hidden + owner.encode(), hashlib.sha256).digest()
    return f"v1.{_b64(nonce)}.{_b64(hidden)}.{_b64(tag)}"


def unseal(sealed: str, owner: str) -> bytes:
    _, nonce, hidden, tag = sealed.split(".")
    nonce, hidden, tag = _unb64(nonce), _unb64(hidden), _unb64(tag)
    if not hmac.compare_digest(tag, hmac.new(_part("seal"), nonce + hidden + owner.encode(), hashlib.sha256).digest()):
        raise ValueError("The key of the phone app was changed or belongs to somebody else.")
    stream = b"".join(hmac.new(_part("stream"), nonce + struct.pack(">I", i), hashlib.sha256).digest() for i in range(len(hidden) // 32 + 1))
    return bytes(a ^ b for a, b in zip(hidden, stream))


# ---- the second factor: codes of a phone app

def new_factor() -> bytes:
    return os.urandom(20)


def factor_text(secret: bytes) -> str:
    """What a person types into the phone app if he cannot scan: groups of four."""
    plain = base64.b32encode(secret).decode().rstrip("=")
    return " ".join(plain[i:i + 4] for i in range(0, len(plain), 4))


def factor_uri(secret: bytes, account: str) -> str:
    plain = base64.b32encode(secret).decode().rstrip("=")
    return f"otpauth://totp/UAvatar:{quote(account)}?secret={plain}&issuer=UAvatar&algorithm=SHA1&digits={DIGITS}&period={STEP}"


def code_at(secret: bytes, step: int) -> str:
    mac = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    at = mac[-1] & 0x0F
    return str((struct.unpack(">I", mac[at:at + 4])[0] & 0x7FFFFFFF) % 10**DIGITS).zfill(DIGITS)


def check_code(secret: bytes, typed: str, last_step: int, now: float | None = None) -> int:
    """The step of the code if it is right, one step early or late allowed for the clock of the phone; 0 if not. A code whose step was used before does not count again."""
    typed = re.sub(r"\D", "", typed)
    if len(typed) != DIGITS:
        return 0
    here = int((time.time() if now is None else now) // STEP)
    found = 0
    for step in (here - 1, here, here + 1):
        if hmac.compare_digest(code_at(secret, step), typed) and step > last_step:
            found = step
    return found


# ---- spare codes, start codes, cookies

def new_code(groups: int) -> str:
    """Groups of four signs of the U Avatar IDs: no I, L, O or U, so it can be read out and typed. 4 groups: 80 bits."""
    return "-".join("".join(secrets.choice(SIGNS) for _ in range(4)) for _ in range(groups))


def tidy_code(typed: str) -> str:
    plain = re.sub(r"[\s-]", "", typed).upper().replace("O", "0").replace("I", "1").replace("L", "1")
    return "-".join(plain[i:i + 4] for i in range(0, len(plain), 4))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
