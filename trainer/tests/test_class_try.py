"""The trial of a live class, the load test and the voice beside the face (trainer/gpu/class_try.py, beside.py, voice_door.py) with the Modal of tests/fake_modal: limits first, one
card or several, measured through the real bridge, and everything ended afterwards. The face is drawn and the voice a tone: no number here says anything about a card."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from ..gpu import beside, class_card, class_try, cloud, voice_door
from ..video import cv2
from .helper import WithService
from .modal_here import ModalHere
from .test_face import voice

LIVE = {"good": True, "why": ""}


def sound(file: Path, seconds: float, rate: int = 16000) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(file), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(voice(seconds, (0, seconds)))
    return file


class AtModal(ModalHere, WithService):
    """An avatar with a lesson in its own voice, and limits for the tests."""

    limits = {"steps": dict.fromkeys("abcdef", 0.0) | {"t_class": 3.0, "t_load": 6.0, "t_beside": 3.0}}

    def use(self, folder) -> None:
        super().use(folder)
        change = mock.patch.dict(os.environ, self.modal_env(folder, **self.limits) | {"TRAINER_FACE_STAND_IN": "1"})
        change.start()
        self.addCleanup(change.stop)

    def setUp(self) -> None:
        super().setUp()
        self.id = self.ask.checked()
        change = mock.patch.dict(os.environ, TRAINER_WHO=self.id)
        change.start()
        self.addCleanup(change.stop)
        self.folder_ = self.data / "avatars" / self.id
        for n in range(3):
            sound(self.folder_ / f"lesson/try-01/spoken/{n}.wav", 6)
        (self.folder_ / "photos").mkdir(exist_ok=True)
        Image.new("RGB", (512, 512), (120, 160, 140)).save(self.folder_ / "photos/board_closeup.png")
        drawn = class_try.order
        for p in (mock.patch.object(class_try, "order", lambda run, cards: drawn(run, cards, drawn=True)), mock.patch.object(class_try, "SENTENCE", 3.0)):
            p.start()
            self.addCleanup(p.stop)

    def own(self) -> dict:
        return json.loads((self.private / "class-trial.json").read_text("utf-8"))


class OneCard(AtModal):
    def test_ten_minutes_shortened_through_the_real_bridge(self) -> None:
        said: list[str] = []
        entry = class_try.step(said.append, minutes=0.15)[0]
        self.assertEqual((entry["open"], entry["nothing_runs"]), (False, True), self.logs())
        card = entry["verdict"]["cards"][0]
        self.assertEqual((card["sentences"], card["way"]), (3, "drawn pictures for the tests"), card)
        self.assertLess(card["first_picture"], 3)
        self.assertEqual((card["card_steps"], card["card_late_steps"]), (12, 0), "what the card did came through the bridge too")
        self.assertGreater(card["card_per_second"], 100, "a drawing is made in no time")
        self.assertTrue(0 < card["kb"] < 30, card)
        self.assertLessEqual({"app", "container", "loading"}, set(card["parts"]))
        self.assertIsNone(entry["verdict"]["good"])
        self.assertIsNone(self.own()["good"])
        with self.assertRaisesRegex(cloud.Refused, "No trial"):  # practice opens nothing for a school
            class_card.Cards().start("haifa", 600, 60)
        self.assertEqual((len(self.calls()), self.working()), (1, []))
        line = self.book()[-1]
        self.assertEqual((line["step"], line["word"], line["open"]), ("t", "class", False))
        self.assertLessEqual(line["dollars"], line["reserved"])
        self.assertTrue((self.private / "runs" / line["run"] / "measured.json").is_file())

    def test_the_time_of_the_card_begins_when_its_software_lies_there(self) -> None:
        """On 29 December 2026 the software of `fast` took seven minutes to put together (418 s in the log of that run): a third of this trial's estimate would be over before there is a card."""
        self.faults(build=25)
        said: list[str] = []
        entry = class_try.step(said.append, minutes=0.1)[0]
        call = self.calls()[0]
        left = float(call["options"]["env"]["UAV_CLASS_END_AT"]) - call["asked"]
        self.assertGreater(left, entry["deadline_s"] - 60 - 18, "the seconds of the building were taken from the card")
        self.assertEqual((len(self.calls()), entry["nothing_runs"]), (1, True), self.logs())
        self.assertTrue(any("No card runs yet" in line for line in said), said)

    def test_what_is_likely_and_the_most_are_two_things(self) -> None:
        cost = class_try.step(only_cost=True)[0]
        self.assertRegex(cost["estimate"], r"^about 21 minutes of work and 1\.5 for the start and the end: [0-9.]+ dollars\. It can be less or more")
        self.assertRegex(cost["at_most"], r"^45 minutes and .* dollars, or your own limit when that is less\. Then it ends by itself")
        self.assertRegex(cloud.told(class_try.expected(), "class", 1.0)["at_most"], r"^1[0-5] minutes and 1\.00 dollars\. Then it ends by itself")

    def test_without_its_own_limit_nothing_starts_and_when_it_is_used_up_neither(self) -> None:
        file = self.private / "walls.json"
        walls = json.loads(file.read_text("utf-8"))
        file.write_text(json.dumps(walls | {"steps": dict.fromkeys("abcdef", 0.0)}), "utf-8")
        with self.assertRaisesRegex(cloud.Refused, "no limit for this test"):
            class_try.step(lambda _: None)
        file.write_text(json.dumps(walls | {"steps": dict.fromkeys("abcdef", 0.0) | {"t_class": 0.05}}), "utf-8")
        with self.assertRaisesRegex(cloud.Refused, "does not begin: its wall"):
            class_try.step(lambda _: None, minutes=0.1)
        self.assertEqual(self.calls(), [])

    def test_a_card_that_breaks_while_it_speaks_is_a_bad_trial(self) -> None:
        def breaks() -> None:
            self.wait(lambda: any(c.get("port") for c in self.calls()))
            self.wait(lambda: '"ready"' in self.logs(), say="it was never ready")
            time.sleep(2)
            self.kill(self.calls()[0])

        t = threading.Thread(target=breaks)
        t.start()
        entry = class_try.step(lambda _: None, minutes=0.5)[0]
        t.join()
        self.assertIs(entry["verdict"]["good"], False)
        self.assertEqual(len(self.calls()), 1, "a lost container is not paid twice")
        self.assertFalse(self.own()["good"])

    def test_two_starts_at_once(self) -> None:
        with cloud.one_at_a_time(), self.assertRaisesRegex(cloud.Refused, "Another step runs"):
            class_try.step(lambda _: None, minutes=0.1)
        self.assertEqual(self.calls(), [])


class TwoCards(AtModal):
    def test_a_lesson_on_each_at_the_same_time_and_the_price_counts_for_both(self) -> None:
        entry = class_try.step(lambda _: None, cards=2, minutes=0.15)[0]
        self.assertEqual([c.get("sentences") for c in entry["verdict"]["cards"]], [3, 3], self.logs())
        self.assertEqual((len(self.calls()), self.working(), entry["nothing_runs"]), (2, [], True))
        began = [c["began"] for c in self.calls()]
        self.assertLess(abs(began[0] - began[1]), 20)
        self.assertEqual({a["description"] for a in cloud.apps()} - {"uavatar-m01-class"}, {"uavatar-m01-class-1", "uavatar-m01-class-2"}, "the third one only put the software together")
        self.assertAlmostEqual(entry["hourly"], 2 * cloud.per_hour(cloud.rates(), gpu=True), 2)
        self.assertFalse((self.private / "class-trial.json").exists())
        with self.assertRaisesRegex(cloud.Refused, "2 to 4 cards"):
            class_try.step(lambda _: None, cards=9)


class TheNumbers(unittest.TestCase):
    good = {"card_per_second": 29.3, "card_steps": 600, "card_late_steps": 2, "per_second": 28.9, "kb": 23.2, "needs_megabits": 4.6, "first_picture": 1.4, "late": 2, "pictures": 9000, "way": "FlashHead, fastest way, 8 bit"}

    def test_the_verdict_of_the_trial(self) -> None:
        self.assertEqual(class_try.verdict([self.good])["good"], True)
        for change, word, card, line in (({"card_per_second": 21.0, "per_second": 20.6, "late": 900}, "the card draws 21.0 .*not 25$", False, None), ({"per_second": 14.0}, "draws 29.3 .*only 14.0 arrive here.*the line is too slow", True, False),
                                         ({"first_picture": 6}, "first picture", True, False), ({"late": 900}, "late", True, False), ({"problem": "gone"}, "gone", False, None)):
            said = class_try.verdict([self.good, self.good | change])
            self.assertEqual((said["good"], said["card"], said["line"]), (False, card, line), change)
            self.assertRegex(said["why"], f"card 2: .*{word}")
        self.assertEqual([class_try.verdict([self.good])[k] for k in ("card", "line")], [True, True])
        self.assertIn("without their pictures", class_try.summed([{"first": None, "pictures": 0, "late": 0, "seconds": 0}])["problem"])

    def test_the_verdict_of_the_voice_beside_the_face(self) -> None:
        face = {"steps": 300, "halves": [{"per_second": 29.0, "late_steps": 0}, {"per_second": 27.0, "late_steps": 1}]}
        talks = {"first_sentence": 1.9, "work_for_a_second": 0.7}
        self.assertEqual(beside.verdict(face, talks)["fits"], True)
        slow = face | {"halves": [face["halves"][0], {"per_second": 22.0, "late_steps": 90}]}
        self.assertRegex(beside.verdict(slow, talks)["why"], "22.0 pictures a second beside the voice.*90 of 150")
        self.assertIs(beside.verdict(face, {"problem": "The graphics memory is not enough"})["fits"], False)
        self.assertIsNone(beside.verdict(face | {"stand_in": True}, talks)["fits"])


class Drop:
    """A line that carries only so many bytes a second, between this PC and the face server."""

    def __init__(self, address: str, bytes_a_second: float) -> None:
        self.carried = 0  # bytes that came back through it
        self.to, self.speed, self.door = address, bytes_a_second, socket.create_server(("127.0.0.1", 0))
        self.address = f"127.0.0.1:{self.door.getsockname()[1]}"
        threading.Thread(target=self._one, daemon=True).start()

    def _one(self) -> None:
        here, _ = self.door.accept()
        host, _, port = self.to.rpartition(":")
        there = socket.create_connection((host, int(port)))
        for s in (here, there):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 15)

        def copy(a: socket.socket, b: socket.socket, slowly: bool) -> None:
            try:
                while piece := a.recv(1 << 13):
                    b.sendall(piece)
                    if slowly:
                        self.carried += len(piece)
                        time.sleep(len(piece) / self.speed)
            except OSError:
                pass
            b.close()
        threading.Thread(target=copy, args=(here, there, False), daemon=True).start()
        copy(there, here, True)


class TheLine(unittest.TestCase):
    """The face server with drawn pictures behind a slow line: what it draws, and what arrives."""

    def setUp(self) -> None:
        self.room = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.room, True)
        self.heard = sound(self.room / "heard.wav", 6)
        luck = np.random.default_rng(1)  # a picture with something in it: a plain one is 3 kB at any quality
        self.start = self.room / "start.png"
        Image.fromarray(luck.integers(90, 160, (64, 64, 3), np.uint8)).resize((512, 512), Image.BICUBIC).save(self.start)

    def test_a_slow_line_is_not_taken_for_a_slow_card(self) -> None:
        with class_try.drawn_server() as address, mock.patch.object(class_try, "SENTENCE", 3.0):
            quick = class_try.measure(address, self.heard, self.start, 0.1)
            slow = class_try.measure(Drop(address, 10 * quick["kb"] * 1000).address, self.heard, self.start, 0.1)
        self.assertLess(slow["per_second"], 20, slow)
        self.assertGreater(slow["card_per_second"], 100, slow)
        self.assertEqual(slow["kb"], quick["kb"])
        said = class_try.verdict([slow | {"way": "a card"}])
        self.assertEqual((said["good"], said["card"], said["line"]), (False, True, False), said)

    def test_a_picture_fits_through_a_normal_line(self) -> None:
        """Smaller than at quality 90, which was 8 megabits a second for the real face."""
        seen = np.asarray(Image.open(self.start).convert("RGB"))
        at_90 = len(cv2.imencode(".jpg", seen[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])[1]) / 1000
        with class_try.drawn_server() as address, mock.patch.object(class_try, "SENTENCE", 3.0):
            line = Drop(address, 1e12)
            seen = class_try.measure(line.address, self.heard, self.start, 0.05)
        self.assertLess(line.carried / seen["pictures"] / 1000, 0.7 * at_90, "counted in the line")
        self.assertAlmostEqual(seen["kb"], line.carried / seen["pictures"] / 1000, delta=1.5)


class VoiceBeside(AtModal):
    def test_the_way_through_the_container(self) -> None:
        entry = beside.practise(lambda _: None)
        said = entry["answer"].get("result", entry["answer"])
        self.assertEqual(said["verdict"]["fits"], None, (said, self.logs()))
        self.assertGreater(said["voice"]["sentences"], 1)
        self.assertEqual(len(said["face"]["halves"]), 2)
        self.assertFalse((self.private / "voice-beside.json").exists())
        self.assertEqual(self.working(), [])

    def test_a_class_has_the_voice_only_after_a_good_measurement_and_then_it_answers_through_the_bridge(self) -> None:
        (self.private / "class-trial.json").write_text(json.dumps(LIVE), "utf-8")
        with mock.patch.dict(os.environ, TRAINER_CLASS_VOICE="1"):
            self.assertFalse(class_card.with_voice())
            (self.private / "voice-beside.json").write_text('{"fits": true}', "utf-8")
            self.assertTrue(class_card.with_voice())
            cards = class_card.Cards(drawn=True)
            self.addCleanup(cards.end)
            cards.start("haifa-v", 600, 60)
        self.assertFalse(class_card.with_voice(), "off by itself")
        self.wait(lambda: cards.running().get("haifa-v", {}).get("state") == "ready", say="the card with a voice is not ready")
        like = sound(self.data / "like.wav", 1)
        through = subprocess.Popen([sys.executable, "-X", "utf8", voice_door.__file__, "through", cards.running()["haifa-v"]["voice"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.addCleanup(lambda: (through.stdin.close(), through.wait(20), through.stdout.close()))
        self.assertTrue(json.loads(through.stdout.readline())["ready"])
        for text, end in (({"say": "Oh, well done!", "about": "glad", "like": str(like)}, {"seconds": 0.75, "heard": "Oh, well done!"}), ({"train": "reading/"}, {"problem": "A training does not go through this door"})):
            through.stdin.write(json.dumps(text) + "\n")
            through.stdin.flush()
            self.assertLessEqual(end.items(), json.loads(through.stdout.readline()).items())


class TheDoor(unittest.TestCase):
    def test_a_file_goes_over_once_and_only_under_its_own_checksum(self) -> None:
        asked: list[dict] = []

        class Program(voice_door.Drawn):
            def ask(self, q):
                asked.append(q | {"bytes": Path(q["like"]).stat().st_size})
                return super().ask(q)

        room = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, room, True)
        like = sound(room / "like.wav", 0.5)
        ours, theirs = socket.socketpair()
        (room / "card").mkdir()
        threading.Thread(target=voice_door._answers, args=(theirs, Program(), room / "card"), daemon=True).start()
        with mock.patch.object(voice_door.socket, "create_connection", return_value=ours):
            door = voice_door.Through("127.0.0.1:1")
        self.addCleanup(door.close)
        for _ in range(2):
            self.assertEqual(door.ask({"say": "Hmm.", "like": str(like)})["heard"], "Hmm.")
        self.assertEqual([a["bytes"] for a in asked], [like.stat().st_size] * 2)
        self.assertEqual(len(list((room / "card").iterdir())), 1)
        self.assertIn("broken", voice_door._answer({"put": "00", "kind": "like", "data": "aGk="}, None, room)["problem"])
        self.assertIn("problem", voice_door._answer({"say": "x", "like_is": "../../secret"}, None, room))


if __name__ == "__main__":
    unittest.main()
