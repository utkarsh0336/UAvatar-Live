"""What is looked at, and how. Every check only looks: it never starts, stops or changes a machine, a container, a volume, a tunnel or a paid service.

Each thing gets one plain state: works, slow, down or not_set_up; `why` is a fixed word, the page has its text and what to do.
Groups: school (its service, pages, database, the knowledge door), module1 (the service of the avatar), gpu (the places for GPUs), pc (this PC).
"""
from __future__ import annotations

import json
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

from school import db
from school.app import names
from school.settings import data, page, practice

from . import money

STARTED = datetime.now(UTC)  # when this service began: "since" of the school's own service
SLOW_DATABASE_MS, SLOW_ANSWER_MS = 500, 1500
MEMORY_LOW, MEMORY_VERY_LOW = 0.12, 0.06  # of all memory still available
DISK_LOW, DISK_VERY_LOW = (0.10, 10.0), (0.03, 2.0)  # share free, and GB free
BUSY = 90.0  # percent of the processor


@dataclass
class Seen:
    what: str
    group: str
    state: str  # works, slow, down, not_set_up
    why: str = ""
    numbers: dict = field(default_factory=dict)


def _ms(since: float) -> int:
    return round((time.monotonic() - since) * 1000)


def _open(host: str, port: int, seconds: float = 0.5) -> bool:
    try:
        socket.create_connection((host, port), timeout=seconds).close()
        return True
    except OSError:
        return False


# --- the school ---------------------------------------------------------------------------------------------------------------------------------
def school() -> Seen:
    """It answers, or this would not run."""
    return Seen("school", "school", "works", numbers={"modules": len(names()), "up_since": STARTED.isoformat()})


def pages() -> Seen:
    if address := os.environ.get("SCHOOL_PAGES_URL", ""):
        began = time.monotonic()
        try:
            ok = httpx.get(address, timeout=3).status_code < 400
        except httpx.HTTPError:
            ok = False
        ms = _ms(began)
        return Seen("pages", "school", ("slow" if ms > SLOW_ANSWER_MS else "works") if ok else "down", "" if ok else "no_answer", {"ms": ms})
    if not practice():
        return Seen("pages", "school", "not_set_up", "no_pages_address")
    began = time.monotonic()
    ok = _open("127.0.0.1", page())
    return Seen("pages", "school", "works" if ok else "down", "" if ok else "pages_off", {"ms": _ms(began)})


def database() -> Seen:
    began = time.monotonic()
    try:
        with db.platform() as c:
            c.execute("select 1")
    except Exception:  # noqa: BLE001 - whatever it is, the database does not answer
        return Seen("database", "school", "down", "no_answer")
    ms = _ms(began)
    return Seen("database", "school", "slow" if ms > SLOW_DATABASE_MS else "works", "slow_answer" if ms > SLOW_DATABASE_MS else "", {"ms": ms})


def knowledge() -> Seen:
    """The door through which the avatar gets its lessons and answers (module 4, docs/avatar-trainer/KNOWLEDGE.md)."""
    if "knowledge" not in names():
        return Seen("knowledge", "school", "not_set_up", "no_module")
    began = time.monotonic()
    try:
        with db.platform() as c:
            there = c.execute("select exists (select from pg_tables where schemaname = 'knowledge' and tablename = 'book') as there").fetchone()["there"]
    except Exception:  # noqa: BLE001
        return Seen("knowledge", "school", "down", "no_answer")
    if not there:
        return Seen("knowledge", "school", "down", "no_tables")
    return Seen("knowledge", "school", "works", "", {"ms": _ms(began), "module1_asks_it": _module1_asks_the_door()})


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
    """The service of module 1 on this PC: its list of places, which only reads (GET /places)."""
    if not os.environ.get("TRAINER_URL") and not money.trainer_data().is_dir():
        return Seen("trainer", "module1", "not_set_up", "no_module1")
    url = trainer_url()
    part = urlsplit(url)
    if not _open(part.hostname or "127.0.0.1", part.port or 80):
        return Seen("trainer", "module1", "down", "trainer_off")
    began = time.monotonic()
    try:
        answer = httpx.get(f"{url}/places", timeout=3)
        places = answer.json() if answer.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        places = None
    ms = _ms(began)
    if not isinstance(places, list):
        return Seen("trainer", "module1", "down", "no_answer", {"ms": ms})
    shown = [{"id": str(p.get("id", "")), "ready": bool(p.get("ready")), "running": int(p.get("running") or 0)} for p in places if isinstance(p, dict)]  # no prices
    return Seen("trainer", "module1", "slow" if ms > SLOW_ANSWER_MS else "works", "slow_answer" if ms > SLOW_ANSWER_MS else "", {"ms": ms, "places": shown})


def big() -> Path:
    """Where module 1 keeps its models and Python environments (trainer/settings.py: big)."""
    if here := os.environ.get("UAVATAR_TRAINER_BIG"):
        return Path(here)
    own = money.trainer_data()
    return Path.home() / "UAvatar-trainer" if "onedrive" in str(own).lower() else own


def _speech_python() -> Path:
    return big() / "envs/speech" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def voice() -> Seen:
    """The voice of the live lesson on this PC's processor (Kokoro, trainer/live/speech.py): only whether it is there. It starts with a lesson, never from here."""
    if not _speech_python().is_file() or not (big() / "models/kokoro/kokoro-v1.0.onnx").is_file():
        return Seen("voice", "module1", "not_set_up", "no_voice")
    return Seen("voice", "module1", "works", "installed")


def ear() -> Seen:
    """The ear for spoken questions (faster-whisper, trainer/live/speech_program.py): only whether it is there."""
    models = [n for n in ("whisper-base.en", "whisper-small.en") if (big() / "models" / n / "model.bin").is_file()]
    if not _speech_python().is_file() or not models:
        return Seen("ear", "module1", "not_set_up", "no_ear")
    return Seen("ear", "module1", "works", "installed", {"models": len(models)})


# --- the places for GPUs ------------------------------------------------------------------------------------------------------------------------
# Each place says honestly: not connected, connected or running (numbers["place"]). Nothing here starts, stops or reaches a machine:
# Modal is read from module 1's ledger on this PC, the places by hand from the list of addresses that the owner gave, and "running" also from
# module 1's own list of places when its service answers.
def _at_work(places: dict | None, place: str) -> int:
    return int((places or {}).get(place, {}).get("running") or 0)


def modal(proof: dict | None = None, now: datetime | None = None, places: dict | None = None) -> Seen:
    """Modal, as module 1's ledger on this PC sees it, and the last proof of Modal's own lists (after a run, or "check now")."""
    if not money.folder().is_dir():
        return Seen("modal", "gpu", "not_set_up", "no_modal", {"place": "not_connected"})
    book = money.ledger()
    if book is None:
        return Seen("modal", "gpu", "not_set_up", "no_ledger", {"place": "not_connected"})
    going = money.runs(book, now)
    # a practice proof or one that failed says nothing about Modal
    proofs = [p for p in (proof, money.last_proof(book)) if p and p.get("nothing_runs") is not None and not p.get("practice")]
    newest = max(proofs, key=lambda p: str(p.get("at", "")), default=None)
    running = bool(going) or _at_work(places, "modal") > 0
    numbers = {"running": len(going), "over": sum(r["over"] for r in going), "runs": going, "proof": newest, "place": "running" if running else "connected"}
    if numbers["over"]:
        return Seen("modal", "gpu", "slow", "run_too_long", numbers)
    if newest and newest["nothing_runs"] is False and not going:
        return Seen("modal", "gpu", "down", "something_runs", numbers | {"place": "running"})
    return Seen("modal", "gpu", "works", "run_at_work" if running else "", numbers)


def _by_hand(place: str, places: dict | None) -> Seen:
    """AMD and AceCloud: machines that the owner makes by hand in a portal (trainer/gpu/byhand.py). Connected: he gave its address to module 1.
    Only the names of the places are read from that private list, never an address."""
    try:
        given = place in json.loads((money.trainer_data() / "rented/byhand.json").read_text("utf-8"))
    except (OSError, ValueError, TypeError):
        given = False
    if _at_work(places, place):
        return Seen(place, "gpu", "works", "run_at_work", {"place": "running"})
    if given:
        return Seen(place, "gpu", "works", "address_given", {"place": "connected"})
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


def graphics() -> Seen:
    """The graphics card of this PC (the desktop's RTX 3050 belongs to module 1): only looked at with nvidia-smi."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return Seen("graphics", "gpu", "not_set_up", "no_card", {"place": "not_connected"})
    try:
        said = subprocess.run([smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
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
    numbers = {"percent": round(busy, 1), "cores": psutil.cpu_count() or 1}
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


CHECKS = (school, pages, database, knowledge, trainer, voice, ear, modal, runpod, amd, acecloud, graphics, memory, processor, disk)
GROUP = {"school": "school", "pages": "school", "database": "school", "knowledge": "school", "trainer": "module1", "voice": "module1", "ear": "module1",
         "modal": "gpu", "runpod": "gpu", "amd": "gpu", "acecloud": "gpu", "graphics": "gpu", "memory": "pc", "processor": "pc", "disk": "pc"}
PLACES = (runpod, amd, acecloud)


def everything(proof: dict | None = None) -> list[Seen]:
    """All checks, one after the other; a check that fails itself says so and never stops the others. The places learn from module 1's list what is at work."""
    seen, places = [], {}
    for check in CHECKS:
        try:
            found = check(proof, places=places) if check is modal else check(places) if check in PLACES else check()
        except Exception:  # noqa: BLE001 - one broken check is one red line, not a broken page
            found = Seen(check.__name__, GROUP[check.__name__], "down", "check_failed")
        if found.what == "trainer":
            places = {p["id"]: p for p in found.numbers.get("places", [])}
        seen.append(found)
    return seen
