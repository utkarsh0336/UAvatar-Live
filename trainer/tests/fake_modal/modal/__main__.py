"""python -m modal app list|stop, container list|stop, billing rates|summary, volume list|ls|rm: what trainer/gpu/cloud.py asks. Every word is written down in words.txt."""
from __future__ import annotations

import json
import os
import signal
import sys
import time

import modal


def apps() -> list[dict]:
    out, working = [], {c["app"] for c in map(modal.seen, modal.calls()) if c["state"] in ("waiting", "running")}
    for f in sorted((modal.HOME / "apps").glob("*.json")):
        said = modal._read(f)
        if said["state"] != "stopped" and said["app_id"] not in working and not modal.alive(said.get("driver", 0)) and not said.get("other"):
            said = modal._change(f, state="stopped")
        out.append({"app_id": said["app_id"], "description": said["description"], "state": said["state"]})
    return out


def stop(call: dict) -> None:
    modal._change(modal.HOME / f"calls/{call['id']}.json", state="stopped", ended=time.time())
    end = time.monotonic() + 3
    while call.get("cls") and modal.alive(call["pid"]) and time.monotonic() < end:  # it ends what it started, as the real one does with everything in a container
        time.sleep(0.05)
    if call["state"] == "running":
        try:
            os.kill(call["pid"], getattr(signal, "SIGKILL", signal.SIGTERM))
        except OSError:
            pass


def cost() -> float:
    a_second = (float(modal.RATES["gpu_hour_cost_rtx6000"]) + 4 * float(modal.RATES["cpu_hour_cost"]) + 48 * float(modal.RATES["mem_gib_hour_cost"])) / 3600
    return sum((c.get("ended", time.time()) - c["began"]) * a_second for c in modal.calls() if c.get("began"))


def main(words: list[str]):
    modal.HOME.mkdir(exist_ok=True)
    with open(modal.HOME / "words.txt", "a", encoding="utf-8") as f:
        f.write(" ".join(words) + "\n")
    try:
        modal._answer()
    except ConnectionError as e:
        print(e)
        return 1
    words = [w for w in words if w not in ("--json", "--yes", "-r")]
    what, rest = tuple(words[:2]), words[2:]
    working = [c for c in map(modal.seen, modal.calls()) if c["state"] in ("waiting", "running")]
    if what == ("app", "list"):
        print(json.dumps(apps()))
    elif what == ("container", "list"):
        print(json.dumps([{"container_id": f"ta-{c['id']}", "app_id": c["app"]} for c in working if c["state"] == "running"]))
    elif what == ("app", "stop"):
        for c in working:
            if c["app"] == rest[0]:
                stop(c)
        modal._change(modal.HOME / f"apps/{rest[0]}.json", state="stopped")
    elif what == ("container", "stop"):
        for c in working:
            if rest[0] == f"ta-{c['id']}":
                stop(c)
    elif what == ("billing", "rates"):
        print(json.dumps(modal.RATES | modal.faults().get("rates", {})))
    elif what == ("billing", "summary"):
        print(json.dumps({"metered_cost": str(modal.faults().get("bill", 0) + cost()), "metered_cost_breakdown": {"volumes": "0"}, "adjustments": {}}))
    elif what == ("volume", "list"):
        print(json.dumps([{"name": d.name} for d in sorted((modal.HOME / "volumes").glob("*"))]))
    elif what == ("volume", "ls"):
        try:
            entries = modal.Volume.from_name(rest[0]).listdir(rest[1] if len(rest) > 1 else "/")
        except FileNotFoundError:
            print("No such file or directory")
            return 1
        print(json.dumps([{"filename": e.path, "type": "file" if e.type == 1 else "dir", "created_modified": "", "size": e.size} for e in entries]))
    elif what == ("volume", "rm"):
        modal.Volume.from_name(rest[0]).remove_file(rest[1], recursive=True)
    else:
        print("unknown:", *words)
        return 2
    return 0


sys.exit(main(sys.argv[1:]))
