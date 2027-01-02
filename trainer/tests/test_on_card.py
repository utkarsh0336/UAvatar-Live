"""The ears on the graphics card and back (live/on_card.py), with a stand-in for the card and for the models: nothing here needs a card."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from ..live import on_card, speech


class Model:
    """A stand-in for faster-whisper. `breaks`: so many sounds the card hears before it is full."""

    def __init__(self, where: str, breaks: int = 99) -> None:
        self.where, self.left = where, breaks

    def transcribe(self, sound, **how):
        def parts():  # as the real one: it works only while this is read
            self.left -= self.where == "cuda"
            if self.left < 0:
                raise RuntimeError("CUDA failed with error out of memory")
            yield f"{sound} on {self.where}"
        return parts(), {"how": how}

    def detect_language(self, sound):
        return "en", 1.0, [("en", 1.0)]


class TheModel(unittest.TestCase):
    def setUp(self):
        on_card.NEWS.clear()
        self.loaded = []

    def model(self, card: bool = True, breaks: int = 99, missing: bool = False, sound: object = None) -> on_card.Model:
        def load(folder, threads, device, kind):
            self.loaded.append((device, kind))
            if missing and device == "cuda":
                raise ValueError("This CTranslate2 package was not compiled with CUDA support")
            return Model(device, breaks)
        return on_card.Model("models/small", 4, card, load, sound)

    def test_on_the_card_and_without_it(self):
        self.assertEqual(self.model().transcribe("Why?")[0], ["Why? on cuda"])
        self.assertEqual(self.model(card=False).transcribe("Why?")[0], ["Why? on cpu"])
        self.assertEqual(self.loaded, [("cuda", "int8_float16"), ("cpu", "int8")], "without the card exactly as before")
        self.assertEqual(on_card.NEWS, [])

    def test_a_card_that_is_full_in_the_middle_of_a_talk_costs_no_sentence(self):
        m = self.model(breaks=1)
        self.assertEqual([m.transcribe(s)[0] for s in ("One", "Two", "Three")], [["One on cuda"], ["Two on cpu"], ["Three on cpu"]])
        self.assertEqual((m.on_card, len(self.loaded)), (False, 2), "it does not go back in the middle of a talk")
        self.assertRegex(" ".join(on_card.NEWS), "small left the graphics card .*out of memory")
        self.assertNotIn("Two", " ".join(on_card.NEWS), "what a student says never stands in a log")

    def test_a_card_that_does_not_work_at_all(self):
        self.assertEqual(self.model(missing=True).transcribe("Why?")[0], ["Why? on cpu"])
        m = self.model(breaks=0, sound="a first sound")  # a library is missing: seen at the start, not by the first student
        self.assertFalse(m.on_card)
        self.assertEqual(len(on_card.NEWS), 2)


class WhoTakesTheCard(unittest.TestCase):
    def place(self, kind="hear", room=4.0, busy=False, keep=0.0, **env):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "nvidia/cublas/bin").mkdir(parents=True)
            with mock.patch.dict(os.environ, {"TRAINER_CUDA_LIBS": folder, "TRAINER_EAR_ON": "auto", "CUDA_VISIBLE_DEVICES": "0"} | env):
                return on_card.place(kind, lambda need: "" if room >= need else "full", lambda: busy, keep)

    def test_when(self):
        self.assertEqual(self.place(), "")
        self.assertEqual(self.place(room=0.5), "full")
        self.assertEqual(self.place(room=4.0, keep=3.2), "full", "his own voice comes first")
        self.assertIn("job", self.place(busy=True))
        self.assertIn("hidden", self.place(CUDA_VISIBLE_DEVICES="-1"))
        self.assertTrue(self.place(TRAINER_EAR_ON="processor"))
        self.assertTrue(self.place(TRAINER_EAR_ON=""), "without the switch on the processor, as before")
        self.assertEqual(self.place(room=0, TRAINER_EAR_ON="card"), "")
        self.assertTrue(self.place(kind="speak"), "the program that only speaks leaves the card alone")
        if os.name == "nt":
            self.assertIn("libraries", self.place(TRAINER_CUDA_LIBS="C:/nothing/here"))


class Program:
    """A stand-in for the program that hears. `dies`: it ends in the middle of this question, as when a driver falls."""

    def __init__(self, where: str, dies: bool = False) -> None:
        self.where, self.dies, self.over = where, dies, False
        self.stdin, self.stdout, self.asked = SimpleNamespace(write=self._write, flush=lambda: None), SimpleNamespace(readline=self._line), []

    def _write(self, line):
        self.asked.append(json.loads(line))

    def _line(self):
        self.over = self.dies
        return "" if self.dies else json.dumps({"text": f"heard on the {self.where}", "trusts": -0.1})

    def poll(self):
        return 1 if self.over else None

    def kill(self):
        self.over = True

    def wait(self):
        return 0


class TheService(unittest.TestCase):
    def setUp(self):
        self.speech, self.started = speech.Speech(), []

        def start(kind):
            where = "processor" if kind in self.speech.off_card else "card"
            self.started.append((kind, where))
            self.speech.ears[kind] = where
            self.speech._programs[kind] = Program(where, dies=where == "card" and self.dies)
        self.speech._start = start

    def test_a_program_that_dies_on_the_card_costs_no_sentence(self):
        self.dies = True
        with self.assertLogs("trainer.live.ears", "WARNING") as log:
            self.assertEqual(self.speech._ask("hear", {"hear": "abc"})["text"], "heard on the processor")
        self.assertEqual(self.started, [("hear", "card"), ("hear", "processor")])
        self.assertIn("processor", log.output[0])
        self.assertEqual(self.speech._ask("hear", {"hear": "abc"})["text"], "heard on the processor")
        self.assertEqual(len(self.started), 2, "and it stays there")

    def test_on_the_processor_a_dead_program_is_as_before(self):
        self.dies = False
        self.speech.off_card.add("hear")
        self.speech._ask("hear", {"hear": "abc"})
        self.speech._programs["hear"].dies = True
        self.assertEqual(self.speech._ask("hear", {"hear": "abc"}), {"problem": "ended"})

    def test_without_a_lesson_the_card_is_free(self):
        self.dies = False
        self.speech._ask("hear", {"hear": "abc"})
        self.speech.off_card.add("guess")
        self.speech._ask("guess", {"guess": "abc"})
        self.speech.rest()
        self.assertEqual(list(self.speech._programs), ["guess"], "the one on the processor may stay, as before")


if __name__ == "__main__":
    unittest.main()
