"""The trial of a live class, the load test and the voice beside the face (trainer/gpu/class_try.py, beside.py, voice_door.py) with the Modal of tests/fake_modal: limits first, one
card or several, measured through the real bridge, and everything ended afterwards. The face is drawn and the voice a tone: no number here says anything about a card."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

from PIL import Image

from ..gpu import beside, class_card, class_try, cloud, voice_door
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
        self.assertEqual({a["description"] for a in cloud.apps()}, {"uavatar-m01-class-1", "uavatar-m01-class-2"})
        self.assertAlmostEqual(entry["hourly"], 2 * cloud.per_hour(cloud.rates(), gpu=True), 2)
        self.assertFalse((self.private / "class-trial.json").exists())
        with self.assertRaisesRegex(cloud.Refused, "2 to 4 cards"):
            class_try.step(lambda _: None, cards=9)


class TheNumbers(unittest.TestCase):
    good = {"per_second": 28.9, "first_picture": 1.4, "late": 2, "pictures": 9000, "way": "FlashHead, fastest way, 8 bit"}

    def test_the_verdict_of_the_trial(self) -> None:
        self.assertEqual(class_try.verdict([self.good])["good"], True)
        for change, word in (({"per_second": 21.0}, "not 25"), ({"first_picture": 6}, "first picture"), ({"late": 900}, "late"), ({"problem": "gone"}, "gone")):
            said = class_try.verdict([self.good, self.good | change])
            self.assertIs(said["good"], False)
            self.assertRegex(said["why"], f"card 2: .*{word}")
        self.assertIn("without their pictures", class_try.summed([{"first": None, "pictures": 0, "late": 0, "seconds": 0}])["problem"])

    def test_the_verdict_of_the_voice_beside_the_face(self) -> None:
        face = {"steps": 300, "halves": [{"per_second": 29.0, "late_steps": 0}, {"per_second": 27.0, "late_steps": 1}]}
        talks = {"first_sentence": 1.9, "work_for_a_second": 0.7}
        self.assertEqual(beside.verdict(face, talks)["fits"], True)
        slow = face | {"halves": [face["halves"][0], {"per_second": 22.0, "late_steps": 90}]}
        self.assertRegex(beside.verdict(slow, talks)["why"], "22.0 pictures a second beside the voice.*90 of 150")
        self.assertIs(beside.verdict(face, {"problem": "The graphics memory is not enough"})["fits"], False)
        self.assertIsNone(beside.verdict(face | {"stand_in": True}, talks)["fits"])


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

        import socket
        import tempfile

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
