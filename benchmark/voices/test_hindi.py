"""The tools for Hindi and the small sounds, without a model and a card:   python -m unittest benchmark.voices.test_hindi     (PYTHONPATH=backend)"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2] / "backend"))
from benchmark.voices import hindi, small_sounds  # noqa: E402
from benchmark.voices.manners import add, rows  # noqa: E402
from benchmark.voices.sound import RATE, read, save  # noqa: E402


def tone(seconds: float, hertz: float = 150, high: float = .3) -> np.ndarray:
    return (high * np.sin(2 * np.pi * hertz * np.arange(int(seconds * RATE)) / RATE)).astype(np.float32)


class Lines(unittest.TestCase):
    def test_every_kind_is_there_and_both_avatars_say_it(self) -> None:
        for who in hindi.WHO:
            own = hindi.lines(who)
            self.assertEqual(len({x.id for x in own}), len(own))
            self.assertEqual({x.kind for x in own}, {*hindi.CODES, *(hindi.MIXED if who in ("jarvis", "nancy") else ())})
            self.assertEqual([sum(x.kind == k for x in own) for k in hindi.CODES], [8, 8])
        self.assertEqual(sum(x.kind in hindi.MIXED and x.kind != "trap" for x in hindi.LINES), 16)

    def test_the_words_that_carry_the_meaning_stand_in_what_the_voice_gets(self) -> None:
        for x in hindi.LINES:
            for word in x.must:
                self.assertIn(word.lower(), hindi.script(x.say).lower(), x.id)
            self.assertEqual(x.kind in ("English", "Hindi", *hindi.CODES), hindi.script(x.say) == x.say, x.id)

    def test_every_clip_has_a_name_of_its_own_and_english_is_not_made_twice(self) -> None:
        with mock.patch.dict(os.environ, {"VOICES_FOLDER": tempfile.gettempdir()}):
            todo = hindi.jobs()
        self.assertEqual(len({j["name"] for j in todo}), len(todo))
        self.assertEqual({hindi.line_of(j["name"]).kind for j in todo if "/script/" in j["name"]}, {"Hinglish", "Hindi", "technical", "trap", *hindi.CODES})
        self.assertEqual({hindi.line_of(j["name"]).kind for j in todo if "/latin/" in j["name"]}, {"Hinglish", "English", "technical", "trap"})
        self.assertTrue(all(hindi.line_of(j["name"]) for j in todo))


@unittest.skipUnless(find_spec("kokoro_onnx"), "the text step of Kokoro is not installed here")
class Heard(unittest.TestCase):
    ORDER = next(x for x in hindi.LINES if x.id == "order")

    def test_hindi_letters_latin_letters_and_figures_are_the_same_sentence(self) -> None:
        for heard in ("Order mil gaya, lekin delivery mein problem hai.", "ऑर्डर मिल गया लेकिन डिलीवरी में प्रॉब्लम है", "order मिल गया लेकिन delivery में problem है"):
            self.assertTrue(hindi.compare(self.ORDER, heard)["right"], heard)
        units = next(x for x in hindi.LINES if x.id == "units")
        self.assertTrue(hindi.compare(units, "delivery 3 din mein hogi aur box 25 kg ka hai")["right"])

    def test_a_lost_or_a_wrong_word_is_found(self) -> None:
        found = hindi.compare(self.ORDER, "order मिल गया delivery में problem है")
        self.assertEqual((found["missing"], found["right"]), (["लेकिन"], False))
        units = next(x for x in hindi.LINES if x.id == "units")
        self.assertIn("पच्चीस", hindi.compare(units, "delivery तीन दिन में होगी और box पैंतालीस किलो का है")["missing"])
        self.assertFalse(hindi.compare(self.ORDER, "")["right"])

    def test_hebrew_and_spanish_are_compared_by_their_letters(self) -> None:
        of = {x.id: x for x in hindi.LINES}
        self.assertTrue(hindi.compare(of["es-number"], "la entrega llega en 3 dias y la caja pesa 25 kilos")["right"])
        self.assertEqual(hindi.compare(of["es-order"], "El pedido llegó y hay un problema con la entrega")["missing"], ["pero"])
        self.assertTrue(hindi.compare(of["he-number"], "המשלוח יגיע בעוד 3 ימים והקופסה שוקלת 25 קילו")["right"])
        self.assertFalse(hindi.compare(of["he-order"], "ההזמנה התקבלה ויש משלוח")["right"])

    def test_a_number_may_be_said_in_english(self) -> None:
        size = next(x for x in hindi.LINES if x.id == "size")
        self.assertTrue(hindi.compare(size, "स्क्रीन fifty-five इंच की है और weight साढ़े eighteen किलो")["right"])
        self.assertFalse(hindi.compare(size, "स्क्रीन पर एक इंच की है और वेट साढ़े आठ किलो")["right"])

    def test_every_line_is_right_when_it_is_heard_as_it_was_written(self) -> None:
        for x in hindi.LINES:
            self.assertTrue(hindi.compare(x, hindi.script(x.say))["right"], x.id)


class TheEarIsUnloaded(unittest.TestCase):
    def test_also_when_the_run_fails(self) -> None:
        for fails in (None, RuntimeError("broken")):
            with mock.patch.object(hindi, "free_gb", lambda: 99), mock.patch.object(hindi, "_hear", side_effect=fails), mock.patch.object(hindi, "unload") as unload:
                with self.assertRaises(RuntimeError) if fails else contextlib.nullcontext():
                    hindi.hear()
                unload.assert_called_once_with()

    def test_it_is_not_loaded_when_others_need_the_memory(self) -> None:
        with mock.patch.object(hindi, "free_gb", lambda: 6), mock.patch.object(hindi, "_hear") as run, self.assertRaises(SystemExit):
            hindi.hear()
        run.assert_not_called()


class Page(unittest.TestCase):
    def test_names_stay_out_of_the_page_and_english_lines_take_the_plain_clip(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"VOICES_FOLDER": folder}):
            where = Path(folder)
            for who in hindi.WHO:
                for x in (x for x in hindi.lines(who) if x.kind in hindi.MIXED):
                    for way in ("today", "own", "hindi", "latin") + (() if x.kind == "English" else ("script",)):
                        name = f"{who}/{x.id}/{way}/1"
                        save(where / "raw" / f"{name}.wav", tone(1.0), RATE)
                        add(where / "spoken.jsonl", {"name": name, "say": x.say, "first": 1, "share": 1, "seconds": 1})
            key = hindi.page("own", "hindi", "script")
            page = (where / "index.html").read_text("utf-8")
            data = json.loads(re.search(r'id="data">(.*?)</script>', page, re.S)[1])
            self.assertEqual(len(data["clips"]), 32)
            self.assertEqual({len(c) for c in data["clips"].values()}, {3})
            for word in ("Kokoro", "VoxCPM", "script", "own\""):
                self.assertNotIn(word, json.dumps(data["clips"]) + json.dumps(data["lines"]))
            self.assertEqual(key["tries"]["nancy/what/script"]["try"], "nancy/what/latin/1")
            self.assertGreater(len({tuple(v.values()) for v in key["solution"].values()}), 2)  # the places change
            self.assertEqual({round(t["lufs"]) for t in key["tries"].values()}, {-20})


class Small(unittest.TestCase):
    def test_a_small_sound_is_soft_and_has_no_hard_end(self) -> None:
        x = small_sounds.cut(np.concatenate([np.zeros(4000, np.float32), tone(.4), np.zeros(9000, np.float32)]))
        self.assertAlmostEqual(len(x) / RATE, .4, delta=.03)
        self.assertAlmostEqual(small_sounds.loudest(x), small_sounds.SOFT, delta=1)
        self.assertLess(max(abs(float(x[0])), abs(float(x[-1]))), .002)
        self.assertEqual(len(small_sounds.cut(np.zeros(5000, np.float32))), 0)

    def test_the_fitting_one_is_chosen(self) -> None:
        good = small_sounds.faults(small_sounds.cut(tone(.38)), 150)
        self.assertLess(good, small_sounds.faults(small_sounds.cut(tone(.9)), 150))
        self.assertLess(good, small_sounds.faults(small_sounds.cut(tone(.38, 260)), 150))


if __name__ == "__main__":
    unittest.main()
