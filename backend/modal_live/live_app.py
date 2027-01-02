"""What runs at Modal for the Live Video Call (LIVE_GPU=modal). Only a Python with the package `modal` reads this file (backend/uav_backend/modal_gpu.py starts it as a
program of its own); the website's server never imports it. It ran at Modal on 29 and 30 December 2026, started from the owner's laptop, never from a server.
The nets and the bridge are those of trainer/gpu/modal_app.py.

    live_app.py live <order>          the container with the face server and the speech worker, and two ports on this machine that lead to them.
                                      It ends when its input closes; with it Modal ends the app and the container (not detached)
    live_app.py build --yes           only the images, so that the first start does not wait for them. No GPU. `fill` builds them too
    live_app.py fill --yes            the models into the Volume, by a function without a GPU. It costs processor time and storage
    live_app.py portrait <folder> <name> --yes    <name>: the id of the avatar's profile (nancy, eitan). portrait.png, and if there are any portrait_serious.png, portrait_hd.png and idle-lib/, into the Volume. Never into the image or git
    live_app.py ear <folder whisper> <name> --yes    small or small.en, our own copy with its checksums compared, into the Volume: only for the comparison of ears (ears.py), no call uses it

The settings are in the environment (UAV_LIVE_...); `python -m uav_backend.modal_gpu build|fill|portrait` gives this program those of the server, so that both mean the same image.

Nets: at most one container, none kept warm, no retries, scaledown 2 seconds; Modal's time limit for every connection and for the start; and a watch in the container that ends
it at a fixed time of the clock, also after a restart. A start is paid once: the container that Modal puts in the place of a lost one loads nothing and says so.
The one address asks for a proxy token. No key is in the image or in the container.

What the start says, one JSON a line: {"live": "starting" | "waiting" | "loading" | "compiling" | "ready" | "failed", "parts": {name: seconds}}. The parts: app (Modal's list of
functions, the files), container (asked for until it speaks), then in it unpacking, loading, compiling or warming and recording, packing, clips for the face, and beside them speech.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import modal

HERE = Path(__file__).resolve()
REPO = HERE.parents[2] if len(HERE.parents) > 2 else Path("/repo")  # in the container the file stands alone
NAME = os.environ.get("UAV_LIVE_APP", "uavatar-live-gpu")
CARD = os.environ.get("UAV_LIVE_CARD", "RTX-PRO-6000")
CORES = float(os.environ.get("UAV_LIVE_CPU", "4"))
MEMORY = int(float(os.environ.get("UAV_LIVE_MEMORY_GIB", "48")) * 1024)
SECONDS = int(os.environ.get("UAV_LIVE_SECONDS", "600"))  # the longest life
FAST = os.environ.get("UAV_LIVE_FAST", "")  # the makers' faster way of the face: "", "no-fp8" or "all" (fh_stream_server.py --fast)
LANGUAGES = os.environ.get("UAV_LIVE_LANGUAGES", "")  # the ear for English, Hindi, Hebrew and Spanish (speech_worker.py --languages): "" none, "large-v3-turbo", or "small"
METER = os.environ.get("UAV_LIVE_METER") == "1"  # only for a measuring run (trainer/gpu/call_try.py): one port more says how much of the card is in use, one compares ears and speaks with VoxCPM2. Never in a call
PORTS = {"face": 8790, "speech": 8792} | ({"card": 8794, "ears": 8796} if METER else {})
BIG = Path("/big")  # the Volume
VOICE = Path("/voice")  # the Volume of the trainer, where VoxCPM2 lies. Only read, and only in a measuring run
HOME = Path("/repo/live")  # where the programs lie in the image
HEAD, EAR = ("Soul-AILab/SoulX-FlashHead-1_3B", "74d81686a7bd750b276ec1ade295bc4077c5868a"), ("facebook/wav2vec2-base-960h", "22aad52d435eb6dbaf354bdad9b0da84ce7d6156")
CODE = ("https://github.com/Soul-AILab/SoulX-FlashHead", "8ca0f753181ec972eb6eff8455638f0878a74317")  # Apache 2.0
KOKORO, WHISPER = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0", "https://huggingface.co/Systran/faster-whisper-base.en/resolve/main"
TURBO = "https://huggingface.co/deepdml/faster-whisper-large-v3-turbo-ct2/resolve/4df90f75321148c3a29a9e2351b7ddf8f5b115a8"  # MIT
SPEECH = {  # the files and checksums of deploy/hostinger/Dockerfile
    "kokoro/kokoro-v1.0.onnx": (KOKORO, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
    "kokoro/voices-v1.0.bin": (KOKORO, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    "whisper/base.en/config.json": (WHISPER, "f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb"),
    "whisper/base.en/model.bin": (WHISPER, "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef"),
    "whisper/base.en/tokenizer.json": (WHISPER, "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df"),
    "whisper/base.en/vocabulary.txt": (WHISPER, "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf"),
    "whisper/large-v3-turbo/config.json": (TURBO, "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
    "whisper/large-v3-turbo/model.bin": (TURBO, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
    "whisper/large-v3-turbo/preprocessor_config.json": (TURBO, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
    "whisper/large-v3-turbo/tokenizer.json": (TURBO, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    "whisper/large-v3-turbo/vocabulary.json": (TURBO, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
}

app = modal.App(NAME)
volume = modal.Volume.from_name("uavatar-live-models", create_if_missing=True, version=2)
# Only for a measuring run, which starts from the owner's PC: these files are not in the image of the website's server, and a call does not ask for them
VOICE_CODE = tuple(Path("benchmark") / "voices" / f"{n}.py" for n in ("__init__", "manners_speak", "manners_measure", "sound", "voxcpm_first")) + tuple(Path("trainer") / "steps" / f"{n}.py" for n in ("voice_program", "voice_loop"))
NETS = dict(max_containers=1, scaledown_window=2, retries=0)
ROUTE = {"routing_region": r} if (r := os.environ.get("UAV_LIVE_ROUTE", "")) not in ("", "us-east") else {}  # each start is an app of its own, so it may change from start to start


def _same(file: Path) -> Path:
    """The same bytes from every checkout. Modal knows an image by the bytes of its files: when only the line ends of one were others (LF, not CRLF), it built everything anew,
    and on 31 December 2026 a caller waited 3.5 minutes for nothing. CRLF, because the images that lie at Modal were built with it; pip reads both.
    The permissions count too: with 664 (a bundle made by `git archive`) the server built everything anew, with 644 it is there after 9 s. Windows always says 644."""
    if not file.is_file():  # in the container, which reads this file too
        return file
    there = file.read_bytes()
    want = there.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if there == want and (os.name == "nt" or file.stat().st_mode & 0o7777 == 0o644):
        return file
    to = Path(tempfile.mkdtemp(prefix="uav-live-")) / file.name
    to.write_bytes(want)
    to.chmod(0o644)
    return to


def _image(fast: str = FAST) -> modal.Image:
    """The two Pythons of benchmark/flashhead/pod/setup_eval.sh (they ran on a rented RTX 4090 with the Lite model), then our own code last.
    `fast`: the Python of the face is then the one that was measured, trainer/requirements-face-fast.txt: torch 2.9.1, because vLLM 0.14.0 was built for it, and that vLLM is the
    last one with the 8 bit under the name that the makers' code asks for. Also for "no-fp8": its 26.3 pictures a second were measured with this torch, not with 2.7.1.
    flash-attn, xfuser and mediapipe are not in it; the face server puts empty ones in their place."""
    flash = "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/flash_attn-2.8.0.post2+cu12torch2.7cxx11abiFALSE-cp312-cp312-linux_x86_64.whl"
    pip = "bin/python -m pip install --quiet --disable-pip-version-check"
    image = (modal.Image.debian_slim(python_version="3.12").apt_install("git", "curl", "libgl1", "libglib2.0-0", "libgomp1")
             .run_commands(f"git clone --quiet {CODE[0]} /opt/face && git -C /opt/face checkout --quiet {CODE[1]}", "python -m venv /opt/face-env"))
    if fast:
        image = (image.add_local_file(_same(REPO / "trainer/requirements-face-fast.txt"), "/opt/requirements-face-fast.txt", copy=True)
                 .run_commands(f"/opt/face-env/{pip} -r /opt/requirements-face-fast.txt"))
    else:
        image = image.run_commands(f"/opt/face-env/{pip} torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128",
                                   f"/opt/face-env/{pip} '{flash}'",
                                   "sed -e /mediapipe/d -e /gradio/d -e /nvidia-nccl/d -e /xfuser/d /opt/face/requirements.txt > /opt/face-requirements.txt",
                                   f"/opt/face-env/{pip} -r /opt/face-requirements.txt xfuser==0.4.3 attrs",
                                   f"/opt/face-env/{pip} --no-deps mediapipe==0.10.21 && /opt/face-env/{pip} absl-py flatbuffers sounddevice 'protobuf<5' matplotlib")
    image = (image.add_local_file(_same(REPO / "benchmark/musetalk/pod/requirements-speech.txt"), "/opt/requirements-speech.txt", copy=True)
             .run_commands("python -m venv /opt/speech-env", f"/opt/speech-env/{pip} torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128",
                           f"/opt/speech-env/{pip} -r /opt/requirements-speech.txt", "/opt/speech-env/bin/python -m pip uninstall --quiet -y onnxruntime || true",
                           f"/opt/speech-env/{pip} --force-reinstall --no-deps onnxruntime-gpu==1.23.2"))
    # the pictures as one H.264 stream (--wire h264). Last, so that the large parts above stay as they are. Without x264 the build ends here, where no card costs anything
    image = image.run_commands(f"/opt/face-env/{pip} av==19.0.2", "/opt/face-env/bin/python -c \"import av; av.CodecContext.create('libx264', 'w')\"")
    if METER:  # the Python of VoxCPM2, as trainer/gpu/modal_app.py makes it. Also before our own code, and no card waits for it
        image = (image.add_local_file(_same(REPO / "trainer" / "requirements-voxcpm.txt"), "/opt/requirements-voxcpm.txt", copy=True)
                 .run_commands("python -m venv /opt/voxcpm-env", f"/opt/voxcpm-env/{pip} -r /opt/requirements-voxcpm.txt",
                               f"sed -n 's/^# alone: //p' /opt/requirements-voxcpm.txt | tr -d '\\r' | xargs -r /opt/voxcpm-env/{pip} --no-deps"))
        for name in VOICE_CODE:
            image = image.add_local_file(REPO / name, f"/repo/{name.as_posix()}")
    for name in ("benchmark/flashhead/pod/fh_stream_server.py", "benchmark/flashhead/pod/detail_hd.py", "benchmark/musetalk/pod/speech_worker.py"):
        image = image.add_local_file(REPO / name, f"/repo/live/{Path(name).name}")
    speech = ["__init__.py", "speech.py", "voices.py", "voice_choice.py"]
    for name in speech + [n for n in ("speakable.py", "interim.py", "language.py", "language_words.json") if (REPO / "backend/uav_backend" / n).is_file()]:  # Hindi words as sounds; a server whose image does not hold that file starts its calls as before
        image = image.add_local_file(REPO / "backend/uav_backend" / name, f"/repo/backend/uav_backend/{name}")
    for name in ("card_meter.py", "ears.py") if METER else ():
        image = image.add_local_file(HERE.with_name(name), f"/repo/live/{name}")
    return image


# --- the models, without a GPU ---
@app.function(image=modal.Image.debian_slim(python_version="3.12").pip_install("huggingface_hub==0.36.2"), cpu=(2.0, 2.0), memory=(2048, 4096), timeout=3600,
              volumes={str(BIG): volume}, **NETS)
def fill() -> dict:
    """Pinned versions. Every large file is compared with its checksum. Model_Lite and VAE_LTX (another licence) are never loaded."""
    import hashlib
    import urllib.request

    from huggingface_hub import HfApi, snapshot_download

    def sha(file: Path) -> str:
        with open(file, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()

    for (repo, revision), folder, want in ((HEAD, "face", ["Model_Pro/*", "VAE_Wan/*", "config.json", "model_index.json", "README.md"]),
                                           (EAR, "ear", ["model.safetensors", "*config.json"])):
        snapshot_download(repo, revision=revision, allow_patterns=want, local_dir=BIG / folder)
        for f in HfApi().model_info(repo, revision=revision, files_metadata=True).siblings:
            there = BIG / folder / f.rfilename
            if f.lfs and there.is_file() and sha(there) != f.lfs.sha256:
                there.unlink()
                raise RuntimeError(f"{f.rfilename}: another checksum than its page says")
        volume.commit()
    for name, (where, want) in SPEECH.items():
        file = BIG / "speech" / name
        if not (file.is_file() and sha(file) == want):
            file.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(f"{where}/{file.name}", file)
            if sha(file) != want:
                file.unlink()
                raise RuntimeError(f"{name}: another checksum than expected")
    volume.commit()
    return {part: round(sum(f.stat().st_size for f in (BIG / part).rglob("*") if f.is_file()) / 2**30, 2) for part in ("face", "ear", "speech")}


# --- the container of the call ---
def programs() -> dict[str, tuple[list[str], str]]:
    """Each program, and the word in its log that says it is ready."""
    who = BIG / "portraits" / os.environ["UAV_LIVE_PORTRAIT"]
    if os.environ.get("UAV_LIVE_FACE", "flashhead-pro") != "flashhead-pro":
        raise RuntimeError("this face is not built")
    if not (who / "portrait.png").is_file():
        raise RuntimeError("the portrait is not in the Volume")
    face = ["/opt/face-env/bin/python", "/repo/live/fh_stream_server.py", "--model-type", "pro", "--code", "/opt/face", "--ckpt", str(BIG / "face"), "--wav2vec", str(BIG / "ear"),
            "--image", str(who / "portrait.png"), "--av-shift", "2", "--port", str(PORTS["face"]), "--overlap",
            "--threads", str(max(4, int(2 * CORES) - 2)),  # Modal's core has two threads
            "--jpeg-q", "85",  # 6.5 megabits a second to the server instead of 9.2 at 92 (measured on a film of this face)
            "--cache-idle-chunks", "4",  # only for an avatar without listening clips: 4.5 s of his own silence, so that the card is free while he listens
            "--avatars", str(BIG / "portraits")]  # a call may choose another one: no new container
    if os.environ.get("UAV_LIVE_WIRE") == "h264":
        face += ["--wire", "h264"]  # about 1 megabit a second; without H.264 in this Python the server says so and sends JPEG
    if FAST:
        face += ["--fast", FAST]
    if os.environ.get("UAV_LIVE_KEEP") == "1":
        face += ["--compiled", str(BIG / "compiled")]
    if (who / "portrait_hd.png").is_file():
        face += ["--hd-ref", str(who / "portrait_hd.png")]
    if (who / "idle-lib/index.json").is_file():
        face += ["--idle-lib", str(who / "idle-lib")]
    speech = ["/opt/speech-env/bin/python", "/repo/live/speech_worker.py", "--backend-src", "/repo/backend", "--models", str(BIG / "speech"),
              "--ear", os.environ.get("UAV_LIVE_EAR") or "base.en", "--port", str(PORTS["speech"])]
    if LANGUAGES:  # "small" is the worker's own way back when the larger one is missing; it has to lie on the Volume for that (the word `ear`)
        speech += ["--languages", LANGUAGES]
    measure = {"card": ([sys.executable, "/repo/live/card_meter.py", str(PORTS["card"])], "METER READY"),
               "ears": (["/opt/speech-env/bin/python", "/repo/live/ears.py", str(PORTS["ears"]), "--models", str(BIG / "speech/whisper"), "--backend-src", "/repo/backend",
                         "--voice", str(VOICE / "VoxCPM2")], "EARS READY")} if METER else {}
    return {"face": (face, "READY port"), "speech": (speech, "SPEECH READY")} | measure


class State:
    """What the bridge tells the server: loading, compiling, ready, or failed with the last lines of the program; and the seconds of every part that is over."""

    def __init__(self) -> None:
        self.ready: set[str] = set()
        self.problem, self.now = "", ""
        self.parts: dict[str, float] = {}

    def said(self) -> dict:
        if self.problem:
            return {"live": "failed", "problem": self.problem}
        return {"live": "ready" if self.ready >= set(PORTS) else "compiling" if self.now == "compiling" else "loading", "parts": dict(self.parts),
                "at": f"{os.environ.get('MODAL_CLOUD_PROVIDER', '')} {os.environ.get('MODAL_REGION', '')}".strip()}  # where Modal put the container: the way there is a part of every answer


STATE = State()


def follow(name: str, program: subprocess.Popen, word: str, state: State, packed=lambda: None, clock=time.monotonic) -> None:
    """The log of one program. The face says "STEP <part>" when a part begins; the other one is one part with its own name. `packed`: a new pack is written."""
    last: list[str] = []
    part, since = "loading" if name == "face" else name, clock()
    for line in program.stdout:
        print(f"{name}: {line}", end="", flush=True)
        last = [*last[-3:], line.strip()[:200]]
        step = line.partition(" STEP ")[2].strip()
        if name not in state.ready and (step or word in line):
            state.parts[part] = round(state.parts.get(part, 0) + clock() - since, 1)
            if part == "packing":
                packed()
            part, since = step, clock()
            if step:
                state.now = step
            else:
                state.ready.add(name)
    state.problem = state.problem or f"{name} ended ({program.wait()}): {' | '.join(last)}"


def commit() -> None:
    """Modal also writes by itself every few seconds; this is for a container that ends the next moment."""
    try:
        volume.commit()
    except Exception as e:  # noqa: BLE001 - the call goes on; the next start compiles again at the worst
        print(f"the Volume was not written: {type(e).__name__}", flush=True)


def first_time(start: str, book: Path) -> bool:
    """False when this start was here before: Modal took its container away and gives the work to a new one (its guide to preemption; it cannot be turned off for a GPU)."""
    try:
        if book.read_text("utf-8") == start:
            return False
    except OSError:
        pass
    book.parent.mkdir(parents=True, exist_ok=True)
    book.write_text(start, "utf-8")
    commit()
    return True


def watch(end_at: float, stop, clock=time.time, sleep=time.sleep) -> None:
    while clock() < end_at:
        sleep(min(5.0, max(0.1, end_at - clock())))
    stop()


@app.cls(image=_image(), gpu=CARD, cpu=(CORES, CORES), memory=(min(32768, MEMORY), MEMORY), timeout=SECONDS, startup_timeout=min(600, SECONDS),
         volumes={str(BIG): volume} | ({str(VOICE): modal.Volume.from_name("uavatar-models", create_if_missing=True, version=2)} if METER else {}),
         env={k: os.environ.get(k, "") for k in ("UAV_LIVE_START", "UAV_LIVE_END_AT", "UAV_LIVE_FACE", "UAV_LIVE_FAST", "UAV_LIVE_WIRE", "UAV_LIVE_KEEP", "UAV_LIVE_PORTRAIT", "UAV_LIVE_EAR", "UAV_LIVE_LANGUAGES",
                                                 "UAV_LIVE_APP", *(["UAV_LIVE_METER"] if METER else []))} | {"UAV_LIVE_CPU": str(CORES)}, **NETS, **ROUTE)
@modal.concurrent(max_inputs=32)  # every TCP connection of the tunnel is one input
class Live:
    @modal.enter()
    def begin(self) -> None:
        self.running: list[subprocess.Popen] = []
        threading.Thread(target=watch, args=(float(os.environ.get("UAV_LIVE_END_AT") or 0), self._end), daemon=True).start()  # no time given: it ends at once
        libs = ":".join(str(p) for p in sorted(Path("/opt/speech-env/lib").glob("python3*/site-packages/nvidia/*/lib")))  # as boot.sh: the ear looks for CUDA there
        try:
            if not first_time(os.environ.get("UAV_LIVE_START", ""), BIG / "starts" / NAME):
                raise RuntimeError("Modal took the container of this start away and began a second one: it is not paid twice")
            for name, (words, word) in programs().items():
                # The face as it was measured, without expandable_segments: the card has room enough
                p = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", cwd=HOME,
                                     env=os.environ | {"PYTHONUNBUFFERED": "1", "DO_NOT_TRACK": "1", "HF_HUB_DISABLE_TELEMETRY": "1"} | ({"LD_LIBRARY_PATH": libs} if name in ("speech", "ears") else {}))
                self.running.append(p)
                threading.Thread(target=follow, args=(name, p, word, STATE, commit), daemon=True).start()
        except (OSError, RuntimeError) as e:
            STATE.problem = str(e)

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


async def bridge(scope, receive, send, ports=PORTS, state=STATE) -> None:
    """/tcp/<name>: the bytes of one TCP connection to a port in this container. /tcp/hold: holds the container and says when it is ready. Nothing else answers."""
    if scope["type"] == "lifespan":
        while (await receive())["type"] != "lifespan.shutdown":
            await send({"type": "lifespan.startup.complete"})
        await send({"type": "lifespan.shutdown.complete"})
        return
    name = scope.get("path", "").removeprefix("/tcp/")
    if scope["type"] != "websocket":
        await send({"type": "http.response.start", "status": 404, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"Only the live bridge is here."})
        return
    await receive()  # websocket.connect
    if name == "hold":
        await send({"type": "websocket.accept"})
        gone = asyncio.ensure_future(_until_closed(receive))
        last = None
        while not gone.done():
            if (said := state.said()) != last:
                await send({"type": "websocket.send", "text": json.dumps(said)})
                last = said
            await asyncio.wait([gone], timeout=1)
        return
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", ports[name])
    except (KeyError, OSError):
        await send({"type": "websocket.close", "code": 1013})
        return
    await send({"type": "websocket.accept"})

    async def up() -> None:
        while (message := await receive())["type"] == "websocket.receive":
            writer.write(message.get("bytes") or b"")
            await writer.drain()

    async def down() -> None:
        while piece := await reader.read(1 << 16):
            await send({"type": "websocket.send", "bytes": piece})
        await send({"type": "websocket.close", "code": 1000})

    try:
        await _first_of(up(), down())
    finally:
        writer.close()


async def _until_closed(receive) -> None:
    while (await receive())["type"] == "websocket.receive":
        pass


async def _first_of(*work) -> None:
    tasks = [asyncio.ensure_future(w) for w in work]
    await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


# --- on the server: the two local ports ---
def say(**what) -> None:
    print(json.dumps(what), flush=True)


TRIES = 3  # to reach the container. The trainer's bridge was once held for 191 s by one request until its container spoke, so more than a few answers "no" are a container that breaks


async def tunnel(address: str, ports: dict[str, int], seconds: float, ended: asyncio.Event, parts: dict[str, float] | None = None) -> None:
    """127.0.0.1:<port> for each name, over a WebSocket with the proxy token. It ends with `ended`, with the container, or after `seconds`.
    Only the line "hold" starts a container: the ports carry nothing before it is there and after it is gone, so nothing starts a second one."""
    import aiohttp

    headers = {"Modal-Key": os.environ["UAV_MODAL_PROXY_KEY"], "Modal-Secret": os.environ["UAV_MODAL_PROXY_SECRET"]}
    over = address.replace("http", "ws", 1).rstrip("/")
    async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=None, connect=900)) as http:

        async def carry(reader, writer, name: str) -> None:
            if not there.is_set():
                return writer.close()
            try:
                async with http.ws_connect(f"{over}/tcp/{name}", max_msg_size=0, heartbeat=20) as ws:

                    async def up() -> None:
                        while piece := await reader.read(1 << 16):
                            await ws.send_bytes(piece)

                    async def down() -> None:
                        async for m in ws:
                            if m.type != aiohttp.WSMsgType.BINARY:
                                break
                            writer.write(m.data)
                            await writer.drain()

                    await _first_of(up(), down())
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                pass
            finally:
                writer.close()

        there = asyncio.Event()
        servers = [await asyncio.start_server(lambda r, w, name=name: carry(r, w, name), "127.0.0.1", port) for name, port in ports.items()]
        asked, tries = time.monotonic(), 0
        over_by, stop = asked + seconds, asyncio.ensure_future(ended.wait())
        try:
            while not stop.done() and time.monotonic() < over_by:  # the first call starts the container; Modal may say "not yet" for a while
                ask = asyncio.ensure_future(http.ws_connect(f"{over}/tcp/hold", heartbeat=20))
                await asyncio.wait([ask, stop], timeout=max(0.1, over_by - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
                if not ask.done():
                    ask.cancel()
                    return
                try:
                    hold = ask.result()
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    status = getattr(e, "status", None)
                    if status in (401, 403, 404):
                        say(live="failed", problem=f"the address answers {status}" + (": is the proxy token allowed?" if status != 404 else ""))
                        return
                    tries += not isinstance(e, aiohttp.ClientConnectorError)  # no connection to Modal at all: nothing was started
                    if tries >= TRIES:
                        say(live="failed", problem=f"the container cannot be reached: {status or type(e).__name__}, {tries} times")
                        return
                    say(live="waiting", status=status or type(e).__name__)
                    await asyncio.wait([stop], timeout=5)
                    continue
                async with hold:
                    there.set()
                    before = (parts or {}) | {"container": round(time.monotonic() - asked, 1)}
                    while not stop.done():
                        heard = asyncio.ensure_future(hold.receive())
                        await asyncio.wait([heard, stop], timeout=max(0.1, over_by - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
                        if not heard.done():
                            heard.cancel()
                            return
                        if heard.result().type != aiohttp.WSMsgType.TEXT:
                            say(live="failed", problem="the container closed the connection")
                            return
                        said = json.loads(heard.result().data)
                        say(**said | ({"parts": before | said["parts"]} if "parts" in said else {}))
        finally:
            there.clear()
            stop.cancel()
            for s in servers:
                s.close()


async def _live(address: str, order: dict, parts: dict[str, float]) -> None:
    ended, loop = asyncio.Event(), asyncio.get_running_loop()

    def wait() -> None:
        sys.stdin.read()
        with contextlib.suppress(RuntimeError):  # the container ended first: the loop is closed already, and nobody waits for this word
            loop.call_soon_threadsafe(ended.set)
    threading.Thread(target=wait, daemon=True).start()
    await tunnel(address, order["ports"], order["end_at"] - time.time(), ended, parts)


def main(words: list[str]) -> int:
    if words[:1] == ["live"] and len(words) == 2:
        order = json.loads(words[1])
        say(live="starting")
        began = time.monotonic()
        with app.run():  # not detached: if this program or its machine goes away, Modal ends the app
            asyncio.run(_live(Live().address.get_web_url() or "", order, {"app": round(time.monotonic() - began, 1)}))
        return 0
    if words[-1:] != ["--yes"]:
        print(__doc__)
        return 2
    if words[0] == "build":
        began = time.monotonic()
        with modal.enable_output(), app.run():
            say(built=round(time.monotonic() - began, 1), face=FAST or "as before")
        return 0
    if words[0] == "fill":
        with app.run():
            say(gib=fill.remote())
        return 0
    if words[0] == "portrait" and len(words) == 4:
        folder, to = Path(words[1]), f"portraits/{words[2]}"
        with volume.batch_upload(force=True) as batch:
            for file in ("portrait.png", "portrait_serious.png", "portrait_hd.png"):
                if file == "portrait.png" or (folder / file).is_file():
                    batch.put_file(folder / file, f"{to}/{file}")
            if (folder / "idle-lib").is_dir():
                batch.put_directory(folder / "idle-lib", f"{to}/idle-lib")
        say(uploaded=to)
        return 0
    if words[0] == "ear" and len(words) == 4:  # our own copy of an ear that is only compared (ears.py). fill() does not know it: no call uses it yet
        from ears import FILES, wrong
        folder, name = Path(words[1]), words[2]
        if name not in FILES or (why := wrong(folder, name)):
            say(problem=why if name in FILES else f"no ear {name} is known here")
            return 1
        with volume.batch_upload(force=True) as batch:
            for file in FILES[name]:
                batch.put_file(folder / name / file, f"speech/whisper/{name}/{file}")
        say(uploaded=f"speech/whisper/{name}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
