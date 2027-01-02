"""Which way the live face is drawn, and what PyTorch compiled for it, kept for the next start.

    all        the makers' faster way with its multiplications in 8 bit: 28.9 to 29.3 pictures a second on an RTX PRO 6000 (docs/avatar-trainer/STATUS.md, prompt 14)
    no-fp8     the same without the 8 bit: 26.3
    ""         the way before it: about 21. Live needs 25, so with this one he falls behind in a long answer

A lesson asks for "all". When a part of it is missing, or it breaks while it loads, the next way down is taken, and every lesson hears which one it has and why.
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

WAYS = ("all", "no-fp8", "")
SAYS = {"all": "fastest way, 8 bit", "no-fp8": "fast way, without 8 bit", "": "slow way"}
KEPT = 1  # another number when something here changes what is compiled


def missing(way: str, model: Path) -> str:
    """Why this way cannot be taken, before anything is loaded. "": nothing is missing as far as can be seen."""
    if way == "all" and importlib.util.find_spec("vllm") is None:
        return "the 8 bit part (vLLM) is not installed here"
    if way == "all" and not (model / "code/flash_head/fp8_gemm.py").is_file():
        return "the makers' code here has no 8 bit part"
    return ""


def first(asked: str, model: Path, why: str = "") -> tuple[str, str]:
    """The fastest way from the asked one down that can be tried, and why it is not the asked one."""
    for way in WAYS[WAYS.index(asked):]:
        if not (said := missing(way, model)):
            return way, why
        why = why or f"{SAYS[way]}: {said}"
    raise AssertionError("the last way needs nothing")


def below(way: str) -> str | None:
    return WAYS[WAYS.index(way) + 1] if way else None


def belongs_to(model: Path, way: str) -> dict:
    """Another torch, card, code or way: another name, so a pack is never taken for something else."""
    def of(package: str) -> str:
        try:
            return version(package)
        except PackageNotFoundError:
            return ""
    try:
        card = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        card = ""
    code = hashlib.sha256()
    for file in sorted((model / "code/flash_head").rglob("*.py")):
        code.update(file.relative_to(model).as_posix().encode() + b"\0" + file.read_bytes())
    return {"torch": of("torch"), "vllm": of("vllm"), "card": card, "code": code.hexdigest(), "way": way, "kept": KEPT}


class Pack:
    """The folder in which PyTorch keeps what it compiled (TORCHINDUCTOR_CACHE_DIR), as one file in `folder`. Missing, broken or made for something else: it is compiled as
    without a pack, and a new one is written, first under a name of its own, so that nobody reads half a one. As in benchmark/flashhead/pod/fh_stream_server.py, where it runs."""

    def __init__(self, folder: Path, what: dict, here: Path | None = None) -> None:
        self.here = here or Path(tempfile.gettempdir()) / "compiled"
        self.known = all(what.get(k) for k in ("torch", "card", "code"))
        self.file = folder / f"{hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:16]}.tar"
        self.found = 0  # files that came out of it
        self.said = ""

    def _files(self) -> int:
        return sum(f.is_file() for f in self.here.rglob("*"))

    def _empty(self) -> None:
        shutil.rmtree(self.here, ignore_errors=True)
        self.here.mkdir(parents=True, exist_ok=True)

    def unpack(self) -> bool:
        """Before torch is loaded. True: there is something, so the start is short."""
        self._empty()
        os.environ.update(TORCHINDUCTOR_CACHE_DIR=str(self.here), TORCHINDUCTOR_FX_GRAPH_CACHE="1")
        if not self.known:
            self.said = "torch, card or code is not known, so no pack is used"
        elif self.file.is_file():
            try:
                with tarfile.open(self.file) as tar:
                    tar.extractall(self.here, filter="data")
                self.found = self._files()
            except (OSError, EOFError, tarfile.TarError) as e:
                self.said = f"the pack is broken ({type(e).__name__}), a new one is made"
                self._empty()
        return self.found > 0

    def keep(self) -> bool:
        """After the first steps. A pack that already held nearly all of it stays."""
        now = self._files()
        if not self.known or not now or now <= self.found * 1.1:
            return False
        part = self.file.with_name(f"{self.file.stem}-{os.getpid()}-{time.time_ns()}.part")
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            for old in self.file.parent.glob("*.part"):  # of a machine that ended while it wrote
                if time.time() - old.stat().st_mtime > 3600:
                    old.unlink(missing_ok=True)
            with tarfile.open(part, "w") as tar:
                tar.add(self.here, arcname=".")
            os.replace(part, self.file)
        except OSError as e:  # the lesson matters more: the next start compiles again
            self.said = f"the pack could not be written ({type(e).__name__})"
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)
            return False
        return True
