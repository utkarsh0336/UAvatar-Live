"""His speaking films: the sound, the pieces, the walls and the order, and what the container says when something breaks. No GPU, no internet, no model."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from trainer import store
from trainer.gpu import cloud, prompt14, speaking as run
from trainer.steps import clips, speaking, speaking_program as program
from trainer.video import read_sound

RATES = {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}
STEPS = {"a": 2.0, "b": 10.0, "c": 12.0, "d": 8.0, "e": 6.0, "f": 2.0}  # made up: the real walls are private
WALLS = {"MONTH": 38.0, "PRACTICE": 2.0, "STEPS": STEPS | {"d_speaking_try": 1.2, "d_speaking": 3.0}}


def tone(file: Path, seconds: float, loud: float = 0.3) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(round(seconds * speaking.VOICE)) / speaking.VOICE
    speaking.write_sound(file, loud * np.sin(2 * np.pi * 200 * t), speaking.VOICE)
    return file


class InAFolder(unittest.TestCase):
    def setUp(self) -> None:
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)


class TheSound(InAFolder):
    def test_real_pauses_with_a_quiet_room_and_the_second_of_every_sentence(self) -> None:
        files = [(id, tone(self.folder / f"{id}.wav", s)) for id, s in (("s01", 1.68), ("s02", 3.84), ("s03", 4.28))]
        sound, places = speaking.one_sound(files)
        self.assertEqual(places, [{"id": "s01", "at": 0.8, "seconds": 1.68}, {"id": "s02", "at": 2.83, "seconds": 3.84}, {"id": "s03", "at": 7.02, "seconds": 4.28}])
        self.assertAlmostEqual(len(sound) / speaking.VOICE, 12.5, places=3)
        for a, b in ((0.0, 0.8), (2.48, 2.83), (6.67, 7.02), (11.3, 12.5)):  # before, between, after: low, and never a dead zero
            part = sound[round(a * speaking.VOICE):round(b * speaking.VOICE)]
            loud = 20 * np.log10(np.sqrt((part**2).mean()))
            self.assertTrue(-72 < loud < -55, f"{a} s: {loud:.0f} dB")
            self.assertGreater(np.abs(part[:4800]).max(), 0)
        self.assertRaises(ValueError, speaking.one_sound, files, between=[0.3])
        self.assertEqual(speaking.one_sound(files, between=[0.5, 1.0])[1][2]["at"], round(0.8 + 1.68 + 0.5 + 3.84 + 1.0, 3))

    def test_the_ear_gets_whole_steps_and_the_film_ends_with_the_sound(self) -> None:
        self.assertEqual([program.steps(n) for n in (1, 33, 34, 61, 62, 313)], [1, 1, 2, 2, 3, 11])
        for seconds in (0.5, 1.32, 10.0, 12.5):
            sound = np.random.default_rng(1).normal(0, 0.1, round(seconds * program.RATE)).astype(np.float32)
            ears, many = program.heard(sound, None)
            self.assertEqual(many, int(np.ceil(seconds * 25)))
            self.assertEqual(len(ears), (33 + 28 * (program.steps(many) - 1)) * program.STEP)
            np.testing.assert_array_equal(ears[:len(sound)], sound)
            self.assertGreater(np.abs(ears[-program.STEP:]).max(), 0)

    def test_a_silent_piece_is_heard_beside_his_voice(self) -> None:
        """Alone it would be made as loud as a voice, and the mouth would move to the hiss."""
        quiet, voice = np.full(16000, 0.0008, np.float32), np.full(32000, 0.2, np.float32)
        ears, many = program.heard(quiet, voice)
        self.assertEqual((many, len(ears) % program.STEP), (25, 0))
        film = (33 + 28 * (program.steps(many) - 1)) * program.STEP
        self.assertLess(np.abs(ears[:film + round(program.GAP * program.RATE)]).max(), 0.001)
        self.assertAlmostEqual(float(ears[film + round(program.GAP * program.RATE) + 10]), 0.2, places=5)


class ThePieces(InAFolder):
    """An avatar as far as the first look needs it: a drawn figure, three sounds, a wall. The avatars of the owner are not touched."""

    def setUp(self) -> None:
        super().setUp()
        self.a = types.SimpleNamespace(poses=[types.SimpleNamespace(id="ready", file="poses/ready/try-01/pose.png")])
        self.at, self.room = self.folder / "avatar", self.folder / "classroom.png"
        file = self.at / "poses/ready/try-01/pose.png"
        file.parent.mkdir(parents=True)
        figure = Image.new("RGBA", (960, 960))
        ImageDraw.Draw(figure).rectangle((40, 150, 630, 959), fill=(90, 120, 200, 255))
        figure.save(file)
        (self.at / "photos").mkdir()
        Image.new("RGB", (1024, 1024), (120, 100, 90)).save(self.at / "photos/board_closeup.png")
        Image.new("RGB", (1536, 864), (230, 225, 215)).save(self.room)
        for id, s in (("s01", 1.0), ("s02", 1.5), ("s03", 2.0)):
            tone(self.at / f"lesson/try-01/lesson-audio/{id}.wav", s)
        patch = mock.patch.object(cloud, "folder", return_value=self.folder / "modal")
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_job_file_of_the_first_look(self) -> None:
        pieces = run.try_pieces(self.a, self.at, self.room)
        jobs = self.folder / "modal/runs/speaking-try/jobs"
        self.assertEqual(json.loads((jobs / "pieces.json").read_text("utf-8")), pieces)
        self.assertEqual([p["id"] for p in pieces], [f"{n}-{s}" for s in (11, 12) for n in ("a-green", "b-classroom", "listens", "nods", "c-closer")])  # every form once, then again
        for p in pieces:
            with Image.open(jobs / p["picture"]) as picture:
                self.assertEqual(list(picture.size), p["size"])
            self.assertFalse(any(edge % 16 for edge in p["size"]))
            self.assertEqual(len(program.read(jobs / p["sound"])), p["samples"])  # 16 kHz, one channel, or read() refuses it
            self.assertAlmostEqual(len(read_sound(jobs / p["voice"], speaking.VOICE)) / speaking.VOICE, p["samples"] / program.RATE, places=3)
            silent = p["id"].startswith(("listens", "nods"))
            self.assertEqual(("level" in p, "sentences" in p), (silent, not silent))
            self.assertEqual("lips stay closed" in p["sentence"], silent)
        self.assertEqual((pieces[1]["size"], "whole" in pieces[1]), ([416, 720], False))
        left, top, right, bottom = pieces[0]["whole"]["window"]
        self.assertEqual((pieces[0]["whole"]["side"], bottom, [right - left, bottom - top]), (640, 640, pieces[0]["size"]))

    def test_around_the_window_the_wall_goes_on(self) -> None:
        pictures = np.zeros((2, 592, 512, 3), np.uint8)
        pictures[:, :, :] = (0, 177, 64)
        pictures[:, 0], pictures[:, :, -1] = 9, 9  # the outermost pixels of the picture packer
        out = program.whole(pictures, {"side": 640, "window": [0, 48, 512, 640]})
        self.assertEqual(out.shape, (2, 640, 640, 3))
        self.assertTrue((out == (0, 177, 64)).all())

    def test_what_is_missing_is_said(self) -> None:
        self.room.unlink()
        self.assertRaisesRegex(cloud.Refused, "classroom.png", run.try_pieces, self.a, self.at, self.room)
        (self.at / "lesson/try-01/lesson-audio/s02.wav").unlink()
        self.assertRaisesRegex(cloud.Refused, "s02", run.try_pieces, self.a, self.at, self.room)

    def test_the_cost_is_an_estimate_until_films_have_come_back(self) -> None:
        pieces = run.try_pieces(self.a, self.at, self.room)
        with mock.patch.object(cloud, "rates", return_value=RATES):
            before = run.expected(pieces)
            self.assertIn("an estimate", before["from"])
            for id, practice in (("one", False), ("two", True)):
                file = self.folder / f"modal/runs/speaking-try/came/done/{id}/result.json"
                file.parent.mkdir(parents=True)
                file.write_text(json.dumps({"a_step": 4.0 if not practice else 0.01, "size": list(run.FRAME), "practice": practice}), "utf-8")
            after = run.expected(pieces)
        self.assertIn("measured", after["from"])
        self.assertLess(after["seconds_on_the_card"], before["seconds_on_the_card"])


class TheWallAndTheOrder(unittest.TestCase):
    def book(self, *steps: dict) -> dict:
        return {"month": "2026-12", "start": 0.0, "practice": [], "judged": {}, "steps": [{"step": "c", "word": "measure", "dollars": 1.0, "open": False}, *steps]}

    def start(self, book: dict, walls: dict = WALLS):
        sent, a = [], (types.SimpleNamespace(poses=[]), Path("avatar"))
        with mock.patch.object(cloud, "walls", return_value=walls), mock.patch.object(cloud, "ledger", return_value=book), mock.patch.object(cloud, "gpu_step", return_value={}) as card, \
                mock.patch.object(cloud, "rates", return_value=RATES), mock.patch.object(prompt14, "avatar", return_value=a), \
                mock.patch.object(run, "try_pieces", return_value=[{"id": "x", "size": [416, 720], "samples": 160000}]) as made, \
                mock.patch.object(prompt14, "upload_jobs", side_effect=lambda r, _: sent.append(r)):
            run.step(lambda _: None, first_look=True)
        return card.call_args, made.called, sent

    def test_it_is_booked_in_d_with_its_own_wall_and_is_no_round(self) -> None:
        call, made, sent = self.start(self.book())
        self.assertEqual((call.args[:3], call.kwargs, made, sent), (("d", "speaking_try", {"run": "speaking-try"}), {"dollars": 1.2}, True, ["speaking-try"]))
        films = [{"step": "d", "word": w, "dollars": 0.4, "open": False} for w in ("speaking_try", "speaking", "speaking")]
        with mock.patch.object(cloud, "walls", return_value=WALLS):
            self.assertGreater(cloud.wall("d", 3.0, self.book(*films), word="jobs"), 0)  # d's two rounds are still there
            self.assertEqual(cloud.in_order(self.book(*films), "d", "jobs"), "")

    def test_all_runs_of_a_word_stay_in_one_wall(self) -> None:
        call, *_ = self.start(self.book({"step": "d", "word": "speaking_try", "dollars": 0.5, "open": False}, {"step": "d", "word": "speaking", "dollars": 2.0, "open": False}))
        self.assertAlmostEqual(call.kwargs["dollars"], 0.7)

    def test_a_lost_driver_is_followed_and_nothing_is_sent_again(self) -> None:
        call, made, sent = self.start(self.book({"step": "d", "word": "speaking_try", "dollars": 1.2, "open": True}))
        self.assertEqual((call.args[1], call.kwargs["dollars"], made, sent), ("speaking_try", 0.0, False, []))  # with nothing left a second one cannot begin

    def test_nothing_without_its_wall_or_before_c(self) -> None:
        self.assertRaisesRegex(cloud.Refused, "d_speaking_try", self.start, self.book(), WALLS | {"STEPS": STEPS})
        before = self.book()
        before["steps"] = []
        self.assertRaisesRegex(cloud.Refused, "waits for step c", self.start, before)

    def test_the_model_costs_from_its_own_fill_on(self) -> None:
        fills = [{"word": "fill", "what": "fill clips-full, speech", "began": "2026-12-27 01:00:00", "dollars": 0}]
        now = cloud.datetime(2026, 12, 27, 13, 0)
        without = cloud.storage({"practice": fills}, 0.09, now)
        fills.append({"word": "fill", "what": "fill speaking", "began": "2026-12-27 13:00:00", "dollars": 0})
        there = cloud.storage({"practice": fills}, 0.09, now)
        a_day = 51.1 * 0.09 / cloud.A_MONTH_DAYS
        self.assertAlmostEqual(there["so_far"], without["so_far"], places=3)
        self.assertAlmostEqual(there["to_come"] - without["to_come"], a_day * (4 + 11 / 24), places=2)
        gone = cloud.storage({"practice": fills, "deleted": {"speaking": "2026-12-27 13:00:00"}}, 0.09, now)
        self.assertAlmostEqual(gone["to_come"], without["to_come"], places=3)


PROGRAM = '''
import json, sys, os
print(json.dumps({"ready": True, "load": 1.0}), flush=True)
print(json.dumps({"piece": "one", "pictures": 25}), flush=True)
if os.environ.get("BREAK"):
    print("Something ended here", file=sys.stderr)
    sys.exit(7)
print(json.dumps({"piece": "two", "word": "broken", "problem": "a plain reason"}), flush=True)
print(json.dumps({"end": True}), flush=True)
'''


class InTheContainer(InAFolder):
    def go(self, there: bool = True, **env) -> tuple[dict, list]:
        root, kept = self.folder / "run", []
        (root / "jobs").mkdir(parents=True, exist_ok=True)
        (root / "jobs/pieces.json").write_text("[]", "utf-8")
        (self.folder / "drawn_program.py").write_text(PROGRAM, "utf-8")
        with mock.patch.object(store, "there", return_value=there), mock.patch.object(store, "python", return_value=Path(sys.executable)), \
                mock.patch.object(run.program, "__file__", str(self.folder / "drawn_program.py")), mock.patch.dict(os.environ, env):
            said = run.on_the_card(root, 100, [], lambda: kept.append(len(kept)), lambda _: None)
        self.assertEqual(json.loads((root / "measured.json").read_text("utf-8")), said)
        return said, kept

    def test_one_broken_piece_does_not_hide_the_others_and_every_piece_is_kept_at_once(self) -> None:
        said, kept = self.go()
        self.assertEqual(said["pieces"], {"one": {"pictures": 25}, "two": {"word": "broken", "problem": "a plain reason"}})
        self.assertNotIn("problem", said)
        self.assertGreaterEqual(len(kept), 4)

    def test_a_program_that_ends_early_leaves_a_reason(self) -> None:
        said, _ = self.go(BREAK="1")
        self.assertIn("ended with 7", said["problem"])
        self.assertIn("Something ended here", said["problem"])
        self.assertIn("one", said["pieces"])

    def test_the_films_of_a_lesson_are_cut_out_beside_the_filming(self) -> None:
        """With the real second program: it ends by itself when no film comes any more, and what it did stands in measured.json."""
        root = self.folder / "run"
        (root / "jobs").mkdir(parents=True)
        wall = np.zeros((64, 64, 3), np.uint8) + np.uint8([0, 177, 64])
        wall[10:, 16:48] = (120, 150, 200)
        Image.fromarray(wall).save(root / "jobs/p.png")
        (root / "done/one").mkdir(parents=True)
        clips.keep_raw(root / "done/one/raw.mkv", np.repeat(wall[None], 6, axis=0), 25)
        (root / "done/one/result.json").write_text(json.dumps({"id": "one", "pictures": 6}), "utf-8")
        said: dict = {}
        for piece in ({"id": "one"}, {"id": "one", "film": "s01", "picture": "p.png", "size": [64, 64]}):  # a first look is only looked at: nothing to cut out
            (root / "jobs/pieces.json").write_text(json.dumps([piece]), "utf-8")
            self.assertEqual(said, {})
            with run._cutting(root, [], 60, lambda _: None, said, lambda: None):
                pass
        self.assertEqual(said["one"]["cut"]["pictures"], 6)
        self.assertTrue((root / "done/one/cut/clip.mp4").is_file())

    def test_without_the_model_it_says_what_to_do(self) -> None:
        self.assertIn("gpu fill speaking", self.go(there=False)[0]["problem"])


class TheProgram(InAFolder):
    def work(self, left: float, step=None):
        jobs = self.folder / "jobs"
        jobs.mkdir()
        Image.new("RGB", (64, 64), (200, 10, 10)).save(jobs / "p.png")
        speaking.write_sound(jobs / "s.wav", np.zeros(16000 * 2), 16000)
        said = []
        work = program.Work(self.folder, left, said.append)
        work.network = types.SimpleNamespace(begin=lambda *_: None, listen=lambda s: s, memory=lambda: 1.0, step=step or (lambda w, n: np.zeros((28 if n else 33, 64, 64, 3), np.uint8)))
        return work, said, [{"id": id, "picture": "p.png", "sound": "s.wav", "sentence": "", "seed": 1, "size": [64, 64]} for id in ("one", "two")]

    def test_films_of_exactly_the_length_of_the_sound_and_done_stays_done(self) -> None:
        work, said, pieces = self.work(1000)
        work.all(pieces)
        result = json.loads((self.folder / "done/one/result.json").read_text("utf-8"))
        self.assertEqual((result["pictures"], result["of"], result["word"]), (50, 50, ""))
        self.assertTrue((self.folder / "done/two/raw.mkv").is_file() and (self.folder / "done/two/film.mp4").is_file())
        work.all(pieces)
        self.assertEqual(len(said), 2)

    def test_a_piece_that_breaks_says_why_and_the_next_one_is_made(self) -> None:
        times = []

        def step(words, n):
            times.append(n)
            if len(times) == 1:
                raise ValueError("The film is broken")
            return np.zeros((28 if n else 33, 64, 64, 3), np.uint8)

        work, said, pieces = self.work(1000, step)
        work.all(pieces)
        self.assertIn("The film is broken", said[0]["problem"])
        self.assertFalse((self.folder / "done/one/raw.mkv").exists())
        self.assertEqual(said[1]["pictures"], 50)

    def test_what_does_not_fit_into_the_time_is_not_begun_and_says_so(self) -> None:
        work, said, pieces = self.work(5)
        work.all(pieces)
        self.assertEqual({m["word"] for m in said}, {"not begun"})

    def test_a_piece_that_ends_the_program_twice_lets_the_others_come(self) -> None:
        work, said, pieces = self.work(1000)
        (self.folder / "done/one").mkdir(parents=True)
        (self.folder / "done/one/begun").write_text("12:00:00\n12:01:00\n", "utf-8")
        work.all(pieces)
        self.assertEqual((said[0]["word"], said[1]["pictures"]), ("broken", 50))


if __name__ == "__main__":
    unittest.main()
