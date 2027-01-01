"""The places made by hand (amd, acecloud) with a stand-in machine in a folder: the same job, the same result; the limit, the idle end, a machine that dies."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from trainer.gpu import byhand
from trainer.gpu.base import Order

WORKER = """import json, sys, pathlib
folder = pathlib.Path(sys.argv[-1])
(folder / "out").mkdir(exist_ok=True)
(folder / "out" / "made.txt").write_text((folder / "in" / "front.txt").read_text() + " made")
(folder / "result.json").write_text(json.dumps({"job": "j1", "place": "practice", "seconds": 0.1, "files": {"made": "made.txt"}}))
"""


class StandInMachine(unittest.TestCase):
    def setUp(self) -> None:
        self.room = tempfile.TemporaryDirectory()
        root = Path(self.room.name)
        self.machine, self.job = root / "machine", root / "job"
        (self.machine / "uavatar").mkdir(parents=True)
        (self.job / "in").mkdir(parents=True)
        (self.job / "in/front.txt").write_text("a picture")
        (self.job / "job.json").write_text("{}")
        worker = root / "worker.py"
        worker.write_text(WORKER)
        self.dead = False
        self.place = byhand.AceCloud(Order("eitan/1", "acecloud", ["j1"], 1, 3600, 300, 60, 1), shell=byhand.Local(self.machine, lambda: self.dead))
        self.place.python = f'"{Path(sys.executable).as_posix()}"'
        self.place.runner = f'"{Path(sys.executable).as_posix()}" "{worker.as_posix()}"'

    def tearDown(self) -> None:
        self.room.cleanup()

    def wait(self, state: str) -> None:
        for _ in range(100):
            if self.place.look()[0].state == state:
                return
            time.sleep(0.1)
        self.fail(f"never {state}: {self.place.look()[0].state}")

    def test_the_same_job_and_the_same_result(self) -> None:
        self.place.start()
        m = self.place.look()[0]
        self.assertEqual(m.state, "free")
        self.place.give(m, self.job)
        self.wait("finished")
        result = self.place.fetch(m, self.job)
        self.assertEqual(result.files, {"made": "made.txt"})
        self.assertEqual((self.job / "out/made.txt").read_text(), "a picture made")
        self.assertEqual(m.state, "free")

    def test_a_program_that_ends_without_a_result_does_not_hold_the_machine(self) -> None:
        self.place.runner = f'"{Path(sys.executable).as_posix()}" -c "raise SystemExit(3)"'
        self.place.start()
        m = self.place.look()[0]
        self.place.give(m, self.job)
        self.wait("finished")
        with self.assertRaisesRegex(ValueError, "ended without one"):  # the worker makes a broken job of it, and it is tried again
            self.place.fetch(m, self.job)
        self.assertEqual(m.state, "free")

    def test_the_limit_ends_it(self) -> None:
        self.place.order.most = 0
        self.place.start()
        self.assertEqual(self.place.look()[0].state, "ended")

    def test_idle_minutes_end_it(self) -> None:
        self.place.start()
        with mock.patch.object(byhand, "IDLE_MINUTES", 0):
            time.sleep(0.05)
            self.assertEqual(self.place.look()[0].state, "ended")

    def test_a_machine_that_dies_is_lost_and_counted_as_gone(self) -> None:
        self.place.start()
        self.dead = True
        with mock.patch.object(byhand, "HERE_SECONDS", 0):
            self.assertEqual(self.place.look()[0].state, "lost")
        self.assertTrue(self.place.gone())

    def test_without_an_address_it_says_what_to_do(self) -> None:
        with mock.patch.object(byhand, "addresses", return_value=Path(self.room.name) / "none.json"):
            self.assertIn("address", byhand.AceCloud.why_not())


class Closed(unittest.TestCase):
    """What no limit ends cannot be chosen, also when everything else is there."""

    def test_a_place_without_a_working_limit_or_without_a_price(self) -> None:
        from trainer.gpu import PLACES

        with mock.patch.object(byhand, "address", return_value=byhand.Address("203.0.113.5")):
            self.assertEqual(byhand.Amd.why_not(), "", "the machine is there")
            self.assertIn("No limit ends its cost", byhand.Amd.closed())
            self.assertIn("no price", byhand.AceCloud.closed())
        for id in ("amd", "runpod"):
            self.assertTrue(PLACES[id].closed(), id)
        self.assertEqual(PLACES["practice"].closed(), "")


class Addresses(unittest.TestCase):
    def test_kept_in_the_private_folder(self) -> None:
        with tempfile.TemporaryDirectory() as room, mock.patch.object(byhand, "addresses", return_value=Path(room) / "a.json"):
            byhand.set_address("acecloud", "203.0.113.5")
            self.assertEqual(byhand.address("acecloud").host, "203.0.113.5")
            self.assertEqual(json.loads((Path(room) / "a.json").read_text())["acecloud"]["user"], "root")



class SshKey(unittest.TestCase):
    """The module makes the SSH key (part 4.1): the private half only in the key store, a file only for the moment of a call."""

    def test_made_kept_and_used(self) -> None:
        import os
        import shutil

        if not shutil.which("ssh-keygen"):
            self.skipTest("ssh-keygen is not on this PC")
        from trainer.gpu import keys

        with mock.patch.dict(os.environ, {"TRAINER_KEYS": "memory"}):
            for place in ("acecloud", "amd"):
                public = byhand.make_key(place)
                self.assertTrue(public.startswith("ssh-ed25519 ") and public.endswith(f"uavatar-{place}"))
                self.assertIn("PRIVATE KEY", keys.get(f"{place}-ssh"))
                with byhand.key_file(place) as file:
                    self.assertIn("BEGIN OPENSSH PRIVATE KEY", file.read_text("utf-8"))
                self.assertFalse(file.exists())  # gone after the call

    def test_the_command_says_the_right_word(self) -> None:
        import os

        from trainer.gpu import keys

        with mock.patch.dict(os.environ, {"TRAINER_KEYS": "memory"}):
            keys.forget("acecloud-ssh")
            with self.assertRaises(byhand.Unreachable) as said, byhand.key_file("acecloud"):
                pass
        self.assertIn("python -m trainer gpu key ssh acecloud", str(said.exception))


if __name__ == "__main__":
    unittest.main()
