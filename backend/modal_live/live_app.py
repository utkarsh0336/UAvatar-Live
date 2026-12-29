"""What runs at Modal for the Live Video Call (LIVE_GPU=modal). Only a Python with the package `modal` reads this file (backend/uav_backend/modal_gpu.py starts it as a
program of its own); the website's server never imports it. NOT TRIED AT MODAL YET: the nets and the bridge are those of trainer/gpu/modal_app.py, which ran there.

    live_app.py live <order>          the container with the face server and the speech worker, and two ports on this machine that lead to them.
                                      It ends when its input closes; with it Modal ends the app and the container (not detached)
    live_app.py fill --yes            the models into the Volume, by a function without a GPU. It costs processor time and storage
    live_app.py portrait <folder> <name> --yes    <name>: the id of the avatar's profile (nancy, eitan). portrait.png, and if there are any portrait_hd.png and idle-lib/, into the Volume. Never into the image or git

Nets: at most one container, none kept warm, no retries, scaledown 2 seconds; Modal's time limit for every connection and for the start; and a watch in the container that ends
it at a fixed time of the clock, also after a restart. The one address asks for a proxy token. No key is in the image or in the container.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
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
PORTS = {"face": 8790, "speech": 8792}
BIG = Path("/big")  # the Volume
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
NETS = dict(max_containers=1, scaledown_window=2, retries=0)


def _image() -> modal.Image:
    """The two Pythons of benchmark/flashhead/pod/setup_eval.sh (they ran on a rented RTX 4090 with the Lite model), then our own code last."""
    flash = "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.0.post2/flash_attn-2.8.0.post2+cu12torch2.7cxx11abiFALSE-cp312-cp312-linux_x86_64.whl"
    pip = "bin/python -m pip install --quiet --disable-pip-version-check"
    image = (modal.Image.debian_slim(python_version="3.12").apt_install("git", "curl", "libgl1", "libglib2.0-0", "libgomp1")
             .run_commands(f"git clone --quiet {CODE[0]} /opt/face && git -C /opt/face checkout --quiet {CODE[1]}",
                           "python -m venv /opt/face-env",
                           f"/opt/face-env/{pip} torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu128",
                           f"/opt/face-env/{pip} '{flash}'",
                           "sed -e /mediapipe/d -e /gradio/d -e /nvidia-nccl/d -e /xfuser/d /opt/face/requirements.txt > /opt/face-requirements.txt",
                           f"/opt/face-env/{pip} -r /opt/face-requirements.txt xfuser==0.4.3 attrs",
                           f"/opt/face-env/{pip} --no-deps mediapipe==0.10.21 && /opt/face-env/{pip} absl-py flatbuffers sounddevice 'protobuf<5' matplotlib")
             .add_local_file(REPO / "benchmark/musetalk/pod/requirements-speech.txt", "/opt/requirements-speech.txt", copy=True)
             .run_commands("python -m venv /opt/speech-env", f"/opt/speech-env/{pip} torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128",
                           f"/opt/speech-env/{pip} -r /opt/requirements-speech.txt", "/opt/speech-env/bin/python -m pip uninstall --quiet -y onnxruntime || true",
                           f"/opt/speech-env/{pip} --force-reinstall --no-deps onnxruntime-gpu==1.23.2"))
    for name in ("benchmark/flashhead/pod/fh_stream_server.py", "benchmark/flashhead/pod/detail_hd.py", "benchmark/musetalk/pod/speech_worker.py"):
        image = image.add_local_file(REPO / name, f"/repo/live/{Path(name).name}")
    for name in ("__init__.py", "speech.py"):
        image = image.add_local_file(REPO / "backend/uav_backend" / name, f"/repo/backend/uav_backend/{name}")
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
            "--image", str(who / "portrait.png"), "--av-shift", "2", "--port", str(PORTS["face"]),
            "--avatars", str(BIG / "portraits")]  # a call may choose another one: no new container
    if (who / "portrait_hd.png").is_file():
        face += ["--hd-ref", str(who / "portrait_hd.png")]
    if (who / "idle-lib/index.json").is_file():
        face += ["--idle-lib", str(who / "idle-lib")]
    speech = ["/opt/speech-env/bin/python", "/repo/live/speech_worker.py", "--backend-src", "/repo/backend", "--models", str(BIG / "speech"),
              "--ear", os.environ.get("UAV_LIVE_EAR") or "base.en", "--port", str(PORTS["speech"])]
    return {"face": (face, "READY port"), "speech": (speech, "SPEECH READY")}


class State:
    """What the bridge tells the server: loading, ready, or failed with the last lines of the program."""

    def __init__(self) -> None:
        self.ready: set[str] = set()
        self.problem = ""

    def said(self) -> dict:
        return {"live": "failed", "problem": self.problem} if self.problem else {"live": "ready" if self.ready >= set(PORTS) else "loading"}


STATE = State()


def follow(name: str, program: subprocess.Popen, word: str, state: State) -> None:
    last: list[str] = []
    for line in program.stdout:
        print(f"{name}: {line}", end="", flush=True)
        last = [*last[-3:], line.strip()[:200]]
        if word in line:
            state.ready.add(name)
    state.problem = state.problem or f"{name} ended ({program.wait()}): {' | '.join(last)}"


def watch(end_at: float, stop, clock=time.time, sleep=time.sleep) -> None:
    while clock() < end_at:
        sleep(min(5.0, max(0.1, end_at - clock())))
    stop()


@app.cls(image=_image(), gpu=CARD, cpu=(CORES, CORES), memory=(min(32768, MEMORY), MEMORY), timeout=SECONDS, startup_timeout=min(600, SECONDS), volumes={str(BIG): volume},
         env={k: os.environ.get(k, "") for k in ("UAV_LIVE_END_AT", "UAV_LIVE_FACE", "UAV_LIVE_PORTRAIT", "UAV_LIVE_EAR")}, **NETS)
@modal.concurrent(max_inputs=32)  # every TCP connection of the tunnel is one input
class Live:
    @modal.enter()
    def begin(self) -> None:
        self.running: list[subprocess.Popen] = []
        threading.Thread(target=watch, args=(float(os.environ.get("UAV_LIVE_END_AT") or 0), self._end), daemon=True).start()  # no time given: it ends at once
        libs = ":".join(str(p) for p in sorted(Path("/opt/speech-env/lib").glob("python3*/site-packages/nvidia/*/lib")))  # as boot.sh: the ear looks for CUDA there
        try:
            for name, (words, word) in programs().items():
                p = subprocess.Popen(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", cwd="/repo/live",
                                     env=os.environ | {"PYTHONUNBUFFERED": "1", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
                                     | ({"LD_LIBRARY_PATH": libs} if name == "speech" else {}))
                self.running.append(p)
                threading.Thread(target=follow, args=(name, p, word, STATE), daemon=True).start()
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


async def tunnel(address: str, ports: dict[str, int], seconds: float, ended: asyncio.Event) -> None:
    """127.0.0.1:<port> for each name, over a WebSocket with the proxy token. It ends with `ended`, with the container, or after `seconds`."""
    import aiohttp

    headers = {"Modal-Key": os.environ["UAV_MODAL_PROXY_KEY"], "Modal-Secret": os.environ["UAV_MODAL_PROXY_SECRET"]}
    over = address.replace("http", "ws", 1).rstrip("/")
    async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=None, connect=900)) as http:

        async def carry(reader, writer, name: str) -> None:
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

        servers = [await asyncio.start_server(lambda r, w, name=name: carry(r, w, name), "127.0.0.1", port) for name, port in ports.items()]
        over_by, stop = time.monotonic() + seconds, asyncio.ensure_future(ended.wait())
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
                    say(live="waiting", status=status or type(e).__name__)
                    await asyncio.wait([stop], timeout=5)
                    continue
                async with hold:
                    while not stop.done():
                        heard = asyncio.ensure_future(hold.receive())
                        await asyncio.wait([heard, stop], timeout=max(0.1, over_by - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
                        if not heard.done():
                            heard.cancel()
                            return
                        if heard.result().type != aiohttp.WSMsgType.TEXT:
                            say(live="failed", problem="the container closed the connection")
                            return
                        say(**json.loads(heard.result().data))
        finally:
            stop.cancel()
            for s in servers:
                s.close()


async def _live(address: str, order: dict) -> None:
    ended, loop = asyncio.Event(), asyncio.get_running_loop()
    threading.Thread(target=lambda: (sys.stdin.read(), loop.call_soon_threadsafe(ended.set)), daemon=True).start()
    await tunnel(address, order["ports"], order["end_at"] - time.time(), ended)


def main(words: list[str]) -> int:
    if words[:1] == ["live"] and len(words) == 2:
        order = json.loads(words[1])
        say(live="starting")
        with app.run():  # not detached: if this program or its machine goes away, Modal ends the app
            asyncio.run(_live(Live().address.get_web_url() or "", order))
        return 0
    if words[-1:] != ["--yes"]:
        print(__doc__)
        return 2
    if words[0] == "fill":
        with app.run():
            say(gib=fill.remote())
        return 0
    if words[0] == "portrait" and len(words) == 4:
        folder, to = Path(words[1]), f"portraits/{words[2]}"
        with volume.batch_upload(force=True) as batch:
            for file in ("portrait.png", "portrait_hd.png"):
                if file == "portrait.png" or (folder / file).is_file():
                    batch.put_file(folder / file, f"{to}/{file}")
            if (folder / "idle-lib").is_dir():
                batch.put_directory(folder / "idle-lib", f"{to}/idle-lib")
        say(uploaded=to)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
