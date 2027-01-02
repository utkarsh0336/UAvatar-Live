"""The ear and the voice of a classroom PC without internet: a second small program beside the box, only where the folder was packed with `--ear` (pack.py).

    python -m school.boxed.speech <port> <folder of the ear> <note>      the box starts it and it ends with the box; nobody calls it by hand

It answers on this PC only, in the words of the service of module 1 (trainer/service/lessons.py), so the class asks it like the big one (classroom/teacher.py, `Module1`):

    GET  /avatars/{id}          what the folder of this avatar says of his pictures. Nothing else of him comes from here
    GET  /avatars/{id}/class    {"voice": "this_pc", "speaks": [languages], "hears": [languages]}
    POST /avatars/{id}/hear     16 bit, 16,000 values a second, at most 30 seconds  ->  {"text", "sure", "room"}
    POST /avatars/{id}/say      {"text", "pace", "manner"}  ->  a WAV, or 204: no voice here reads this, and the class reads it
    GET  /state                 {"ear": "works" | "loading" | "not_allowed" | "library_missing" | "broken", "voice": true}

The ear is Whisper base.en: English only. The voice is the one that Windows has (trainer/live/windows.py), never the teacher's own. Everything else (a lesson to be spoken beforehand, a live
face) is not here: 404, and the class goes on as without this program. No sound is kept, and no line of a log holds a word: there is no log.
"""
from __future__ import annotations

import errno
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from school.settings import REPO

MODEL, PACKAGES = "model", "packages"  # the two parts of the folder that pack.py makes
NOTE = "ear.txt"  # in the folder of the box: why the ear does not work, for `look`
LONGEST = 30 * 32000
WAITS = 10.0  # seconds: one is heard after the other, and the class waits 12 for the ear (classroom/teacher.py)
AGAIN, SOON = 5, 2.0  # so many times it begins again when it ended by itself, and after so many seconds
# Below this the text is a guess: nothing was understood, and the student says it again. Module 1 takes -1.0, but there a second and larger ear hears again what the first is unsure of.
# 30 made-up questions, 24 of them with noise (2 January 2027): 26 right and one with "high" for "height" had -0.52 and better, the three wrong ones ("Is 7 a crime number?") -0.68 and worse
HOPELESS = -0.6
CALL = re.compile(r"^/avatars/([a-z0-9-]{1,40})(?:/(class|say|hear))?$")
SAY = {"not_allowed": "Windows does not let a library of the ear load (Smart App Control, or a rule of the school's Windows). Typing works. The office can ask whoever looks after the PCs.",
       "library_missing": "A file that the ear needs is missing in Windows or in the folder. Typing works. Pack the folder again with --ear.",
       "broken": "The ear did not start. Typing works."}


# ---- in the box: start it, if there is one

def folder() -> Path | None:
    """The ear of this PC: install.ps1 writes its place into box.cmd, when the stick has one. None: this box has no ear, and everything is as it was before."""
    said = os.environ.get("UAVATAR_BOX_EAR", "").strip()
    return Path(said) if said and (Path(said) / MODEL / "model.bin").is_file() else None


def begin(ear: Path, port: int, note: Path, avatars: Path) -> subprocess.Popen:
    """It reads its input until the end of the box, however that comes, and then it ends too. Nothing of the box's keys and addresses goes with it."""
    service = Path(importlib.util.find_spec("pydantic").origin).parents[1]  # of the service it takes only what trainer/contract needs; what both have comes from the ear's folder
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SCHOOL_", "TRAINER_"))} | {"PYTHONPATH": os.pathsep.join(map(str, (REPO, ear / PACKAGES, service))), "PYTHONUTF8": "1",
                                                                                                 "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "UAVATAR_TRAINER_DATA": str(avatars)}
    return subprocess.Popen([python(), "-S", "-m", "school.boxed.speech", str(port), str(ear), str(note)], cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            **({"creationflags": 0x08000000} if os.name == "nt" else {}))


class Kept:
    """The program as long as the box runs. When it ends by itself (the memory of the PC was full, somebody ended it) it begins again at the same place, and the class hears again."""

    def __init__(self, start: Callable[[], subprocess.Popen]) -> None:
        self.start, self.program, self.over = start, start(), threading.Event()
        threading.Thread(target=self._watch, daemon=True).start()

    def _watch(self) -> None:
        for _ in range(AGAIN):
            self.program.wait()
            if self.over.wait(SOON):
                return
            self.program = self.start()

    def end(self) -> None:
        self.over.set()
        end(self.program)


def end(program: subprocess.Popen) -> None:
    program.stdin.close()
    try:
        program.wait(10)
    except subprocess.TimeoutExpired:
        program.kill()


def stands() -> dict:
    """For /box-here: how the ear and the voice of this box stand. {}: it has none."""
    if not os.environ.get("SCHOOL_BOX_EAR"):
        return {}
    import httpx
    try:
        return httpx.get(f"{os.environ['TRAINER_URL']}/state", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return {"ear": "away", "voice": False}


def python() -> str:
    """The plain Python, and with -S none of its own packages: on a school PC that is the one of the stick, here the one from which the environment was made."""
    there = Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python3")
    return str(there if there.is_file() else sys.executable)


# ---- the program itself

def whisper(model: Path):  # noqa: ANN201
    """faster-whisper without three packages that it names and that a recording of our page never needs: `av` opens films (its FFmpeg has parts under the GPL), `huggingface_hub` loads models
    from the internet, `onnxruntime` looks for pauses. They are not on the stick; empty names stand in their place."""
    import types
    for name in ("av", "huggingface_hub"):
        sys.modules.setdefault(name, types.ModuleType(name))
    from faster_whisper import WhisperModel
    return WhisperModel(str(model), device="cpu", compute_type="int8", cpu_threads=max(2, min(4, (os.cpu_count() or 2) // 2)), local_files_only=True)


class Ear:
    def __init__(self, model) -> None:  # noqa: ANN001 - what `whisper` gives, or a stand-in of the same form
        self.model, self.lock = model, threading.Lock()

    def hear(self, sound: bytes) -> tuple[str, float]:
        """The text, and how sure the ear is, 0 to 1. "": nothing was understood."""
        if not self.lock.acquire(timeout=WAITS):
            raise TimeoutError  # nobody waits for it any more: what is asked now is not held up by it
        try:
            import numpy as np
            values = np.frombuffer(sound[:len(sound) // 2 * 2], "<i2").astype(np.float32) / 32768
            return sentence(list(self.model.transcribe(values, language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False, without_timestamps=True, temperature=0.0)[0]))
        finally:
            self.lock.release()


def sentence(parts: list) -> tuple[str, float]:
    """What the model heard, without what it only made up: words into a silence, one word again and again, a guess."""
    parts = [p for p in parts if p.no_speech_prob < 0.6 and p.compression_ratio < 2.4]
    many = [max(1, len(p.tokens)) for p in parts]
    sure = sum(p.avg_logprob * n for p, n in zip(parts, many, strict=True)) / sum(many) if parts else -9.0
    return (" ".join(p.text.strip() for p in parts), round(math.exp(min(0.0, sure)), 2)) if sure > HOPELESS else ("", 0.0)


def look(sound: bytes) -> str:
    """"" somebody speaks; else why the ear is not asked: "quiet", "loud", "two" (trainer/live/room.py)."""
    from trainer.live.room import look
    return look(sound).what


class Voice:
    """The voice that Windows has. Which one that is, and for which languages, is different on each PC."""

    def __init__(self) -> None:
        from trainer import languages
        from trainer.live.windows import TEACHER, shared
        self.windows = shared()
        there = [(v["name"], v["culture"].lower().split("-")[0]) for v in self.windows._ask("speak", {"voices": True})["voices"]]
        # a voice that cannot read a language would only say the numbers in it: so only its own language, and only where the list of languages allows a voice of Windows
        self.names = {code: next((n for n, of in there if of == code and n == TEACHER), next((n for n, of in there if of == code), "")) for code in languages.CODES if "windows" in languages.voices(code)}

    def speaks(self) -> list[str]:
        return [code for code, name in self.names.items() if name]

    def say(self, text: str, pace: float = 1.0, manner: str = "") -> bytes | None:
        """`pace`: so many times as long. Windows counts from -10 to 10, and 10 is three times as quick."""
        from trainer.live.spoken import tongue
        if not (name := self.names.get(tongue(text))):
            return None
        rate = round(-10 * math.log(min(1.6, max(0.6, pace)), 3)) - (manner == "clear")
        return self.windows.speak(text, voice=name, rate=rate)[0]


class Speech:
    """Both parts, each loaded in the background. What is not there is not promised: the class then reads and types."""

    def __init__(self, ear: Callable[[], Ear], voice: Callable[[], Voice], note: Path | None = None, look: Callable[[bytes], str] = look) -> None:
        self.ear, self.voice, self.state, self.note, self.look = None, None, "loading", note, look
        self.loading = [threading.Thread(target=self._ear, args=(ear,), daemon=True), threading.Thread(target=self._voice, args=(voice,), daemon=True)]
        for t in self.loading:
            t.start()

    def _ear(self, load: Callable[[], Ear]) -> None:
        try:
            ear = load()
            ear.hear(bytes(32000))  # the first sentence takes longer than all others: that is over before somebody asks
            self.ear, self.state = ear, "works"
        except Exception as e:  # noqa: BLE001 - whatever it is, the class goes on with the keyboard
            self.state = why(e)
            if self.note:
                self.note.write_text(f"{SAY[self.state]} ({type(e).__name__}: {e})", "utf-8")  # before a class: no word of a student is in it

    def _voice(self, load: Callable[[], Voice]) -> None:
        try:
            self.voice = load()
        except Exception:  # noqa: BLE001 - no voice: the class reads it
            pass

    def can(self, patience: float = 2.0) -> dict:
        """Right after the start it waits a moment for both: what is said here counts for twenty seconds in the class (teacher.YES), and a page asks it once."""
        end = time.monotonic() + patience
        for t in self.loading:
            t.join(max(0.0, end - time.monotonic()))
        return {"voice": "this_pc", "speaks": self.voice.speaks() if self.voice else [], "hears": ["en"] if self.ear else []}

    def hear(self, sound: bytes, language: str, room: bool) -> tuple[int, dict]:
        if not sound or len(sound) > LONGEST:
            return 422, {"say": "The recording is empty or longer than 30 seconds."}
        if language != "en" or not self.ear:
            return 409, {"say": "No ear on this PC hears this language."}
        found = self.look(sound)
        if found == "quiet" or found and room:  # a student at the own device holds a button: only silence is not asked about there, because an ear writes words into silence
            return 200, {"text": "", "sure": 0, "room": found if room else ""}
        text, sure = self.ear.hear(sound)
        return 200, {"text": text, "sure": sure, "room": ""}

    def say(self, what: dict) -> bytes | None:
        text = str(what.get("text") or "").strip()
        return self.voice.say(text, float(what.get("pace") or 1), str(what.get("manner") or "")) if self.voice and 0 < len(text) <= 500 else None


def why(e: Exception) -> str:
    """Windows gives a number when it refuses a library: 4551 is a rule of this PC (Smart App Control), 126 a file that is not there. Within an ImportError it stands only in words."""
    number = getattr(e, "winerror", None)
    words = str(e).lower()
    if number in (4551, 1260, 577) or "application control" in words or "policy" in words:
        return "not_allowed"
    return "library_missing" if number == 126 or isinstance(e, ImportError) or getattr(e, "errno", None) == errno.ENOENT else "broken"


def serve(speech: Speech, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a: object) -> None: ...  # nothing of a class is written down

        def _send(self, code: int, body: bytes = b"", kind: str = "application/json", **more: str) -> None:
            self.send_response(code)
            for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", **{k.replace("_", "-"): v for k, v in more.items()}}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, what: dict | list) -> None:
            self._send(code, json.dumps(what, ensure_ascii=False).encode())

        def _ours(self) -> bool:
            """Only the box asks. A page of the internet that is open in the browser of this PC sends its address with it, or comes under another name."""
            return self.headers.get("Host", "") == f"127.0.0.1:{port}" and not self.headers.get("Origin")

        def do_GET(self) -> None:  # noqa: N802
            path, found = urlsplit(self.path).path, CALL.match(urlsplit(self.path).path)
            if not self._ours():
                return self._json(403, {"say": "Only the box of this PC asks here."})
            if path == "/state":
                return self._json(200, {"ear": speech.state, "voice": bool(speech.voice and speech.voice.speaks())})
            if path == "/places":  # the page "Health" asks for the strong computers of this service: there are none
                return self._json(200, [])
            if not found or found[2] in ("say", "hear") or self.headers.get("Upgrade"):  # a line for a live face: there is none
                return self._json(404, {"say": "That is not here."})
            self._json(200, speech.can() if found[2] else of(found[1]))

        def do_POST(self) -> None:  # noqa: N802
            asked = urlsplit(self.path)
            found = CALL.match(asked.path)
            length = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else -1
            fits = 0 <= length <= 2 * LONGEST
            body = self.rfile.read(length) if fits else b""  # taken also where the answer is no: else Windows breaks the line before the answer is read
            if not self._ours():
                return self._json(403, {"say": "Only the box of this PC asks here."})
            if not fits:
                return self._json(422, {"say": "That is too long."})
            try:
                if found and found[2] == "hear":
                    q = parse_qs(asked.query)
                    return self._json(*speech.hear(body, q.get("language", ["en"])[0], q.get("room", [""])[0].lower() in ("true", "1")))
                if found and found[2] == "say":
                    wav = speech.say(json.loads(body))
                    return self._send(200, wav, "audio/wav", X_Practice="1") if wav else self._send(204)
            except Exception:  # noqa: BLE001 - one sentence does not end the program. What it was is not told: a message may hold the sentence
                return self._json(500, {"say": "That did not work."})
            self._json(404, {"say": "That is not here."})

        do_HEAD = do_PUT = do_DELETE = lambda self: self._send(404)  # noqa: E731

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def of(id: str) -> dict:
    """What the class takes from his folder when this program is not there (teacher.Media.avatar). The same words, so that his pictures stay."""
    try:
        return json.loads((Path(os.environ.get("UAVATAR_TRAINER_DATA") or ".") / "avatars" / id / "avatar.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def main() -> None:
    port, ear, note = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    # The pipe to the box gets a number of its own, and "input" is empty: while somebody waits at it, Windows lets nobody else look at it, and every library that looks at its input while it
    # is loaded (numpy does) would stand still for ever
    box = os.dup(0)
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    speech = Speech(lambda: Ear(whisper(ear / MODEL)), Voice, note)
    server = serve(speech, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    while os.read(box, 64):  # until the box ends
        pass
    if speech.voice:
        speech.voice.windows.close()
    os._exit(0)


if __name__ == "__main__":
    main()
