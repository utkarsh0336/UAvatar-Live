"""The two tests of 29 December 2026: the faster live face (trainer/gpu/fast.py) and AptAvatar (trainer/gpu/speaking.py). No GPU, no internet, no model, and nothing that could start one."""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from trainer import store
from trainer.gpu import __main__ as words, cloud, fast, live_measure, prompt14, speaking as run
from trainer.settings import REPO
from trainer.steps import speaking_moves as moves, speaking_program as program

from . import test_speaking
from .test_speaking import RATES, WALLS

BOOK = {"month": "2026-12", "start": 0.0, "practice": [], "judged": {}, "steps": []}


def walls(**tests: float) -> dict:
    return WALLS | {"STEPS": WALLS["STEPS"] | {f"t_{k}": v for k, v in tests.items()}}


def nothing_starts(book: dict, given: dict):
    """The driver with everything taken away that could reach Modal."""
    return (mock.patch.object(cloud, "walls", return_value=given), mock.patch.object(cloud, "ledger", return_value=book), mock.patch.object(cloud, "rates", return_value=RATES),
            mock.patch.object(cloud, "gpu_step", return_value={}), mock.patch.object(cloud, "cpu_step", return_value={}), mock.patch.object(cloud, "run_app", side_effect=AssertionError("it reached for Modal")),
            mock.patch.object(prompt14, "upload_avatar"), mock.patch.object(prompt14, "upload_jobs"), mock.patch.object(prompt14, "avatar", return_value=(types.SimpleNamespace(poses=[]), Path("avatar"))))


class Driver(unittest.TestCase):
    def go(self, what, book: dict = BOOK, given: dict = WALLS):
        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", return_value=Path(room)):
            patches = nothing_starts(book, given)
            made = [p.start() for p in patches]
            self.card, self.processor, self.avatar, self.jobs = made[3], made[4], made[6], made[7]
            try:
                return what()
            finally:
                for p in patches:
                    p.stop()


class NothingWithoutTheOwner(Driver):
    """A yes for the code is no yes for a run: without the limit that the owner writes for it, neither test begins, and nothing is sent anywhere."""

    def test_without_its_limit_no_test_begins(self) -> None:
        for name, start in (("t_fast", lambda: fast.step(lambda _: None)), ("t_apt_try", lambda: run.apt(lambda _: None))):
            with mock.patch.object(store, "licence_says", return_value="apache-2.0"), self.assertRaisesRegex(cloud.Refused, f"no limit for this test yet .*{name}"):
                self.go(start)

    def test_the_words_of_the_command_refuse_too(self) -> None:
        for line in (["step", "fast"], ["step", "apt", "--try"], ["step", "apt"], ["step", "fast", "--now"]):
            with mock.patch.object(store, "licence_says", return_value="apache-2.0"), mock.patch("sys.stderr"):
                self.assertEqual(self.go(lambda: words.main(line)), 1, line)

    def test_each_test_has_its_own_wall_and_takes_nothing_of_the_steps(self) -> None:
        ended = {"step": "t", "word": "fast", "dollars": 1.0, "open": False}
        with mock.patch.object(cloud, "walls", return_value=walls(fast=2.5, apt_try=0.8)):
            self.assertAlmostEqual(cloud.wall("t", 0, BOOK, word="fast"), 2.5)
            self.assertAlmostEqual(cloud.wall("t", 1, BOOK | {"steps": [ended]}, word="fast"), 1.5)
            self.assertAlmostEqual(cloud.wall("t", 1, BOOK | {"steps": [ended]}, word="apt_try"), 0.8)
            self.assertAlmostEqual(cloud.wall("t", 31.5, BOOK, word="fast"), 0.5, msg="the month and the wall of e stay above it: 38 - 6 - 31.5")

    def test_the_faster_face_is_booked_with_what_is_left_of_its_wall(self) -> None:
        shown: list[str] = []
        self.go(lambda: fast.step(shown.append), BOOK | {"steps": [{"step": "t", "word": "fast", "dollars": 0.5, "open": False}]}, walls(fast=2.5))
        self.assertEqual((self.card.call_args.args[:3], self.card.call_args.kwargs), (("t", "fast", {"run": "fast-1", "minutes": 10.0}), {"dollars": 2.0}))
        self.avatar.assert_called_once()
        self.assertIn("an estimate", shown[0], "what it is likely to cost is said before it begins")

    def test_the_second_run_needs_the_other_face_and_keeps_to_what_is_left(self) -> None:
        book = BOOK | {"steps": [{"step": "t", "word": "fast", "dollars": 0.5, "open": False}]}
        self.assertRaisesRegex(cloud.Refused, "other face is not ready", self.go, lambda: fast.step(lambda _: None, second=True), book, walls(fast=2.5))
        self.assertFalse(self.card.called or self.avatar.called)

        def ready() -> None:
            jobs = cloud.folder() / "runs/fast-2/jobs"
            jobs.mkdir(parents=True)
            for name in fast.OTHER:
                (jobs / name).write_bytes(b"1")
            fast.step(lambda _: None, second=True)

        self.go(ready, book, walls(fast=2.5))
        self.assertEqual((self.card.call_args.args[2], self.card.call_args.kwargs), ({"run": "fast-2", "minutes": 10.0}, {"dollars": 2.0}))
        self.assertEqual(self.jobs.call_args.args[0], "fast-2")

    def test_a_lost_driver_is_followed_and_nothing_is_sent_again(self) -> None:
        with mock.patch.object(cloud, "settle") as settled:  # it asks Modal whether the lost one still runs; tried in test_call_try.py, test_this_pc_dies_in_the_middle
            self.go(lambda: fast.step(lambda _: None), BOOK | {"steps": [{"step": "t", "word": "fast", "dollars": 2.5, "open": True}]}, walls(fast=2.5))
        settled.assert_called_once_with("t", "fast")
        self.avatar.assert_not_called()

    def test_only_the_estimate_costs_nothing_and_needs_no_wall(self) -> None:
        said = self.go(lambda: fast.step(only_cost=True))[0]
        self.assertIn("nothing of it is measured", said["from"])
        self.assertTrue(20 * 60 < said["seconds_on_the_card"] < 40 * 60, said)
        self.assertLess(said["seconds_on_the_card"], cloud.TESTS["fast"])
        self.assertFalse(self.card.called or self.processor.called or self.avatar.called)


class TheLicence(Driver):
    """The owner: before the test of AptAvatar costs anything, the licence of its weights is confirmed."""

    def page(self, says, listed: str = ""):
        return mock.patch.object(store, "_ask", return_value={"cardData": says}), mock.patch.object(store, "about", return_value={"licence_said": listed})

    def says(self, card, listed: str = "") -> str:
        a, b = self.page(card, listed)
        with a, b:
            return store.licence_says("speaking-films")

    def test_a_page_without_a_licence_needs_the_makers_own_answer(self) -> None:
        for card in ({}, None, {"license": None}):
            self.assertRaisesRegex(store.Refused, "names no licence", self.says, card)
            self.assertRaisesRegex(store.Refused, "names no licence", self.says, card, "yes, somebody told me")
        self.assertIn("https://example.org/answer", self.says({}, "https://example.org/answer"))
        self.assertEqual(self.says({"license": "apache-2.0"}), "apache-2.0")

    def test_another_licence_is_refused_whatever_stands_in_the_list(self) -> None:
        self.assertRaisesRegex(store.Refused, "another licence", self.says, {"license": "cc-by-nc-4.0"}, "https://example.org/answer")

    def test_no_word_of_it_costs_anything_before(self) -> None:
        for start in (lambda: run.apt(lambda _: None), run.practise_apt, lambda: prompt14.fill(["speaking-films"])):
            a, b = self.page({})
            with a, b, self.assertRaisesRegex(cloud.Refused, "names no licence"):
                self.go(start, given=walls(apt_try=0.8))
            self.assertFalse(self.card.called or self.processor.called or self.jobs.called)

    def test_a_model_with_its_licence_is_filled_as_before(self) -> None:
        self.go(lambda: prompt14.fill(["speaking"]))
        self.processor.assert_called_once()

    def test_it_is_to_be_tested_and_flashtalk_stays(self) -> None:
        listed = {m["id"]: m for m in json.loads((REPO / "trainer/data/models.json").read_text("utf-8"))["models"]}
        self.assertEqual(listed["speaking-films"].get("licence_said"), "", "the makers have not answered yet")
        self.assertIn("to be tested", json.dumps(listed["speaking-films"]).lower())
        self.assertIs(program.NETWORKS["talk"], program.FlashTalk)
        self.assertEqual(inspect.signature(run.try_pieces).parameters["network"].default, "talk")


class ItsPieces(test_speaking.ThePieces):
    """The same sounds, pictures and seeds as FlashTalk had, so that only the network differs."""

    def test_the_same_pieces_with_what_his_hands_do(self) -> None:
        talk = run.try_pieces(self.a, self.at)
        apt = run.try_pieces(self.a, self.at, run.APT_TRY, "apt")
        self.assertEqual([(p["id"], p["seed"], p["samples"], p["size"]) for p in apt], [(p["id"], p["seed"], p["samples"], p["size"]) for p in talk])
        for p in apt:
            self.assertEqual((p["network"], len(p["moves"])), ("apt", program.steps(program.pictures_for(p["samples"]), program.APT)))
        self.assertFalse(any("moves" in p or "network" in p for p in talk))
        two = [p["moves"][0] for p in apt if p["id"].startswith("board")]
        self.assertEqual(len(set(two)), len(two), "two seeds do not begin with the same movement")
        with mock.patch.object(cloud, "rates", return_value=RATES):
            self.assertLess(run.expected(apt)["seconds_on_the_card"], cloud.TESTS["apt_try"])

    # the tests of ThePieces itself run in test_speaking.py
    test_the_job_file_of_the_second_look = test_every_film_begins_with_his_calm_picture_if_there_is_one = test_around_the_window_the_wall_goes_on = None
    test_what_is_missing_is_said = test_the_cost_is_an_estimate_until_films_have_come_back = None


class WhatHisHandsDo(unittest.TestCase):
    def test_one_sentence_for_every_step_in_the_form_of_the_makers(self) -> None:
        said = moves.of(25 * 12, [{"at": 0.0, "seconds": 4.0}, {"at": 9.0, "seconds": 3.0}])
        self.assertEqual(len(said), program.steps(300, program.APT))
        for one in said:
            self.assertRegex(one, r"^步骤1：\*帧 0~20\*.+步骤2：\*帧 25~45\*.+步骤3：\*帧 50~70\*.+$")
        self.assertNotIn(moves.AT_REST, said[0].split("步骤2")[0], "he speaks")
        self.assertEqual(said[2].count(moves.AT_REST), 3, "between his sentences his hands are at rest: pictures 128 to 201, 5.1 to 8 s")

    def test_the_near_camera_sees_no_hands_and_silence_has_none(self) -> None:
        near = "".join(moves.of(300, [{"at": 0.0, "seconds": 12.0}], near=True))
        self.assertFalse(any(m in near for m in moves.WITH_HANDS))
        self.assertTrue(all(one.count(moves.AT_REST) == 3 for one in moves.of(200, [])))


class ThePartsInModal(unittest.TestCase):
    def test_every_word_reaches_its_function_with_its_options(self) -> None:
        call = next(n for n in ast.parse(Path(cloud.APP).read_text("utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "_call")
        made = {k: mock.Mock() for k in ("jobs", "measure", "speaking", "late", "fast", "voices", "card", "voice_card", "beside")}  # beside: the trial of 2 January 2027
        room = made | {"os": os, "GPU": "g", "CPU": 4, "MEMORY": 32, "SAFE": 60}
        exec(compile(ast.Module([call], []), "modal_app", "exec"), room)
        room["_call"]("fast", {"run": "fast-1", "deadline": 900, "gpu": True, "minutes": 10.0})
        room["_call"]("apt_try", {"run": "apt-try", "deadline": 600, "gpu": True})
        made["fast"].with_options.return_value.spawn.assert_called_once_with("fast-1", 900.0, 10.0)
        made["speaking"].with_options.return_value.spawn.assert_called_once_with("apt-try", 600.0)
        self.assertEqual(made["fast"].with_options.call_args.kwargs["gpu"], "g")
        for word in ("card", "voice_card"):  # the card of the button: its end stands at Modal too, and so does the time without work
            room["_call"](word, {"run": "button-a", "deadline": 900, "gpu": True, "call": "c1", "idle": 300})
            made[word].with_options.return_value.spawn.assert_called_once_with("button-a", 900.0, 300.0)
            self.assertEqual(made[word].with_options.call_args.kwargs["timeout"], 960)
        room["_call"]("voice_card", {"run": "button-a", "deadline": 900, "gpu": False, "stand_in": True, "idle": 300})
        self.assertNotIn("gpu", {k for k, v in made["voice_card"].with_options.call_args.kwargs.items() if v})  # a try without a card never asks for one

    def test_the_large_parts_are_only_in_the_container_of_that_test(self) -> None:
        text = Path(cloud.APP).read_text("utf-8")
        self.assertIn('if os.environ.get("UAVATAR_FAST") else LIVE', text)
        self.assertEqual(text.count('"face-fast"'), 1)
        packages = (REPO / "trainer/requirements-face-fast.txt").read_text("utf-8")
        today = (REPO / "trainer/requirements-face.txt").read_text("utf-8")
        for name in ("transformers", "diffusers", "accelerate", "safetensors", "einops"):  # only what the 8 bit needs is another version
            line = next(row for row in today.splitlines() if row.startswith(name + "=="))
            self.assertIn(line, packages.splitlines())


class InTheContainer(unittest.TestCase):
    """The whole way with the drawn face: three programs, one after the other, and the numbers they leave."""

    def setUp(self) -> None:
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.root = Path(room.name)
        tone = (3000 * np.sin(np.arange(16000 * 3) / 12)).astype("<i2")
        for name, rate, times in (("heard", 16000, 1), ("voice", 48000, 3)):
            with wave.open(str(self.root / f"{name}.wav"), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
                w.writeframes(np.repeat(tone, times).tobytes())
        Image.new("RGB", (512, 512), (90, 90, 90)).save(self.root / "start.png")
        self.sounds = (self.root / "heard.wav", self.root / "voice.wav", self.root / "start.png")

    def test_all_three_ways_at_their_pace_and_what_they_leave(self) -> None:
        with mock.patch.object(live_measure, "STAND_IN", True), mock.patch.object(live_measure, "_avatar", return_value=self.root), \
                mock.patch.object(live_measure, "sound_for", return_value=self.sounds), mock.patch.object(store, "python", return_value=Path(sys.executable)), \
                mock.patch.object(store, "folder", return_value=self.root), mock.patch.dict(os.environ, {"TRAINER_FACE_STAND_IN": "1"}):
            said = fast.test(self.root, 0.05, 2000)
        self.assertEqual(json.loads((self.root / "measured.json").read_text("utf-8")), said)
        for name in ("all", "today", "no-fp8"):
            self.assertNotIn("problem", said[name], name)
            self.assertTrue((self.root / f"face-{name}.mp4").is_file(), name)
            self.assertTrue((self.root / said[name]["first"]).is_file(), name)
        self.assertIsNone(said["verdict"]["keeps_up"], "the drawn face says nothing about the speed")

    def test_what_is_over_the_wall_is_not_begun(self) -> None:
        with mock.patch.object(live_measure, "STAND_IN", True), mock.patch.object(live_measure, "_avatar", return_value=self.root), \
                mock.patch.object(live_measure, "sound_for", return_value=self.sounds), mock.patch.object(fast, "film", return_value={"stand_in": True}) as made:
            said = fast.test(self.root, 10, 60)
        self.assertEqual((made.call_count, said["today"]["problem"], said["no-fp8"]["problem"]), (1, "not begun: the wall of this test", "not begun: the wall of this test"))

    def test_the_questions_come_only_when_everything_is_compiled_and_only_in_the_long_film(self) -> None:
        order: list[str] = []
        ask = types.SimpleNamespace(begin=lambda: order.append("questions"), end=lambda: order.append("end"))
        lines = ["compiling\n", "ready\n", '{"pictures": 1}\n']
        program_ = types.SimpleNamespace(stdout=iter(lines), wait=lambda: 0)
        with mock.patch.object(subprocess, "Popen", return_value=program_) as begun, mock.patch("builtins.print", side_effect=lambda *a, **_: order.append(a[0].split(": ")[1].strip())):
            said = fast.film("all", True, *self.sounds, self.root / "f.mp4", 100, ask)
        self.assertEqual((said, order[:3], order[-1]), ({"pictures": 1}, ["compiling", "ready", "questions"], "end"))
        env = begun.call_args.kwargs["env"]
        self.assertEqual((env["TRAINER_FACE_FAST"], env["TRAINER_MEASURE_PACED"], env["TRAINER_MEASURE_QUICK"]), ("all", "1", ""))

    def test_the_8_bit_is_made_inside_the_setting_of_vllm(self) -> None:
        """The first run on a card ended here: a part of vLLM was made without vLLM's setting."""
        now: list[str] = []

        @contextlib.contextmanager
        def set_current(setting):
            now.append(setting.device)
            yield
            now.pop()

        config = types.ModuleType("vllm.config")
        config.DeviceConfig = lambda device: types.SimpleNamespace(device=device)
        config.VllmConfig = lambda device_config: device_config
        config.set_current_vllm_config = set_current
        spec = importlib.util.spec_from_file_location("the_engine", REPO / "trainer/gpu/face_server/engine.py")
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        with mock.patch.dict(sys.modules, {"vllm": types.ModuleType("vllm"), "vllm.config": config}):
            with engine._setting_of_vllm(device="cpu"):
                self.assertEqual(now, ["cpu"])
            self.assertEqual(now, [])
        with engine._setting_of_vllm(False):  # today's way and no-fp8 never ask for vLLM
            self.assertEqual(now, [])

    def test_practice_says_when_the_8_bit_cannot_be_made(self) -> None:
        code = self.root / "code/flash_head"
        code.mkdir(parents=True)
        with mock.patch.object(store, "python", return_value=Path(sys.executable)), mock.patch.object(store, "folder", return_value=self.root):
            self.assertIn("left_out", fast.eight_bit())
            (code / "fp8_gemm.py").write_text("raise RuntimeError('no setting')", "utf-8")
            with mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=1, stdout="", stderr="Traceback\nAssertionError: no setting")):
                bad = fast.eight_bit()
            with mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=0, stdout='a warning\n{"made": "FP8Linear", "way": "torch"}\n', stderr="")):
                self.assertEqual(fast.eight_bit()["made"], "FP8Linear")
        self.assertEqual(bad, {"problem": "AssertionError: no setting"})
        self.assertIs(fast.verdict({"stand_in": True}, bad)["keeps_up"], False)
        self.assertIsNone(fast.verdict({"stand_in": True}, {"made": "FP8Linear"})["keeps_up"])

    def second(self, minutes: float = 0.1, **film) -> dict:
        """again() with the files of this test, in a folder as in the Volume."""
        root = self.root / "work/runs/fast-2"
        (root / "jobs").mkdir(parents=True)
        for name, file in zip(fast.OTHER, ("start.png", "heard.wav", "voice.wav")):
            shutil.copyfile(self.root / file, root / "jobs" / name)
        with mock.patch.object(live_measure, "STAND_IN", True), mock.patch.object(live_measure, "_avatar", return_value=self.root), \
                mock.patch.object(live_measure, "sound_for", return_value=self.sounds), mock.patch.object(store, "python", return_value=Path(sys.executable)), \
                mock.patch.object(store, "folder", return_value=self.root), mock.patch.dict(os.environ, {"TRAINER_FACE_STAND_IN": "1"}), \
                (mock.patch.object(fast, "film", **film) if film else contextlib.nullcontext()):
            said = fast.again(root, minutes, 2000)
        self.assertEqual(json.loads((root / "measured.json").read_text("utf-8")), said)
        self.assertTrue((self.root / "work/kept/face-compiled.tar").is_file())
        return said

    def test_the_second_run_films_the_other_face_first_and_then_starts_again(self) -> None:
        said = self.second()
        for name, made in (("other", "face-other.mp4"), ("all", "face-all.mp4")):
            self.assertNotIn("problem", said[name], name)
            self.assertEqual(said[name]["way"], "all")
            self.assertTrue((self.root / "work/runs/fast-2" / made).is_file(), made)
        self.assertEqual(len(said["all"]["halves"]), 2, "with and without questions")
        self.assertEqual(said["all"]["late_at"], [])

    def test_what_was_compiled_reaches_the_second_start_only_through_the_pack(self) -> None:
        seen: list[tuple] = []

        def film(way, paced, *files, compiled):
            seen.append((way, paced, compiled.name, sorted(f.name for f in compiled.rglob("*")) if compiled.is_dir() else []))
            compiled.mkdir(exist_ok=True)
            (compiled / "kernel.bin").write_bytes(b"1")
            return {"stand_in": True}

        said = self.second(side_effect=film)
        self.assertEqual(seen, [("all", False, "first", []), ("all", True, "second", ["kernel.bin"])])
        self.assertEqual(said["pack"]["files"], 1)

    def test_without_the_8_bit_the_second_run_goes_on_and_says_so(self) -> None:
        said = self.second(side_effect=[{"problem": "no 8 bit"}, {"pictures": 1}, {"stand_in": True}])
        self.assertEqual((said["without_8_bit_because"], said["other"]["way"], said["all"]["way"]), ("no 8 bit", "no-fp8", "no-fp8"))

    def test_the_questions_wait_for_the_second_half(self) -> None:
        ask = fast.Questions.__new__(fast.Questions)
        ask.over, ask.rows, ask.quiet, waits = types.SimpleNamespace(wait=lambda s: waits.append(s) or len(waits) == 2), [], 300.0, []
        ask._ask()
        self.assertEqual((waits, ask.rows), ([300.0, fast.EVERY], []))

    def test_what_the_numbers_say(self) -> None:
        good = {"per_second": 29.0, "late_steps": 0, "steps": 536, "pictures": 15000, "sound_seconds": 600.0, "slowest": 1.01, "fast": {"fp8": 300}}
        self.assertTrue(fast.verdict(good)["keeps_up"])
        for change, why in (({"per_second": 21.0}, "not 25"), ({"late_steps": 3}, "were late"), ({"pictures": 9000}, "ended before"), ({"fast": {"fp8": 0}}, "8 bit"), ({"problem": "no card"}, "no card")):
            said = fast.verdict(good | change)
            self.assertFalse(said["keeps_up"], change)
            self.assertIn(why, said["why"])


if __name__ == "__main__":
    unittest.main()
