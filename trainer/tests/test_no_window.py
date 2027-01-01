"""No program of the trainer opens a window on the screen. On 1 January 2027 windows kept popping up: a program that was started without any console has none to share, so Windows
opened a new one for each program that it started, also for the real Python behind the python.exe of an environment."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from .. import settings
from ..gpu import modal_place
from ..settings import REPO

LOOK = """import ctypes, json, subprocess, sys
k, u = ctypes.windll.kernel32, ctypes.windll.user32
seen = [k.GetConsoleCP() != 0, bool(u.IsWindowVisible(k.GetConsoleWindow()))]
if len(sys.argv) == 3:
    from trainer.settings import no_window
    below = subprocess.run([sys.executable, "-c", sys.argv[2], sys.argv[1]], stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=no_window())
    seen = [seen, json.loads(below.stdout)]
    open(sys.argv[1], "w").write(json.dumps(seen))
else:
    print(json.dumps(seen))
"""


class NoWindow(unittest.TestCase):
    def test_nobody_asks_for_a_program_without_a_console_or_with_a_window(self) -> None:
        for file in (REPO / "trainer").rglob("*.py"):
            if file != Path(__file__).resolve():
                text = file.read_text("utf-8")
                for word in ("DETACHED_PROCESS", "CREATE_NEW_CONSOLE"):
                    self.assertNotIn(word, text, file)

    @unittest.skipUnless(os.name == "nt", "only Windows opens windows")
    def test_without_a_console_the_flag_is_given(self) -> None:
        import ctypes
        for page, flag in ((0, subprocess.CREATE_NO_WINDOW), (850, 0)):
            with mock.patch.object(ctypes, "windll") as windll:
                windll.kernel32.GetConsoleCP.return_value = page
                self.assertEqual(settings.no_window(), flag)

    @unittest.skipUnless(os.name == "nt", "only Windows opens windows")
    def test_the_program_that_outlives_the_worker_and_its_own_programs_show_none(self) -> None:
        """Started with the very flags of modal_place.beside, by the python.exe of an environment: the program and the one below it have a console, and nobody sees it."""
        with tempfile.TemporaryDirectory() as room:
            said, started = Path(room) / "said.json", []
            real = subprocess.Popen

            def instead(command, **how):
                started.append(real([sys.executable, "-c", LOOK, str(said), LOOK], **how))
                return started[-1]
            with mock.patch.object(modal_place.subprocess, "Popen", instead):
                modal_place.beside("close")
            self.assertEqual(started[0].wait(60), 0)
            end = time.monotonic() + 5
            while not said.is_file() and time.monotonic() < end:
                time.sleep(0.05)
            self.assertEqual(json.loads(said.read_text()), [[True, False], [True, False]])
