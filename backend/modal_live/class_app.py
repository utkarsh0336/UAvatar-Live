"""What runs at Modal for the live face of one class: the face server of the trainer on one card, and one port on this machine that leads to it. Only a Python with the package
`modal` reads this file. trainer/gpu/class_card.py starts it for the school, trainer/gpu/class_try.py for the trial and the load test; nothing else does.

    class_app.py live <order>     one card. It ends when its input closes; with it Modal ends the app and the container (not detached)
    class_app.py class <order>    the same, for the trial of the trainer (python -m trainer gpu class)
    class_app.py load <order>     as many cards as the order says, each an app of its own
    class_app.py build --yes      only the software of a class, put together at Modal without a card. The trials do it first: their time has a fixed end (`END_AT`) that counts from the start
                                  of this program, and building can take longer than the whole class

The order: {"app", "port" (here, of the face), "start" (a word of its own for each start), "end_at" (time of the clock), "seconds" (the longest life), "silent_s"}, and as it is
wanted "ports" (`load`: one for each card), "voice_port" (the expressive voice beside the face, trainer/gpu/voice_door.py; off by itself), "drawn" (only the tests).

The bridge, the tunnel and the nets are those of live_app.py beside this file, which ran at Modal on 29 to 31 December 2026; image and card are those of trainer/gpu/modal_app.py.
This file itself has run only against the made-up Modal of the tests (trainer/tests/fake_modal).

A card ends by whichever comes first: the input of this program closes; nobody said "here" for `silent_s` seconds and no sound came; `end_at`; Modal's own time limit. The second
container that Modal puts in the place of a lost one loads nothing and says so, so a start is never paid twice. The address asks for a proxy token.

What it says, one JSON a line: {"live": "starting" | "waiting" | "loading" | "compiling" | "ready" | "failed", "parts": {name: seconds}, "problem"}; with `load` also "card".
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import modal

HERE = Path(__file__).resolve()
LOCAL = modal.is_local()
ORDER = json.loads(sys.argv[2]) if LOCAL and len(sys.argv) == 3 and sys.argv[1] != "build" else {}
NAME = ORDER.get("app") or os.environ.get("UAV_CLASS_APP", "uavatar-m01-class")
SECONDS = int(ORDER.get("seconds") or ORDER.get("deadline") or 600)
END_AT = float(ORDER.get("end_at") or time.time() + SECONDS - 60)
VOICE = bool(ORDER.get("voice_port")) or os.environ.get("UAV_CLASS_VOICE") == "1"
WORK = Path(os.environ.get("UAVATAR_WORK") or "/work")  # elsewhere only for the tests
FACE = int(os.environ.get("UAV_CLASS_PORT") or 8803)  # another one only for the tests, where several containers are on one computer
PORTS = {"face": FACE} | ({"voice": FACE + 1} if VOICE else {})


def _from(file: Path, name: str):
    """A file that is no package, as a module of its own."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, file)
    made = sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


beside = HERE.with_name("live_app.py")
bridge_of = _from(beside if beside.is_file() else Path("/repo/live/live_app.py"), "class_bridge")
trainer = _from(HERE.parents[2] / "trainer/gpu/modal_app.py", "class_trainer") if LOCAL else None  # its image and its card. In the container the image is there already

app = modal.App(NAME)
models = modal.Volume.from_name("uavatar-models", create_if_missing=True, version=2)
work = modal.Volume.from_name("uavatar-work", create_if_missing=True, version=2)
bridge_of.PORTS, bridge_of.volume = PORTS, work  # this copy of the bridge has the ports and the Volume of a class
STATE = bridge_of.State()


class Heard:
    """When somebody last said that this card is needed: "here" from the service, or sound for the face."""

    def __init__(self) -> None:
        self.at = time.monotonic()

    def now(self) -> None:
        self.at = time.monotonic()

    def silent(self) -> float:
        return time.monotonic() - self.at


HEARD = Heard()


def programs() -> dict[str, tuple[list[str], str]]:
    """Each program, and the word in its log that says it is ready. The face server as a lesson has it: the fastest way that works, and what was compiled is kept."""
    code, drawn = Path("/repo/trainer/gpu"), os.environ.get("UAV_CLASS_DRAWN") == "1"
    if drawn:  # for the tests: no card, no face, and a tone for a voice
        code = HERE.parents[2] / "trainer/gpu"
    face, voice = [str(code / "face_server/server.py"), "--port", str(PORTS["face"])], [str(code / "voice_door.py"), "serve", "--port", str(PORTS.get("voice"))]
    if drawn:
        face, voice = [sys.executable, "-X", "utf8", *face, "--drawn"], [*voice, "--drawn"]
    else:
        from trainer import store

        face = [str(store.python("face-fast")), "-X", "utf8", *face, str(store.folder("live-face")), str(store.folder("live-face-ear")), "--kept", str(WORK / "kept/face")]
    return {"face": (face, "ready on 127.0.0.1")} | ({"voice": ([sys.executable, "-X", "utf8", *voice], "VOICE READY")} if VOICE else {})


def _options() -> dict:
    if not LOCAL:
        return {"image": modal.Image.debian_slim()}
    return {"image": trainer._image("face-fast", *(("voxcpm", "voice") if VOICE else ())).add_local_file(beside, "/repo/live/live_app.py"), "gpu": trainer.GPU, "cpu": trainer.CPU, "memory": trainer.MEMORY,
            "timeout": SECONDS, "startup_timeout": min(600, SECONDS),
            "env": {"UAV_CLASS_APP": NAME, "UAV_CLASS_START": str(ORDER.get("start", "")), "UAV_CLASS_END_AT": str(END_AT), "UAV_CLASS_VOICE": "1" if VOICE else "",
                    "UAV_CLASS_SILENT": str(ORDER.get("silent_s", 0)), "UAV_CLASS_DRAWN": "1" if ORDER.get("drawn") else ""}}


@app.cls(volumes={"/big/models": models, "/work": work}, **_options(), **bridge_of.NETS)
@modal.concurrent(max_inputs=32)  # every connection of the tunnel is one input
class Live:
    @modal.enter()
    def begin(self) -> None:
        self.running: list[subprocess.Popen] = []
        threading.Thread(target=bridge_of.watch, args=(float(os.environ.get("UAV_CLASS_END_AT") or 0), self._end), daemon=True).start()  # no time given: it ends at once
        threading.Thread(target=self._silence, args=(float(os.environ.get("UAV_CLASS_SILENT") or 0),), daemon=True).start()
        try:
            if not bridge_of.first_time(os.environ.get("UAV_CLASS_START", ""), WORK / "starts" / NAME):
                raise RuntimeError("Modal took the container of this start away and began a second one: it is not paid twice")
            for name, (words, word) in programs().items():
                p = subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=os.environ | {"PYTHONUNBUFFERED": "1"})
                self.running.append(p)
                threading.Thread(target=bridge_of.follow, args=(name, p, word, STATE, bridge_of.commit), daemon=True).start()
        except (OSError, RuntimeError) as e:
            STATE.problem = str(e)

    def _silence(self, most: float) -> None:
        while HEARD.silent() < most:
            time.sleep(min(5.0, max(0.1, most - HEARD.silent())))
        print(f"nobody said for {most:.0f} s that this card is needed: it ends", flush=True)
        self._end()

    def _end(self) -> None:
        for p in self.running:
            p.kill()
        os._exit(0)

    @modal.exit()
    def close(self) -> None:
        for p in self.running:
            p.kill()

    @modal.asgi_app(requires_proxy_auth=True)
    def address(self):
        return bridge


async def bridge(scope, receive, send) -> None:
    """The bridge of live_app.py. /tcp/here only says that somebody is there; sound for the face says it too, and the line that holds the container does not."""
    async def heard() -> dict:
        m = await receive()
        if m["type"] == "websocket.receive":
            HEARD.now()
        return m

    if scope["type"] == "websocket" and scope.get("path") == "/tcp/here":
        await receive()
        await send({"type": "websocket.accept"})
        while (await heard())["type"] == "websocket.receive":
            pass
        return
    await bridge_of.bridge(scope, heard, send, PORTS, STATE)


# --- on this side ---
async def _hold(address: str, order: dict, parts: dict[str, float]) -> None:
    """The tunnel until the input closes. A line "here" on the input goes on to the card, at most every few seconds."""
    ended, loop, here = asyncio.Event(), asyncio.get_running_loop(), asyncio.Event()

    def tell(event: asyncio.Event) -> None:
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:  # the card ended first
            pass

    def listens() -> None:
        for _ in sys.stdin:
            tell(here)
        tell(ended)

    async def says(port: int) -> None:
        while True:
            await here.wait()
            here.clear()
            try:
                _, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.write(b"here")
                await writer.drain()
                await asyncio.sleep(1)
                writer.close()
            except OSError:
                pass

    threading.Thread(target=listens, daemon=True).start()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    also = asyncio.ensure_future(says(port))
    try:
        ports = {"face": order["port"], "here": port} | ({"voice": order["voice_port"]} if VOICE else {})
        await bridge_of.tunnel(address, ports, END_AT - time.time(), ended, parts)
    finally:
        also.cancel()


def _many(order: dict) -> int:
    """`load`: one program for each card, each with an app of its own. They end together, when the input of this one closes."""
    saying = threading.Lock()

    def follow(n: int, p: subprocess.Popen) -> None:
        for line in p.stdout:
            with saying:
                print(json.dumps(json.loads(line) | {"card": n}) if line.startswith("{") else f"card {n}: {line.rstrip()}", flush=True)

    programs = []
    for n, port in enumerate(order["ports"], 1):
        mine = {k: v for k, v in order.items() if k != "ports"} | {"app": f"{NAME}-{n}", "port": port, "start": f"{order['start']}-{n}", "end_at": END_AT}
        programs.append(subprocess.Popen([sys.executable, "-X", "utf8", str(HERE), "live", json.dumps(mine)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace"))
    readers = [threading.Thread(target=follow, args=(n, p), daemon=True) for n, p in enumerate(programs, 1)]
    for t in readers:
        t.start()

    def listens() -> None:
        for line in sys.stdin:
            for p in programs:
                _write(p, line)
        for p in programs:
            _close(p)

    threading.Thread(target=listens, daemon=True).start()
    for t, p in zip(readers, programs):
        t.join()
        p.wait()
    return 0


def _write(p: subprocess.Popen, line: str) -> None:
    try:
        p.stdin.write(line)
        p.stdin.flush()
    except (OSError, ValueError):  # this one has ended already
        pass


def _close(p: subprocess.Popen) -> None:
    try:
        p.stdin.close()
    except OSError:
        pass


def main(words: list[str]) -> int:
    if len(words) != 2 or words[0] not in ("live", "class", "load", "build") or (words[0] == "build") != (words[1] == "--yes"):
        print(__doc__)
        return 2
    if words[0] == "build":
        began = time.monotonic()
        with modal.enable_output(), app.run():  # nobody asks for the address, so no container begins
            print(json.dumps({"built": round(time.monotonic() - began, 1)}), flush=True)
        return 0
    for name in ("KEY", "SECRET"):  # the trainer's word for the proxy token, and the one of the bridge
        os.environ.setdefault(f"UAV_MODAL_PROXY_{name}", os.environ.get(f"UAVATAR_PROXY_{name}", ""))
    if words[0] == "load":
        return _many(ORDER)
    bridge_of.say(live="starting")
    began = time.monotonic()
    with app.run():  # not detached: if this program or its machine goes away, Modal ends the app
        asyncio.run(_hold(Live().address.get_web_url() or "", ORDER, {"app": round(time.monotonic() - began, 1)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
