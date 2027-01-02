"""Which way the live face is drawn: the fastest first, a slower one with its reason when that cannot be, and what was compiled kept for the next start. With the real face
server, its real line, and engines made up for the test. No card draws here, so nothing is said about pictures a second."""
from __future__ import annotations

import importlib
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from ..live import face
from ..settings import REPO

FOLDER = str(REPO / "trainer/gpu/face_server")
RED, BLUE = Image.new("RGB", (64, 64), (200, 40, 40)), Image.new("RGB", (64, 64), (40, 40, 200))


class Made:
    """An engine that breaks in the ways named in `breaks`, as one whose 8 bit part does not fit its card."""

    name, many, breaks = "made up", 28, ()

    def __init__(self, model, ear, fast="") -> None:
        if fast in self.breaks:
            raise RuntimeError("out of memory on this card\nand more lines")
        self.way, self.warmed = fast, 0

    def warm(self) -> None:
        self.warmed += 1


class Ways(unittest.TestCase):
    def setUp(self) -> None:
        sys.path.insert(0, FOLDER)
        self.addCleanup(sys.path.remove, FOLDER)
        with mock.patch.dict(sys.modules):
            self.server, self.ways = importlib.import_module("server"), importlib.import_module("ways")
        kept = tempfile.TemporaryDirectory()
        self.addCleanup(kept.cleanup)
        self.root = Path(kept.name)
        self.model = self.root / "model"
        (self.model / "code/flash_head").mkdir(parents=True)
        (self.model / "code/flash_head/fp8_gemm.py").write_text("x = 1\n", "utf-8")
        for change in (mock.patch.object(self.server, "FlashHead", Made), mock.patch.object(Made, "breaks", ()), mock.patch.dict(os.environ),
                       mock.patch.object(self.ways.importlib.util, "find_spec", lambda name: types.SimpleNamespace() if name == "vllm" else None),
                       mock.patch.object(self.ways.tempfile, "gettempdir", lambda: str(self.root / "temp"))):
            change.start()
            self.addCleanup(change.stop)

    def asked(self, *more: str):
        with mock.patch.object(sys, "argv", ["server.py", str(self.model), str(self.root), *more]):
            return self.server.words()

    # --- the choice ---
    def test_a_lesson_asks_for_the_fastest_way_without_being_told(self) -> None:
        engine, way, why = self.server.loaded(self.asked())
        self.assertEqual((engine.way, way, why, engine.warmed), ("all", "all", "", 1))
        self.assertEqual(engine.name, "made up, fastest way, 8 bit")

    def test_without_the_8_bit_part_the_next_way_is_taken_before_anything_is_loaded(self) -> None:
        with mock.patch.object(self.ways.importlib.util, "find_spec", lambda name: None):
            engine, way, why = self.server.loaded(self.asked())
        self.assertEqual((engine.way, way), ("no-fp8", "no-fp8"))
        self.assertIn("vLLM", why)
        (self.model / "code/flash_head/fp8_gemm.py").unlink()
        self.assertIn("makers' code", self.server.loaded(self.asked())[2])
        self.assertEqual(self.server.loaded(self.asked("--fast", "slow"))[1:], ("", ""))  # asked for: no reason is needed

    def test_a_way_that_breaks_while_it_loads_begins_again_with_the_next_one(self) -> None:
        Made.breaks = ("all",)
        calls = []
        with mock.patch.object(sys, "argv", ["server.py", str(self.model), str(self.root), "--port", "8803", "--fast", "all"]), mock.patch.object(self.server.subprocess, "call", lambda c: calls.append(c) or 0), \
                mock.patch.object(self.server.os, "name", "nt"), self.assertRaises(SystemExit):
            self.server.loaded(self.server.words())
        with mock.patch.object(sys, "argv", calls[0][3:]):
            v = self.server.words()
            self.assertEqual((v.fast, v.port, v.model), ("no-fp8", 8803, self.model.resolve()))
            engine, way, why = self.server.loaded(v)
        self.assertEqual((way, why), ("no-fp8", "fastest way, 8 bit: RuntimeError: out of memory on this card"))
        # and if that breaks too: the first reason stays, and the slowest is the last one
        Made.breaks = ("all", "no-fp8")
        with mock.patch.object(self.server, "begin_again", side_effect=SystemExit) as again, self.assertRaises(SystemExit):
            self.server.loaded(v)
        self.assertEqual(again.call_args.args, ("", why))
        Made.breaks = self.ways.WAYS
        with self.assertRaises(RuntimeError):
            self.server.loaded(self.asked("--fast", "slow"))

    def test_on_a_rented_machine_it_begins_again_in_the_same_process_with_an_empty_card(self) -> None:
        done = []
        with mock.patch.object(self.server.os, "name", "posix"), mock.patch.object(self.server.os, "closerange", lambda *a: done.append("lines")), mock.patch.object(sys, "argv", ["server.py", "a", "b", "--why", "old", "--kept", "k"]), \
                mock.patch.object(self.server.os, "execv", lambda program, call: done.append(call)):
            self.server.begin_again("", "new")
        self.assertEqual(done[0], "lines")
        self.assertEqual(done[1][4:], ["a", "b", "--kept", "k", "--fast", "slow", "--why", "new"])

    # --- what was compiled ---
    def test_the_second_start_finds_what_the_first_one_compiled(self) -> None:
        packs, what = self.root / "packs", {"torch": "2.9", "card": "RTX", "code": "abc", "way": "all"}
        pack = self.ways.Pack(packs, what)
        self.assertFalse(pack.unpack())
        for n in range(3):
            (pack.here / f"kernel-{n}").write_bytes(b"1")
        self.assertTrue(pack.keep())
        again = self.ways.Pack(packs, what)
        self.assertTrue(again.unpack())
        self.assertEqual(again.found, 3)
        self.assertFalse(again.keep(), "nothing new: the pack stays")
        self.assertFalse(self.ways.Pack(packs, what | {"way": "no-fp8"}).unpack(), "another way is never taken for this one")
        again.file.write_bytes(b"half")
        broken = self.ways.Pack(packs, what)
        self.assertFalse(broken.unpack())
        self.assertIn("broken", broken.said)
        self.assertFalse(self.ways.Pack(packs, what | {"card": ""}).unpack())

    def test_a_server_with_a_kept_folder_writes_the_pack_after_it_is_warm(self) -> None:
        def warm(engine) -> None:
            (Path(os.environ["TORCHINDUCTOR_CACHE_DIR"]) / "kernel").write_bytes(b"1")

        with mock.patch.object(self.ways, "belongs_to", lambda model, way: {"torch": "1", "card": "c", "code": "d", "way": way}), mock.patch.object(Made, "warm", warm):
            self.server.loaded(self.asked("--kept", str(self.root / "kept")))
        self.assertEqual(len(list((self.root / "kept").glob("*.tar"))), 1)
        other = self.ways.belongs_to(self.model, "all")
        (self.model / "code/flash_head/fp8_gemm.py").write_text("x = 2\n", "utf-8")
        self.assertNotEqual(other["code"], self.ways.belongs_to(self.model, "all")["code"])

    # --- what a lesson hears ---
    def lesson(self, engine, way: str, why: str) -> socket.socket:
        """One connection to the real server side of a lesson."""
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        threading.Thread(target=self.server.Lesson(theirs, engine, way, why).run, daemon=True).start()
        return ours

    def test_every_lesson_hears_which_way_it_has_and_why(self) -> None:
        line = self.lesson(self.server.Drawn(), "no-fp8", "fastest way, 8 bit: it broke").makefile("rb")
        self.addCleanup(line.close)
        said = json.loads(line.read(struct.unpack("<I", line.read(4))[0])[1:])
        self.assertEqual((said["type"], said["way"], said["why"]), ("hello", "no-fp8", "fastest way, 8 bit: it broke"))

    def test_the_next_lesson_begins_with_nothing_of_the_one_before(self) -> None:
        engine = self.server.Drawn()
        for pictures, moods in (({"neutral": RED, "smile": BLUE}, {"neutral", "smile"}), ({"neutral": BLUE}, {"neutral"})):
            f = face.ServerFace.__new__(face.ServerFace)
            with mock.patch.object(face.socket, "create_connection", lambda *a: self.lesson(engine, "drawn", "")), mock.patch.object(face.heads, "points_of", return_value=None):
                f.__init__("127.0.0.1:1")
                f.start(pictures)
            self.assertEqual(set(engine.pictures), moods)
            self.assertEqual(engine.now, "neutral")
        self.assertGreater(int(np.asarray(engine.pictures["neutral"])[100, 100, 2]), 150)


if __name__ == "__main__":
    unittest.main()
