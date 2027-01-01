"""Where the private files of this device lie, the ports, and the limits.

They are read from trainer.toml in the data folder. The file is not needed: for everything that it does not name, these safe values count.

    port = 8788             # the service, only for this PC
    page = 5173             # the website while `python -m trainer` runs

    [limits]
    rupees = 0              # the most that one run on rented GPUs may cost. 0: nothing can be rented, whatever a page asks for
    gpus = 8                # rented at the same time
    idle_minutes = 5        # then a rented machine ends by itself
    run_hours = 12          # the longest run on rented machines
    photo_mb = 25           # one photo
    photos = 27             # in one upload

    [desktop]
    night = ""              # "22:00-07:00": the graphics card of this PC begins work only in these hours. Empty: at once

    [knowledge]
    address = ""            # the knowledge base for lessons and questions (docs/avatar-trainer/KNOWLEDGE.md). Empty: the language model on this PC

Never a key in it: with one the service does not start.
"""
from __future__ import annotations

import math
import os
import re
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MOST = {"port": 65535, "page": 65535, "gpus": 8, "photos": 27}


class Wrong(ValueError):
    """trainer.toml cannot be used. The message says why, in one sentence."""


@dataclass(frozen=True)
class Limits:
    rupees: float = 0.0
    gpus: int = 8
    idle_minutes: float = 5.0
    run_hours: float = 12.0
    photo_mb: float = 25.0
    photos: int = 27


@dataclass(frozen=True)
class Settings:
    port: int = 8788
    page: int = 5173
    limits: Limits = Limits()
    knowledge: str = ""
    night: str = ""


def no_window() -> int:
    """The creationflags of every program that is started here. On Windows a program without a console would open a window on the screen for each program that it starts.
    With a console, seen or hidden, the new one shares it, and what it says is read there."""
    if os.name != "nt":
        return 0
    import ctypes
    return 0 if ctypes.windll.kernel32.GetConsoleCP() else 0x08000000  # CREATE_NO_WINDOW


def data() -> Path:
    """The private data folder of this device. It is never inside the repository."""
    return Path(os.environ.get("UAVATAR_TRAINER_DATA") or Path.home() / "Documents/UAvatar-private/avatar-trainer")


def big(name: str) -> Path:
    """The folder for the models and for the Python environments. Never where OneDrive would copy it into the cloud."""
    here = os.environ.get("UAVATAR_TRAINER_BIG") or (Path.home() / "UAvatar-trainer" if "onedrive" in str(data()).lower() else data())
    return Path(here) / name


def same_text(one: Path, other: Path) -> bool:
    """Whether the packages are the ones of the list. Git ends the lines of a file in another way on Windows, so the words count and not the bytes."""
    return one.is_file() and one.read_text("utf-8").split() == other.read_text("utf-8").split()


def settings() -> Settings:
    file = data() / "trainer.toml"
    try:
        said = tomllib.loads(file.read_text("utf-8-sig"))
    except FileNotFoundError:
        said = {}
    except (OSError, ValueError) as e:
        raise Wrong(f"{file} cannot be read: {e}.") from None
    limits = said.pop("limits", {})
    if not isinstance(limits, dict):
        raise Wrong(f"{file}: the limits stand below a line [limits].")
    known = said.pop("knowledge", {})
    if not isinstance(known, dict) or set(known) - {"address"} or not isinstance(known.get("address", ""), str):
        raise Wrong(f"{file}: below [knowledge] stands only the address of the knowledge base, in quotation marks.")
    address = known.get("address", "")
    if address and not re.fullmatch(r"https://[\w.-]+(:\d+)?(/[\w./-]*)?|http://(127\.0\.0\.1|localhost)(:\d+)?(/[\w./-]*)?", address):
        raise Wrong(f"{file}: the address of the knowledge base begins with https://, or with http://127.0.0.1 on this PC, and holds no key.")
    desktop = said.pop("desktop", {})
    if not isinstance(desktop, dict) or set(desktop) - {"night"}:
        raise Wrong(f"{file}: below [desktop] stands only night, the hours in which the graphics card works.")
    night = desktop.get("night", "")
    if not isinstance(night, str) or night and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d", night) or night and night[:5] == night[6:]:
        raise Wrong(f"{file}: the hours of the night look like this: night = \"22:00-07:00\".")
    for name, variable in (("port", "TRAINER_PORT"), ("page", "TRAINER_PAGE")):  # a second one beside it: the tests, and `python -m trainer try`
        if os.environ.get(variable):
            said[name] = int(os.environ[variable])
    return Settings(**_checked(file, Settings, said), limits=Limits(**_checked(file, Limits, limits)), knowledge=address, night=night)


def _checked(file: Path, kind: type, said: dict) -> dict:
    known = {f.name: f.default for f in fields(kind) if f.name not in ("limits", "knowledge", "night")}
    for name, value in said.items():
        if re.search("key|token|secret|password", name, re.I):
            raise Wrong(f"{file}: “{name}” looks like a key. Keys never stand in a file: delete this line and make a new key, because others could read this one.")
        if name not in known:
            raise Wrong(f"{file} does not know “{name}”. It knows {', '.join(known)}.")
        whole = isinstance(known[name], int)
        most = MOST.get(name, math.inf)
        if isinstance(value, bool) or not isinstance(value, int if whole else (int, float)) or not 0 <= value <= most or value == math.inf:
            raise Wrong(f"{file}: “{name}” has to be a {'whole ' * whole}number from 0 {'on' if most == math.inf else f'to {most}'}.")
    return said
