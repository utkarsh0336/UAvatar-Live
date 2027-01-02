"""One container: it waits for a card, mounts its own copy of the Volume, calls the function, and ends at its time limit whatever the function does."""
from __future__ import annotations

import importlib.util
import os
import random
import socket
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
    name = Path(call["file"]).stem
    if call.get("cls"):
        os.environ["UAV_CLASS_PORT"] = str(_free(2))
    spec = importlib.util.spec_from_file_location(name, call["file"])
    app = importlib.util.module_from_spec(spec)
    sys.modules[name] = app
    spec.loader.exec_module(app)
    if name == "live_app":  # the call of Nancy and Jarvis: its Volume is named otherwise, and its three programs have stand-ins
        app.work, app.BIG, app.HOME = app.volume, room / "work", room
        for n, port in enumerate(app.PORTS):
            app.PORTS[port] = _free()
        app.programs = lambda: {part: ([sys.executable, "-X", "utf8", str(Path(call["file"]).parents[2] / "trainer/tests/drawn_call.py"), part, str(port)], "READY") for part, port in app.PORTS.items()}
    os.environ["UAV_JOBS"] = str(room / "jobs")  # a container has a disk of its own
    app.work.mount = room / "work"
    app.work.mount.mkdir()
    app.work.reload()
    if call.get("cls"):
        _serve(app.app.classes[call["function"]].kind())
    try:
        result = app.app.functions[call["function"]].run(*call["args"])
        app.work.commit()
        modal._change(FILE, state="done", result=result, ended=time.time())
    except BaseException as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        modal._change(FILE, state="failed", problem=f"{type(e).__name__}: {e}", ended=time.time())
    os._exit(0)


def _free(many: int = 1) -> int:
    """A free port with as many free ones behind it as are asked for. Not one that the system gives out by itself (Windows from 49152, Linux from 32768): it hands these
    out one after the other, so the port behind a free one went to the next test that ran beside this one, before the voice could take it."""
    while True:
        first = random.randrange(20000, 32000)
        doors = [socket.socket() for _ in range(many)]
        try:
            for n, s in enumerate(doors):
                s.bind(("127.0.0.1", first + n))
            return first
        except OSError:
            pass
        finally:
            for s in doors:
                s.close()


FIRST = 18.0  # seconds more until somebody comes for the first time


def _serve(thing) -> None:
    """A class with an address: what begins, begins; then its address answers, only with the proxy token. It ends with its app, with the program that asked for it, or two
    seconds after the last connection (scaledown_window). Before the first one it waits longer: whoever asked for it looks again only every few seconds, and where a closed
    door says no at once (Linux) the container was gone before the second look."""
    import uvicorn

    def all_(word: str) -> None:
        for f in [getattr(thing, n) for n in dir(type(thing)) if getattr(getattr(type(thing), n), "at_modal", "") == word]:
            f()

    now = {"open": 0, "since": time.monotonic() + FIRST}
    answers, port = thing.address(), _free()

    async def door(scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            return await answers(scope, receive, send)
        said = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        now["open"] += 1
        try:
            if (said.get("modal-key"), said.get("modal-secret")) != ("made-up modal-proxy-key", "made-up modal-proxy-secret"):
                await receive()
                return await send({"type": "websocket.close", "code": 1008} if scope["type"] == "websocket" else {"type": "http.response.start", "status": 401})
            await answers(scope, receive, send)
        finally:
            now["open"] -= 1
            now["since"] = time.monotonic()

    def watches() -> None:
        while True:
            time.sleep(0.1)
            said = modal._read(FILE)
            if said.get("state") != "stopped" and modal.alive(said.get("driver", 0)) and (now["open"] or time.monotonic() - now["since"] < 2):
                continue
            all_("exit")
            if said.get("state") != "stopped":
                modal._change(FILE, state="done", ended=time.time())
            os._exit(0)

    all_("enter")
    modal._change(FILE, port=port, children=[p.pid for p in getattr(thing, "running", [])])
    threading.Thread(target=watches, daemon=True).start()
    uvicorn.run(door, host="127.0.0.1", port=port, ws="wsproto", log_level="warning")


def start() -> None:
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with open(modal.HOME / f"calls/{ID}.log", "wb") as log:
        subprocess.Popen([sys.executable, "-X", "utf8", "-m", "modal.container", ID], stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=flags, start_new_session=os.name != "nt")


start() if sys.argv[1] == "start" else main()
