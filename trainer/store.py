"""The store for the large free models of this device. They lie in the private folder, outside of OneDrive, never in git.

    python -m trainer.store list            what there is: name, size, licence and its page, folder
    python -m trainer.store get pictures    reads the licence again on the page of the model, says the size, then loads it, with its own Python
    python -m trainer.store check           compares every file with its checksum

A stopped "get" goes on where it was. Each model is fixed to one version, and the checksums are those that its page names for this version.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import venv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from .files import write
from .lists import load
from .settings import REPO, big, same_text

PAGE = "https://huggingface.co/"
SPARE = 20 * 2**30  # so much of the disk stays free
LIST = "checksums.json"  # beside the model: size and checksum of each file
STOPPED = (OSError, urllib.error.URLError, TimeoutError)


@dataclass(frozen=True)
class Model:
    folder: str
    repo: str
    version: str
    files: tuple[str, ...]
    licence: str  # as its page has to name it
    python: str = ""  # its environment: envs/<python>, from trainer/requirements-<python>.txt
    python_gb: float = 0  # to load


MODELS = {  # by the id in trainer/data/models.json
    "pictures": Model("FLUX.2-klein-4B", "black-forest-labs/FLUX.2-klein-4B", "e7b7dc27f91deacad38e78976d1f2b499d76a294",
                      ("transformer/*", "text_encoder/*", "tokenizer/*", "vae/*", "scheduler/*", "model_index.json"), "apache-2.0", "pictures", 3.0),
}


class Refused(Exception):
    """In one sentence, why not."""


def about(id: str) -> dict:
    return next(m for m in load("models")["models"] if m["id"] == id)


def folder(id: str) -> Path:
    return big("models") / MODELS[id].folder


def python(name: str) -> Path:
    return big(f"envs/{name}") / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def there(id: str) -> bool:
    """Everything has arrived: the list of checksums is written last."""
    return (folder(id) / LIST).is_file() and (not MODELS[id].python or _packages_there(MODELS[id].python))


# --- the page of the model ---
def _ask(address: str) -> dict:
    with urllib.request.urlopen(address, timeout=30) as r:
        return json.load(r)


def licence_now(m: Model) -> str:
    """What the page of the model says today, not what it said when this list was written."""
    return str(_ask(f"{PAGE}api/models/{m.repo}").get("cardData", {}).get("license", "none"))


def files(m: Model) -> dict[str, dict]:
    """Size and checksum of each file. Large files have a sha256, small ones the number that git gives them."""
    return {s["rfilename"]: {"size": s["size"], "sum": s["lfs"]["sha256"] if s.get("lfs") else s["blobId"]}
            for s in _ask(f"{PAGE}api/models/{m.repo}/revision/{m.version}?blobs=true")["siblings"] if any(fnmatch(s["rfilename"], f) for f in m.files)}


def right(path: Path, want: dict) -> bool:
    if not path.is_file() or path.stat().st_size != want["size"]:
        return False
    with open(path, "rb") as f:
        if len(want["sum"]) == 64:
            return hashlib.file_digest(f, "sha256").hexdigest() == want["sum"]
        return hashlib.sha1(b"blob %d\0" % want["size"] + f.read()).hexdigest() == want["sum"]


def _fetch(m: Model, name: str, want: dict, to: Path) -> str:
    path = to / name
    if right(path, want):
        return "is there"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    for last in (False, False, False, False, True):  # a line that breaks off is normal with files of this size
        have = part.stat().st_size if part.is_file() else 0
        try:
            if have < want["size"]:
                ask = urllib.request.Request(f"{PAGE}{m.repo}/resolve/{m.version}/{name}", headers={"Range": f"bytes={have}-"} if have else {})
                with urllib.request.urlopen(ask, timeout=60) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
            if right(part, want):
                os.replace(part, path)
                return "loaded"
            if part.stat().st_size >= want["size"]:
                part.unlink()  # complete and wrong
        except STOPPED:
            if last:
                raise
    raise Refused(f"{name} did not arrive as its page describes it. Try again later.")


# --- a Python of its own ---
def _packages_there(name: str) -> bool:
    mark, wanted = big(f"envs/{name}") / "packages.txt", REPO / f"trainer/requirements-{name}.txt"
    return python(name).is_file() and same_text(mark, wanted)


def environment(name: str, say: str) -> None:
    """Tools that do not go together each get a Python of their own."""
    if _packages_there(name):
        return
    print(say, flush=True)
    wanted = REPO / f"trainer/requirements-{name}.txt"
    if not python(name).is_file():
        venv.create(big(f"envs/{name}"), with_pip=True)
    subprocess.run([python(name), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", wanted], check=True)
    (big(f"envs/{name}") / "packages.txt").write_bytes(wanted.read_bytes())


# --- the three commands ---
def get(id: str) -> None:
    m, card = MODELS[id], about(id)
    now = licence_now(m)
    print(f"{card['name']}: {card['use']}\n  licence   {now}, read just now on {PAGE}{m.repo}")
    if now != m.licence:
        raise Refused(f"The page names another licence than before ({m.licence}). Nothing was loaded: look at it first.")
    want, to = files(m), folder(id)
    size, missing = sum(w["size"] for w in want.values()), sum(w["size"] for n, w in want.items() if not (to / n).is_file())
    print(f"  size      {size / 1e9:.1f} GB, still to load {missing / 1e9:.1f} GB" + (f", and about {m.python_gb:.0f} GB of free Python packages" if m.python and not _packages_there(m.python) else ""))
    to.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(to).free < missing + SPARE:
        raise Refused(f"The disk is too full: {(missing + SPARE) / 1e9:.0f} GB have to be free.")
    print(f"  folder    {to}", flush=True)
    with ThreadPoolExecutor(4) as several:
        for name, how in zip(want, several.map(lambda n: _fetch(m, n, want[n], to), want)):
            print(f"  {name:55} {how}", flush=True)
    write(to / LIST, {"model": m.repo, "version": m.version, "licence": now, "files": want})
    if m.python:
        environment(m.python, "The free Python packages for it are loaded ...")
    print("Ready.")


def check(id: str) -> list[str]:
    """The files that are missing or not as they came."""
    return [n for n, w in json.loads((folder(id) / LIST).read_text("utf-8"))["files"].items() if not right(folder(id) / n, w)]


def show() -> None:
    for id, m in MODELS.items():
        card, size = about(id), "not loaded"
        if (folder(id) / LIST).is_file():
            size = f"{sum(w['size'] for w in json.loads((folder(id) / LIST).read_text('utf-8'))['files'].values()) / 1e9:.1f} GB" + ("" if there(id) else ", its Python is missing")
        print(f"{id}\n  name      {card['name']}\n  use       {card['use']}\n  size      {size}\n  licence   {card['licence']}, {PAGE}{m.repo}\n  folder    {folder(id)}")


def main(words: list[str]) -> int:
    match words:
        case ["list"]:
            show()
        case ["get", id] if id in MODELS:
            get(id)
        case ["check", *ids] if set(ids) <= set(MODELS):
            wrong = 0
            for id in ids or [i for i in MODELS if (folder(i) / LIST).is_file()]:
                if not (folder(id) / LIST).is_file():
                    raise Refused(f"“{id}” is not loaded.")
                bad = check(id)
                wrong += len(bad)
                print(f"{id}: {'every file is right' if not bad else 'wrong or missing: ' + ', '.join(bad)}")
            return bool(wrong)
        case _:
            print(f"{__doc__}\nModels: {', '.join(MODELS)}")
            return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (Refused, *STOPPED) as e:
        sys.exit(f"{e}")
