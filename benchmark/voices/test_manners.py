"""python -X utf8 -m unittest benchmark.voices.test_manners     (no model, no card, no voice: only hums, and nothing outside of a temporary folder)"""
import contextlib
import io
import json
import os
import random
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from . import manners_run, manners_table
from .hear import compare
from .manners import AGAIN, CLIPS, EMOTIONS, LINES, MAIN, MANNERS, PACES, PILOT, SAME, SORRY, WAYS, WHO, about, add, fresh, manner_of, name_of, parts, rows, text_of
from .manners_measure import NUMBERS, best_limit, clocks, guessed, higher, measure, middle_and_worst, one_sound, silences, told_apart
from .manners_page import NAMES, build, first_right, halves, solve
from .sound import LOUD, RATE, loudness, read, save
from .test_voices import hum

REPO = Path(__file__).resolve().parents[2]


class Manners(unittest.TestCase):
    def test_the_manners_are_those_of_the_contract(self):
        contract = json.loads((REPO / "docs/reactions/cases.json").read_text("utf-8"))
        self.assertEqual(set(EMOTIONS), set(contract["emotions"]))
        for name, m in MANNERS.items():
            self.assertIn(m.emotion, EMOTIONS, name)
            self.assertIn(m.pace, PACES, name)
            self.assertTrue(0 <= m.intensity <= 1 and m.words and set(m.expect) <= set(NUMBERS) and set(m.expect.values()) <= {1, -1}, name)
            self.assertNotRegex(m.words + m.full + m.strong + m.sound, r"[()]", name)  # the brackets belong to the model

    def test_every_line_has_a_manner_and_an_own_name(self):
        self.assertEqual(len({x.id for x in LINES}), len(LINES))
        self.assertTrue(14 <= len(LINES) <= 20)
        for x in LINES:
            self.assertTrue(x.manner in MANNERS and x.tone in manners_run.TONES and set(x.who) <= set(WHO) and "-" not in x.id, x.id)
        for who in WHO:
            self.assertGreaterEqual(sum(who in x.who for x in LINES), 12)

    def test_the_numbers_and_names_of_the_lines_are_known_however_the_ear_writes_them(self):
        must = {x.id: [list(m) for m in x.must] for x in LINES}
        for line, heard, right in (("number", "There are 247 seats on 3 floors.", True), ("number", "There are two hundred and forty-seven seats on three floors.", True), ("number", "There are 274 seats on three floors.", False),
                                   ("surprise", "40 kilometers on foot, I did not expect that.", True), ("product", "The Blue Heron Mini, model B4, fits into any small room.", True), ("product", "The blue hair on mini, model B4, fits into any small room.", False)):
            self.assertEqual(compare(text_of(line), heard, must[line])["right"], right, heard)
        for x in LINES:
            self.assertTrue(compare(x.say, x.say, must[x.id])["right"], x.id)

    def test_the_tones_of_the_lesson_are_still_those_of_today(self):
        self.assertEqual(manners_run.TONES, json.loads((REPO / "trainer/data/voice.json").read_text("utf-8"))["style_for_tone"])

    def test_how_a_manner_is_told(self):
        self.assertEqual((about("sorry", "plain"), about("sorry", "clip")), ("", ""))
        self.assertEqual(about("sorry", "words"), about("sorry", "clip+words"))
        self.assertEqual(len({about("sorry", w) for w in WAYS}), 5)
        self.assertEqual((text_of("same-sorry"), manner_of("same-sorry"), text_of("clip-glad"), manner_of("bad")), (SAME, "sorry", CLIPS["glad"], "sorry"))

    def test_a_name_goes_both_ways_and_the_last_row_counts(self):
        self.assertEqual(parts(name_of("nancy", "bad", "words", 3)), ("nancy", "bad", "words", 3))
        with tempfile.TemporaryDirectory() as t:
            file = Path(t) / "a/spoken.jsonl"
            self.assertEqual(rows(file), {})
            add(file, {"name": "x", "n": 1}), add(file, {"name": "y", "n": 2}), add(file, {"name": "x", "n": 3})
            self.assertEqual({k: r["n"] for k, r in rows(file).items()}, {"x": 3, "y": 2})


class Jobs(unittest.TestCase):
    def test_plain_and_told_differ_in_nothing_but_the_words(self):
        todo = {j["name"]: j for j in manners_run.jobs("make")}
        self.assertEqual(len(todo), len(manners_run.jobs("make")))
        for who in WHO:
            for x in LINES:
                for seed in MAIN:
                    a, b = todo[name_of(who, x.id, "plain", seed)], todo[name_of(who, x.id, "words", seed)]
                    self.assertEqual({k for k in a if a[k] != b[k]}, {"name", "about"})
        self.assertEqual(todo["teacher/bad/today/12"]["about"], "quiet and serious")

    def test_other_words_for_sorry_have_tries_of_their_own(self):
        todo = manners_run.jobs("sorry")
        self.assertEqual(len({j["name"] for j in todo}), len(todo))
        self.assertEqual({parts(j["name"])[3] for j in todo}, set(AGAIN))
        self.assertFalse(set(AGAIN) & {*PILOT, *MAIN})
        self.assertEqual({j["about"] for j in todo if "/plain/" in j["name"]}, {""})
        self.assertEqual(len({j["about"] for j in todo}), 1 + len(SORRY))
        self.assertEqual(fresh({j["name"]: {} for j in todo}), {})

    def test_the_tries_of_the_pilot_do_not_count_for_the_result(self):
        self.assertFalse(set(PILOT) & set(MAIN))
        self.assertTrue(all(parts(j["name"])[3] in MAIN for what in ("make", "same", "small") for j in manners_run.jobs(what)))
        self.assertEqual(set(fresh({"nancy/bad/words/1": {}, "nancy/bad/words/11": {}, "nancy/bad/kokoro/1": {}})), {"nancy/bad/words/11", "nancy/bad/kokoro/1"})

    def test_a_clip_in_a_manner_takes_the_place_of_the_calm_one(self):
        todo = {j["name"]: j for j in manners_run.jobs("pilot")}
        self.assertTrue(todo["nancy/bad/clip/1"]["like"].endswith("nancy-sorry.wav") and todo["nancy/bad/words/1"]["like"].endswith("nancy.wav"))
        self.assertEqual((todo["jarvis/bad/words-guide3/1"]["guide"], todo["jarvis/bad/words-guide3/1"]["about"]), (3.0, MANNERS["sorry"].words))


class Card(unittest.TestCase):
    def test_it_waits_while_somebody_else_has_the_card(self):
        answers, slept = ["RTX, 5301, 2742, 13", "RTX, 5301, 2742, 13", "RTX, 1300, 6700, 2"], []
        with mock.patch.object(manners_run.subprocess, "run", lambda *a, **k: mock.Mock(stdout=answers.pop(0))), mock.patch.object(manners_run.time, "sleep", slept.append), contextlib.redirect_stdout(io.StringIO()):
            manners_run.card(5.8)
            self.assertEqual((answers, slept), ([], [20, 20]))
            answers += ["RTX, 5301, 2742, 13"]
            with self.assertRaises(SystemExit):
                manners_run.card(5.8, patience=-1)
            answers += [""]
            manners_run.card(0)  # only looks


class Clock(unittest.TestCase):
    def test_a_piece_that_comes_too_late_is_a_gap(self):
        quick = clocks([.2, .3, .4], [.16] * 3, [.01, .3, .3])
        self.assertEqual((quick["first"], quick["heard"], quick["gap"], quick["share"]), (.2, .3, 0, round(.4 / .48, 3)))
        self.assertAlmostEqual(clocks([.2, .5, .6], [.16] * 3, [1] * 3)["gap"], .14, places=3)  # played until 0.36, the next one at 0.5
        self.assertAlmostEqual(clocks([.2, .5, .9], [.16] * 3, [1] * 3)["gap"], .24, places=3)  # after the gap it is played until 0.66

    def test_the_worst_is_told_too(self):
        self.assertEqual(middle_and_worst([.2, .1, .9]), {"middle": .2, "p95": .83, "worst": .9, "of": 3})
        self.assertEqual(middle_and_worst([]), {"of": 0})


class Measure(unittest.TestCase):
    def test_pauses_are_found_and_do_not_count_for_the_pace(self):
        x = np.concatenate([np.zeros(RATE // 2), hum(120, 1), np.zeros(int(.4 * RATE)), hum(120, 1), np.zeros(int(.06 * RATE)), hum(120, 1), np.zeros(RATE)])
        self.assertEqual(len(silences(x, RATE)), 1)
        got = measure(x, RATE, 9)
        self.assertAlmostEqual(got["pauses"], .4, delta=.03)
        self.assertAlmostEqual(got["quick"], 9 / 3.06, delta=.15)

    def test_higher_wider_louder_and_up_at_the_end(self):
        low, high = measure(hum([110, 112, 108, 110], 2), RATE, 6), measure(hum([150, 210, 140, 220], 2, loud=.2), RATE, 6)
        for k, by in (("hertz", 30), ("wide", 4), ("loud", 5), ("ends", 1)):
            self.assertGreater(high[k] - low[k], by, k)

    def test_one_sound_whatever_stands_before_it(self):
        x = hum([110, 140, 100], 1.5)
        self.assertGreater(one_sound(x, np.concatenate([np.zeros(3000, np.float32), .4 * x])), .999)
        self.assertLess(one_sound(x, hum([150, 120, 170], 1.5)), .5)

    def test_silence_does_not_break_it(self):
        self.assertEqual(measure(np.zeros(RATE, np.float32), RATE, 3)["hertz"], 0)

    def test_chance_is_not_taken_for_a_manner(self):
        dice = np.random.default_rng(3)
        real = told_apart([(dice.normal(3, 1, 5), dice.normal(0, 1, 5)) for _ in range(4)], 500)
        none = told_apart([(dice.normal(0, 1, 5), dice.normal(0, 1, 5)) for _ in range(4)], 500)
        self.assertTrue(real["share"] > .9 and real["chance"] < .01 and real["by"] > 2)
        self.assertGreater(none["chance"], .05)
        self.assertEqual((higher(np.array([1.]), np.array([1.])), higher(np.array([2., np.nan]), np.array([1.]))), (.5, 1))

    def test_a_manner_is_guessed_only_when_the_numbers_know_it(self):
        dice, names = np.random.default_rng(4), ["a", "b", "c"] * 6
        good = np.array([dice.normal({"a": 0, "b": 5, "c": 10}[n], 1, 3) for n in names])
        self.assertGreater(np.mean([x == y for x, y in zip(guessed(good, names), names)]), .9)
        self.assertLess(np.mean([x == y for x, y in zip(guessed(dice.normal(0, 1, (18, 3)), names), names)]), .7)

    def test_where_two_voices_are_parted(self):
        limit, mistakes = best_limit(np.array([.8, .85, .9, .7]), np.array([.3, .4, .5]))
        self.assertTrue(.5 < limit <= .7 and mistakes == 0)
        self.assertEqual(best_limit(np.array([.5, .6]), np.array([.5, .6]))[1], .5)


class Table(unittest.TestCase):
    """A made-up run in which "sorry" is really slower and lower, and nothing else changes."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.where, dice = Path(self.t.name), np.random.default_rng(5)
        os.environ["VOICES_FOLDER"], self.before = str(self.where), os.environ.get("VOICES_FOLDER")
        near = {f"raw/like/{w}.wav": v for w, v in zip(WHO, np.eye(8)[:, None].repeat(2, 1))} | {"raw/others/eitan-1-1.wav": np.eye(8)[[3, 3]], "raw/others/nancy-1-2.wav": np.eye(8)[[4, 4]]}
        for i, who in enumerate(WHO):
            for line in ("bad", "back", "same-neutral", "same-sorry"):
                for way in ("plain", "words"):
                    for seed in MAIN:
                        told, name = way == "words" and manner_of(line) == "sorry", name_of(who, line, way, seed)
                        row = {"quick": 4 - told + dice.normal(0, .1), "pauses": .3, "hertz": 120 * 2 ** ((-3 * told + dice.normal(0, .3)) / 12), "wide": 8 + dice.normal(0, 1), "loud": -20.0, "bright": -9.0, "ends": 0.0}
                        add(self.where / "heard.jsonl", {"name": name, "right": seed != 15, "understood": 1.0, "missing": [], "names_wrong": [], "heard": ""} | row)
                        add(self.where / "spoken.jsonl", {"name": name, "first": .2, "heard": .2, "share": .6, "gap": 0.0, "memory_gb": 5.5, "no_end": False})
                        near[f"raw/{name}.wav"] = np.eye(8)[[i, i]] if (who, line, way, seed) != ("nancy", "bad", "words", 11) else np.eye(8)[[4, 4]]  # one clip is another woman
        np.savez(self.where / "who.npz", **near)

    def tearDown(self):
        self.t.cleanup()
        if self.before is None:
            del os.environ["VOICES_FOLDER"]
        else:
            os.environ["VOICES_FOLDER"] = self.before

    def test_a_real_manner_is_found_and_an_empty_one_is_not(self):
        with contextlib.redirect_stdout(io.StringIO()):
            got = manners_table.make("words")
        sorry, curious = got["manner"]["sorry"], got["manner"]["curious"]
        self.assertTrue(sorry["quick"]["share"] < .05 and sorry["quick"]["chance"] < .01 and sorry["quick"]["wanted"] == -1)
        self.assertAlmostEqual(sorry["high"]["by"], -3, delta=.5)
        self.assertGreater(curious["quick"]["chance"], .05)
        self.assertEqual((got["words"]["nancy/words"]["right"], got["words"]["nancy/words"]["of"], len(got["words"]["nancy/words"]["wrong"])), (8, 10, 2))  # only the lines, not SAME
        self.assertEqual(got["clock"]["words"]["first"]["of"], 60)
        self.assertLess(got["same_sentence"]["against_neutral"]["sorry"]["quick"]["chance"], .01)
        self.assertEqual(got["same_sentence"]["guessed"], {"right": 30, "of": 30, "by_chance": got["same_sentence"]["guessed"]["by_chance"], "by_manner": {"neutral": "15/15", "sorry": "15/15"}})
        for net in manners_table.NETS:
            self.assertEqual(got["voice"][net]["plain"]["under_limit"], 0)
            self.assertAlmostEqual(got["voice"][net]["words"]["under_limit"], 1 / 60, places=2)
            self.assertEqual(got["voice"][net]["worst"][0][1], "nancy/bad/words/11")
            self.assertEqual((got["voice"][net]["two_plain_tries"], got["voice"][net]["plain_and_told"]), (1, 1))


class Page(unittest.TestCase):
    def test_today_is_a_in_half_of_the_sentences(self):
        for seed in range(20):
            row = halves(13, random.Random(seed))
            self.assertIn(sum(row), (6, 7))
            self.assertIsNone(re.search("1111|0000", "".join("01"[x] for x in row)))

    def test_no_try_is_chosen_by_its_sound(self):
        heard = {"nancy/bad/words/1": {"right": False}, "nancy/bad/words/2": {"right": True}, "nancy/bad/words/10": {"right": True}}
        self.assertEqual(first_right(heard, "nancy", "bad", "words"), "nancy/bad/words/2")
        self.assertEqual(first_right({"nancy/bad/words/1": {"right": False}}, "nancy", "bad", "words"), "nancy/bad/words/1")
        self.assertEqual(first_right(heard, "nancy", "good", "words"), "")

    def test_the_page_has_no_names_and_the_result_is_solved_with_the_key(self):
        with tempfile.TemporaryDirectory() as t:
            where = Path(t)
            for who, today in (("jarvis", "kokoro"), ("teacher", "today")):
                for x in LINES[:4]:
                    for way, loud in ((today, .05), ("words", .2)):
                        save(where / f"raw/{who}/{x.id}/{way}/{1 if way == 'kokoro' else 11}.wav", hum(120, 1, loud=loud), RATE)
                        add(where / "heard.jsonl", {"name": name_of(who, x.id, way, 1 if way == "kokoro" else 11), "of": 1, "right": True})
            key = build("words", where)
            page = (where / "index.html").read_text("utf-8")
            self.assertIsNone(re.search(r"kokoro|voxcpm|/plain/|words/|" + "|".join(NAMES.values()), page, re.I))
            self.assertIn('"keyFile": "key.js"', page)
            self.assertEqual(len(key["solution"]), 8)
            self.assertEqual({round(loudness(*read(f))) for f in (where / "sounds").glob("*.wav")}, {round(LOUD)})
            first = key["solution"]["jarvis/hello"]
            text = f"Awaaz ka result (page {key['build']})\n\nJarvis\n1 Namaste: {next(k for k, v in first.items() if v == 'told')} | B jaldi bola\n2 Achhi khabar: dono ek jaise\n3 Buri khabar: koi nahi\n4 Hairani: baaki\n\nAI teacher\n1 Namaste: A\n"
            got = solve(text, where)
            self.assertEqual(got["Jarvis"], {"today": 0, "told": 1, "=": 1, "-": 1, "open": 1})
            self.assertEqual(got["AI teacher"][key["solution"]["teacher/hello"]["A"]], 1)
            with self.assertRaises(SystemExit):
                solve("Awaaz ka result (page 000000)", where)


if __name__ == "__main__":
    unittest.main()
