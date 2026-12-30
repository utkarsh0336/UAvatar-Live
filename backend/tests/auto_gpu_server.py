"""The real server with public calls and LIVE_GPU=modal, for frontend/scripts/verify-auto-gpu.mjs: does the GPU start with a call, and end with it?

    python -m tests.auto_gpu_server <port> <dist> <seconds of a call> <seconds until the GPU is ready>

Real: the page, the server, modal_gpu.py with its ledger, its reaper and its programs. Made up: Modal. This file is also the program in the place of modal_live/live_app.py and
of Modal's command line: it writes down when the container would begin and end. No key, no network, no GPU. The face is a plain test picture. Only Jarvis (eitan) has a live face.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

BOOK = Path(os.environ.get("AUTO_GPU_BOOK", "."))  # a folder: `up` is there while the container runs, `book` holds a line for each beginning and end


def note(what: str) -> None:
    with open(BOOK / "book", "a", encoding="utf-8") as f:
        f.write(f"{what} {time.time():.2f}\n")


def container(order: dict) -> None:
    """In the place of live_app.py: it holds the container until its input closes."""
    import socketserver
    import struct

    from tests.visitors_server import pictures
    from uav_backend.local_video_fixture import start_fixture

    def say(**what) -> None:
        print(json.dumps(what), flush=True)

    class Speech(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            while head := self.rfile.read(4):
                self.rfile.read(struct.unpack("<I", head)[0])
                body = json.dumps({"device": "stand-in"}).encode()
                self.wfile.write(struct.pack("<I", len(body) + 1) + b"P" + body)
    (BOOK / "up").touch()
    note("on")
    say(live="starting")
    over = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), over.set()), daemon=True).start()
    say(live="loading", parts={})
    if not over.wait(float(os.environ["AUTO_GPU_BOOT_S"])):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            pictures(Path(d))
            face = start_fixture(Path(d))
        socketserver.ThreadingTCPServer.allow_reuse_address = True
        there = socketserver.ThreadingTCPServer(("127.0.0.1", order["ports"]["face"]), face.RequestHandlerClass)
        there.daemon_threads, there.frames = True, face.frames
        speech = socketserver.ThreadingTCPServer(("127.0.0.1", order["ports"]["speech"]), Speech)
        speech.daemon_threads = True
        for s in (there, speech):
            threading.Thread(target=s.serve_forever, daemon=True).start()
        say(live="ready", parts={"loading": float(os.environ["AUTO_GPU_BOOT_S"])})
        over.wait()
    (BOOK / "up").unlink()
    note("off")
    os._exit(0)


def main() -> None:
    from unittest.mock import patch

    from tests.visitors_server import HEARD, Ear, Voice, visitor
    from uav_backend.config import Settings
    from uav_backend.llm import FixtureLLM
    from uav_backend.server import App, serve
    port, dist, seconds, boot = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        book = Path(d)
        for folder in ("spm", "gpu", "modal"):
            (book / folder).mkdir()
        (book / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
        (book / "modal" / "__main__.py").write_text(  # `python -m modal app list --json`
            "import json, os, sys\nfrom pathlib import Path\nup = Path(os.environ['AUTO_GPU_BOOK'], 'up').exists()\n"
            "print(json.dumps([{'app_id': 'ap-1', 'description': 'auto-gpu-test', 'state': 'ephemeral' if up else 'stopped'}] if sys.argv[1] == 'app' else []))\n", "utf-8")
        made_up = {"MODAL_TOKEN_ID": "ak-madeupmadeup1", "MODAL_TOKEN_SECRET": "as-madeupmadeup2", "UAV_MODAL_PROXY_KEY": "wk-madeupmadeup3", "UAV_MODAL_PROXY_SECRET": "ws-madeupmadeup4"}
        limits = {"CARD_PER_S": "0.000842", "CPU_CORE_PER_S": "0.0000131", "MEMORY_GIB_PER_S": "0.00000222", "DAY_CAP_USD": "50", "MONTH_CAP_USD": "50", "MAX_STARTS_PER_DAY": "20",
                  "MAX_CALLS_PER_DAY": "20", "MAX_POD_MINUTES": "10", "BOOT_TIMEOUT_S": "120", "APPROVED_UNTIL": "2099-12-31", "PORTRAIT": "eitan", "KEY_DIR": str(book / "gpu"),
                  "MODAL_APP": "auto-gpu-test", "LOCAL_PORT": str(port + 20), "LOCAL_SPEECH_PORT": str(port + 21), "EAR": "cpu", "VOICE": "cpu",
                  "MODAL_PYTHON": sys.executable, "APP_FILE": __file__}
        env = {k: v for k, v in os.environ.items() if not k.startswith(("LIVE_", "MODAL_", "UAV_MODAL"))} | made_up | {f"LIVE_GPU_{k}": v for k, v in limits.items()} | {
            "SPEECH_KEEP_WARM_S": "0", "AUTO_GPU_BOOK": d, "AUTO_GPU_BOOT_S": boot, "PYTHONPATH": os.pathsep.join([d, str(Path(__file__).parents[1]), os.environ.get("PYTHONPATH", "")])}
        with patch.dict(os.environ, env, clear=True):
            app = App(Settings(port=port, knowledge="spm", knowledge_dir=d, static_dir=dist, media_dir="", trust_proxy=True, public_calls=True, public_call_s=seconds, live_gpu="modal",
                               visitors_file=str(book / "visitors.json"), costs_file=str(book / "costs.jsonl")), Ear(), Voice(), FixtureLLM(0, 0, "It is a nice day."))
            app.visitors.gap_s = 0
            srv = serve(app.settings, app, {f"http://127.0.0.1:{port + n}" for n in range(6)})
            for n in range(1, 6):
                visitor(port + n, port, f"203.0.113.{n}")
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            print("ready", flush=True)
            for line in io.TextIOWrapper(sys.stdin.buffer, "utf-8"):
                if line.startswith("!book"):
                    lines = (book / "book").read_text("utf-8").split("\n")[:-1] if (book / "book").exists() else []
                    pods = app.live_provider.m.ledger.pods
                    print("book " + json.dumps({"folder": d, "lines": lines, "up": (book / "up").exists(), "ledger": [[p["reason"], p["end"]] for p in pods]}), flush=True)
                else:
                    HEARD.append(line.strip())
            srv.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["live"]:
        sys.path.insert(0, str(Path(__file__).parents[1]))
        container(json.loads(sys.argv[2]))
    else:
        main()
