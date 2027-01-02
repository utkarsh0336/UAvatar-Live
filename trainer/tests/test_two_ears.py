"""Hindi and English by voice (two_ears.py). The two ears are stand-ins that say after how long what they heard; the models themselves are tried outside of the tests."""
from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from ..live import speech, two_ears
from ..live.two_ears import TwoEars, among, repeats, written


def ear(said, after: float = 0.0):
    def hears(sound: bytes):
        time.sleep(after)
        if isinstance(said, Exception):
            raise said
        return said
    return hears


class WhichOfTheTwo(unittest.TestCase):
    def setUp(self):
        for name, seconds in (("SHORT", 0.1), ("LONG", 0.5)):
            p = mock.patch.object(two_ears, name, seconds)
            p.start()
            self.addCleanup(p.stop)

    def test_english_stays_with_the_ear_of_every_day(self):
        ears = TwoEars(ear(("Why both sides?", 1.0, -0.1)), ear(("en", "")))
        self.assertEqual(ears.hear(b""), ("Why both sides?", 1.0))
        self.assertEqual(ears.last, "en")

    def test_hindi_takes_the_words_of_the_other_ear(self):
        ears = TwoEars(ear(("Mooji Yehe and equationi.", 1.0, -0.9)), ear(("hi", "mujhe yeh equation samajh nahi aaya"), 0.3))
        self.assertEqual(ears.hear(b""), ("mujhe yeh equation samajh nahi aaya", 1.0), "the English ear does not trust itself, so there is time")
        self.assertEqual(ears.last, "hi")

    def test_nobody_waits_long_for_it_when_the_english_ear_is_sure(self):
        ears = TwoEars(ear(("Wait.", 1.0, -0.1)), ear(("en", ""), 0.4))
        t = time.perf_counter()
        self.assertEqual(ears.hear(b"")[0], "Wait.")
        self.assertLess(time.perf_counter() - t, 0.3)

    def test_after_a_line_in_hindi_it_gets_its_time(self):
        ears = TwoEars(ear(("Do note that a punch.", 1.0, -0.2)), ear(("hi", "dono taraf kyun"), 0.3))
        ears.last = "hi"
        self.assertEqual(ears.hear(b"")[0], "dono taraf kyun")

    def test_one_at_a_time(self):
        asked, gate = [], threading.Event()
        ears = TwoEars(ear(("Yes.", 1.0, -0.1)), lambda sound: asked.append(sound) or gate.wait(2) and ("en", ""))
        for i in range(3):
            ears.hear(bytes([i]))
        gate.set()
        self.assertEqual(asked, [b"\0"], "while it still works on one sound it gets no other one")

    def test_without_it_or_when_it_breaks_he_hears_english(self):
        for broken in (None, OSError("gone")):
            self.assertEqual(TwoEars(ear(("Yes.", 1.0, -2.0)), ear(broken)).hear(b""), ("Yes.", 1.0))
        self.assertEqual(TwoEars(ear((None, 0.0, 0.0)), ear(("hi", "haan"))).hear(b""), (None, 0.0), "a device that cannot hear")


class WhatItWrites(unittest.TestCase):
    def test_only_the_languages_of_the_talk(self):
        self.assertEqual(among({"ur": 0.9, "hi": 0.08, "en": 0.01}), "hi", "Urdu and Hindi sound the same: it is written down as Hindi")
        self.assertEqual(among({"ur": 0.5, "hi": 0.45, "en": 0.01}), "hi")
        self.assertEqual(among({"en": 0.6, "hi": 0.35}), "en")
        self.assertEqual(among({}), "en")

    def test_one_word_again_and_again_is_no_sentence(self):
        self.assertTrue(repeats("yai yai yai yai yai"))
        self.assertTrue(repeats("nahi " * 30))
        self.assertTrue(repeats("main hoon " * 8))
        for text in ("haan haan", "nahi nahi nahi", "Thoda dheere, thoda dheere.", "No, no, no, that is not what I meant."):
            self.assertFalse(repeats(text), text)
        self.assertEqual(written("नहीं " * 20), "")

    def test_latin_letters(self):
        self.assertEqual(written("मुझे समझ नहीं आया।"), "mujhe samajh nahi aaya.")

    def test_where_the_ear_lies(self):
        with mock.patch.dict("os.environ", {"TRAINER_EAR_MIXED": "off"}):
            self.assertIsNone(speech.many_languages())
            self.assertIsNone(speech.Speech().mixed(b"\0\0"))
        with mock.patch.dict("os.environ", {"TRAINER_EAR_MIXED": "C:/nothing/here"}):
            self.assertIsNone(speech.many_languages(), "a folder without a model is no ear")


if __name__ == "__main__":
    unittest.main()
