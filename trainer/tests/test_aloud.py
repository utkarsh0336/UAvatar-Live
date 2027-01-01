"""Numbers and signs of mathematics in Hebrew and Arabic words, the ears by language with a stand-in of the same form, and the one list of languages. No model, no sound of a person."""
from __future__ import annotations

import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from .. import languages
from ..checks import tongues, voice
from ..live.aloud import GLUE, aloud, arabic, hebrew
from ..live.ear import Ear
from ..live.sentences import Kept, Made, make, tone_of
from ..live.sound import wav
from ..live.spoken import in_words, spoken
from ..lists import load
from ..steps.voice import _understood

ROWS = load("aloud_examples")


class Words(unittest.TestCase):
    def test_the_table_for_the_native_reader_is_what_the_voice_says(self) -> None:
        for of in ("he", "ar"):
            for row in ROWS[of]:
                unsure: list[tuple[str, str]] = []
                self.assertEqual(aloud(row["written"], of, unsure), row["spoken"], row["written"])
                self.assertEqual(sorted({why for _, why in unsure}), sorted(row.get("for_the_reader", [])), row["written"])

    def test_nothing_is_left_that_a_voice_would_skip(self) -> None:
        for of in ("he", "ar"):
            for row in ROWS[of]:
                self.assertIsNone(re.search(rf"[0-9+−×÷=·²³%°√<>≤≥≠≈()a-zA-Z{GLUE}]", row["spoken"]), row)
                self.assertEqual(aloud(row["spoken"], of), row["spoken"])  # words stay words

    def test_every_number_comes_back_from_its_words(self) -> None:
        for n in (*range(0, 1100), 1948, 1999, 2000, 2001, 2027, 2100, 3000, 7777, 10000, 11000, 12345, 20000, 100000, 200000, 365000, 999999, 1000000, 2000000, 5000000, 12500000):
            for said, of in ((hebrew(n), "he"), (hebrew(n, "m"), "he"), (arabic(n), "ar"), (arabic(n, "f"), "ar"), (arabic(n, other=True), "ar"), (arabic(n, "f", True), "ar")):
                self.assertEqual(tongues.words(said, of), [str(n)], f"{n} {of} “{said}”")

    def test_how_much_is_no_kilometre(self) -> None:
        self.assertEqual(voice.words("كم يساوي ثلاثة زائد أربعة؟", of="ar")[:2], ["كم", "يساوي"])
        self.assertEqual(voice.words("5 كم", of="ar"), voice.words("خمسة كيلومترات", of="ar"))

    def test_a_wrong_number_or_sign_is_heard(self) -> None:
        for of, text, wrong in (("he", "נכתוב 3x + 5 = 20", "נכתוב שלוש איקס ועוד חמש שווה עשר"), ("he", "אורך הקו הוא 5 ס\"מ", "אורך הקו הוא חמישה מטרים"), ("he", "זה 3/4 מהעוגה", "זה שני רבעים מהעוגה"),
                                ("ar", "نكتب 3x + 5 = 20", "نكتب ثلاثة إكس زائد خمسة يساوي عشرة"), ("ar", "طول الخط 5 سم", "طول الخط خمسة أمتار"), ("ar", "هذا 3/4 من الكعكة", "هذا نصف الكعكة")):
            self.assertEqual(voice.missing(text, aloud(text, of)), [], text)
            self.assertNotEqual(voice.missing(text, wrong), [], text)

    def test_a_line_without_letters_takes_the_language_of_the_lesson(self) -> None:
        self.assertEqual(spoken("3 + 4 = 7"), "three plus four equals seven")
        self.assertEqual(in_words("3 + 4 = 7", "he"), "שלוש ועוד ארבע שווה שבע")
        self.assertEqual(in_words("3 + 4 = 7", "ar"), "ثلاثة زائد أربعة يساوي سبعة")
        self.assertEqual(in_words("3 + 4 = 7", "en"), "3 + 4 = 7")
        self.assertEqual(in_words("Eitan", "he"), "Eitan")

    def test_the_tone_of_a_sum(self) -> None:
        self.assertEqual(tone_of("שלוש ועוד ארבע שווה שבע."), "numbers")
        self.assertEqual(tone_of("ثلاثة زائد أربعة يساوي سبعة."), "numbers")
        self.assertEqual(tone_of("היום נלמד יחד."), "calm")


class Model:
    """A stand-in of the form of faster-whisper: it "hears" what it was told."""

    def __init__(self, text: str) -> None:
        self.text, self.asked = text, []

    def transcribe(self, sound, language: str, **more):  # noqa: ANN001, ANN201
        self.asked.append(language)
        words = self.text.split()
        return [SimpleNamespace(words=[SimpleNamespace(word=f" {w}", start=n * 0.3, end=n * 0.3 + 0.25) for n, w in enumerate(words)], text=self.text)], None


class Ears(unittest.TestCase):
    def setUp(self) -> None:
        self.models = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def put(self, *folders: str) -> None:
        for f in folders:
            (self.models / f).mkdir()
            (self.models / f / "model.bin").write_bytes(b"x")

    def test_each_language_has_its_own_ear(self) -> None:
        self.put("whisper-base.en", "whisper-he")
        made = {"whisper-base.en": Model("two plus three"), "whisper-he": Model("שלוש ועוד ארבע")}
        ear, sound = Ear(self.models, lambda folder: made[folder.name]), np.zeros(16000, np.float32)
        said = ear.compare(sound, 16000, "3 ועוד 4")
        self.assertEqual((said["understood"], said["checked"], made["whisper-he"].asked, made["whisper-base.en"].asked), (1.0, True, ["he"], []))
        self.assertEqual([w for w, _, _ in said["words"]], ["3", "ועוד", "4"])
        said = ear.compare(sound, 16000, "مرحبا بكم")
        self.assertEqual((said["understood"], said["missing"], said["checked"], made["whisper-base.en"].asked), (0.0, [], False, []))

    def test_another_ear_by_a_setting(self) -> None:
        self.put("whisper-other")
        self.assertEqual(languages.missing_ear("he", self.models).source, "ivrit-ai/whisper-large-v3-turbo-ct2")
        with mock.patch.dict(os.environ, {"TRAINER_EAR_HE": "whisper-other", "TRAINER_VOICE_AR": "windows", "TRAINER_VOICE_HE": "off"}):
            self.assertEqual([f.name for f in languages.ear_folders("he", self.models)], ["whisper-other"])
            self.assertIsNone(languages.missing_ear("he", self.models))
            self.assertEqual((languages.voices("ar"), languages.voices("he")), (("windows",), ()))
        self.assertEqual(languages.voices("he"), ("own", "windows"))

    def test_an_unheard_sentence_is_never_called_understood(self) -> None:
        ask = lambda q: {"wav": "", "seconds": 1, "words": [], "understood": 0.0, "missing": [], "heard": "", "checked": False}  # noqa: E731
        made = make(ask, "שלום לכולם")
        self.assertEqual((made.checked, made.tries), (False, 1))
        with mock.patch.object(voice, "big", return_value=self.models):
            said = _understood([made], ["שלום לכולם"], of="he")
        self.assertEqual((said.ok, said.value, said.say), (None, None, "Not checked: there is no ear for Hebrew on this device yet"))

    def test_the_share_counts_the_words_of_the_language(self) -> None:
        """Fault of before: without the language a Hebrew text had no words, and every one of them counted as understood."""
        wrong = Made(b"", 1, (), 0.5, ("קטנה", "ביחד"), "היום נפתור משוואה")
        self.assertEqual(_understood([wrong], ["היום נפתור משוואה קטנה ביחד."], of="he").value, 0.6)
        wrong = Made(b"", 1, (), 0.5, ("صغيره",), "اليوم نحل معادلة")
        said = _understood([wrong], ["اليوم نحلّ معادلة صغيرة."], of="ar")
        self.assertEqual((said.value, said.ok), (0.75, False))

    def test_a_sentence_made_without_an_ear_is_made_again_when_there_is_one(self) -> None:
        like = self.models / "voice.wav"
        like.write_bytes(wav(np.zeros(100, np.float32), 16000))
        with mock.patch("trainer.live.sentences.data", return_value=self.models), mock.patch.object(languages, "big", return_value=self.models):
            kept = Kept(like)
            kept.put("שלום לכולם", "calm", Made(b"wav", 1.0, (), checked=False))
            self.assertFalse(kept.get("שלום לכולם", "calm").checked)
            self.put("whisper-he")
            self.assertIsNone(kept.get("שלום לכולם", "calm"))


class OneList(unittest.TestCase):
    def test_every_language_has_what_the_programs_need(self) -> None:
        self.assertEqual(languages.CODES[0], "en")
        for t in languages.all_():
            self.assertIn(t.dir, ("ltr", "rtl"))
            self.assertTrue(t.ears and t.voices and t.name and t.called, t.code)
            if t.code != "en":
                self.assertEqual(len(load("test_sentences")[t.code]), 20)
                self.assertTrue(all(voice.words(s, of=t.code) for s in load("test_sentences")[t.code]))
                self.assertEqual({voice.tongue(s) for s in load("test_sentences")[t.code]}, {t.code})
