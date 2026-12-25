"""The service as a program of its own: how it starts and ends, and how much memory it takes."""
from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx

from .. import __main__ as command
from ..files import gone
from ..settings import REPO
from .helper import KIT, TEMP, private_folder, small_eitan

MB = 1_000_000
PYTHON = getattr(sys, "_base_executable", sys.executable)  # on Windows sys.executable is only a small program that starts this one


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def most_memory(process: subprocess.Popen) -> float:
    """The most that this program has ever used, in MB."""
    if os.name != "nt":
        return next(int(line.split()[1]) for line in Path(f"/proc/{process.pid}/status").read_text().splitlines() if line.startswith("VmHWM")) * 1024 / MB
    counters = (ctypes.c_size_t * 9)(72)  # PROCESS_MEMORY_COUNTERS: its size, page faults, then the peak of the working set
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(process._handle)), counters, 72)
    return counters[1] / MB


class AProgram(unittest.TestCase):
    def setUp(self) -> None:
        self.data = Path(tempfile.mkdtemp(prefix="trainer-test-", dir=TEMP))
        self.addCleanup(gone, self.data)
        self.env = os.environ | {"UAVATAR_TRAINER_DATA": str(self.data), "UAVATAR_TRAINER_BIG": str(self.data), "PYTHONIOENCODING": "utf-8", "TRAINER_UNTIL_CLOSED": "1", "PYTHONUNBUFFERED": "1",
                                 "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}

        private_folder(self.data)

    def started(self) -> tuple[subprocess.Popen, httpx.Client]:
        port = free_port()
        service = subprocess.Popen([PYTHON, "-m", "trainer.service"], cwd=REPO, env=self.env | {"TRAINER_PORT": str(port)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        page = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120, verify=False)
        self.addCleanup(service.stdout.close)
        self.addCleanup(service.wait)
        self.addCleanup(service.stdin.close)
        self.addCleanup(page.close)
        self.said = [service.stdout.readline().decode() for _ in range(3)]
        return service, page

    def one(self, *words: str, port: int = 0) -> subprocess.CompletedProcess:
        return subprocess.run([PYTHON, "-m", "trainer.service", *words], cwd=REPO, env=self.env | {"TRAINER_PORT": str(port or free_port())}, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")

    def test_it_says_where_it_is_and_ends_with_its_input(self):
        small_eitan(self.data / "avatars/eitan")
        service, page = self.started()
        self.assertEqual([a["name"] for a in page.get("/avatars").json()], ["Eitan"])
        port = page.base_url.port
        self.assertIn(f"http://127.0.0.1:{port}/docs", self.said[0])
        self.assertIn("1 avatar", self.said[1])
        second = self.one(port=port)
        self.assertEqual((second.returncode, second.stderr.count("\n"), "already running" in second.stderr), (1, 1, True), second.stderr)
        self.assertEqual(len(page.get("/avatars").json()), 1)  # the first one does not notice it
        service.stdin.close()
        self.assertEqual(service.wait(10), 0)

    def test_the_index_can_be_built_by_hand_also_while_it_runs(self):
        small_eitan(self.data / "avatars/eitan")
        self.assertIn("1 avatar, 0 events", self.one("index").stdout)
        (self.data / "index.sqlite").unlink()
        service, page = self.started()
        page.patch("/avatars/eitan", data={"name": "Eitan B"})
        again = self.one("index")
        self.assertEqual((again.returncode, "1 avatar, 1 event" in again.stdout), (0, True), again.stdout + again.stderr)
        self.assertEqual([a["name"] for a in page.patch("/avatars/eitan", data={"name": "Eitan C"}) and page.get("/avatars").json()], ["Eitan C"])

    def test_memory_stays_small_while_a_large_avatar_goes_out_and_comes_in(self):
        """TRAINER_TEST_MB=500 makes the large one."""
        size = int(os.environ.get("TRAINER_TEST_MB", 80)) * MB
        service, page = self.started()
        id = page.post("/avatars", data={"name": "Noor"}).json()["id"]
        clip, sums = self.data / "avatars" / id / "clips/point_1/try-01/clip.mp4", hashlib.sha256()
        clip.parent.mkdir(parents=True)
        with open(clip, "wb") as f:
            for _ in range(size // MB):
                f.write(piece := os.urandom(MB))
                sums.update(piece)
        before = most_memory(service)
        zipped = self.data / "export.zip"
        times = [time.monotonic()]
        with page.stream("POST", f"/avatars/{id}/export", json={"what": "everything"}) as going, open(zipped, "wb") as f:
            for piece in going.iter_raw():
                f.write(piece)
        times.append(time.monotonic())
        out = most_memory(service)
        self.assertEqual(page.request("DELETE", f"/avatars/{id}", json={"name": "Noor"}).status_code, 204)
        self.assertFalse(clip.exists())
        times.append(time.monotonic())
        with open(zipped, "rb") as f:
            answer = page.post("/avatars/import", files={"file": f})
        times.append(time.monotonic())
        self.assertEqual((answer.status_code, answer.json()["id"]), (201, id))
        came = most_memory(service)
        with open(clip, "rb") as f:
            self.assertEqual(hashlib.file_digest(f, "sha256").hexdigest(), sums.hexdigest())
        self.assertEqual(list((self.data / "work/now").iterdir()), [])
        print(f"\n{size // MB} MB: at the start {before:.0f} MB of memory, at most {out:.0f} MB while it goes out ({times[1] - times[0]:.1f} s) and {came:.0f} MB while it comes in ({times[3] - times[2]:.1f} s)")
        self.assertGreater(before, 30)  # it is really the service that was measured
        self.assertLess(came - before, 40)


class TheCommand(unittest.TestCase):
    @unittest.skipUnless(KIT.is_dir(), "the kit is not on this device")
    def test_try_still_has_eitan_in_the_form_of_the_first_version(self):
        """Until prompt 4: his folder may be in the new form already."""
        with tempfile.TemporaryDirectory(dir=TEMP) as folder, mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=folder), mock.patch.object(command, "pages") as pages:
            shutil.copytree(KIT, Path(folder) / "avatars/eitan")
            old, new = Path(folder) / "avatars/eitan/kit.json", Path(folder) / "avatars/eitan/avatar.json"
            if not old.exists():
                shutil.copy(new, old)
            new.write_text("{}")
            found = []
            pages.side_effect = lambda exe, service, env, *_: found.append((service, env["VITE_TRAINER"], '"made_with"' in (Path(env["UAVATAR_TRAINER_DATA"]) / "avatars/eitan/avatar.json").read_text("utf-8")))
            command.attempt(Path(sys.executable))
            self.assertEqual(found, [("trainer.first", "1", True)])
