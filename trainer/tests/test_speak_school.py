"""A lesson of the school in Hebrew and in Arabic on its way to the card and back, with the stand-in voice; and the ear of another language, that nobody loads by accident."""
from __future__ import annotations

import hashlib
import json
import unittest
from unittest import mock

from .. import voice_models
from ..checks import speak_school as job
from ..contract import Job, Lesson
from ..files import write
from ..lists import load
from ..steps import REAL, voice
from .helper import Folder


def lesson(language: str) -> dict:
    said = {"he": ("שלום לכולם.", "שלוש איקס", "ועוד חמש", "אני לא בטוח."), "ar": ("مرحبًا بالجميع.", "ثلاثة إكس", "زائد خمسة", "لست متأكدًا.")}[language]
    told = Lesson(**load("sample_lesson")).model_dump()
    first, line = next(s for s in told["steps"] if s["say"] and not s["parts"]), next(s for s in told["steps"] if s["parts"])
    told |= {"language": language, "direction": "rtl", "questions": [], "steps": [first | {"say": said[0]}, line | {"say": f"{said[1]} {said[2]}", "parts": [line["parts"][0] | {"say": said[1], "write": "3x"}, line["parts"][0] | {"say": said[2], "write": " + 5"}]}]}
    told["when_not_sure"] = told["when_not_sure"] | {"say": said[3]}
    return {"lesson": told, "also": [said[0]]}


class TheJob(Folder):
    def test_the_sentences_and_a_lesson_in_each_language(self) -> None:
        for language in ("he", "ar"):
            write(self.data / "lesson.json", lesson(language))
            folders = job.lay(language, self.data / "lesson.json", self.data / language, practice=True)
            with self.assertRaises(ValueError):
                job.lay("ar" if language == "he" else "he", self.data / "lesson.json", self.data / "x")
            done = job.try_(folders)
            self.assertEqual([(r.practice, r.checks[0].ok, r.checks[0].value) for r in done], [(True, None, None)] * 2, "no ear has heard it: that is no 100 percent")
            self.assertEqual(len(json.loads((folders[0] / "out/test.json").read_bytes())["sentences"]), 20)
            told = Lesson.model_validate_json((folders[1] / "out/lesson.json").read_bytes())
            self.assertEqual((told.language, all((folders[1] / "out" / s).is_file() for s in told.sounds())), (language, True))
            self.assertGreater(told.steps[1].parts[1].at, told.steps[1].parts[0].at, "the hand follows the words")
            self.assertIn("Not checked", job.read(self.data / language))

    def test_on_the_card_the_ear_counts_the_words_of_the_language(self) -> None:
        """The same functions, with a voice whose ear misses a word."""
        write(self.data / "lesson.json", lesson("he"))
        write(self.data / "voice.wav", b"v")
        folder = job.lay("he", self.data / "lesson.json", self.data / "he", voice=self.data / "voice.wav")[0]
        told, text = Job.model_validate_json((folder / "job.json").read_bytes()), load("test_sentences")["he"]
        (folder / "out").mkdir()

        def heard(q: dict) -> dict:
            return job.hum(q) | {"checked": True, "understood": 0.5 if q["shown"] == text[0] else 1.0, "missing": ["בבוקר"] if q["shown"] == text[0] else [], "heard": q["shown"]}
        with mock.patch.object(voice, "ask", heard):
            _, checks = REAL[told.kind](told, folder / "in", folder / "out")
        self.assertEqual((told.place, checks[0].ok), ("desktop", True))
        self.assertLess(checks[0].value, 1)


class TheEar(Folder):
    def test_nothing_is_loaded_without_a_yes_and_checksums(self) -> None:
        with mock.patch.object(voice_models, "fetch", side_effect=AssertionError("loaded")):
            for code in ("he", "ar"):
                end, said = voice_models.ear(code)
                self.assertEqual((end, "has not said yes" in said, "1.6 GB" in said), (1, True, True))
            yes = json.loads(json.dumps(load("languages")))
            yes["languages"][1]["ears"][0]["yes"] = True
            with mock.patch.object(voice_models, "listed", return_value=yes):
                self.assertIn("checksums", voice_models.ear("he")[1])

    def test_with_both_it_comes_and_is_there(self) -> None:
        from .. import languages
        store, rows = self.data / "store/a/b/resolve/v1", json.loads(json.dumps(load("languages")))
        for name in ("config.json", "model.bin"):
            write(store / name, name.encode())
        rows["languages"][1]["ears"] = [{"folder": "whisper-he", "from": "a/b", "gb": 0.1, "licence": "MIT", "yes": True, "version": "v1", "files": {n: hashlib.sha256(n.encode()).hexdigest() for n in ("model.bin", "config.json")}}]
        with mock.patch.object(voice_models, "listed", return_value=rows), mock.patch.object(voice_models, "PLACE", (self.data / "store").as_uri() + "/{source}/resolve/{version}/"), \
                mock.patch.object(voice_models, "big", return_value=self.data / "models"):
            self.assertEqual(voice_models.ear("he")[0], 0)
            rows["languages"][1]["ears"][0]["files"]["config.json"] = "0" * 64
            with self.assertRaises(OSError):
                voice_models.ear("he")
        self.assertEqual([f.name for f in languages.ear_folders("he", self.data / "models")], ["whisper-he"])


if __name__ == "__main__":
    unittest.main()
