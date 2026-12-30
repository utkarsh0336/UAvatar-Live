#!/usr/bin/env python3
"""The watchdog for LIVE_GPU=modal, beside live_gpu_watchdog.py (which is only for RunPod). It runs on the host from a timer, outside the app container, also after
`docker compose down`. It ends only apps with the name of this server (LIVE_GPU_MODAL_APP), and it never starts anything. It needs a Python with the package modal:
LIVE_GPU_MODAL_PYTHON in its own environment, not in the env file of the container.

What runs is ended when the ledger knows of no open container, the container is older than its longest life, its idle deadline passed more than 2 minutes ago, or the
server was silent for more than 2 minutes (compose down, a crash). --all-idle: also when it only waits for the next caller.

The log goes to the folder LOGS_DIRECTORY (the systemd service sets it), else only to the output: never into LIVE_GPU_DIR, which the container may write.

usage: live_modal_watchdog.py ENV_FILE LIVE_GPU_DIR [--all-idle] [--dry-run]
Exit 0 = nothing to do, or ended and proven by Modal's list; 1 = not proven (alert); 2 = no token.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from uav_backend.gpu_manager import GpuError  # noqa: E402
from uav_backend.modal_gpu import ModalCloud, ModalConfig, hide  # noqa: E402

GRACE_S = 120


def env(path: str) -> dict[str, str]:
    """As Docker Compose reads it: what stands behind a blank and # is a remark, but not in quotes."""
    lines = (line.partition("=") for line in Path(path).read_text().splitlines() if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): m[2] if (m := re.match(r"""\s*(["'])(.*?)\1""", v)) else re.sub(r"(^|\s)#.*", "", v).strip().strip("\"'") for k, _, v in lines}


def _read(file: Path, empty):
    try:
        return json.loads(file.read_text())
    except (OSError, ValueError):
        return empty


def why_end(folder: Path, cfg: ModalConfig, now: float, all_idle: bool = False) -> str:
    """The reason to end what runs, or ""."""
    line = next((p for p in reversed(_read(folder / "ledger.json", [])) if p.get("end") is None), None)
    if line is None:
        return "the ledger knows of nothing that should run"
    if now - line["start"] > min(cfg.most_seconds(), line.get("most_s") or cfg.most_seconds()):  # the ledger knows it also when the settings cannot be read
        return "older than its longest life"
    if now - float(_read(folder / "alive", 0) or 0) > GRACE_S:
        return "the server is silent"
    if line.get("deadline") and now > line["deadline"] + GRACE_S:
        return "the server missed the idle deadline"
    return "the owner ends what is idle" if all_idle and line.get("deadline") else ""


def main(argv: list[str], make=ModalCloud, clock=time.time, sleep=time.sleep) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    settings, folder = env(argv[0]), Path(argv[1])
    cfg, wrong = ModalConfig.to_end(lambda k, d: settings.get(k, d))
    cfg.key_dir = str(folder)
    try:
        cloud = make(cfg, env={**os.environ, **settings, "LIVE_GPU_MODAL_PYTHON": os.environ.get("LIVE_GPU_MODAL_PYTHON", "")})
    except GpuError as e:
        print(f"watchdog: {hide(str(e), settings)}; nothing was asked")
        return 2

    def note(text: str, alert: bool = False) -> None:
        text = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(clock()))} modal watchdog: {hide(text, settings)}"
        print(text)
        logs = os.environ.get("LOGS_DIRECTORY", "")
        for name in (["watchdog.log"] + ["alerts.log"] * alert) if logs else []:
            with open(Path(logs) / name, "a") as f:
                f.write(text + "\n")

    if wrong:
        note(wrong, alert=True)
    try:
        there = cloud.running()
    except GpuError as e:
        note(f"Modal's list could not be read: {e}", alert=True)
        return 1
    why = why_end(folder, cfg, clock(), "--all-idle" in argv) if there else ""
    if not why or "--dry-run" in argv:
        if why:
            print(f"watchdog: would end {', '.join(there)}: {why}")
        return 0
    for _ in range(5):
        try:
            cloud.stop()
            if not cloud.running():
                note(f"ended {', '.join(there)}: {why}; Modal's list shows nothing of this server")
                return 0
        except GpuError as e:
            print(f"watchdog: {hide(str(e), settings)}")
        sleep(5)
    note(f"{', '.join(there)}: {why}: NOT PROVEN ENDED, it may still cost money", alert=True)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
