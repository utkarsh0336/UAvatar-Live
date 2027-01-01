"""The program that measures an ear: the word faults, the noise, and a whole run with a stand-in ear. No recording of a person, no model."""
from __future__ import annotations

import csv
import json
import unittest

import numpy as np

from ..checks import hear
from ..files import write
from ..live.sound import wav
from .helper import Folder

QUESTIONS = {"he": [{"n": 1, "say": "כמה זה עשרים וחמש ועוד שבע?"}, {"n": 2, "say": "מה זה אחוז?"}], "en": [{"n": 1, "say": "What is a quotient?"}]}


def voice(seconds: float = 1) -> np.ndarray:
    return (0.3 * np.sin(2 * np.pi * 200 * np.arange(round(seconds * 16000)) / 16000)).astype(np.float32)


class Faults(unittest.TestCase):
    def test_words_left_out_put_in_and_changed(self) -> None:
        self.assertEqual(hear.faults("What is a quotient?", "what is a quotient", "en"), (0, 4))
        self.assertEqual(hear.faults("What is a quotient?", "what a question now", "en"), (3, 4))
        self.assertEqual(hear.faults("כמה זה עשרים וחמש ועוד שבע?", "כמה זה 25 ועוד 7", "he"), (0, 5))
        self.assertEqual(hear.faults("كم يساوي سالب ثلاثة زائد خمسة؟", "كم يساوي سالب ثلاثة زائد ستة", "ar"), (1, 6))
        self.assertEqual(hear.faults("What is a quotient?", "", "en"), (4, 4))

    def test_the_noise_is_as_loud_as_it_says(self) -> None:
        sound = voice(2)
        made = hear.with_noise(sound, 16000, 10)
        scale = np.dot(made, sound) / np.dot(sound, sound)
        left = made / scale - sound
        self.assertAlmostEqual(10 * np.log10((sound ** 2).mean() / (left ** 2).mean()), 10, delta=0.5)
        self.assertTrue(np.array_equal(made, hear.with_noise(sound, 16000, 10)), "every ear hears the same noise")


class Run(Folder):
    def test_a_run_by_language_accent_and_noise(self) -> None:
        hear.sheet("he", QUESTIONS["he"], self.data)
        hear.sheet("en", QUESTIONS["en"], self.data)
        rows = list(csv.DictReader((self.data / "recordings.csv").open(encoding="utf-8-sig")))
        self.assertEqual([r["file"] for r in rows], ["he-001.wav", "he-002.wav", "en-001.wav"])
        for r in rows[:2]:
            write(self.data / r["file"], wav(voice(), 24000))
        with (self.data / "recordings.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, hear.COLUMNS)
            w.writeheader()
            w.writerows([rows[0] | {"accent": "north", "noise": "quiet"}, rows[1] | {"accent": "south", "noise": "quiet"}, rows[2]])
        given = []

        def ear(sound: bytes, language: str) -> str:
            given.append((len(sound), language))
            return ["כמה זה 25 ועוד 7", "מה זה"][len(given) - 1]
        heard, table = hear.measure(self.data, QUESTIONS, ear)
        self.assertEqual([x["faults"] for x in heard], [0, 1])
        self.assertEqual({k: (r.questions, r.faults, r.words, r.exact) for k, r in table.items()}, {("he", "", ""): (2, 1, 8, 1), ("he", "north", "quiet"): (1, 0, 5, 1), ("he", "south", "quiet"): (1, 1, 3, 0)})
        self.assertEqual(given, [(round(16000 * 16000 / 24000) * 2, "he")] * 2, "16,000 values a second, whatever the recording had")
        self.assertIn("12.5 word faults", next(iter(hear.tell(table))))

    def test_without_an_ear_it_says_which_one_is_missing(self) -> None:
        hear.sheet("he", QUESTIONS["he"], self.data)
        write(self.data / "he-001.wav", wav(voice(), 16000))
        with self.assertRaisesRegex(LookupError, "ivrit-ai"):
            hear.measure(self.data, QUESTIONS, lambda *_: None)


if __name__ == "__main__":
    unittest.main()
