"""The check of a voice in Hebrew and Arabic: what was said against what an ear could have written. Written pairs, no sound: a real ear for these languages is not loaded yet."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from ..checks import tongues, voice


class Hebrew(unittest.TestCase):
    def test_a_wrong_sentence_is_never_all_understood(self) -> None:
        said = "היום נפתור משוואה קטנה ביחד."
        self.assertEqual(voice.missing(said, "היום נפתור משוואה קטנה ביחד"), [])
        self.assertEqual(voice.missing(said, "היום נפתור משוואה ביחד"), ["קטנה"])
        for nothing in ("", "...", "hello class today", "مرحبا بكم", "مرحبا 5"):  # the fault of before: every one of these was "all understood"
            self.assertEqual(voice.understood(said, nothing), 0, nothing)
        self.assertEqual(len(voice.missing(said, "ביחד קטנה משוואה נפתור היום")), 4)  # the order counts too

    def test_numbers_in_figures_and_in_words_of_every_form(self) -> None:
        for figures, spoken in (("15", "חמש עשרה"), ("15", "חמישה עשר"), ("12", "שנים עשר"), ("23", "עשרים ושלוש"), ("23", "עשרים ושלושה"), ("100", "מאה"), ("113", "מאה ושלוש עשרה"), ("125", "מאה עשרים וחמש"),
                                ("200", "מאתיים"), ("365", "שלוש מאות שישים וחמישה"), ("1948", "אלף תשע מאות ארבעים ושמונה"), ("2027", "אלפיים עשרים ושבע"), ("3000", "שלושת אלפים"),
                                ("20000", "עשרים אלף"), ("5000000", "5 מיליון"), ("1500", "1,500"), ("0", "אפס"), ("12", "שתים עשרה")):
            self.assertEqual(tongues.words(spoken, "he"), [figures], spoken)
        self.assertEqual(voice.missing("התשובה היא 15.", "התשובה היא חמש עשרה"), [])
        self.assertEqual(voice.missing("התשובה היא 15.", "התשובה היא חמישים"), ["15"])
        self.assertEqual(voice.missing("עשרים ושלוש תלמידים", "עשרים וארבע תלמידים"), ["23"])
        self.assertEqual(tongues.words("אחת, שתיים, שלוש", "he"), ["1", "2", "3"])
        self.assertEqual(tongues.words("שלוש וחמש", "he"), tongues.words("3 ו-5", "he"))
        self.assertEqual(tongues.words("בחמש", "he"), tongues.words("ב-5", "he"))
        self.assertEqual(tongues.words("שלוש נקודה ארבע עשרה", "he"), tongues.words("3.14", "he"))

    def test_a_line_of_the_board(self) -> None:
        said = "3x + 5 = 20"
        for heard in ("שלוש איקס ועוד חמש שווה עשרים", "3x פלוס 5 שווה 20", "3 x + 5 = 20", "שלושה אקס פלוס חמישה שווה עשרים"):
            self.assertEqual(voice.missing(f"נכתוב {said}", f"נכתוב {heard}"), [], heard)
        self.assertEqual(voice.missing(f"נכתוב {said}", "נכתוב שלוש איקס פחות חמש שווה עשרים"), ["ועוד"])
        self.assertEqual(voice.missing("זה 25% מהכיתה", "זה עשרים וחמישה אחוזים מהכיתה"), [])

    def test_what_is_only_another_way_to_write(self) -> None:
        self.assertEqual(voice.missing("הִסְתַּכְּלוּ עַל הַלּוּחַ", "הסתכלו על הלוח"), [])  # points
        self.assertEqual(voice.missing("הוא אומר שלום", "הוא אמר שלום"), [])  # a vowel letter more or less
        self.assertEqual(voice.missing("אורך הקו הוא 5 ס״מ", "אורך הקו הוא חמישה סנטימטר"), [])
        self.assertEqual(voice.missing("בית־ספר", "בית ספר"), [])
        self.assertNotEqual(voice.missing("הלוח הלבן", "הלוח הירוק"), [])
        self.assertEqual(voice.missing("שלום, אני איתן.", "שלום, אני אתן", ["איתן"]), [])
        self.assertEqual(voice.missing("שלום, אני איתן.", "שלום, אני", ["איתן"]), voice.words("איתן"))


class Arabic(unittest.TestCase):
    def test_a_wrong_sentence_is_never_all_understood(self) -> None:
        said = "اليوم نحلّ معًا معادلة صغيرة."
        self.assertEqual(voice.missing(said, "اليوم نحل معا معادلة صغيرة"), [])  # without the marks of the short vowels
        self.assertEqual(len(voice.missing(said, "اليوم نحل معا معادلة")), 1)
        for nothing in ("", "؟", "today we solve", "שלום לכולם"):
            self.assertEqual(voice.understood(said, nothing), 0, nothing)

    def test_numbers_in_figures_and_in_words_of_every_form(self) -> None:
        for figures, spoken in (("15", "خمسة عشر"), ("15", "خمس عشرة"), ("23", "ثلاثة وعشرون"), ("23", "ثلاث وعشرين"), ("23", "٢٣"), ("100", "مئة"), ("100", "مائة"), ("125", "مئة وخمسة وعشرون"),
                                ("125", "مائة و خمسة و عشرين"), ("200", "مئتان"), ("300", "ثلاثمئة"), ("300", "ثلاث مئة"), ("365", "ثلاثمائة وخمسة وستون"), ("1948", "ألف وتسعمئة وثمانية وأربعون"),
                                ("2027", "ألفان وسبعة وعشرون"), ("3000", "ثلاثة آلاف"), ("20000", "عشرون ألف"), ("11", "أحد عشر"), ("12", "اثنا عشر"), ("0", "صفر"), ("1", "واحد")):
            self.assertEqual(tongues.words(spoken, "ar"), [figures], spoken)
        self.assertEqual(voice.missing("الجواب هو 15.", "الجواب هو خمسة عشر"), [])
        self.assertEqual(voice.missing("الجواب هو 15.", "الجواب هو خمسون"), ["15"])
        self.assertEqual(tongues.words("واحد، اثنان، ثلاثة", "ar"), ["1", "2", "3"])
        self.assertEqual(tongues.words("ثلاثة فاصلة واحد أربعة", "ar"), tongues.words("3.14", "ar"))

    def test_a_line_of_the_board(self) -> None:
        for heard in ("ثلاثة إكس زائد خمسة يساوي عشرين", "3x + 5 = 20", "٣ x زائد ٥ يساوي ٢٠"):
            self.assertEqual(voice.missing("نكتب 3x + 5 = 20", f"نكتب {heard}"), [], heard)
        self.assertEqual(len(voice.missing("نكتب 3x + 5 = 20", "نكتب ثلاثة إكس ناقص خمسة يساوي عشرين")), 1)
        self.assertEqual(voice.missing("هذا 25% من الصف", "هذا خمسة وعشرون بالمئة من الصف"), [])

    def test_what_is_only_another_way_to_write(self) -> None:
        self.assertEqual(voice.missing("انظروا إلى اللوحة", "انظروا الى اللوحه"), [])
        self.assertNotEqual(voice.missing("انظروا إلى اللوحة", "انظروا إلى النافذة"), [])


class NoEarYet(unittest.TestCase):
    def test_the_check_says_so_and_never_asks_the_english_ear(self) -> None:
        with mock.patch.object(voice, "big", return_value=Path("no-such-folder")):
            for of, text in (("Hebrew", "שלום לכולם"), ("Arabic", "مرحبا بكم")):
                voice._model.cache_clear()
                said = voice.check([(Path("a.wav"), text)])
                self.assertEqual((said.ok, said.say), (None, f"Not checked: there is no ear for {of} on this device yet"))
        voice._model.cache_clear()

    def test_the_share_of_a_whole_text(self) -> None:
        text = {"a.wav": "שלום לכולם", "b.wav": "عندنا 5 تفاحات", "c.wav": "Two plus three is five."}
        heard = {"a.wav": "שלום לכולם", "b.wav": "عندنا خمس تفاحات", "c.wav": "two plus 3 is 5"}
        self.assertEqual(voice.check([(Path(f), s) for f, s in text.items()], lambda f: heard[f.name]).value, 1.0)
        self.assertLess(voice.check([(Path(f), s) for f, s in text.items()], lambda f: "...").value, 0.01)

    def test_any_other_writing_is_compared_too(self) -> None:
        self.assertEqual(voice.understood("Привет класс", "привет класс"), 1.0)
        self.assertEqual(voice.understood("Привет класс", ""), 0.0)
