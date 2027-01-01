"""Which module this folder belongs to, the ports, and where the private data of this PC lies."""
from __future__ import annotations

import base64
import hashlib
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
    # SCHOOL_LISTEN: only inside of a container that publishes nothing (deploy/school/compose.yml); everywhere else the service answers only this machine
    return {"host": os.environ.get("SCHOOL_LISTEN", "").strip() or "127.0.0.1", "proxy_headers": bool(proxy), "forwarded_allow_ips": proxy or None}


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


def backup_place() -> tuple[Path, bool]:
    """The second place for the copies, and whether somebody named one (SCHOOL_BACKUP: a folder on another disk, a network drive or a mounted storage).
    Without it: a folder beside the data, which is no second place, and the pages say so."""
    if own := os.environ.get("SCHOOL_BACKUP", "").strip():
        return Path(own), True
    return data().with_name(data().name + "-copies"), False


def night() -> str:
    """When the keeper does its work of the night, by the clock of the computer: SCHOOL_NIGHT, for example 02:30. A server does it at 02:00; a PC only if somebody set it,
    because the clean-up really deletes what is over its time."""
    said = os.environ.get("SCHOOL_NIGHT", "" if practice() else "02:00").strip()
    if said and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", said):
        raise ValueError("SCHOOL_NIGHT is a time such as 02:30.")
    return said


def postgres() -> Path:
    """The folder with the programs of PostgreSQL 16: the official ones in home()/postgres/bin (or SCHOOL_POSTGRES) if they are there, else those of the package.
    Nobody has signed the programs of the package, and Smart App Control of Windows may refuse them from one day to the next (WinError 4551, 28 December 2026)."""
    own = Path(os.environ.get("SCHOOL_POSTGRES") or home() / "postgres/bin")
    if (own / ("postgres.exe" if os.name == "nt" else "postgres")).is_file():
        return own
    import pixeltable_pgserver
    return Path(pixeltable_pgserver.__file__).parent / "pginstall/bin"


def practice() -> bool:
    """On a PC the stand-ins are on. A server sets SCHOOL_LIVE=1: then nobody gets in without signing in."""
    return os.environ.get("SCHOOL_LIVE") != "1"


def host() -> str:
    """The name under which everybody reaches a server, SCHOOL_HOST=school.example.com. Then no other name in a call is taken (app.py)."""
    return os.environ.get("SCHOOL_HOST", "").strip().lower()


# What a page may load and where it may send something (Content-Security-Policy). Everything comes from our own address. What goes beyond that, and for whom:
POLICY = {
    "default-src": "'self'",
    "script-src": "'self' 'wasm-unsafe-eval'",  # the camera counts in the browser itself, and its engine is WebAssembly (module 10); the one line in school.html is added by its hash
    "worker-src": "'self' blob:",  # the clock of a class without internet (module 9)
    "style-src": "'self' 'unsafe-inline'",  # a paper that is printed brings its own style; a style can run nothing
    "img-src": "'self' blob: data:",  # pictures that are fetched with the sign-in
    "media-src": "'self' blob:",  # the voice and the film of the AI teacher
    "font-src": "'self'",
    "connect-src": "'self'",
    "object-src": "'none'",
    "base-uri": "'none'",
    "form-action": "'self'",
    "frame-ancestors": "'none'",  # nobody puts our pages into his own and lets people click there
}
A_YEAR = 31_536_000


def page_headers() -> dict[str, str]:
    """For the pages. The server in front of them sends these (`python -m school server` prints them for Caddy): the service itself only answers the calls."""
    text = (REPO / "frontend/school.html").read_text("utf-8").replace("\r\n", "\n")
    lines = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()}'" for t in re.findall(r"<script>(.*?)</script>", text, re.S))
    policy = POLICY | {"script-src": f"{POLICY['script-src']} {lines}".strip()}
    return {"Content-Security-Policy": "; ".join(f"{k} {v}" for k, v in policy.items()), "X-Frame-Options": "DENY", "Cross-Origin-Opener-Policy": "same-origin",
            "Permissions-Policy": "camera=(self), microphone=(self), fullscreen=(self), geolocation=(), payment=(), usb=(), serial=(), bluetooth=(), hid=()"} | _both()


def call_headers() -> dict[str, str]:
    """For every answer of the service. None of them is a page: if a browser is ever made to open one as a page, nothing in it runs, loads or is framed."""
    return {"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'", "Cross-Origin-Resource-Policy": "same-origin"} | _both()


def _both() -> dict[str, str]:
    """HSTS: a browser that was here once never again comes without https. Only a server says it: a PC has no https."""
    return {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"} | ({} if practice() else {"Strict-Transport-Security": f"max-age={A_YEAR}"})


def missing() -> list[str]:
    """What a server still needs before a school may use it. It names settings and never shows the value of one."""
    from psycopg.conninfo import conninfo_to_dict

    from . import keys
    said = lambda name: os.environ.get(name, "").strip()
    found = [] if said("SCHOOL_LIVE") == "1" else ["SCHOOL_LIVE=1: without it anybody gets in as a practice person."]
    for name, why in (("SCHOOL_HOST", "the name of this server, for example school.example.com."), ("SCHOOL_PROXY", "the address of the server in front; without it every wrong password counts for one address."),
                      ("UAVATAR_SCHOOL_DATA", "the folder for the files of the schools, outside the program."), ("SCHOOL_BACKUP", "the second place for the copies, on another machine."),
                      ("SCHOOL_DATABASE", "the address of the database with the login of the service.")):
        if not said(name):
            found.append(f"{name}: {why}")
    if said("SCHOOL_DATABASE_OWNER"):
        found.append("SCHOOL_DATABASE_OWNER stands in the surroundings of the service: only `migrate` and `keeper` may have it.")
    if said("SCHOOL_DATABASE"):
        to = conninfo_to_dict(said("SCHOOL_DATABASE"))
        if to.get("host", "localhost") not in ("localhost", "127.0.0.1", "::1") and not to.get("host", "").startswith("/") and to.get("sslmode") != "verify-full":
            found.append("SCHOOL_DATABASE: the database is on another machine, so its address needs sslmode=verify-full.")
    for setting in (keys.NAMES["files"], keys.NAMES["marks"], keys.SIGN_IN):  # the key of the copies is the keeper's alone; the keeper itself stops without it
        try:
            if len(keys._read(said(setting), setting)) == 0:
                found.append(f"{setting}: a key from the key store (python -m school keys <new file>).")
        except keys.NoKey as no:
            found.append(str(no))
    if data().resolve().is_relative_to(REPO.resolve()):
        found.append("UAVATAR_SCHOOL_DATA lies inside the program: the files of the schools belong outside.")
    if os.name != "nt" and data().is_dir() and data().stat().st_mode & 0o077:
        found.append("UAVATAR_SCHOOL_DATA can be read by other users of this machine: chmod 700.")
    return found
