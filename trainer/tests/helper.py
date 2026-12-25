"""A data folder and a service of its own for each test, and the kit in small: on GitHub there is none."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from unittest import mock

import httpx
from PIL import Image

from ..contract import Avatar, Lesson, Problem, calls
from ..files import gone, write
from ..lists import load
from ..names import PICTURES
from ..service.web import Running
from ..settings import big, data

KIT = data() / "avatars/eitan"  # the real one, if this device has it
MODELS = big("models")
TEMP = tempfile.gettempdir()  # a running service moves it into its own folder


@cache
def drawn(size=(1100, 1300), light=170, kind="JPEG", **save) -> bytes:
    """A plain picture. It shows nobody, so the face finder finds nobody."""
    out = io.BytesIO()
    Image.new("RGB", size, (light, light, light)).save(out, kind, **save)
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
    """A running service, and how a page asks it."""

    def __init__(self, running: Running) -> None:
        self.running, self.store, self.used = running, running.service.store, set()
        self.http = httpx.Client(base_url=f"http://127.0.0.1:{running.port}", timeout=30, verify=False)  # http only: loading the certificates takes a quarter of a second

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
        return self("photos", id, files=[("files", (f"{name}.jpg", picture or drawn(), "image/jpeg")) for name in names])


class WithService(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.ask = self.started()

    def started(self) -> Asked:
        """One more service, on the data folder that is in use now."""
        running = Running(0).__enter__()
        ask = Asked(running)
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
        return (self.data / "logs/service.log").read_text("utf-8").splitlines()

    @contextmanager
    def refused(self, status: int, words: str) -> Iterator[None]:
        with self.assertRaises(Refused) as e:
            yield
        self.assertEqual(e.exception.status, status, e.exception)
        self.assertIn(words, e.exception.problem.say)
        self.assertRegex(e.exception.problem.say, r"^[A-Z27].*[.!?]$")  # a whole sentence

    def nothing_unfinished(self, ask: Asked | None = None) -> None:
        self.assertEqual(list(((ask or self.ask).store.now).iterdir()), [])


def said(stream: httpx.Response) -> Iterator[dict]:
    """The events of one connection."""
    number = 0
    for line in stream.iter_lines():
        if line.startswith("id: "):
            number = int(line[4:])
        elif line.startswith("data: "):
            yield (event := json.loads(line[6:]))
            assert event["id"] == number
