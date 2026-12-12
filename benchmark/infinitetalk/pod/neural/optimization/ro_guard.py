"""Process-level read-only guard for the shared Nancy volume (RunPod network mounts have no read-only flag).

install(roots) registers a sys.addaudithook that raises PermissionError for any write/append/create open, delete,
rename, chmod, mkdir, truncate or symlink/link creation whose resolved path is under one of `roots`. Reads (and reads
through the container-disk symlink farm) are untouched. Covers every Python-level file write in the benchmark
processes (torch.save, safetensors, HF cache, open()); native code writing directly via libc is covered by the
before/after volume audit. Env: AVTAR_RO_ROOTS (comma list, default /nancy_vol).
"""
from __future__ import annotations

import os
import sys

_ROOTS: tuple[str, ...] = ()
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_PATH_EVENTS = {"os.remove": 1, "os.rmdir": 1, "os.rename": 2, "os.chmod": 1, "os.mkdir": 1, "os.truncate": 1,
                "os.symlink": 2, "os.link": 2, "os.utime": 1, "os.chown": 1, "shutil.rmtree": 1, "os.replace": 2}
BLOCKED: list[str] = []


def _under(p) -> bool:
    if isinstance(p, int) or p is None:
        return False
    try:
        r = os.path.realpath(os.fsdecode(p))
    except (TypeError, ValueError):
        return False
    return any(r == root or r.startswith(root + os.sep) for root in _ROOTS)


def _hook(event, args):
    if event == "open":
        path, mode, flags = (list(args) + [None, None, 0])[:3]
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (flags or 0) & _WRITE_FLAGS
        if writing and _under(path):
            BLOCKED.append(f"open {path} {mode}")
            raise PermissionError(f"Avtar ro_guard: write to shared read-only volume refused: {path}")
    elif event in _PATH_EVENTS:
        n = _PATH_EVENTS[event]
        for p in args[:n]:
            if _under(p):
                BLOCKED.append(f"{event} {p}")
                raise PermissionError(f"Avtar ro_guard: {event} on shared read-only volume refused: {p}")


def install(roots=None) -> tuple[str, ...]:
    global _ROOTS
    roots = roots or [r for r in os.environ.get("AVTAR_RO_ROOTS", "/nancy_vol").split(",") if r]
    new = tuple(os.path.realpath(r) for r in roots)
    first = not _ROOTS
    _ROOTS = tuple(sorted(set(_ROOTS) | set(new)))
    if first:
        sys.addaudithook(_hook)  # cannot be removed; process-wide
    return _ROOTS
