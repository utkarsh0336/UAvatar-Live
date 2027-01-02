"""The service as a program of its own: how it starts and ends, and how much memory it takes."""
from __future__ import annotations

import ctypes
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from .. import __main__ as command
from .helper import TEMP, Programs, small_eitan

MB = 1_000_000


def most_memory(process: subprocess.Popen) -> float:
    """The most that this program has ever used, in MB."""
    if os.name != "nt":
        return next(int(line.split()[1]) for line in Path(f"/proc/{process.pid}/status").read_text().splitlines() if line.startswith("VmHWM")) * 1024 / MB
    counters = (ctypes.c_size_t * 9)(72)  # PROCESS_MEMORY_COUNTERS: its size, page faults, then the peak of the working set
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(process._handle)), counters, 72)
    return counters[1] / MB


class AProgram(Programs):
    def test_it_says_where_it_is_and_ends_with_its_input(self):
        small_eitan(self.data / "avatars/eitan")
        service, ask = self.started()
        page = ask.http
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
        service, ask = self.started()
        page = ask.http
        page.patch("/avatars/eitan", data={"name": "Eitan B"})
        again = self.one("index")
        self.assertEqual((again.returncode, "1 avatar, 1 event" in again.stdout), (0, True), again.stdout + again.stderr)
        self.assertEqual([a["name"] for a in page.patch("/avatars/eitan", data={"name": "Eitan C"}) and page.get("/avatars").json()], ["Eitan C"])

    def test_memory_stays_small_while_a_large_avatar_goes_out_and_comes_in(self):
        """TRAINER_TEST_MB=500 makes the large one."""
        size = int(os.environ.get("TRAINER_TEST_MB", 80)) * MB
        service, ask = self.started()
        page = ask.http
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
    def test_try_works_with_a_copy_of_the_sample_as_it_came(self):
        """Whatever was made of Eitan on this device since then stays where it is."""
        with tempfile.TemporaryDirectory(dir=TEMP) as folder, mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=folder), mock.patch.object(command, "pages") as pages:
            mine = {"avatar.json": "my trained Eitan", "kit.json": "as he came", "photos/head_front.png": "a photo", "photos/kit.json/x.png": "deep", "clips/point_2/try-01/clip.mp4": "a film"}
            for name, text in mine.items():
                (Path(folder) / "avatars/eitan" / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(folder) / "avatars/eitan" / name).write_text(text)
            files = lambda place: {f.relative_to(place).as_posix(): f.read_text() for f in Path(place).rglob("*") if f.is_file()}
            found = []
            pages.side_effect = lambda exe, env, *_: found.append((env["UAVATAR_TRAINER_DATA"] != folder, files(env["UAVATAR_TRAINER_DATA"])))
            command.attempt(Path(sys.executable))
            self.assertEqual(found, [(True, {"avatars/eitan/avatar.json": "as he came", "avatars/eitan/photos/head_front.png": "a photo", "avatars/eitan/photos/kit.json/x.png": "deep"})])
            self.assertEqual(files(Path(folder) / "avatars/eitan"), mine)


class TheNotesAtGitHub(unittest.TestCase):
    def test_a_class_that_failed_is_named_with_its_test_and_its_reason(self) -> None:
        said = "F.\nE       AssertionError: 1 != 2, 50%\nE         more\nFAILED trainer/tests/test_x.py::Some::test_that - AssertionError: 1 != 2\n1 failed, 1 passed in 2 s"
        self.assertEqual(command.note("test_x", "Some", said), "::error title=test_x Some test_that::AssertionError: 1 != 2, 50%25%0Amore")
        self.assertEqual(command.note("test_x", "Some", "it fell down\nwithout a word"), "::error title=test_x Some ::it fell down%0Awithout a word")
