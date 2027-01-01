"""One container: it waits for a card, mounts its own copy of the Volume, calls the function, and ends at its time limit whatever the function does."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import modal

ID = sys.argv[-1]
FILE = modal.HOME / f"calls/{ID}.json"


def main() -> None:
    call = modal._read(FILE)
    while modal.faults().get("full"):
        if modal._read(FILE)["state"] == "stopped":
            return
        time.sleep(0.05)
    time.sleep(modal.faults().get("start", 0))
    if modal._read(FILE)["state"] == "stopped":
        return
    modal._change(FILE, state="running", pid=os.getpid(), began=time.time())
    threading.Timer(call["options"]["timeout"], lambda: (modal._change(FILE, state="failed", problem="FunctionTimeoutError", ended=time.time()), os._exit(1))).start()
    room = Path(tempfile.mkdtemp(prefix="container-", dir=modal.HOME))
    os.environ.update({k: str(v) for k, v in call["options"]["env"].items()}, UAVATAR_WORK=str(room / "work"), FAKE_MODAL_CALL=ID, UAVATAR_TRAINER_DATA=os.environ["FAKE_MODAL_DATA"], UAVATAR_TRAINER_BIG=str(room / "big"),
                      TMPDIR=str(room), TEMP=str(room), TMP=str(room))
    for name in [n for n in os.environ if n.startswith("MODAL_TOKEN")]:
        del os.environ[name]
    spec = importlib.util.spec_from_file_location("modal_app", call["file"])
    app = importlib.util.module_from_spec(spec)
    sys.modules["modal_app"] = app
    spec.loader.exec_module(app)
    app.work.mount = room / "work"
    app.work.mount.mkdir()
    app.work.reload()
    try:
        result = app.app.functions[call["function"]].run(*call["args"])
        app.work.commit()
        modal._change(FILE, state="done", result=result, ended=time.time())
    except BaseException as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        modal._change(FILE, state="failed", problem=f"{type(e).__name__}: {e}", ended=time.time())
    os._exit(0)


def start() -> None:
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with open(modal.HOME / f"calls/{ID}.log", "wb") as log:
        subprocess.Popen([sys.executable, "-X", "utf8", "-m", "modal.container", ID], stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=flags, start_new_session=os.name != "nt")


start() if sys.argv[1] == "start" else main()
