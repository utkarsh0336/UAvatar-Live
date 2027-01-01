"""The check of a lesson (trainer/live/check_lesson.py): the sample lesson has nothing wrong, and each fault is named with its step."""
from __future__ import annotations

import copy
import io
import json
from contextlib import redirect_stdout

from ..files import write
from ..lists import load
from ..live import check_lesson
from ..live.check_lesson import check
from .helper import Folder


class Checked(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.lesson = copy.deepcopy(load("sample_lesson"))

    def step(self, id: str) -> dict:
        return next(s for s in self.lesson["steps"] if s["id"] == id)

    def found(self, kind: str = "wrong", **more) -> dict[str, str]:
        return {f.step: f.say for f in check(self.lesson, **more) if f.kind == kind}

    def test_the_sample_lesson_has_nothing_wrong(self) -> None:
        self.assertEqual(self.found(), {})

    def test_the_signs_are_those_of_the_page(self) -> None:
        signs = check_lesson.signs()
        self.assertTrue(set("0123456789x+−=·÷ ²-") <= set(signs))
        self.assertEqual((signs["0"], signs["1"], signs["2"]), (57, 26, 57))
        self.assertNotIn("ש", signs)

    def test_each_fault_is_named_with_its_step(self) -> None:
        self.step("s04")["parts"][3]["write"] = " 21 § and much more than the board can hold"
        self.step("s08")["target"] = "+ 9"
        self.step("s15")["parts"] = [{"say": "x equals six", "write": "x = 6", "at": 0, "speech_seconds": 1, "write_seconds": 1}]
        self.step("s20")["say"] = "Fifteen plus five is thirty."
        self.step("s12")["id"] = "s11"
        wrong = [(f.step, f.say) for f in check(self.lesson) if f.kind == "wrong"]
        for step, words in (("s04", "cannot write §"), ("s04", "wider than the board"), ("s08", "“+ 9”, which is not on the board"), ("s20", "this sum is not right"), ("s11", "two steps have this name")):
            self.assertTrue(any(s == step and words in say for s, say in wrong), (step, words, wrong))
        self.assertTrue(any("x is" in f.say or "not right" in f.say for f in check(self.lesson) if f.step in ("s11", "s14", "s15")), "the lines do not fit together")

    def test_a_page_is_full_and_a_line_is_taken(self) -> None:
        self.step("s09")["line"] = 1
        self.assertIn("is taken by “3x + 5 = 20”", self.found()["s09"])

    def test_a_form_that_is_not_right(self) -> None:
        self.step("s05")["event"] = "sing"
        self.assertIn("steps.4.event", self.found()["s05"])
        self.lesson["steps"] = []
        self.assertIn("no step", self.found()[""])

    def test_what_is_missing(self) -> None:
        avatar = self.data / "avatars/noor"
        write(avatar / "avatar.json", {"id": "noor", "movements": [], "poses": []})
        write(avatar / "lesson/lesson-audio/s01.mp3", b"a sound")
        missing = [(f.step, f.say) for f in check(self.lesson, avatar / "lesson", avatar) if f.kind == "missing"]
        self.assertNotIn(("s01", "the sound lesson-audio/s01.mp3"), missing)
        self.assertIn(("s02", "the sound lesson-audio/s02.mp3"), missing)
        self.assertTrue(any("the movement" in say for _, say in missing) and any("the picture ready" in say for _, say in missing))

    def test_hebrew_is_no_fault(self) -> None:
        self.lesson |= {"language": "he", "direction": "rtl"}
        self.lesson["steps"] = [{"id": "s1", "event": "lesson.start", "say": "שלום כיתה.", "seconds": 2}, {"id": "s2", "event": "board.write", "line": 1, "seconds": 3, "parts": [
            {"say": "שלוש איקס", "write": "משוואה", "at": 0, "speech_seconds": 1, "write_seconds": 2}]}, {"id": "s3", "event": "ask.class", "say": "מה זה איקס?", "seconds": 2, "wait": 3}]
        self.lesson["questions"] = []
        self.assertEqual(self.found(), {})
        self.assertIn("in a typeface", self.found("look")["s2"])

    def test_from_the_keyboard(self) -> None:
        file = self.data / "lesson.json"
        write(file, self.lesson)
        said = io.StringIO()
        with redirect_stdout(said):
            self.assertEqual(check_lesson.main([str(file)]), 0)
            self.step("s20")["say"] = "Fifteen plus five is thirty."
            file.write_text(json.dumps(self.lesson), "utf-8")
            self.assertEqual(check_lesson.main([str(file)]), 1)
            self.assertEqual(check_lesson.main([str(self.data / "none.json")]), 2)
