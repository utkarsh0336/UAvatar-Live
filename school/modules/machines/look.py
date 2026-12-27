"""What is looked at, and how. Every check only looks: it never starts, stops or changes a machine, a container, a volume, a tunnel or a paid service.

Each thing gets one plain state; `why` is a fixed word, the page has its text and what to do. One rule for all of them:

    works, slow    only when the thing itself was asked just now and answered; `answered` is the time of that answer
    down           it was asked and did not answer, or something is wrong that somebody has to see
    off            it is normally not running on this PC (the service of module 1). Only one that was on and fell is "down": watch.py knows what was before
    not_checked    nobody asked it: it is only installed, only entered in a list, or cannot be asked now. Never "works"
    not_set_up     it is not there

Groups: school (its service, pages, database, the knowledge door), module1 (the service of the avatar), gpu (the places for GPUs), money (the ledger), pc (this PC).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import subprocess
import time
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psutil
import psycopg

from school import db
from school.app import names
from school.offers import ask
from school.settings import data, page, practice

from . import modal as rented
from . import money

STARTED = datetime.now(UTC)  # when this service began: "since" of the school's own service
SLOW_DATABASE_MS, SLOW_ANSWER_MS = 500, 1500
MEMORY_LOW, MEMORY_VERY_LOW = 0.12, 0.06  # of all memory still available
DISK_LOW, DISK_VERY_LOW = (0.10, 10.0), (0.03, 2.0)  # share free, and GB free
BUSY = 90.0  # percent of the processor
STARTING = 60  # seconds that the pages may take to start beside this service
MODEL_LEAST = 1_000_000  # bytes: a model smaller than that is a broken file


@dataclass
class Seen:
    what: str
    group: str
    state: str  # works, slow, down, off, not_checked, not_set_up
    why: str = ""
    numbers: dict = field(default_factory=dict)
    answered: datetime | None = None  # when it really answered; everything() fills it in for what was asked in this look


def _ms(since: float) -> int:
    return round((time.monotonic() - since) * 1000)


def _open(host: str, port: int, seconds: float = 0.5) -> bool:
    try:
        socket.create_connection((host, port), timeout=seconds).close()
        return True
    except OSError:
        return False


def _twice(ask_it, wait: float = 0.7):
    """One lost answer on a full PC is no outage: asked again once before it counts."""
    return ask_it() or (time.sleep(wait), ask_it())[1]


# --- the school ---------------------------------------------------------------------------------------------------------------------------------
def school() -> Seen:
    """It answers, or this would not run."""
    return Seen("school", "school", "works", numbers={"modules": len(names()), "up_since": STARTED.isoformat()})


def pages() -> Seen:
    address = os.environ.get("SCHOOL_PAGES_URL", "") or (f"http://127.0.0.1:{page()}/school.html" if practice() else "")
    if not address:
        return Seen("pages", "school", "not_set_up", "no_pages_address")
    took = 0

    def answers() -> bool:
        nonlocal took
        began = time.monotonic()
        try:
            return httpx.get(address, timeout=3, follow_redirects=True).status_code < 400
        except httpx.HTTPError:
            return False
        finally:
            took = _ms(began)
    if _twice(answers):
        return Seen("pages", "school", "slow" if took > SLOW_ANSWER_MS else "works", "slow_answer" if took > SLOW_ANSWER_MS else "", {"ms": took})
    if (datetime.now(UTC) - STARTED).total_seconds() < STARTING:  # they start beside this service and need a little longer
        return Seen("pages", "school", "not_checked", "starting")
    return Seen("pages", "school", "down", "pages_off" if practice() else "no_answer", {"ms": took})


def database_there(seconds: float = 1.0) -> bool:
    """Whether anybody listens at the address of the database: a thousandth of a second, while a call to a database that is gone waits half a minute."""
    try:
        where = psycopg.conninfo.conninfo_to_dict(db.address())
        host, port = str(where.get("host") or "127.0.0.1").split(",")[0], int(str(where.get("port") or 5432).split(",")[0])
        if host.startswith("/"):
            line = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            line.settimeout(seconds)
            with line:
                line.connect(f"{host}/.s.PGSQL.{port}")
        else:
            socket.create_connection((host, port), timeout=seconds).close()
        return True
    except Exception:  # noqa: BLE001 - whatever it is: nobody reaches it
        return False


def database() -> Seen:
    """A line of its own, not one of the pool: that one waits half a minute for a database that is gone."""
    took = 0

    def answers() -> bool:
        nonlocal took
        if not database_there():
            return False
        try:
            with psycopg.connect(db.address(), connect_timeout=5) as c:
                began = time.monotonic()
                c.execute("select 1")
                took = _ms(began)
                return True
        except psycopg.Error:
            return False
    if not _twice(answers):
        return Seen("database", "school", "down", "database_gone")
    return Seen("database", "school", "slow" if took > SLOW_DATABASE_MS else "works", "slow_answer" if took > SLOW_DATABASE_MS else "", {"ms": took})


def knowledge() -> Seen:
    """The door through which the avatar gets its lessons and answers (module 4, docs/avatar-trainer/KNOWLEDGE.md): a real search in the approved books,
    as a question of the avatar makes it. It only reads, and it calls no model."""
    if "knowledge" not in names():
        return Seen("knowledge", "school", "not_set_up", "no_module")
    if not database_there():
        return Seen("knowledge", "school", "not_checked", "no_database")
    began = time.monotonic()
    try:
        with db.school_by_id("") as c:
            found = ask("knowledge.search", c, "What is an equation?", None, None, "en", n=1, stand_in=None)
    except Exception:  # noqa: BLE001
        found = None
    if found is None:
        return Seen("knowledge", "school", "down", "no_answer")
    ms = _ms(began)
    return Seen("knowledge", "school", "slow" if ms > SLOW_ANSWER_MS else "works", "slow_answer" if ms > SLOW_ANSWER_MS else "", {"ms": ms, "module1_asks_it": _module1_asks_the_door()})


def _module1_asks_the_door() -> bool:
    """Whether module 1 has the address of the knowledge base in its trainer.toml. Only that one value is read; a key never stands there."""
    try:
        said = tomllib.loads((money.trainer_data() / "trainer.toml").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return False
    known = said.get("knowledge", {})
    return isinstance(known, dict) and bool(known.get("address"))


# --- module 1 -----------------------------------------------------------------------------------------------------------------------------------
def trainer_url() -> str:
    return os.environ.get("TRAINER_URL") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}"


def trainer() -> Seen:
    """The service of module 1 on this PC: its list of places, which only reads (GET /places). Not running is normal here: "off"; watch.py makes "down" of it
    when it was on before."""
    if not os.environ.get("TRAINER_URL") and not money.trainer_data().is_dir():
        return Seen("trainer", "module1", "not_set_up", "no_module1")
    url = trainer_url()
    part = urlsplit(url)
    if not _twice(lambda: _open(part.hostname or "127.0.0.1", part.port or 80)):
        return Seen("trainer", "module1", "off", "trainer_off")
    places, ms = None, 0

    def answers() -> bool:
        nonlocal places, ms
        began = time.monotonic()
        try:
            answer = httpx.get(f"{url}/places", timeout=3)
            places = answer.json() if answer.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            places = None
        ms = _ms(began)
        return isinstance(places, list)
    if not _twice(answers):
        return Seen("trainer", "module1", "down", "no_answer", {"ms": ms})
    shown = [{"id": str(p.get("id", "")), "ready": bool(p.get("ready")), "running": int(p.get("running") or 0)} for p in places if isinstance(p, dict)]  # no prices
    return Seen("trainer", "module1", "slow" if ms > SLOW_ANSWER_MS else "works", "slow_answer" if ms > SLOW_ANSWER_MS else "", {"ms": ms, "places": shown})


def _whole(file: Path, least: int = 1) -> bool:
    try:
        return file.is_file() and file.stat().st_size >= least
    except OSError:
        return False


def _speech(what: str, models: list[Path], missing: str) -> Seen:
    """The voice and the ear of the live lesson start with a lesson, never from here, so nobody asks them: "not checked", never "works"."""
    python = money.big() / "envs/speech" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    there = [m for m in models if m.exists()]
    if not python.exists() or not there:
        return Seen(what, "module1", "not_set_up", missing)
    if not _whole(python) or not (whole := [m for m in there if _whole(m, MODEL_LEAST)]):
        return Seen(what, "module1", "not_set_up", "files_broken")
    return Seen(what, "module1", "not_checked", "installed", {"models": len(whole)})


def voice() -> Seen:
    """Kokoro, trainer/live/speech.py."""
    return _speech("voice", [money.big() / "models/kokoro/kokoro-v1.0.onnx"], "no_voice")


def ear() -> Seen:
    """faster-whisper, trainer/live/speech_program.py."""
    return _speech("ear", [money.big() / "models" / n / "model.bin" for n in ("whisper-base.en", "whisper-small.en")], "no_ear")


# --- the places for GPUs ------------------------------------------------------------------------------------------------------------------------
# Each place says honestly in numbers["place"]: not_connected; set_up (entered on this PC, nobody asked it a short while ago); connected (it was asked and
# answered); running; may_run (something may still run and cost money). Nothing here starts, stops or reaches a machine: Modal is known from module 1's ledger on
# this PC and from the last real look at Modal's lists (modal.py), the places by hand from the list of addresses that the owner gave, and "running" also from
# module 1's own list of places when its service answers.
def _at_work(places: dict | None, place: str) -> int:
    return int((places or {}).get(place, {}).get("running") or 0)


def modal(places: dict | None = None, now: datetime | None = None) -> Seen:
    """Modal: "works" only a short while after its own lists answered that nothing unexpected runs. "Something may still run" stays until a real look clears it."""
    known = rented.facts(now)
    look = known.answered
    numbers = {"runs": known.runs, "looked": look, "place": "set_up"}
    at = datetime.fromisoformat(look["at"]).astimezone() if look else None
    if known.may_run:
        return Seen("modal", "gpu", "down", known.may_run["why"], numbers | {"place": "may_run", "since": known.may_run["since"]}, at)
    if known.ledger == "none" and not look:
        return Seen("modal", "gpu", "not_set_up", "no_ledger" if money.folder().is_dir() else "no_modal", {"place": "not_connected"})
    if any(not run["over"] for run in known.runs) or _at_work(places, "modal"):  # one over its limit, and a look since then found nothing: only its line is open
        return Seen("modal", "gpu", "not_checked", "run_at_work", numbers | {"place": "running"}, at)
    if rented.lately(look, now):
        return Seen("modal", "gpu", "works", "nothing_runs", numbers | {"place": "connected"}, at)
    return Seen("modal", "gpu", "not_checked", "modal_not_asked", numbers, at)


def ledger() -> Seen:
    """Module 1's book of its rented runs. One that cannot be read hides open runs and money: that is an alarm of its own."""
    state, book = money.ledger()
    if state == "none":
        return Seen("ledger", "money", "not_set_up", "no_ledger")
    if state == "ok" and money.money(False)["why"] == "ledger_broken":
        state = "broken"  # it is read, but module 1's own functions cannot count it
    return Seen("ledger", "money", "down", "ledger_broken") if state == "broken" else Seen("ledger", "money", "works", "ledger_read")


def _by_hand(place: str, places: dict | None) -> Seen:
    """AMD and AceCloud: machines that the owner makes by hand in a portal (trainer/gpu/byhand.py). Set up: he gave its address to module 1.
    Only the names of the places are read from that private list, never an address."""
    try:
        given = place in json.loads((money.trainer_data() / "rented/byhand.json").read_text("utf-8"))
    except (OSError, ValueError, TypeError):
        given = False
    if _at_work(places, place):
        return Seen(place, "gpu", "works", "run_at_work", {"place": "running"})
    if given:
        return Seen(place, "gpu", "not_checked", "address_given", {"place": "set_up"})
    return Seen(place, "gpu", "not_set_up", "waits_owner", {"place": "not_connected"})


def acecloud(places: dict | None = None) -> Seen:
    return _by_hand("acecloud", places)


def amd(places: dict | None = None) -> Seen:
    return _by_hand("amd", places)


def runpod(places: dict | None = None) -> Seen:
    """Module 1 has no way to RunPod yet ("comes with prompt 13"); its key is never read here."""
    if _at_work(places, "runpod"):
        return Seen("runpod", "gpu", "works", "run_at_work", {"place": "running"})
    return Seen("runpod", "gpu", "not_set_up", "runpod_not_connected", {"place": "not_connected"})


RENTED = ("modal", "runpod", "amd", "acecloud")


def practice_rented(look: dict | None) -> list[Seen]:
    """The rented places and the ledger as a stand-in sees them: invented, and none of the owner's runs, looks or addresses. `look`: his own practice look."""
    at = datetime.fromisoformat(look["at"]).astimezone() if look else None
    first = Seen("modal", "gpu", "works", "nothing_runs", {"place": "connected", "runs": [], "looked": look}, at) if rented.lately(look) else \
        Seen("modal", "gpu", "not_checked", "modal_not_asked", {"place": "set_up", "runs": [], "looked": look}, at)
    rest = [Seen(p, "gpu", "not_set_up", why, {"place": "not_connected"}) for p, why in (("runpod", "runpod_not_connected"), ("amd", "waits_owner"), ("acecloud", "waits_owner"))]
    return [first, *rest, Seen("ledger", "money", "not_checked", "practice_ledger")]


def graphics() -> Seen:
    """The graphics card of this PC (the desktop's RTX 3050 belongs to module 1): only looked at with nvidia-smi."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return Seen("graphics", "gpu", "not_set_up", "no_card", {"place": "not_connected"})
    try:
        said = subprocess.run([smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip().splitlines()[0]
        name, busy, used, total = (s.strip() for s in said.split(","))
        numbers = {"name": name[:60], "percent": float(busy), "used_gb": round(float(used) / 1024, 1), "total_gb": round(float(total) / 1024, 1), "place": "connected"}
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return Seen("graphics", "gpu", "down", "no_answer", {"place": "connected"})
    busy = numbers["percent"] >= BUSY
    return Seen("graphics", "gpu", "slow" if busy else "works", "card_busy" if busy else "", numbers | {"place": "running" if busy else "connected"})


# --- this PC ------------------------------------------------------------------------------------------------------------------------------------
def memory() -> Seen:
    m = psutil.virtual_memory()
    free = m.available / m.total
    numbers = {"total_gb": round(m.total / 2**30, 1), "free_gb": round(m.available / 2**30, 1), "free_share": round(free, 3)}
    if free < MEMORY_VERY_LOW:
        return Seen("memory", "pc", "down", "memory_very_low", numbers)
    return Seen("memory", "pc", "slow" if free < MEMORY_LOW else "works", "memory_low" if free < MEMORY_LOW else "", numbers)


def processor() -> Seen:
    busy = psutil.cpu_percent(interval=0.3)
    threads = psutil.cpu_count() or 1
    numbers = {"percent": round(busy, 1), "cores": psutil.cpu_count(logical=False) or threads, "threads": threads}
    return Seen("processor", "pc", "slow" if busy >= BUSY else "works", "processor_busy" if busy >= BUSY else "", numbers)


def disk() -> Seen:
    place = data()
    while not place.exists() and place.parent != place:
        place = place.parent
    d = shutil.disk_usage(place)
    share, gb = d.free / d.total, d.free / 2**30
    numbers = {"total_gb": round(d.total / 2**30, 1), "free_gb": round(gb, 1), "free_share": round(share, 3)}
    if share < DISK_VERY_LOW[0] or gb < DISK_VERY_LOW[1]:
        return Seen("disk", "pc", "down", "disk_very_low", numbers)
    low = share < DISK_LOW[0] or gb < DISK_LOW[1]
    return Seen("disk", "pc", "slow" if low else "works", "disk_low" if low else "", numbers)


CHECKS = (school, pages, database, knowledge, trainer, voice, ear, modal, runpod, amd, acecloud, graphics, ledger, memory, processor, disk)
GROUP = {"school": "school", "pages": "school", "database": "school", "knowledge": "school", "trainer": "module1", "voice": "module1", "ear": "module1",
         "modal": "gpu", "runpod": "gpu", "amd": "gpu", "acecloud": "gpu", "graphics": "gpu", "ledger": "money", "memory": "pc", "processor": "pc", "disk": "pc"}


def everything() -> list[Seen]:
    """All checks, one after the other; a check that fails itself says so and never stops the others. The places learn from module 1's list what is at work."""
    seen, places = [], {}
    for check in CHECKS:
        try:
            found = check(places) if check.__name__ in RENTED else check()
        except Exception:  # noqa: BLE001 - one broken check is one red line, not a broken page
            logging.getLogger("school").exception("machines: the check %s failed", check.__name__)
            found = Seen(check.__name__, GROUP[check.__name__], "down", "check_failed")
        if found.what == "trainer":
            places = {p["id"]: p for p in found.numbers.get("places", [])}
        if found.state in ("works", "slow") and found.answered is None:
            found.answered = datetime.now(UTC)
        seen.append(found)
    return seen
