"""The expressive voice (VoxCPM2, trainer/steps/voice_program.py) on the rented card, spoken to from this PC as if it ran here. Switched off: a class gets it only with
TRAINER_CLASS_VOICE=1, and that only after the measurement beside the live face was good (trainer/gpu/beside.py). Nobody knows before that whether both fit on one card.

    python voice_door.py serve --port 8804          on the card: opens the door when the model is loaded ("VOICE READY on 127.0.0.1:8804")
    python voice_door.py through 127.0.0.1:<port>   on this PC: speaks on its input and output exactly like voice_program.py, so it can stand in its place

A line to the door is a line of voice_program.py. The files that it names (`like`, `addon`) lie on this PC: they go over once, under the checksum of what is in them. A training
does not go through here. One sentence after the other, as the program itself does it; the whole sentence comes back, not its beginning.
`serve --drawn`: for the tests, a tone for every word. It is no voice.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import wave
from io import BytesIO
from pathlib import Path

FILES = ("like", "addon")
MOST = 200 << 20  # bytes of one line: an add-on with its letters


class Voice:
    """voice_program.py, one question after the other."""

    def __init__(self, command: list) -> None:
        self.lock = threading.Lock()
        self.program = subprocess.Popen([str(c) for c in command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.ready = json.loads(self.program.stdout.readline() or "{}")
        if not self.ready.get("ready"):
            raise RuntimeError("the program of the voice did not begin")

    def ask(self, question: dict) -> dict:
        with self.lock:
            self.program.stdin.write(json.dumps(question) + "\n")
            self.program.stdin.flush()
            said = self.program.stdout.readline()
        if not said:
            raise RuntimeError("the program of the voice ended")
        return json.loads(said)

    def end(self) -> None:
        self.program.kill()
        self.program.wait()
        for pipe in (self.program.stdin, self.program.stdout):
            try:
                pipe.close()
            except OSError:
                pass


class Drawn:
    """A tone of a quarter of a second for every word, with the form of the real answers."""

    ready = {"ready": True, "gpu": "", "memory_gb": 0.0, "stand_in": True}

    def ask(self, question: dict) -> dict:
        words, out = str(question.get("say", "")).split(), BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(n * 0.03))) for n in range(12000 * len(words))))
        return {"wav": base64.b64encode(out.getvalue()).decode(), "seconds": round(len(words) * 0.25, 3), "made": 0.0, "took": 0.0, "heard": " ".join(words), "understood": 1.0, "missing": [],
                "words": [[w, n * 0.25, n * 0.25 + 0.25] for n, w in enumerate(words)], "memory_gb": 0.0, "stand_in": True}


def program() -> Voice:
    """As trainer/tools.py starts it, from the folder of the package."""
    from trainer import store
    from trainer.settings import REPO

    return Voice([store.python("voxcpm"), "-X", "utf8", REPO / "trainer/steps/voice_program.py", store.folder("voice")])


# --- on the card ---
def serve(port: int, voice) -> None:
    room = Path(tempfile.mkdtemp(prefix="voice-door-"))
    with socket.create_server(("127.0.0.1", port)) as door:
        print(f"VOICE READY on 127.0.0.1:{door.getsockname()[1]}", flush=True)
        while True:
            line, _ = door.accept()
            threading.Thread(target=_answers, args=(line, voice, room), daemon=True).start()


def _answers(line: socket.socket, voice, room: Path) -> None:
    with line, line.makefile("rwb") as both:
        def say(what: dict) -> None:
            both.write(json.dumps(what).encode() + b"\n")
            both.flush()
        try:
            say(voice.ready)
            while said := both.readline(MOST):
                say(_answer(json.loads(said), voice, room))
        except (OSError, ValueError):  # the other side has gone, or it does not speak this language
            pass


def _answer(m: dict, voice, room: Path) -> dict:
    try:
        if "put" in m:  # a file, named by what is in it
            data = base64.b64decode(m["data"])
            if hashlib.sha256(data).hexdigest() != m["put"]:
                return {"problem": "a file arrived broken"}
            name = room / (m["put"] + {"like": ".wav", "addon": ".safetensors"}[m["kind"]])
            part = name.with_suffix(f".{threading.get_ident()}.part")
            part.write_bytes(data)
            os.replace(part, name)
            return {"ok": True}
        if "train" in m:
            return {"problem": "A training does not go through this door"}
        q = dict(m)
        for kind, end in (("like", ".wav"), ("addon", ".safetensors")):
            if sha := q.pop(f"{kind}_is", ""):
                file = room / (f"{int(sha, 16):064x}" + end)  # only a checksum can be a name here
                if not file.is_file():
                    return {"missing_file": kind}
                q[kind] = str(file)
            else:
                q.pop(kind, None)
        return voice.ask(q)
    except (KeyError, ValueError, RuntimeError) as e:
        return {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}


# --- on this PC ---
class Through:
    def __init__(self, address: str) -> None:
        host, _, port = address.rpartition(":")
        self.line = socket.create_connection((host or "127.0.0.1", int(port)), 20)
        self.line.settimeout(120)
        self.both = self.line.makefile("rwb")
        self.sums: dict[tuple, str] = {}
        self.ready = self._heard()

    def _heard(self) -> dict:
        if not (said := self.both.readline(MOST)):
            raise ConnectionError("the door of the voice is closed")
        return json.loads(said)

    def _say(self, what: dict) -> dict:
        self.both.write(json.dumps(what).encode() + b"\n")
        self.both.flush()
        return self._heard()

    def ask(self, question: dict) -> dict:
        q, files = dict(question), {}
        for kind in FILES:
            if path := q.pop(kind, ""):
                data = Path(path)
                key = (path, data.stat().st_mtime_ns, data.stat().st_size)
                if key not in self.sums:
                    self.sums[key] = hashlib.sha256(data.read_bytes()).hexdigest()
                q[f"{kind}_is"], files[kind] = self.sums[key], data
        for _ in range(len(FILES) + 1):
            said = self._say(q)
            if not (kind := said.get("missing_file")):
                return said
            sent = self._say({"put": q[f"{kind}_is"], "kind": kind, "data": base64.b64encode(files[kind].read_bytes()).decode()})
            if "problem" in sent:
                return sent
        return {"problem": "the files of the voice do not arrive"}

    def close(self) -> None:
        self.both.close()
        self.line.close()


def through(address: str) -> int:
    door = Through(address)
    print(json.dumps(door.ready), flush=True)
    for line in sys.stdin:
        if line.strip():
            print(json.dumps(door.ask(json.loads(line))), flush=True)
    return 0


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("what", choices=["serve", "through"])
    a.add_argument("address", nargs="?", default="")
    a.add_argument("--port", type=int, default=8804)
    a.add_argument("--drawn", action="store_true")
    v = a.parse_args()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    if v.what == "through":
        sys.exit(through(v.address))
    serve(v.port, Drawn() if v.drawn else program())
