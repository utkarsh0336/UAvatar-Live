"""Which module this folder belongs to, the ports, and where the private data of this PC lies."""
from __future__ import annotations

import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MODULES = REPO / "school/modules"


def number() -> int:
    """The module this folder works for, from its name: .claude/worktrees/M05-quizzes. 0: a folder for no module in particular."""
    return number_of(REPO)


def number_of(folder: Path) -> int:
    """From the name of the folder, or else from a file .module in it: the copy of an agent has a name of its own (.claude/worktrees/agent-...).
    Read as bytes, because PowerShell may write the file in UTF-16; git ignores it."""
    found = re.match(r"M(\d\d)", folder.name)
    if found:
        return int(found[1])
    try:
        raw = (folder / ".module").read_bytes()
    except OSError:
        return 0
    found = re.search(rb"\d{1,2}", raw.replace(b"\x00", b""))  # UTF-16 has a zero byte beside each digit
    return int(found[0]) if found else 0


def name() -> str:
    return f"M{number():02d}"


# Every session has ports of its own, so that sixteen of them can run side by side on one PC.
def port() -> int:
    return int(os.environ.get("SCHOOL_PORT") or 8900 + number())


def serving() -> dict:
    """How uvicorn serves the calls. Only behind a proxy of our own (SCHOOL_PROXY = its address) does the address of the caller come from the header X-Forwarded-For.
    Otherwise never: anybody can write that header, and the slow-down of the sign-in counts the wrong tries of an address."""
    proxy = os.environ.get("SCHOOL_PROXY", "").strip()
    return {"host": "127.0.0.1", "proxy_headers": bool(proxy), "forwarded_allow_ips": proxy or None}


def page() -> int:
    return int(os.environ.get("SCHOOL_PAGE") or 5300 + number())


def home() -> Path:
    """Never inside the repository, and on Windows never in a folder that OneDrive copies away."""
    if own := os.environ.get("UAVATAR_SCHOOL_HOME"):
        return Path(own)
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    return Path(base) / "UAvatar-school" if base else Path.home() / ".local/share/uavatar-school"


def data() -> Path:
    """The database and the files of this session. Another session never sees them."""
    return Path(os.environ.get("UAVATAR_SCHOOL_DATA") or home() / name())


def practice() -> bool:
    """On a PC the stand-ins are on. A server sets SCHOOL_LIVE=1: then nobody gets in without signing in."""
    return os.environ.get("SCHOOL_LIVE") != "1"
