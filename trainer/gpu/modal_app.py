"""The place "modal": what runs at Modal. Only the Python of envs/modal reads this file, because only it has the package `modal`; the service never imports it.

    python trainer/gpu/modal_app.py <word> <order as JSON>      trainer/gpu/cloud.py calls it, with the key from the key store in its environment, never in a file

The walls of docs/avatar-trainer/RULES.md and of part 4 of the owner's orders, all of them here in the code:
- No region is chosen. No container stays warm: no min_containers, no buffer, scaledown_window of 2 seconds, at most one container for each function.
- Every function has a time limit (Modal's own net) and a watch of its own that ends the work before the wall of its step, counted in the Volume, so also over a
  restart after an interruption (the machine's net). trainer/gpu/cloud.py keeps the books and stops everything after each step (the service's net).
- Every result goes into the Volume at once. Models come into the Volume by a function without a GPU.
- The only address is the live bridge, and it asks for a proxy token. Never Modal's Model APIs, Shared Endpoints or `modal endpoint`.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
from pathlib import Path

import modal

REPO = Path(__file__).resolve().parents[2] if len(Path(__file__).resolve().parents) > 2 else Path("/repo")  # in a container the file may stand alone
NAME = "uavatar-m01"
GPU = "RTX-PRO-6000"  # one at a time, 96 GB
CPU = (4.0, 4.0)  # cores asked for, and the most: without a limit Modal allows 16 more and bills what is used
FILL_CPU = (2.0, 2.0)
MEMORY = (32768, 49152)  # MiB: what is asked for, and the most it may take. The walls count the most
SMALL_MEMORY = (8192, 12288)  # practice on the processor
SAFE = 60  # seconds before the wall in which a function saves what it has and ends
OLLAMA = ("v0.40.26", "af4d3fd9162092b20626fcf1c28903d45fffe4b32a58a10343121467122a802d")  # ollama-linux-amd64.tar.zst of this release, its checksum
ANSWERS = "qwen3.5:4b"  # the answer model of the live lesson (trainer/live/knowledge.py), Apache 2.0
PORTS = {"service": 8788, "face": 8803}  # what the live bridge lets through, inside the container
WORK = Path(os.environ.get("UAVATAR_WORK") or "/work")  # the Volume of the runs. Elsewhere only for the tests, which have a Modal of their own on this PC

ENV = {"UAVATAR_TRAINER_BIG": "/big", "UAVATAR_TRAINER_DATA": "/data", "PYTHONPATH": "/repo", "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8",
       "OLLAMA_MODELS": "/big/models/ollama", "OLLAMA_HOST": "127.0.0.1:11434", "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}

app = modal.App(NAME)
models = modal.Volume.from_name("uavatar-models", create_if_missing=True, version=2)
work = modal.Volume.from_name("uavatar-work", create_if_missing=True, version=2)


def _python(name: str) -> list[str]:
    """A Python of its own, exactly as trainer/store.py environment() makes it on a PC, with the same packages.txt, so store.there() says yes."""
    want, env = f"/opt/req/requirements-{name}.txt", f"/big/envs/{name}"
    return [f"python -m venv {env}",
            f"{env}/bin/python -m pip install --quiet --disable-pip-version-check -r {want}",
            f"sed -n 's/^# alone: //p' {want} | xargs -r {env}/bin/python -m pip install --quiet --disable-pip-version-check --no-deps",
            f"cp {want} {env}/packages.txt"]


def _image(*pythons: str, ollama: bool = False) -> modal.Image:
    image = (modal.Image.debian_slim(python_version="3.12")
             .apt_install("git", "curl", "zstd", "libgl1", "libglib2.0-0")
             .add_local_file(REPO / "trainer/requirements.txt", "/opt/req/requirements.txt", copy=True)
             .run_commands("python -m pip install --quiet --disable-pip-version-check -r /opt/req/requirements.txt"))
    for name in pythons:
        image = image.add_local_file(REPO / f"trainer/requirements-{name}.txt", f"/opt/req/requirements-{name}.txt", copy=True).run_commands(*_python(name))
        if name == "voice":  # the ear and Kokoro look for it as envs/speech (voice_models.py, live/speech.py): the service of e and the recorder of c
            image = image.run_commands("ln -sfn /big/envs/voice /big/envs/speech")
    if ollama:
        version, sha = OLLAMA
        image = image.run_commands(f"curl -fsSL -o /tmp/ollama.tar.zst https://github.com/ollama/ollama/releases/download/{version}/ollama-linux-amd64.tar.zst",
                                   f"echo '{sha}  /tmp/ollama.tar.zst' | sha256sum -c -", "tar --zstd -xf /tmp/ollama.tar.zst -C /usr/local", "rm /tmp/ollama.tar.zst")
    # The code of the module comes last and fresh at every start: a change in it builds nothing again
    return image.env(ENV).add_local_dir(REPO / "trainer", "/repo/trainer", ignore=["**/__pycache__", "**/*.pyc", "tests/**"])


FILL = _image(ollama=True)
CLIPS = _image("clips", "finish", "pictures")  # the turns and the looks back get a picture of their middle (steps/look_back.py)
LIVE = _image("face", "voxcpm", "voice", ollama=True)
# The faster live face (trainer/gpu/face_server/ways.py): vLLM makes it 11 GB larger, so only the words that draw him live build it (cloud.FASTER)
FAST = _image("face", "face-fast", "voxcpm", "voice", ollama=True) if os.environ.get("UAVATAR_FAST") else LIVE
VOLUMES = {"/big/models": models, "/work": work}
LIMITS = dict(max_containers=1, scaledown_window=2, retries=0)
_COMMITS = threading.Lock()


def commit() -> None:
    """What is written into /work is safe at Modal from now on, also if the container dies the next moment."""
    with _COMMITS:
        work.commit()


# --- the watch: every function counts its seconds in the Volume and ends before the wall ---
class Watch:
    """`deadline`: the seconds that the wall of this step pays for this function, also over a restart after an interruption. `call`: one start by the driver;
    a new start of the same run is paid by a new wall and counts anew."""

    def __init__(self, root: Path, deadline: float, stop=lambda: None, call: str = "") -> None:
        call = call or os.environ.get("TRAINER_CALL", "")
        self.file, self.deadline, self.stop, self.lock = root / f"ledger-{call}.json", deadline, stop, threading.Lock()
        root.mkdir(parents=True, exist_ok=True)
        old = json.loads(self.file.read_text("utf-8")) if self.file.is_file() else {}
        self.before, self.starts, self.began, self.state = float(old.get("seconds", 0)), int(old.get("starts", 0)) + 1, time.monotonic(), "working"
        self.ended = threading.Event()
        self.write()
        threading.Thread(target=self._watch, daemon=True).start()

    def used(self) -> float:
        return self.before + time.monotonic() - self.began

    def over(self) -> bool:
        return self.used() >= self.deadline - SAFE

    def write(self, state: str = "") -> None:
        self.state = state or self.state
        with self.lock:
            part = self.file.with_suffix(".part")
            part.write_text(json.dumps({"seconds": round(self.used(), 1), "deadline": self.deadline, "starts": self.starts, "state": self.state,
                                        "at": time.strftime("%Y-%m-%d %H:%M:%S")}), "utf-8")
            os.replace(part, self.file)
        commit()

    def _watch(self) -> None:
        while not self.ended.wait(15):
            if self.over() and self.state == "working":
                self.write("ended by the wall")
                self.stop()
            else:
                self.write()
            if self.used() >= self.deadline:
                os._exit(3)  # nothing ended in time: the container ends, Modal's time limit would end it a moment later

    def end(self, state: str) -> None:
        self.ended.set()
        self.write(state)


def _say(root: Path, line: str) -> None:
    with open(root / "log.txt", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
    print(line, flush=True)


# --- models into the Volume, without a GPU ---
@app.function(image=FILL, cpu=FILL_CPU, memory=(2048, 4096), timeout=3 * 3600, volumes={"/big/models": models}, **LIMITS)
def fill(ids: list[str]) -> list[str]:
    """The models by trainer/store.py, with their licence read again on their page and every checksum compared; the small models of the checks; the answer model."""
    import subprocess

    from trainer import small_models, store, voice_models

    store.environment = lambda *a, **k: None  # the Pythons are in the pictures of the functions that use them, not here
    store.SPARE = 0
    said = []
    for id in ids:
        if id == "small":
            said.append(f"small: {small_models.load()}")
        elif id == "speech":
            said += [f"{name}: {voice_models.fetch(name)}" for name in voice_models.FILES]
        elif id == "answers":
            server = subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(3)
                subprocess.run(["ollama", "pull", ANSWERS], check=True, stdout=subprocess.DEVNULL)
                said.append(f"answers: {ANSWERS} pulled")
            finally:
                server.terminate()
        elif id in ("ear-he", "ear-ar"):  # only with the owner's yes and its checksums in trainer/data/languages.json
            wrong, words = voice_models.ear(id.removeprefix("ear-"))
            if wrong:
                raise RuntimeError(words)
            said.append(f"{id}: there")
        else:
            store.get(id)
            said.append(f"{id}: there" if (store.folder(id) / store.LIST).is_file() else f"{id}: MISSING")
        models.commit()
    return said


# --- jobs of trainer.run_job: clips, voice, add-ons. One process, so a tool keeps its model for the next job of the same kind ---
@app.function(image=CLIPS, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def jobs(run: str, deadline: float) -> dict:
    """Pictures, poses and clips."""
    return _jobs(run, deadline)


@app.function(image=LIVE, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def voices(run: str, deadline: float) -> dict:
    """The voice, its add-on and the film of the lips: only this image has their Pythons (trainer/gpu/card.py TAKES)."""
    return _jobs(run, deadline)


@app.function(image=CLIPS, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def card(run: str, deadline: float, idle_seconds: float) -> dict:
    """The card of the button, for pictures, poses and clips (trainer/gpu/modal_place.py gives it one job after the other)."""
    return _card("card", run, deadline, idle_seconds)


@app.function(image=LIVE, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def voice_card(run: str, deadline: float, idle_seconds: float) -> dict:
    """The same for the jobs of the voice and the face."""
    return _card("voice_card", run, deadline, idle_seconds)


def _card(machine: str, run: str, deadline: float, idle_seconds: float) -> dict:
    from trainer.gpu.card import serve
    from trainer.tools import HAND

    root = WORK / "runs" / run
    os.environ["TRAINER_CALL_ID"] = modal.current_function_call_id() or ""
    watch = Watch(root, deadline, HAND.put_down)
    _say(root, f"{machine}: start {watch.starts}, {watch.before:.0f} s used before, wall {deadline:.0f} s")
    said: dict = {}
    try:
        said = serve(root, os.environ.get("TRAINER_CALL", ""), machine, idle_seconds, watch.over, watch.used, commit, work.reload, lambda line: _say(root, line))
    finally:
        watch.end(said.get("why") or "broke off")
    return said


def _jobs(run: str, deadline: float) -> dict:
    """Does every job folder in /work/runs/<run>/jobs in the order of its name, and puts each finished one into done/ at once. What is done already stays done, if it was
    made from the same order; what another order made is moved aside."""
    import shutil

    from trainer import run_job
    from trainer.gpu.card import aside, same_as_done
    from trainer.tools import HAND

    root = WORK / "runs" / run
    watch, said = Watch(root, deadline, HAND.put_down), {}
    _say(root, f"start {watch.starts}, {watch.before:.0f} s used before, wall {deadline:.0f} s")
    try:
        _middles_first(root, watch, said)
        for job in sorted(p for p in (root / "jobs").iterdir() if p.is_dir()):
            done = root / "done" / job.name
            if done.is_dir() and not same_as_done(job, done):
                _say(root, f"{job.name}: what was there was made from another order and lies in {aside(done).name} now")
            if (done / "result.json").is_file() and not json.loads((done / "result.json").read_text("utf-8")).get("error"):
                continue  # done stays done; what broke is tried again
            if watch.over():
                said[job.name] = "not begun: the wall of this step"
                continue
            needs = json.loads((job / "needs.json").read_text("utf-8")) if (job / "needs.json").is_file() else {}
            if missing := [other for other in needs.values() if not (root / "done" / other).is_file()]:  # b: to_class_1 ran without the turn of to_board_1, and ffmpeg broke
                said[job.name] = f"not begun: it is {missing[0].split('/')[0]} backwards, and that clip was not made"
                continue
            here = Path(os.environ.get("UAV_JOBS") or "/tmp/jobs") / job.name  # the tests run many of these containers on one PC
            shutil.rmtree(here, ignore_errors=True)
            shutil.copytree(job, here)
            for name, other in needs.items():  # a turn that the job before made: this one is the same backwards
                shutil.copyfile(root / "done" / other, here / "in" / name)
            began = time.monotonic()
            result = run_job.run(here)
            shutil.rmtree(done, ignore_errors=True)
            shutil.copytree(here, done.with_name(done.name + ".part"), ignore=shutil.ignore_patterns("in"))  # what came in is in jobs/ already
            os.replace(done.with_name(done.name + ".part"), done)
            commit()
            said[job.name] = result.error or f"done in {time.monotonic() - began:.0f} s"
            _say(root, f"{job.name}: {said[job.name]}")
    finally:
        HAND.put_down()
        watch.end("ended by the wall" if watch.state == "ended by the wall" else "finished")
    return said


def _middles_first(root: Path, watch, said: dict) -> None:
    """Every picture of a middle that the clips of this run need, before the first clip: the picture model is loaded once, then the video model once for all."""
    from trainer.contract import Job
    from trainer.gpu.card import same_as_done
    from trainer.steps import clips

    for job in sorted(p for p in (root / "jobs").iterdir() if p.is_dir()):
        if (root / "done" / job.name / "result.json").is_file() and same_as_done(job, root / "done" / job.name) or watch.over():
            continue
        task = Job.model_validate_json((job / "job.json").read_text("utf-8"))
        try:
            if clips.middle_first(task, job / "in"):
                (job / "job.json").write_text(task.model_dump_json(indent=1), "utf-8")
                commit()
                _say(root, f"{job.name}: the picture of the middle is made")
        except Exception as e:  # noqa: BLE001 - the clip itself says it again when it begins
            said[job.name + " middle"] = f"{type(e).__name__}: {e}".splitlines()[0]
            _say(root, f"{job.name}: no middle picture: {said[job.name + ' middle']}")


# --- his speaking films, and those of his waiting and listening, before the lesson begins ---
@app.function(image=LIVE, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def speaking(run: str, deadline: float) -> dict:
    """trainer/steps/speaking_program.py films every piece of the run, trainer/gpu/speaking.py watches it; here only the watch and the Volume."""
    from trainer.gpu.speaking import on_the_card

    root, program = WORK / "runs" / run, []
    watch = Watch(root, deadline, lambda: [p.kill() for p in program])
    _say(root, f"start {watch.starts}, {watch.before:.0f} s used before, wall {deadline:.0f} s")
    try:
        return on_the_card(root, deadline - SAFE - watch.used(), program, commit, lambda line: _say(root, line))
    finally:
        commit()
        watch.end("ended by the wall" if watch.state == "ended by the wall" else "finished")


# --- the late pass: his finished films once more through the whole Wan 2.2, for teeth, fingers, eyelids, hair and cloth ---
@app.function(image=CLIPS, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def late(run: str, deadline: float) -> dict:
    """trainer/steps/late_program.py does the work, trainer/gpu/late.py gives it one film after the other; here only the watch and the Volume."""
    from trainer.gpu.late import on_the_card

    root, program = WORK / "runs" / run, []
    watch = Watch(root, deadline, lambda: [p.kill() for p in program])
    _say(root, f"start {watch.starts}, {watch.before:.0f} s used before, wall {deadline:.0f} s")
    try:
        return on_the_card(root, deadline - SAFE - watch.used(), program, commit, lambda line: _say(root, line))
    finally:
        for p in program:
            p.kill()
        commit()
        watch.end("ended by the wall" if watch.state == "ended by the wall" else "finished")


# --- the live face, the voice and the answers on one card: measured without a person, then the 20 second film ---
@app.function(image=LIVE, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def measure(run: str, deadline: float, minutes: float = 10.0) -> dict:
    """trainer/gpu/live_measure.py does the work; here only the watch and the Volume."""
    return _measured("trainer.gpu.live_measure", run, deadline, minutes)


@app.function(image=FAST, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def fast(run: str, deadline: float, minutes: float = 10.0) -> dict:
    """The test of the faster live face: trainer/gpu/fast.py does the work."""
    return _measured("trainer.gpu.fast", run, deadline, minutes)


@app.function(image=FAST, cpu=CPU, memory=SMALL_MEMORY, timeout=1800, volumes=VOLUMES, **LIMITS)
def beside(run: str, deadline: float, minutes: float = 6.0) -> dict:
    """The expressive voice beside the live face, measured: trainer/gpu/beside.py does the work."""
    return _measured("trainer.gpu.beside", run, deadline, minutes)


def _measured(module: str, run: str, deadline: float, minutes: float) -> dict:
    import subprocess

    root = WORK / "runs" / run
    program: list[subprocess.Popen] = []
    watch = Watch(root, deadline, lambda: [p.kill() for p in program])
    _say(root, f"start {watch.starts}, {watch.before:.0f} s used before, wall {deadline:.0f} s")
    left = max(60.0, deadline - SAFE - watch.used())
    program.append(subprocess.Popen([sys.executable, "-m", module, str(root), str(minutes), str(left)], cwd=REPO))
    try:
        program[0].wait()
    finally:
        commit()
        watch.end("ended by the wall" if watch.state == "ended by the wall" else "finished")
    out = root / "measured.json"
    return json.loads(out.read_text("utf-8")) if out.is_file() else {"problem": "nothing was measured"}


# --- the live lesson for a person: the service and the face server in the container, reached only through the live bridge with a proxy token ---
LIVE_GPU = os.environ.get("UAVATAR_LIVE_GPU", GPU) or None  # set by the driver before this file is read: practice has none
LIVE_TIMEOUT = int(os.environ.get("UAVATAR_LIVE_TIMEOUT", "1800"))  # the longest one connection may last; the watch ends the container at its wall before


@app.cls(image=FAST, gpu=LIVE_GPU, cpu=CPU, memory=MEMORY if LIVE_GPU else SMALL_MEMORY, timeout=LIVE_TIMEOUT, volumes=VOLUMES, **LIMITS)
@modal.concurrent(max_inputs=48)  # each TCP connection of the tunnel is one input: a browser opens several
class Live:
    """Lives while a connection holds it (the tunnel keeps one open), and 2 seconds after the last one. Its wall stands in /work/live.json, written by the driver."""

    @modal.enter()
    def begin(self) -> None:
        import subprocess

        order = json.loads((WORK / "live.json").read_text("utf-8"))
        if order.get("stand_in"):  # practice without a card: the drawn face of the tests
            os.environ["TRAINER_FACE_STAND_IN"] = "1"
        self.root = WORK / "runs" / order["run"]
        self.programs: list[subprocess.Popen] = []
        self.watch = Watch(self.root, float(order["deadline"]), self._end_all, order.get("call", ""))
        _say(self.root, f"live start {self.watch.starts}, wall {self.watch.deadline:.0f} s")
        if (first := order.get("measure")) and self.watch.starts == 1:  # step a: in this one container first the short measure (face, answers, film), then the bridge
            flags = {"TRAINER_MEASURE_QUICK": "1"} | ({"TRAINER_MEASURE_COMPILED": "1"} if first.get("compiled") else {})
            left = max(60.0, self.watch.deadline - SAFE - self.watch.used() - 90)  # a minute and a half stays for one call through the bridge
            measured = subprocess.Popen([sys.executable, "-m", "trainer.gpu.live_measure", str(self.root), str(first.get("minutes", 0.5)), str(left)], cwd=REPO,
                                        env=os.environ | flags)
            self.programs.append(measured)
            measured.wait()
            commit()
        left = max(60.0, self.watch.deadline - SAFE - self.watch.used())
        self.programs.append(subprocess.Popen([sys.executable, "-m", "trainer.gpu.live_measure", str(self.root), "0", str(left), "serve"], cwd=REPO))

    def _end_all(self) -> None:
        for p in self.programs:
            p.kill()
        commit()
        os._exit(0)  # the container ends with the wall, whatever a connection still does

    @modal.exit()
    def close(self) -> None:
        for p in self.programs:
            p.kill()
        self.watch.end("ended by the wall" if self.watch.state == "ended by the wall" else "closed")

    @modal.asgi_app(requires_proxy_auth=True)
    def address(self):
        return bridge


async def bridge(scope, receive, send) -> None:
    """A WebSocket at /tcp/<name> carries the bytes of one TCP connection to a port in this container, like an SSH tunnel. Nothing else answers."""
    import asyncio

    if scope["type"] == "lifespan":
        while (await receive())["type"] != "lifespan.shutdown":
            await send({"type": "lifespan.startup.complete"})
        await send({"type": "lifespan.shutdown.complete"})
        return
    name = scope.get("path", "").removeprefix("/tcp/")
    if scope["type"] == "websocket" and name == "hold":  # the tunnel holds the container with this while it is open; nothing goes through it
        await receive()
        await send({"type": "websocket.accept"})
        while (await receive())["type"] == "websocket.receive":
            pass
        return
    if scope["type"] != "websocket" or name not in PORTS:
        if scope["type"] == "http":
            await send({"type": "http.response.start", "status": 404, "headers": [(b"content-type", b"text/plain")]})
            await send({"type": "http.response.body", "body": b"Only the live bridge is here."})
        return
    await receive()  # websocket.connect
    for _ in range(120):  # the program behind the port may still be starting
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", PORTS[name])
            break
        except OSError:
            await asyncio.sleep(1)
    else:
        await send({"type": "websocket.close", "code": 1013})
        return
    await send({"type": "websocket.accept"})

    async def up() -> None:
        while (message := await receive())["type"] == "websocket.receive":
            writer.write(message.get("bytes") or (message.get("text") or "").encode())
            await writer.drain()
        writer.close()

    async def down() -> None:
        while piece := await reader.read(1 << 16):
            await send({"type": "websocket.send", "bytes": piece})
        await send({"type": "websocket.close", "code": 1000})

    tasks = [asyncio.ensure_future(up()), asyncio.ensure_future(down())]
    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in tasks:
        task.cancel()


# --- the driver: what trainer/gpu/cloud.py asks for. Its last line is JSON ---
LINES = ("upload", "download", "read", "sizes", "status", "remove")  # what may be asked over the line of the button: nothing of it starts a container


def _volume(name: str) -> modal.Volume:
    return {"models": models, "work": work}[name]


def main(word: str, order: dict) -> dict:
    if word == "upload":  # {"from": local folder, "to": "runs/<run>"}
        with work.batch_upload(force=True) as batch:
            batch.put_directory(order["from"], order["to"])
        return {"uploaded": order["to"]}
    if word == "download":  # {"from": "runs/<run>/done", "to": local folder}
        return {"files": _download(order["from"], Path(order["to"]))}
    if word == "read":  # {"file": "runs/<run>/ledger.json"}, and "volume": "models" for the other Volume
        try:
            return {"text": b"".join(_volume(order.get("volume", "work")).read_file(order["file"])).decode("utf-8")}
        except Exception as e:  # noqa: BLE001 - not there yet
            return {"text": "", "problem": type(e).__name__}
    if word == "proxy-token":  # the key and the secret go back through the pipe to the key store, never onto the screen
        tokens = modal.Workspace.from_context().proxy_tokens
        token = tokens.create(name="uavatar-m01-live")
        tokens.allow(token.token_id, order.get("environment", "main"))  # a new token is scoped: it opens nothing until it is allowed for the environment
        return {"key": token.token_id, "secret": token.token_secret}
    if word == "proxy-delete":  # at the end: the proxy token of the live bridge is deleted at Modal too
        tokens = modal.Workspace.from_context().proxy_tokens
        gone = [t.token_id for t in tokens.list() if t.name == "uavatar-m01-live"]
        for token in gone:
            tokens.delete(token)
        return {"deleted_proxy_tokens": len(gone)}
    if word == "proxy-allow":  # the token of the key store, for the environment of our app
        modal.Workspace.from_context().proxy_tokens.allow(os.environ["UAVATAR_PROXY_KEY"], order.get("environment", "main"))
        return {"allowed": order.get("environment", "main")}
    if word == "status":  # {"call_id"}: whether a call still waits or works. Asks once and waits for nothing
        try:
            return {"state": "ended", "result": modal.FunctionCall.from_id(order["call_id"]).get(timeout=0)}
        except TimeoutError:
            return {"state": "works"}
        except Exception as e:  # noqa: BLE001 - it broke off, was stopped, or is not known any more: in each case it does not work
            return {"state": "broke off", "problem": f"{type(e).__name__}: {e}".splitlines()[0]}
    if word == "sizes":  # {"volume", "path"}: every file below it with its size, for `gpu ready`. Only a list: nothing is loaded
        try:
            return {"sizes": {e.path.strip("/"): e.size for e in _volume(order["volume"]).listdir(order["path"], recursive=True) if e.type == modal.volume.FileEntryType.FILE}}
        except Exception as e:  # noqa: BLE001 - the Volume is empty or not there
            return {"sizes": {}, "problem": type(e).__name__}
    if word == "remove":  # {"path"}: one folder of a run. What is not there is no fault
        try:
            work.remove_file(order["path"], recursive=True)
            return {"removed": order["path"]}
        except Exception as e:  # noqa: BLE001
            return {"removed": "", "problem": type(e).__name__}
    if word == "lines":  # the line of the button (modal_place.py): one question and one answer in each line, so that not every look starts a Python of its own
        print(json.dumps({"lines": "open"}), flush=True)
        for line in sys.stdin:
            asked = json.loads(line)
            try:
                said = main(asked["word"], asked["order"]) if asked["word"] in LINES else {"problem": "not a word of this line"}
            except Exception as e:  # noqa: BLE001 - the line stays open: the next question may be answered
                said = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
            print(json.dumps({"n": asked["n"], "said": said}), flush=True)
        return {"lines": "closed"}
    if word == "follow":  # {"call_id", "deadline"}: waits for a call that a lost driver started, without starting anything
        try:
            return {"result": modal.FunctionCall.from_id(order["call_id"]).get(timeout=float(order["deadline"]))}
        except Exception as e:  # noqa: BLE001 - ended, stopped or not over yet: the driver stops and proves anyway
            return {"result": {}, "problem": f"{type(e).__name__}: {e}".splitlines()[0]}
    if word == "live":  # {"run", "deadline", "ports": {name: port on this PC}}: the bridge and the tunnel stay until the caller closes the input of this program, or the wall
        with work.batch_upload(force=True) as batch:
            batch.put_file(_order_file(order), "live.json")
        with modal.enable_output(), app.run():  # not detached: if this PC goes away, Modal stops the app
            asyncio.run(_tunnel(Live().address.get_web_url() or "", order["ports"], float(order["deadline"]) + SAFE))
        return {"live": "ended"}
    asked = threading.Event()
    if word in ("card", "voice_card"):  # the worker that wants the card may be gone before it was asked for: then nobody asks for it
        threading.Thread(target=lambda: (sys.stdin.read(), asked.is_set() or os._exit(4)), daemon=True).start()
    with modal.enable_output(), app.run(detach=True):
        if word == "fill":
            return {"said": fill.with_options(timeout=int(float(order["deadline"])) + SAFE).remote(order["ids"])}  # its reservation's time, not the 3 hours of its decorator, if this driver dies
        if word == "idle":
            call = idle.spawn(float(order["deadline"]))
            print(json.dumps({"call": call.object_id}), flush=True)
            try:
                return {"result": call.get(timeout=float(order["deadline"]) + 120)}
            except Exception as e:  # noqa: BLE001 - stopped from outside: that is the point
                return {"result": {}, "problem": type(e).__name__}
        asked.set()
        call = _call(word, order)
        print(json.dumps({"call": call.object_id}), flush=True)
        return {"result": call.get(timeout=order["deadline"] + 900)}


@app.function(image=FILL, cpu=(0.25, 0.25), memory=(256, 512), timeout=600, **LIMITS)
def idle(seconds: float) -> str:
    """Only for the proof that stopping works: a container that waits, on a quarter of a core."""
    time.sleep(min(seconds, 540))
    return "waited"


def _call(word: str, order: dict):
    """The step with the options of its wall. Practice: the same functions without a GPU and with a stand-in."""
    real, deadline = order.get("gpu", False), float(order["deadline"])
    env = {"TRAINER_CLIPS": "full", "TRAINER_CALL": order.get("call", ""), "TRAINER_WHO": os.environ.get("TRAINER_WHO", "")} | ({"TRAINER_STAND_IN": "1"} if order.get("stand_in") else {}) | {k: "1" for k, on in (("TRAINER_MEASURE_RECORD", order.get("record")),
                                                                                                   ("TRAINER_MEASURE_COMPILED", order.get("compiled"))) if on} \
        | ({"TRAINER_MEASURE_ONLY": order["only"]} if order.get("only") else {}) | ({} if real else {"TRAINER_CLIPS_STAND_IN": "1", "TRAINER_FACE_STAND_IN": "1"}) | ({"TRAINER_MEASURE_QUICK": "1"} if order.get("quick") else {})
    options = dict(timeout=int(deadline) + SAFE, env=env)
    if real:
        options |= dict(gpu=GPU, cpu=CPU, memory=MEMORY)
    function = {"jobs": jobs, "measure": measure, "speaking": speaking, "speaking_try": speaking, "late": late, "late_try": late, "pictures": jobs, "talk": measure,
                "apt_try": speaking, "fast": fast, "beside": beside, "tongues": voices, "clip": jobs, "voices": voices, "card": card, "voice_card": voice_card}[word].with_options(**options)  # d's pictures of the middle are jobs too, with their own wall
    return function.spawn(order["run"], deadline, *([order.get("minutes", 10.0)] if word in ("measure", "talk", "fast", "beside") else
                                                       [float(order.get("idle", 300))] if word in ("card", "voice_card") else []))


def _order_file(order: dict) -> str:
    import tempfile

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"run": order["run"], "deadline": float(order["deadline"]), "stand_in": not order.get("gpu", False), "call": order.get("call", ""),
                   "measure": order.get("measure")}, f)
    return f.name


async def _tunnel(address: str, ports: dict[str, int], seconds: float) -> None:
    """On this PC: 127.0.0.1:<port> for each name, carried through the live bridge with the proxy token, like an SSH tunnel. It ends when the input of this
    program closes, when the container ends, or after `seconds`."""
    import aiohttp

    headers = {"Modal-Key": os.environ["UAVATAR_PROXY_KEY"], "Modal-Secret": os.environ["UAVATAR_PROXY_SECRET"]}
    over = address.replace("https://", "wss://", 1)
    loop, ended = asyncio.get_running_loop(), asyncio.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), loop.call_soon_threadsafe(ended.set)), daemon=True).start()
    async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=None, connect=900)) as http:

        async def carry(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, name: str) -> None:
            try:
                async with http.ws_connect(f"{over}/tcp/{name}", max_msg_size=0, heartbeat=20) as ws:  # the bridge waits until the port answers

                    async def up() -> None:
                        while piece := await reader.read(1 << 16):
                            await ws.send_bytes(piece)
                        await ws.close()

                    async def down() -> None:
                        async for m in ws:
                            if m.type != aiohttp.WSMsgType.BINARY:
                                break
                            writer.write(m.data)
                            await writer.drain()

                    both = [asyncio.ensure_future(up()), asyncio.ensure_future(down())]
                    await asyncio.wait(both, return_when=asyncio.FIRST_COMPLETED)
                    for task in both:
                        task.cancel()
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                pass
            finally:
                writer.close()

        servers = [await asyncio.start_server(lambda r, w, name=name: carry(r, w, name), "127.0.0.1", port) for name, port in ports.items()]
        print(json.dumps({"live": "starting", "ports": ports}), flush=True)
        began = time.monotonic()
        try:
            while True:  # the first call starts the container: it may answer "not yet" for a while
                try:
                    hold = await http.ws_connect(f"{over}/tcp/hold", heartbeat=20)
                    break
                except (aiohttp.WSServerHandshakeError, aiohttp.ClientConnectionError, asyncio.TimeoutError) as e:  # the container starts (in a: measures first)
                    status = getattr(e, "status", None)
                    print(json.dumps({"live": "waiting", "status": status or type(e).__name__}), flush=True)
                    if status in (401, 403, 404) or time.monotonic() - began > seconds or ended.is_set():
                        raise
                    await asyncio.sleep(5)
            async with hold:  # it holds the container while it is open
                print(json.dumps({"live": "open", "ports": ports}), flush=True)
                gone = asyncio.ensure_future(hold.receive())
                closed = asyncio.ensure_future(ended.wait())
                await asyncio.wait([gone, closed], timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
                for task in (gone, closed):
                    task.cancel()
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            print(json.dumps({"live": "failed", "problem": type(e).__name__, "status": getattr(e, "status", None)}), flush=True)
        finally:
            for server in servers:
                server.close()


def _download(prefix: str, to: Path) -> int:
    count = 0
    for entry in work.listdir(prefix, recursive=True):
        if entry.type != modal.volume.FileEntryType.FILE:
            continue
        target = to / Path(entry.path).relative_to(prefix)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target.with_name(target.name + ".part"), "wb") as f:
            for piece in work.read_file(entry.path):
                f.write(piece)
        os.replace(target.with_name(target.name + ".part"), target)
        count += 1
    return count


if __name__ == "__main__":
    said = main(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})
    print(json.dumps(said), flush=True)
