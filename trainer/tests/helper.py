"""A data folder and a service of its own for each test, and the kit in small: on GitHub there is none."""
from __future__ import annotations

import io
import itertools
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from unittest import mock

import httpx
from PIL import Image, ImageDraw

from .. import small_models
from ..contract import Avatar, Lesson, Problem, calls
from ..files import gone, write
from ..jobs.plan import LISTS
from ..lists import load
from ..names import PICTURES
from ..service.web import Running
from ..settings import REPO, big, data

KIT = data() / "avatars/eitan"  # the real one, if this device has it
MODELS = big("models")
TEMP = tempfile.gettempdir()  # a running service moves it into its own folder
PYTHON = getattr(sys, "_base_executable", sys.executable)  # on Windows sys.executable is only a small program that starts this one
QUICK = {"TRAINER_PRACTICE_PACE": "0.02", "TRAINER_PRACTICE_SIDE": "160",  # practice mode without its pauses, and with small clips
         "TRAINER_KEYS": "memory", "TRAINER_MODAL_PYTHON": sys.executable}  # no test reads the real keys or finds the real program of Modal


def with_small_models(folder: Path) -> None:
    """The small models of the checks for a data folder of a test. The large ones lie beside them and are many gigabytes: they are never copied."""
    (folder / "models").mkdir(parents=True, exist_ok=True)
    for name in small_models.FILES:
        if (MODELS / name).is_file():
            shutil.copy2(MODELS / name, folder / "models" / name)


@cache
def drawn(size=(1100, 1300), light: int | tuple[int, int, int] = 170, kind="JPEG", **save) -> bytes:
    """A plain picture. It shows nobody, so the face finder finds nobody."""
    out = io.BytesIO()
    Image.new("RGB", size, light if isinstance(light, tuple) else (light, light, light)).save(out, kind, **save)
    return out.getvalue()


NAMES: dict[str, int] = {}
SENT = itertools.count()


@cache
def unlike(name: str) -> bytes:
    """A plain picture with a dark band of its own for each name: the service refuses the same photo twice. It shows nobody either."""
    n = NAMES.setdefault(name, len(NAMES)) % (32 * 27)
    picture = Image.new("RGB", (1100, 1300), (170, 170, 170))
    ImageDraw.Draw(picture).rectangle((0, 40 * (n % 32), 1099, 40 * (n % 32) + 39), fill=(60, 60, 60))
    ImageDraw.Draw(picture).rectangle((40 * (n // 32), 0, 40 * (n // 32) + 39, 1299), fill=(90, 90, 90))
    out = io.BytesIO()
    picture.save(out, "JPEG")
    return out.getvalue()


def private_folder(data: Path) -> Path:
    """What the start of the service looks for in the private folder, as small files: on GitHub there is no kit."""
    for sound in Lesson(**load("sample_lesson")).sounds():
        (data / "practice" / sound).parent.mkdir(parents=True, exist_ok=True)
        (data / "practice" / sound).write_bytes(b"a sound")
    return data


def small_eitan(folder: Path) -> None:
    """The sample avatar in the form of the kit: 27 pictures, four voices."""
    for id in PICTURES:
        write(folder / f"photos/{id}.png", drawn((1024, 1024), kind="PNG"))
    voices = [{"id": v["id"], "name": v["name"], "file": f"voices/{i}.mp3", "made_with": "Kokoro-82M, stand-in"} for i, v in enumerate(load("voice")["voices"])]
    for v in voices:
        write(folder / v["file"], b"a sound")
    write(folder / "avatar.json", {
        "id": "eitan", "name": "Eitan", "person": "ai", "look": "man", "about": "AI-made, not a real person.", "state": "draft", "voice_words": "", "voices": voices,
        "pictures": [{"id": id, "text": "", "file": f"photos/{id}.png", "size": [1024, 1024]} for id in PICTURES], "cutouts": [], "cutouts_note": ""})


class Folder(unittest.TestCase):
    """An empty data folder. No face finder: the drawn pictures show nobody."""

    def setUp(self) -> None:
        self.data = self.folder()
        self.use(self.data)
        for change in (mock.patch("os.fsync"), mock.patch("builtins.print")):
            change.start()
            self.addCleanup(change.stop)

    def folder(self) -> Path:
        path = Path(tempfile.mkdtemp(prefix="trainer-test-", dir=TEMP))
        self.addCleanup(gone, path)
        return path

    def use(self, folder: Path) -> None:
        change = mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=str(folder), UAVATAR_TRAINER_BIG=str(folder))
        change.start()
        self.addCleanup(change.stop)


class Refused(Exception):
    def __init__(self, status: int, problem: Problem) -> None:
        super().__init__(f"{status}: {problem.say}")
        self.status, self.problem = status, problem


class Asked:
    """A service, and how a page asks it."""

    def __init__(self, port: int, running: Running | None = None) -> None:
        self.running, self.store, self.used = running, running and running.service.store, set()
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=90, verify=False)  # http only: loading the certificates takes a quarter of a second

    def __call__(self, call: str, *path: str, **more):
        """`call`: the name of the function in trainer/contract/calls.py. `path`: what stands in the brackets of its address."""
        route = next(r for r in calls.app.routes if r.name == call)
        self.used.add(call)
        address = route.path
        for part in path:
            address = re.sub(r"\{.+?\}", lambda _: part, address, count=1)
        answer = self.http.request(*route.methods, address, **more)
        if answer.status_code >= 400:
            raise Refused(answer.status_code, Problem.model_validate_json(answer.content))
        return answer.json() if answer.content and "json" in answer.headers["content-type"] else answer

    def avatar(self, id: str) -> Avatar:
        return Avatar(**self("avatar", id))

    def new(self, name: str = "Noor", **more) -> str:
        return self("create", data={"name": name, **more})["id"]

    def send(self, id: str, *names: str, picture: bytes | None = None) -> list[dict]:
        return self("photos", id, files=[("files", (f"{name}.jpg", picture or unlike(f"{name} {next(SENT)}"), "image/jpeg")) for name in names])  # never the same photo twice

    def until(self, id: str, true=lambda a: a.state not in ("checking", "training"), seconds: float = 90) -> Avatar:
        """Waits until this is true. As a rule: until the run is over."""
        end = time.monotonic() + seconds
        while not true(a := self.avatar(id)):
            assert time.monotonic() < end, f"{a.state}, {a.percent} %, {a.progress}, {a.problem}"
            time.sleep(0.05)
        return a

    def checked(self, name: str = "Noor", light=(120, 160, 140)) -> str:
        """An avatar after my first yes: photo, check, voice."""
        id = self.new(name)
        self.send(id, "head_front", picture=drawn(light=light))
        self("check", id, json={})
        a = self.until(id)
        assert a.state == "first_yes", (a.state, a.problem, [(p.id, p.problem) for p in a.pictures if p.problem])
        self("approve", id, json={"which": "first", "voice": "calm"})
        return id

    def train(self, id: str, gpus: int = 6, **more) -> dict:
        return self("train", id, json={"place": "practice", "gpus": gpus, **more})

    def judge(self, id: str) -> dict:
        """My six words and my second yes."""
        for part in ("look", "movements", "expressions", "voice", "writing", "questions"):
            self("verdict", id, json={"part": part, "word": "good"})
        return self("approve", id, json={"which": "second"})


class WithService(Folder):
    def setUp(self) -> None:
        super().setUp()
        private_folder(self.data)
        self.ask = self.started()

    def started(self) -> Asked:
        """One more service, on the data folder that is in use now."""
        running = Running(0).__enter__()
        ask = Asked(running.port, running)
        self.addCleanup(self.ended, ask)
        return ask

    def ended(self, ask: Asked) -> None:
        if not ask.http.is_closed:
            ask.http.close()
            ask.running.__exit__()

    def files(self, folder: Path | None = None) -> dict[str, bytes]:
        folder = folder or self.data / "avatars"
        return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}

    def log(self) -> list[str]:
        """The lines of the log. The service writes a line a moment after its answer: so first everything that runs in it ends."""
        end = time.monotonic() + 10
        while self.ask.running.server.server_state.tasks and time.monotonic() < end:
            time.sleep(0.01)
        return (self.data / "logs/service.log").read_text("utf-8").splitlines()

    @contextmanager
    def refused(self, status: int, words: str) -> Iterator[None]:
        with self.assertRaises(Refused) as e:
            yield
        self.assertEqual(e.exception.status, status, e.exception)
        self.assertIn(words, e.exception.problem.say)
        self.assertRegex(e.exception.problem.say, r"^[A-Z27₹“].*[.!?]$")  # a whole sentence

    def nothing_unfinished(self, ask: Asked | None = None) -> None:
        self.assertEqual(list(((ask or self.ask).store.now).iterdir()), [])


    def almost(self, id: str, *open_: str) -> None:
        """As if everything was made already except these, for example "write2_1": then a training takes a second."""
        pose = drawn((960, 960), (120, 160, 140), "PNG")
        with self.ask.store.edit(id) as (a, _):
            for name in LISTS["training"]:
                for r in getattr(a, name):
                    if r.id not in open_:
                        r.state, r.practice, r.tries, r.file = "done", True, 1, f"{name}/{r.id}/try-01/file.png"
                        write(self.data / "avatars" / id / r.file, pose)


class Programs(unittest.TestCase):
    """The service as a program of its own, on an empty data folder."""

    def setUp(self) -> None:
        self.data = Path(tempfile.mkdtemp(prefix="trainer-test-", dir=TEMP))
        self.addCleanup(gone, self.data)
        self.env = os.environ | {"UAVATAR_TRAINER_DATA": str(self.data), "UAVATAR_TRAINER_BIG": str(self.data), "PYTHONIOENCODING": "utf-8", "TRAINER_UNTIL_CLOSED": "1", "PYTHONUNBUFFERED": "1",
                                 "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
        private_folder(self.data)

    def started(self) -> tuple[subprocess.Popen, Asked]:
        port = free_port()
        service = subprocess.Popen([PYTHON, "-m", "trainer.service"], cwd=REPO, env=self.env | {"TRAINER_PORT": str(port)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ask = Asked(port)
        for undo in (service.stdout.close, service.wait, service.stdin.close, ask.http.close):
            self.addCleanup(undo)
        self.said = [service.stdout.readline().decode() for _ in range(3)]
        return service, ask

    def one(self, *words: str, port: int = 0) -> subprocess.CompletedProcess:
        return subprocess.run([PYTHON, "-m", "trainer.service", *words], cwd=REPO, env=self.env | {"TRAINER_PORT": str(port or free_port())}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def job_list(data: Path) -> dict[str, list[str]]:
    """What logs/jobs.log tells about each job, in its order. A job that was finished never begins again."""
    told: dict[str, list[str]] = {}
    for line in (data / "logs/jobs.log").read_text("utf-8").splitlines():
        _, job, _, what = line.split(" | ")
        told.setdefault(job, []).append(what)
    twice = {job: words for job, words in told.items() if "finished" in words[:-1]}
    assert not twice, twice
    return told


def said(stream: httpx.Response) -> Iterator[dict]:
    """The events of one connection."""
    number = 0
    for line in stream.iter_lines():
        if line.startswith("id: "):
            number = int(line[4:])
        elif line.startswith("data: "):
            yield (event := json.loads(line[6:]))
            assert event["id"] == number
