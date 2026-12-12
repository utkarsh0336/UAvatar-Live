"""Run an upstream script with the SDPA shim active.

    torchrun --nproc_per_node=1 -m neural.optimization.sdpa_launch <script.py> [script args...]
    python -m neural.optimization.sdpa_launch <script.py> [script args...]

Also installs ro_guard (AVTAR_RO_ROOTS, default /nancy_vol). Env: AVTAR_SHIM_PREFIXES (comma list, default "wan.,liveavatar.,src."), AVTAR_SHIM_REPORT (path to write patched list).
"""
from __future__ import annotations

import atexit
import json
import os
import runpy
import sys
from pathlib import Path

from neural.optimization import ro_guard, sdpa_shim


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    script = Path(sys.argv[1]).resolve()
    prefixes = tuple(p for p in os.environ.get("AVTAR_SHIM_PREFIXES", "wan.,liveavatar.,src.").split(",") if p)
    import inspect
    if not hasattr(inspect, "ArgSpec"):  # removed in Python 3.12; InfiniteTalk wan/multitalk.py imports it (unused)
        inspect.ArgSpec = inspect.FullArgSpec
    ro_roots = ro_guard.install()  # before any upstream import: no Python-level write can reach the shared volume
    active = sdpa_shim.install(prefixes)
    if os.environ.get("AVTAR_XFORMERS_CUTLASS", "1") == "1":
        sdpa_shim.patch_xformers_cutlass()
    if active and int(os.environ.get("WORLD_SIZE", "1")) > 1:
        sdpa_shim.patch_xfuser_torch_attn()   # InfiniteTalk USP without flash-attn
    report = os.environ.get("AVTAR_SHIM_REPORT")
    if report:
        atexit.register(lambda: Path(report).write_text(json.dumps(
            {"shim_active": active, "patched": sdpa_shim.PATCHED, "ro_roots": list(ro_roots),
             "ro_blocked": ro_guard.BLOCKED}, indent=1)))
    sys.argv = [str(script), *sys.argv[2:]]
    # upstream scripts expect cwd = repo root (relative config paths); keep cwd, expose both on sys.path
    sys.path[:0] = [str(script.parent), os.getcwd()]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
