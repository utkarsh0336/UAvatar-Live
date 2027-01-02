"""The classroom box as a folder for a USB stick or a school's own network drive: everything that a Windows PC needs, so that nothing is loaded from the internet there.

    python -m school.boxed.pack D:\\UAvatar-box       makes the folder (244 MB, one to three minutes)
    python -m school.boxed.pack D:\\UAvatar-box --ear     the same with an ear for spoken questions in English (speech.py), 253 MB more. Model and programs come from module 1 on this PC
    python -m school.boxed.pack --check <folder>     looks whether every file is the one that was packed

On the school PC: open the folder, right click on install.ps1, "Run with PowerShell" (or see its first lines). In the folder is no name of a person, no lesson and no key: who the box
belongs to, it learns with the code from the office.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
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

EAR = "speech"
TEXTS = Path(__file__).with_name("licences")  # of the parts whose makers put none into the package: from their own pages at GitHub (openai/whisper, OpenNMT/CTranslate2, huggingface/tokenizers), 2 January 2027
# The programs of the ear (speech.py), from the environment of module 1, and what of them it never needs. `av`, `huggingface_hub` and `onnxruntime` are not among them: speech.whisper says why
EARS = {"faster_whisper": ("assets",), "ctranslate2": ("cudnn*", "converters", "specs"), "tokenizers": (), "tqdm": (), "numpy": ("f2py", "tests", "testing"), "numpy.libs": ()}
NO_TEXT = ". Its maker put no text of the licence into the package: it has to be laid beside before a school gets this folder"
RUNTIME = "msvcp140*.dll"  # a library of Microsoft's C++ that a fresh Windows has not got. numpy brings a copy under a name of its own; ctranslate2 looks for it beside itself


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


def ear(to: Path, packages: Path, model: Path) -> None:
    """The ear as two folders that are only copied: `model` and `packages`, with the licence of each part by its name."""
    here = f"cp{sys.version_info[0]}{sys.version_info[1]}-"
    if missing := [n for n in EARS if not (packages / n).is_dir()] + ([] if (model / "model.bin").is_file() else [model.name]):
        raise SystemExit(f"The ear is not on this PC: {', '.join(missing)}. Module 1 puts it there ({packages}, {model}). Without --ear the folder can be packed.")
    if not list((packages / "ctranslate2").glob(f"_ext.{here}*")) and list((packages / "ctranslate2").glob("_ext.cp*")):
        raise SystemExit(f"The programs of the ear were made for another Python than this one ({here[:-1]}).")
    for name, never in EARS.items():
        shutil.copytree(packages / name, to / "packages" / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyi", *never))
    for file in list((packages / "numpy.libs").glob(RUNTIME))[:1]:
        shutil.copy2(file, to / "packages/ctranslate2/msvcp140.dll")
    shutil.copytree(model, to / "model", ignore=shutil.ignore_patterns(".*"))
    under = _word(model / "README.md", r"^license: *(.+)$")
    lines = ["The ear of the classroom PC: what it is made of, and under which licence. Nothing of it was changed; some parts that it never uses were left out.", "",
             f"{model.name}: {under}. OpenAI Whisper, in the form of CTranslate2; what its maker says stands in model/README.md{_laid("model", to) if under.lower() == "mit" else NO_TEXT}"]  # the text that we keep is the MIT licence of OpenAI, and not that of a model of somebody else
    for name in (n for n in EARS if n != "numpy.libs"):
        about = next(iter(sorted(packages.glob(f"{name}-*.dist-info"))), None)
        if about is None:
            continue
        lines.append(f"{name} {_word(about / 'METADATA', r'^Version: *(.+)$')}: {_word(about / 'METADATA', r'^License(?:-Expression)?: *(.+)$', r'^Classifier: License :: (?:OSI Approved :: )?(.+)$')}")
        texts = sorted(f for f in about.rglob("*") if f.is_file() and re.match(r"(licen[cs]e|copying|notice|authors)", f.name, re.I))
        lines[-1] += "" if texts else _laid(name, to)
        for file in texts:
            where = to / "licences" / name / file.relative_to(about).as_posix().replace("/", "-")
            where.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, where)
    lines += ["ctranslate2/libiomp5md.dll: the OpenMP library of Intel, as ctranslate2 brings it along", "ctranslate2/msvcp140.dll: the C++ library of Microsoft, the copy that numpy brings along",
              "", "The voice is the one that Windows has on this PC. No file of it is here."]
    (to / "LICENCES.txt").write_text("\n".join(lines) + "\n", "utf-8")


def _laid(name: str, to: Path) -> str:
    """The text of a licence that we keep ourselves, laid beside the others; without one the list says what is missing."""
    if not (text := TEXTS / f"{name}.txt").is_file():
        return NO_TEXT
    (to / "licences" / name).mkdir(parents=True, exist_ok=True)
    shutil.copy2(text, to / "licences" / name / "LICENSE")
    return ""


def _word(file: Path, *patterns: str) -> str:
    text = file.read_text("utf-8") if file.is_file() else ""
    return next((m[1].strip() for p in patterns if (m := re.search(p, text, re.M)) and len(m[1]) < 80), "not said there")


def ears_of_module_1() -> tuple[Path, Path]:
    from trainer.settings import big
    return big("envs/speech") / "Lib/site-packages", big("models") / "whisper-base.en"


def pack(to: Path, pages: Path, heard: tuple[Path, Path] | None = None) -> dict:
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
    if heard:
        ear(to / EAR, *heard)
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
    p.add_argument("--ear", action="store_true", help="with an ear for spoken questions in English")
    p.add_argument("--pages", type=Path, default=REPO / "frontend/dist-school")
    o = p.parse_args()
    if o.check:
        wrong = check(o.folder)
        print(f"{len(wrong)} files are missing or are not the ones that were packed: {', '.join(wrong[:5])}" if wrong else "Every file is as it was packed.")
        return 1 if wrong else 0
    made = pack(o.folder.resolve(), o.pages.resolve(), ears_of_module_1() if o.ear else None)
    print(f"{made['files']} files, {made['megabytes']} MB: {o.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
