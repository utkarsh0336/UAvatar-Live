#!/usr/bin/env python3
"""Independent cleanup check for the staging live-video pod (runs on the VPS host from a systemd timer, outside the
app container; stdlib only). It never relies on a browser, CLI or chat timer, and it touches ONLY pods recorded in
the app's ledger (created by the staging LivePodManager, names uav-live-stg-*).

A pod is terminated when any of these holds:
  * the ledger says it ended (or was asked to end) but the provider still has it
  * it is older than its lifetime cap + margin
  * the app's persisted idle deadline passed more than GRACE_S ago (the app missed it)
  * the app no longer tracks it and it is older than the boot timeout + idle window
  * --all-idle was given and the app shows it idle (owner's "end it now"; a busy pod is never touched)

usage: live_gpu_watchdog.py ENV_FILE LIVE_GPU_DIR [--all-idle] [--dry-run]
Exit 0 = nothing to do or all confirmed gone; 1 = a termination could not be confirmed (alert written).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.runpod.io/v2"
PREFIX = "uav-live-stg-"
GRACE_S = 120


def env(path: str) -> dict:
    out = {}
    for line in Path(path).read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, _, v = line.partition("=")
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def req(key: str, method: str, path: str):
    r = urllib.request.Request(API + path, method=method, headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def pods(key: str) -> list[dict]:
    r = req(key, "GET", "/pods")
    if isinstance(r, list):
        return r
    if isinstance(r, dict):
        return next((v for v in r.values() if isinstance(v, list)), [])
    return []


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    e, d = env(argv[0]), Path(argv[1])
    all_idle, dry = "--all-idle" in argv, "--dry-run" in argv
    key = e.get("RUNPOD_API_KEY", "")
    if not key:
        print("watchdog: no RUNPOD_API_KEY in env file; nothing can have been created")
        return 0
    life = float(e.get("LIVE_GPU_MAX_POD_MINUTES", "60")) + float(e.get("LIVE_GPU_CLEANUP_MARGIN_MIN", "5"))
    boot = float(e.get("LIVE_GPU_BOOT_TIMEOUT_S", "600"))
    ledger = json.loads((d / "ledger.json").read_text()) if (d / "ledger.json").is_file() else []
    state = json.loads((d / "state.json").read_text()) if (d / "state.json").is_file() else {}
    mine = {p["id"]: p for p in ledger}
    cur = (state.get("pod") or {})
    now, bad = time.time(), 0
    for p in pods(key):
        pid, name = p.get("id"), str(p.get("name") or "")
        if pid not in mine or not name.startswith(PREFIX):
            continue  # not created by the staging manager: never touched
        rec, why = mine[pid], ""
        age = now - float(rec.get("start") or now)
        if rec.get("end") or rec.get("term_requested"):
            why = "ledger says ended but provider still has it"
        elif age > life * 60:
            why = f"older than lifetime {life:g} min"
        elif cur.get("pod_id") == pid and cur.get("deadline") and now > float(cur["deadline"]) + GRACE_S:
            why = "idle deadline missed by the app"
        elif cur.get("pod_id") != pid and state.get("terminating") != pid and age > boot + 60 + GRACE_S:
            why = "not tracked by the app"
        elif all_idle and cur.get("pod_id") == pid and cur.get("deadline"):
            why = "owner asked to end idle pods now"
        if not why:
            continue
        print(f"watchdog: terminating {pid} {name}: {why}")
        if dry:
            continue
        ok = False
        for _ in range(5):
            try:
                req(key, "DELETE", f"/pods/{pid}")
                if req(key, "GET", f"/pods/{pid}") is None:
                    ok = True
                    break
            except (urllib.error.URLError, OSError) as ex:
                print(f"watchdog: delete {pid} failed: {ex}")
            time.sleep(5)
        msg = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} watchdog {pid}: {why}: " \
              f"{'confirmed gone' if ok else 'NOT CONFIRMED - still billing'}"
        print(msg)
        with open(d / "watchdog.log", "a") as fh:
            fh.write(msg + "\n")
        if not ok:
            bad += 1
            with open(d / "alerts.log", "a") as fh:
                fh.write(msg + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
