"""The card of a live class (trainer/gpu/class_card.py and backend/modal_live/class_app.py) with the Modal of tests/fake_modal and the drawn face: start, ready, a sentence through
the bridge, lost, silent, over, and never two for one class. It proves the way, not the work of a card: no face is drawn here."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from ..gpu import class_card, cloud
from ..live import face
from ..settings import REPO
from .helper import Folder
from .modal_here import KILL, ModalHere
from .test_face import voice

GREY = Image.new("RGB", (300, 300), (120, 120, 120))


class AtModal(ModalHere, Folder):
    def setUp(self) -> None:
        super().setUp()
        change = mock.patch.dict(os.environ, self.modal_env(self.data) | {"TRAINER_CLASS_DRAWN": "1"})
        change.start()
        self.addCleanup(change.stop)
        (self.private / "class-trial.json").write_text(json.dumps({"good": True}), "utf-8")

    def program(self) -> subprocess.Popen:
        """class_card.py as the school starts it."""
        p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "trainer.gpu.class_card", "serve"], cwd=REPO, stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        def over() -> None:
            p.stdin.close()
            p.wait(60)
            p.stdout.close()
        self.addCleanup(over)
        return p

    def ask(self, p: subprocess.Popen, **what) -> dict:
        p.stdin.write(json.dumps(what) + "\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    def ready(self, p: subprocess.Popen, place: str) -> str:
        end = time.monotonic() + 60
        while (card := self.ask(p, running=True)["cards"].get(place, {})).get("state") != "ready":
            self.assertLess(time.monotonic(), end, (card, self.logs()))
            time.sleep(0.2)
        return card["address"]

    def over(self, p: subprocess.Popen, place: str) -> dict:
        end = time.monotonic() + 60
        while place in self.ask(p, running=True)["cards"]:
            self.assertLess(time.monotonic(), end, self.logs())
            time.sleep(0.2)
        return class_card.read(place)

    def apps(self) -> list[str]:
        return [a["description"] for a in cloud.apps() if cloud._running(a)]

    def drawn_programs(self) -> list[int]:
        return [pid for c in self.calls() for pid in c.get("children", ()) if _lives(pid)]

    def test_a_class_gets_a_card_speaks_and_gives_it_back(self) -> None:
        p = self.program()
        self.assertEqual(self.ask(p, why_not=True), {"why_not": ""})
        self.assertEqual(self.ask(p, running=True), {"cards": {}})
        self.assertEqual(self.ask(p, start="haifa-1", longest_s=600, silent_s=60), {"ok": True})
        self.assertEqual(self.ask(p, start="haifa-1", longest_s=600, silent_s=60), {"ok": True})  # said twice
        address = self.ready(p, "haifa-1")
        f = face.ServerFace(address)
        self.addCleanup(f.close)
        with mock.patch.object(face.heads, "points_of", return_value=None):
            f.start({"neutral": GREY})
            self.assertEqual(len(list(f.speak(voice(1, (0, 1))))), 56)
        self.assertEqual(f.state()["face"], "drawn pictures for the tests")
        self.assertEqual(len(self.calls()), 1)
        call = self.calls()[0]
        self.assertEqual((call["options"]["gpu"], call["options"]["timeout"]), ("RTX-PRO-6000", 720))
        self.assertTrue(self.apps()[0].startswith("uavatar-class-"), "an app of its own: no step of the trainer stops it")
        self.assertFalse(cloud.ours(cloud.apps()[0]))
        said = class_card.read("haifa-1")
        self.assertLessEqual({"app", "container", "loading"}, set(said["parts"]), said)
        self.assertEqual(self.ask(p, stop="haifa-1"), {"ok": True})
        said = self.over(p, "haifa-1")
        self.assertEqual((said["state"], said["confirmed"], said["problem"]), ("ended", True, ""))
        self.assertEqual((self.apps(), self.working()), ([], []))
        self.wait(lambda: not self.drawn_programs(), 5, "the face server runs on")
        self.assertEqual(self.ask(p, start="haifa-1", longest_s=600, silent_s=60), {"ok": True})
        self.assertEqual(len(self.calls()), 1, "a place that is over never gets a second card")
        self.assertEqual(self.ask(p, stop="haifa-1"), {"ok": True})

    def test_two_copies_of_the_service_start_one_card_and_both_see_it(self) -> None:
        one, two = self.program(), self.program()
        for p in (one, two):
            p.stdin.write(json.dumps({"start": "haifa-2", "longest_s": 600, "silent_s": 60}) + "\n")
            p.stdin.flush()
        self.assertEqual([json.loads(p.stdout.readline()) for p in (one, two)], [{"ok": True}] * 2)
        self.assertEqual(self.ready(one, "haifa-2"), self.ready(two, "haifa-2"))
        self.assertEqual(len(self.calls()), 1)
        mine = class_card.read("haifa-2")
        self.ask(two, stop="haifa-2")  # also the copy that did not start it ends it
        self.over(two, "haifa-2")
        self.assertEqual(self.over(one, "haifa-2")["began"], mine["began"])
        self.assertEqual(self.working(), [])

    def test_when_the_service_dies_its_cards_end(self) -> None:
        p = self.program()
        self.ask(p, start="haifa-3", longest_s=600, silent_s=60)
        self.ready(p, "haifa-3")
        os.kill(p.pid, KILL)
        self.wait(lambda: not self.working(), say="a card runs on without its service")
        self.wait(lambda: not self.drawn_programs(), 5, "the face server runs on")
        with mock.patch.object(class_card, "GONE", 0):  # the next service looks a little later
            self.assertEqual(class_card.Cards().running(), {})
        said = class_card.read("haifa-3")
        self.assertEqual((said["state"], said["confirmed"], said["problem"]), ("ended", True, "its program was gone"))

    def test_a_container_that_is_lost_ends_the_card_and_is_not_paid_twice(self) -> None:
        p = self.program()
        self.ask(p, start="haifa-4", longest_s=600, silent_s=60)
        self.ready(p, "haifa-4")
        self.kill(self.calls()[0])
        said = self.over(p, "haifa-4")
        self.assertIn("closed the connection", said["problem"])
        self.assertEqual(len(self.calls()), 1)

    def card(self, place: str, longest: float, silent: float, **order) -> class_card.Card:
        c = class_card.Card(place, longest, silent, drawn=True)
        c.order |= order
        self.addCleanup(lambda: (c.end(), c.join(30)))
        c.begin()
        return c

    def test_the_second_container_of_one_start_loads_nothing(self) -> None:
        book = self.home / "volumes/uavatar-work/starts" / class_card.app_of("haifa-5")
        book.parent.mkdir(parents=True)
        book.write_text("the same start", "utf-8")
        c = self.card("haifa-5", 600, 60, start="the same start")
        self.wait(lambda: class_card.read("haifa-5").get("problem"), say="it did not notice")
        self.assertIn("not paid twice", class_card.read("haifa-5")["problem"])
        self.assertEqual(self.calls()[0].get("children"), [])
        c.end()

    def test_nobody_looks_and_it_ends_by_itself(self) -> None:
        c = self.card("haifa-6", 600, 8)  # longer than the five seconds between two looks at a card that is not there yet
        self.wait(lambda: class_card.read("haifa-6").get("state") == "ready")
        began = time.monotonic()
        while time.monotonic() - began < 11:  # longer than the silence: the school looks, so it stays
            class_card._mark("haifa-6", "here")
            time.sleep(0.5)
        self.assertEqual(class_card.read("haifa-6")["state"], "ready", self.logs())
        self.wait(lambda: not self.working(), say="a card that nobody wants runs on")
        c.join(40)
        self.assertEqual(class_card.read("haifa-6")["state"], "ended")

    def test_the_longest_time_is_over(self) -> None:
        c = self.card("haifa-7", 8, 60)
        self.wait(lambda: self.calls() and not self.working(), say="it runs beyond its time")
        c.join(40)
        self.assertTrue(class_card.read("haifa-7")["confirmed"])

    def test_no_card_is_free(self) -> None:
        self.faults(full=True)
        p = self.program()
        self.ask(p, start="haifa-8", longest_s=600, silent_s=60)
        self.wait(lambda: self.calls())
        self.assertEqual(self.ask(p, running=True)["cards"]["haifa-8"]["state"], "starting")
        self.ask(p, stop="haifa-8")
        self.over(p, "haifa-8")
        self.assertEqual([c.get("began") for c in self.calls()], [None], "nothing ever worked")

    def test_what_has_to_be_there_first(self) -> None:
        cards = class_card.Cards()

        def refused(words: str) -> None:
            with self.assertRaisesRegex(cloud.Refused, words):
                cards.start("haifa-9", 600, 60)

        trial = self.private / "class-trial.json"
        trial.write_text(json.dumps({"good": False}), "utf-8")
        refused("No trial")
        trial.write_text(json.dumps({"good": True}), "utf-8")
        with mock.patch.dict(os.environ, TRAINER_KEYS="memory"):
            refused("token is not in the key store")
        with self.assertRaisesRegex(cloud.Refused, "no name"):
            cards.start("../haifa", 600, 60)
        with self.assertRaisesRegex(cloud.Refused, "5 hours"):
            cards.start("haifa-9", 10**6, 60)
        file = self.private / "walls.json"
        said = json.loads(file.read_text("utf-8"))
        file.write_text(json.dumps(said | {"month": 0.1}), "utf-8")
        refused("limit of this month does not pay")
        file.write_text(json.dumps(said | {"for": "2026-12"}), "utf-8")
        refused("given for 2026-12")
        self.assertEqual((self.calls(), class_card.Cards().running()), ([], {}))


def _lives(pid: int) -> bool:
    if os.name != "nt":
        return Path(f"/proc/{pid}").exists()
    import ctypes
    handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
    code = ctypes.c_ulong()
    ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(handle)
    return bool(handle) and code.value == 259


if __name__ == "__main__":
    unittest.main()
