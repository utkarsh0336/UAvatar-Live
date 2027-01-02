"""python -X utf8 -m unittest benchmark.voices.test_voices     (no model, no sentence of a card, no sound file outside a temporary folder)"""
import json
import random
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np

from .hear import compare, plain
from .lines import FEELING, note, said
from .page import best_tries, build, hear, orders
from .sound import LOUD, RATE, even, loudness, manner, melody, read, save, to_rate, warmer


def hum(hertz, seconds, rate=RATE, loud=0.1):
    """Something like a voice: a tone whose height may change, with overtones."""
    n = int(seconds * rate)
    turn = 2 * np.pi * np.cumsum(np.broadcast_to(hertz, n) if np.isscalar(hertz) else np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(hertz)), hertz)) / rate
    turn -= turn[0]
    return (loud * sum(np.sin(k * turn) / k for k in range(1, 9))).astype(np.float32)


class Sound(unittest.TestCase):
    def test_the_loudness_is_that_of_the_standard(self):
        for rate in (24000, 48000):  # a tone of 997 Hz at full height is -3.01 LUFS in one channel
            self.assertAlmostEqual(loudness(np.sin(2 * np.pi * 997 * np.arange(3 * rate) / rate), rate), -3.01, delta=0.06)

    def test_every_clip_is_equally_loud_and_never_too_high(self):
        for sound, rate in ((hum(120, 2, loud=.01), RATE), (hum(200, 1.2, 48000, .3), 48000), (np.concatenate([hum(150, 1), np.zeros(RATE), hum(150, 1, loud=.02)]), RATE)):
            out = even(sound, rate)
            self.assertAlmostEqual(loudness(out, RATE), LOUD, delta=0.3)
            self.assertLess(np.abs(out).max(), 0.9)

    def test_the_height_is_found_without_a_fall_of_an_octave(self):
        for hertz in (95, 118, 205, 280):
            high = melody(hum(hertz, 1), RATE)
            self.assertAlmostEqual(np.median(high[high > 0]), hertz, delta=hertz * .03)
        up = manner(hum([110, 110, 110, 165], 1.5), RATE, 4)
        self.assertGreater(up["ends"], 1)
        self.assertLess(manner(hum(110, 1.5), RATE, 4)["moves"], 0.5)

    def test_another_rate_keeps_the_sound(self):
        self.assertLess(np.abs(to_rate(hum(200, 1, 48000), 48000)[2000:-2000] - hum(200, 1)[2000:-2000]).max(), 0.02)

    def test_warmer_is_only_a_little(self):
        tone = lambda hertz: np.sin(2 * np.pi * hertz * np.arange(RATE) / RATE)  # noqa: E731
        change = lambda hertz: 20 * np.log10(np.std(warmer(tone(hertz), RATE)[4000:-4000]) / np.std(tone(hertz)[4000:-4000]))  # noqa: E731
        self.assertTrue(1.5 < change(100) < 2.1 and -1.7 < change(3500) < -1.3 and abs(change(1000)) < .4)


class Hearing(unittest.TestCase):
    def test_one_way_to_write_it(self):
        self.assertEqual(plain("Thirty-two millimetres, 20-gauge; it's 5ml."), plain("32 mm 20G, it is 5 milliliters"))
        self.assertEqual(plain("Forty kilometres on foot?"), plain("40 kilometers on foot."))

    def test_a_code_counts_only_with_every_sign(self):
        text, must = "The code is 7QX415.", [["7QX415"]]
        self.assertTrue(compare(text, "The code is 7, Q, X, 4-1-5.", must)["right"])
        self.assertTrue(compare(text, "The code is seven Q X four one five.", must)["right"])
        for heard in ("The code is 7QX414.", "The code is 7QS415.", "The code is 7QX4155."):
            self.assertEqual(compare(text, heard, must)["names_wrong"], ["7QX415"])

    def test_a_name_and_the_other_words_are_two_things(self):
        got = compare("Blue Lake is a quiet lake.", "Blue Leg is a quiet lake.", [["Blue Lake"]])
        self.assertEqual((got["names_wrong"], got["missing"]), (["Blue Lake"], []))
        got = compare("Blue Lake is a quiet lake.", "Bluelake is quite a lake.", [["Blue Lake"]])
        self.assertEqual((got["names_wrong"], got["missing"], got["right"]), ([], ["quiet"], False))


class Lines(unittest.TestCase):
    def test_what_was_heard_wrong_is_spoken_in_another_way(self):
        self.assertEqual(said("SPM has a prefilled WIN, code 7QX415."), "S P M has a pre-filled Win, code seven Q X four one five.")
        self.assertEqual((said("A new Vein."), said("A new Vein.", repaired=False)), ("A new Vane.", "A new Vein."))


class Page(unittest.TestCase):
    def test_no_place_is_always_the_same_voice(self):
        voices = ["a", "b", "c", "d", "e"]
        rows = orders(voices, 8, random.Random(1))
        self.assertTrue(all(sorted(r) == voices for r in rows))
        self.assertLessEqual(max(sum(r[p] == v for r in rows) for v in voices for p in range(5)), 3)

    def test_the_best_try_has_every_name_and_stays_the_same_person(self):
        good = {"right": True, "names_wrong": [], "missing": [], "hertz": 120, "words_a_second": 2.8}
        heard = {"x/1-1": good | {"names_wrong": ["N"]}, "x/1-2": good | {"hertz": 190}, "x/1-3": good, "x/2-1": good | {"missing": ["a"]}}
        self.assertEqual(best_tries(heard, "x", [1, 2]), {1: "1-3", 2: "2-1"})

    def test_the_page_hides_which_voice_is_which_and_the_key_knows_it(self):
        with tempfile.TemporaryDirectory() as t:
            folder, says = Path(t), {1: "How are you?", 2: "Fine </script> thanks."}
            (folder / "sentences.json").write_text(json.dumps({"lines": [{"id": n, "kind": "k", "feeling": "calm", "says": [s], "must": []} for n, s in says.items()]}), "utf-8")
            for v, hertz in (("kokoro-now", 120), ("voxcpm2", 140)):
                for a in ("eitan", "nancy"):
                    for n in says:
                        if (v, a, n) != ("voxcpm2", "nancy", 2):  # Nancy has a line too little in this voice
                            save(folder / f"raw/{v}/{a}/{n}-1.wav", hum(hertz, 1 + n / 5), RATE)
                            note(v, {f"{a}/{n}-1": {"seconds": 1.0, "took": .5}}, folder)

            class Stands:
                def hear(self, sound, rate):
                    return "How are you?"
            hear([], folder, Stands())
            results = build(folder)
            self.assertEqual(set(results), {"eitan/kokoro-now", "eitan/voxcpm2", "nancy/kokoro-now"})
            page, key = (folder / "index.html").read_text("utf-8"), json.loads((folder / "key.json").read_text("utf-8"))
            self.assertIsNone(re.search(r"kokoro|voxcpm|qwen|chatterbox", page, re.I))
            self.assertEqual(page.count("</script>"), 2)
            self.assertEqual(sorted(key["solution"]["eitan/1"].values()), ["kokoro-now", "voxcpm2"])
            formats = {(rate, round(loudness(sound, rate))) for sound, rate in map(read, (folder / "sounds").glob("*.wav"))}
            self.assertEqual(formats, {(RATE, round(LOUD))})

    def test_every_feeling_has_its_words(self):
        self.assertEqual(len(FEELING), 8)


if __name__ == "__main__":
    unittest.main()
