"""The classroom box as a folder for a USB stick or a school's own network drive: everything that a Windows PC needs, so that nothing is loaded from the internet there.

    python -m school.boxed.pack D:\\UAvatar-box       makes the folder (244 MB, one to three minutes)
    python -m school.boxed.pack --check <folder>     looks whether every file is the one that was packed

On the school PC: open the folder, right click on install.ps1, "Run with PowerShell" (or see its first lines). In the folder is no name of a person, no lesson and no key: who the box
belongs to, it learns with the code from the office.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from school import prepare
from school.settings import REPO, postgres

LIST = "files.json"
OUT = ("__pycache__", "tests", "*.pyc", "*.md", "setup.*", "*.draft", ".pytest_cache")
# Only for making and testing: a box never runs it. pixeltable_pgserver is the PostgreSQL of a practice PC; the box has the official one beside it.
NOT_PACKAGES = ("pip", "pip-*", "pixeltable*", "_pytest", "pytest*", "pygments", "Pygments*", "iniconfig*", "pluggy*")
NOT_PAGES = ("local-media", "sofia")  # pictures of the website that lie only on our PC, and its live face: no page of the school asks for them
# What the service reads from module 1: the form of a lesson, its rules, its sums, the list of languages, and the words of a spoken sentence. Nothing of an avatar
TRAINER = ("__init__.py", "lists.py", "settings.py", "names.py", "files.py", "languages.py", "contract", "live", "data", "checks/__init__.py", "checks/voice.py", "checks/tongues.py")

BESIDE = ("frontend/src/teacher/board/signs.ts", "docs/school/security/data.json", "docs/school/papers/guides/*.md", "frontend/src/school/**/texts/*.json")  # single files that the service reads


def program(to: Path) -> None:
    """The service itself, as it stands on a school PC: there is nothing else of the repository beside it."""
    skip = shutil.ignore_patterns(*OUT)
    shutil.copytree(REPO / "school", to / "school", ignore=skip)
    for part in TRAINER:
        where = to / "trainer" / part
        where.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(REPO / "trainer" / part, where, ignore=skip) if (REPO / "trainer" / part).is_dir() else shutil.copy2(REPO / "trainer" / part, where)
    for some in BESIDE:
        for file in REPO.glob(some):
            where = to / file.relative_to(REPO)
            where.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, where)


def pack(to: Path, pages: Path) -> dict:
    if to.exists() and any(to.iterdir()):
        raise SystemExit(f"{to} is not empty. Choose another folder, or empty it first.")
    if not (pages / "school.html").is_file():
        raise SystemExit(f"The built pages are not in {pages}. First: npm run build:school in frontend/")
    if not prepare.ready():
        raise SystemExit("First: python -m school.prepare")
    base = Path(sys.base_prefix)
    program(to / "program")
    shutil.copytree(pages, to / "program/frontend/dist-school", ignore=lambda folder, names: [n for n in names if n in NOT_PAGES])
    shutil.copytree(base, to / "python", ignore=lambda folder, names: [n for n in names if (n in ("site-packages", "test", "idlelib", "tcl", "include", "libs", "share", "Scripts", "ensurepip", "tkinter", "__pycache__"))])
    shutil.copytree(prepare.folder() / "Lib/site-packages", to / "packages", ignore=shutil.ignore_patterns(*NOT_PACKAGES, "__pycache__"))
    for part in ("bin", "lib", "share"):
        if (postgres().parent / part).is_dir():
            shutil.copytree(postgres().parent / part, to / "postgres" / part)
    for licence in postgres().parent.glob("*licen*.txt"):
        shutil.copy2(licence, to / "postgres" / licence.name)
    shutil.copy2(Path(__file__).with_name("install.ps1"), to / "install.ps1")
    files = {f.relative_to(to).as_posix(): _sum(f) for f in sorted(to.rglob("*")) if f.is_file()}
    (to / LIST).write_text(json.dumps(files, indent=0), "utf-8")
    return {"files": len(files), "megabytes": round(sum(f.stat().st_size for f in to.rglob("*") if f.is_file()) / 1e6)}


def _sum(file: Path) -> str:
    with open(file, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(folder: Path) -> list[str]:
    """What is missing or is not the file that was packed: a stick that was pulled out too early, or a file that somebody changed."""
    files = json.loads((folder / LIST).read_text("utf-8"))
    return [name for name, mark in files.items() if not (folder / name).is_file() or _sum(folder / name) != mark]


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m school.boxed.pack", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path)
    p.add_argument("--check", action="store_true")
    p.add_argument("--pages", type=Path, default=REPO / "frontend/dist-school")
    o = p.parse_args()
    if o.check:
        wrong = check(o.folder)
        print(f"{len(wrong)} files are missing or are not the ones that were packed: {', '.join(wrong[:5])}" if wrong else "Every file is as it was packed.")
        return 1 if wrong else 0
    made = pack(o.folder.resolve(), o.pages.resolve())
    print(f"{made['files']} files, {made['megabytes']} MB: {o.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
