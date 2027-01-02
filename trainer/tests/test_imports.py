"""The school reads the lessons, the rules and the contract of the trainer in an environment without numpy (school/modules/lessons/checks.py), and its check on GitHub has none."""
from __future__ import annotations

import subprocess
import sys
import unittest

from ..settings import REPO

LIGHT = ("trainer.live.session", "trainer.live.rules", "trainer.live.timeline", "trainer.live.sentences", "trainer.live.reactions", "trainer.live.turns",
         "trainer.contract")


class TestImports(unittest.TestCase):
    def test_what_the_school_reads_needs_no_numpy(self) -> None:
        for name in LIGHT:
            with self.subTest(name):
                done = subprocess.run([sys.executable, "-X", "utf8", "-c", f"import sys; sys.modules['numpy'] = None; import {name}"], cwd=REPO, capture_output=True, encoding="utf-8")
                self.assertEqual(done.returncode, 0, done.stderr[-600:])
