"""The voice: how texts are spoken, the small tools for sound, three tries, the store of sentences, and the five kinds of jobs with a drawn voice. No GPU, no model."""
from __future__ import annotations

import base64
import json
import re
import unittest
import zipfile
from unittest import mock

import numpy as np

from ..checks import voice as check
from ..contract import Job, Lesson
from ..files import gone, write
from ..jobs.plan import plan
from ..lists import load
from ..live import sentences, sound, speech, spoken, talk, timeline
from ..live.sentences import Kept
from ..steps import REAL, voice, voice_train
from ..tools import TOOLS
from .helper import Folder
from .test_desktop import avatar, finish_all

RATE = 16000


def tone(seconds: float, loud: float = 0.3) -> np.ndarray:
    return (loud * np.sin(2 * np.pi * 200 * np.arange(round(seconds * RATE)) / RATE)).astype(np.float32)


def drawn(text: str) -> tuple[np.ndarray, list]:
    """A voice that hums: a quarter of a second for each word, a pause after each, a longer one after a comma."""
    pieces, words, at = [np.zeros(RATE // 10, np.float32)], [], 0.1
    for w in text.split():
        pause = 0.25 if w[-1] in ",.?!:" else 0.02
        pieces += [tone(0.25), np.zeros(round(pause * RATE), np.float32)]
        words.append((w, at, at + 0.25))
        at += 0.25 + pause
    return np.concatenate(pieces), words


class Drawn:
    """Stands for the program with the model. `misses`: a text, and in how many tries it swallows its last word."""

    def __init__(self, **misses: int) -> None:
        self.misses, self.asked = {k.replace("_", " "): n for k, n in misses.items()}, []

    def __call__(self, name: str, q: dict | None = None) -> dict:
        q = name if q is None else q
        self.asked.append(q)
        if "train" in q:
            return self.train(q)
        whole, words = drawn(q["shown"])
        made = sound.even(whole, RATE)
        said, left = q["shown"], next((k for k, n in self.misses.items() if k in q["shown"] and n > 0), None)
        if left:
            self.misses[left] -= 1
            said = said.rsplit(" ", 1)[0]
        return {"wav": base64.b64encode(sound.wav(made, RATE)).decode(), "seconds": len(made) / RATE, "understood": check.understood(q["shown"], said, q["names"]),
                "missing": check.missing(q["shown"], said, q["names"]), "heard": said, "words": [[w, round(a - 0.07, 3), round(b - a, 3)] for w, a, b in words]}

    def train(self, q: dict) -> dict:
        states = [q["to"].replace(".safetensors", f"-{n}.safetensors") for n in (1, 2, 3)]
        for n, state in enumerate(states):
            write(voice.Path(state), f"state {n + 1}".encode())
        return {"states": states, "kept_back": ["One, two.", "Three, four."], "steps": 48, "lessons": 120, "seconds": 9.0, "memory_gb": 6.0,
                "history": [{"round": 0, "kept_back": 1.0}, *({"round": n, "kept_back": loss} for n, loss in ((1, 0.8), (2, 0.7), (3, 0.75)))]}


class TheWords(unittest.TestCase):
    def test_signs_units_dates_and_names(self):
        for text, said in {
            "3x + 5 = 20": "three x plus five equals twenty", "x = 15 ÷ 3": "x equals fifteen divided by three", "3x − 4": "three x minus four", "7 - 2": "seven minus two",
            "x² is 49.": "x squared is forty-nine.", "The angle is 35°.": "The angle is thirty-five degrees.", "25 % of 80": "twenty-five percent of eighty",
            "2.5 cm": "two point five centimetres", "36 cm²": "thirty-six square centimetres", "1 kg": "one kilogram", "60 km/h": "sixty kilometres per hour",
            "3m + 5 = 20": "three m plus five equals twenty", "May 14, 1948": "May fourteenth, nineteen forty-eight", "at 8:15": "at eight fifteen", "3/4 of it": "three quarters of it",
            "1,250 people": "one thousand two hundred fifty people", "the 3rd line": "the third line", "10-15 minutes": "ten to fifteen minutes",
        }.items():
            self.assertEqual(spoken.written_out(text), said)
        self.assertEqual(spoken.spoken("Hello, I'm Eitan."), f"Hello, I'm {load('spoken')['names']['Eitan']}.")

    def test_none_of_my_sentences_is_changed_by_accident(self):
        lists = load("voice")
        for text in (*(row["say"] for row in lists["training_text"]), *lists["test_text"]):
            self.assertEqual(check.words(spoken.written_out(text)), check.words(text), text)
            self.assertFalse(re.search(r"[\d=+×÷°%²]", spoken.written_out(text)), text)

    def test_the_ear_may_write_it_in_another_way(self):
        for text, heard in (("Three x plus five.", "3x plus 5."), ("Three point seven rounds up to four.", "3.7 rounds up to 4."), ("It is eight fifteen.", "It is 8.15."),
                            ("In nineteen forty-eight.", "in 1948"), ("36 cm²", "36 square centimeters"), ("x² is 49", "x squared is 49"), ("I'm here, let us begin.", "I am here. Let's begin.")):
            self.assertEqual(check.missing(text, heard), [], text)
        self.assertEqual(check.missing("Three x plus five.", "3x plus."), ["five"])
        self.assertEqual((check.missing("I'm Eitan.", "I'm 8, Don.", ["Eitan"]), check.missing("I'm Eitan.", "I'm.", ["Eitan"])), ([], ["eitan"]))


class TheSound(unittest.TestCase):
    def test_every_sentence_is_equally_loud_and_begins_at_once(self):
        for loud in (0.02, 0.3, 0.9):
            made = sound.even(np.concatenate([np.zeros(RATE // 2, np.float32), tone(1, loud), np.zeros(RATE, np.float32)]), RATE)
            self.assertAlmostEqual(20 * np.log10(sound.loudness(made, RATE)), 20 * np.log10(sound.LOUD), delta=0.3)
            self.assertAlmostEqual(len(made) / RATE, 1 + sound.BEFORE + sound.AFTER, delta=0.03)
            self.assertLessEqual(np.abs(made).max(), sound.PEAK)
        self.assertEqual(len(sound.even(np.zeros(100, np.float32), RATE)), 100)
        again, rate = sound.open_wav(sound.wav(made, RATE))
        self.assertEqual((rate, len(again)), (RATE, len(made)))
        self.assertLess(np.abs(again - made).max(), 1e-3)

    def test_the_time_of_each_word_as_the_page_writes_it(self):
        heard = [("Three", 0.1, 0.3), ("x", 0.3, 0.5), ("plus", 0.5, 0.8), ("five", 0.8, 1.2), ("equals", 1.2, 1.6), ("20.", 1.6, 2.2)]
        self.assertEqual(sound.times("3x + 5 = 20", heard, 2.4), [["3x", 0.1, 0.4], ["+", 0.5, 0.3], ["5", 0.8, 0.4], ["=", 1.2, 0.4], ["20", 1.6, 0.6]])
        self.assertEqual(sound.times("Hello, Maya.", [("Hello", 0.0, 0.4), ("Meyer", 0.5, 0.9)], 1.0)[1][1:], [0.4, 0.6])  # a name that it did not understand
        self.assertEqual(sound.times("Nothing was heard", [], 3.0)[-1][1] + sound.times("Nothing was heard", [], 3.0)[-1][2], 3.0)

    def test_the_times_without_the_ear(self):
        """The stand-in of an answer: each word gets its share by its length, a pause is left out."""
        whole = np.concatenate([tone(1), np.zeros(RATE // 2, np.float32), tone(1)])
        got = sound.without_pauses(sound.times("Take away five, then divide.", [], 2.5), whole, RATE)
        self.assertEqual([w for w, _, _ in got], ["Take", "away", "five,", "then", "divide."])
        self.assertTrue(all(a + long <= b + 0.02 for (_, a, long), (_, b, _) in zip(got, got[1:])), got)
        self.assertTrue(got[0][1] == 0 and abs(sum(got[-1][1:]) - 2.5) < 0.02, got)

    def test_a_line_is_cut_in_its_pauses(self):
        line = ["Three x", "plus five", "equals", "twenty."]
        breath = [(0.5, 0.2), (0.5, 0.2), (0.12, 0.07), (0.25, 0.04), (0.4, 0)]  # the k of “equals” is a silence too, longer than the one before “twenty”
        spoken_on = np.concatenate([part for speaks, silent in breath for part in (tone(speaks), np.zeros(round(silent * RATE), np.float32))])
        for whole, expected in ((drawn("Three x, plus five, equals, twenty.")[0], (0.52, 0.52, 0.25, 0.25)), (spoken_on, (0.5, 0.5, 0.44, 0.4))):
            for part, seconds in zip(sound.cut(whole, RATE, line), expected, strict=True):
                self.assertAlmostEqual(len(part) / RATE, seconds + 2 * sound.BEFORE, delta=0.05)
        self.assertEqual(len(sound.cut(tone(2), RATE, line)), 4, "without any pause")
        placed = sound.without_pauses([["five,", 0.9, 0.7]], np.concatenate([tone(1.2), np.zeros(RATE // 2, np.float32), tone(1)]), RATE)
        self.assertAlmostEqual(placed[0][1] + placed[0][2], 1.2, delta=0.03)


class ASentence(Folder):
    def test_three_tries_and_the_best_one_stays(self):
        ask = Drawn(once=1, never=9)
        self.assertEqual((sentences.make(ask, "Only once.").tries, [q["seed"] for q in ask.asked]), (2, [1, 2]))
        never = sentences.make(ask, "This never works.")
        self.assertEqual((never.tries, never.missing, round(never.understood, 2)), (3, ("works",), 0.67))
        self.assertEqual(sentences.make(ask, "3x² = 48").tries, 1)
        self.assertEqual((ask.asked[-1]["say"], ask.asked[-1]["shown"]), ("three x squared equals forty-eight", "3x² = 48"))

    def test_text_voice_tone_and_add_on_are_the_key(self):
        voices = [self.data / "a.wav", self.data / "b.wav"]
        for v in voices:
            write(v, v.name.encode())
        write(self.data / "x.safetensors", b"an add-on")
        made, kept = sentences.make(Drawn(), "Well done."), Kept(voices[0])
        kept.put("Well done.", "calm", made)
        self.assertEqual((kept.get("Well done.", "calm").sound, kept.get("Well done.", "calm").words), (made.sound, made.words))
        self.assertEqual([kept.get("Well done!", "calm"), kept.get("Well done.", "praise"), Kept(voices[1]).get("Well done.", "calm"),
                          Kept(voices[0], self.data / "x.safetensors").get("Well done.", "calm")], [None] * 4)
        kept.put("A word is missing.", "calm", sentences.Made(b"", 1.0, (), 0.8, ("missing",)))
        self.assertIsNone(kept.get("A word is missing.", "calm"))
        kept.put("Hello.", "calm", made, self.data / "from another place")
        self.assertEqual([k.get("Hello.", "calm") is None for k in (kept, Kept(voices[0], also=self.data / "from another place"))], [True, False])

    def test_the_tone_of_a_sentence(self):
        for text, event, mood, said in (("Is it clear now?", "", "cheerful", "question"), ("Three x plus five.", "", "cheerful", "numbers"), ("It fits!", "", "cheerful", "praise"),
                                        ("It fits!", "", "serious", "serious"), ("This is our answer.", "board.underline", "cheerful", "lead"), ("Think of the scale.", "", "cheerful", "calm")):
            self.assertEqual(sentences.tone_of(text, event, mood), said)
        self.assertLessEqual({row["tone"] for row in load("voice")["training_text"]}, set(load("voice")["style_for_tone"]))


class TheSteps(Folder):
    def work(self, kind: str, ask: Drawn, settings: dict | None = None, **inputs: bytes):
        given, out = self.data / "job/in", self.data / f"job/{kind}"
        gone(out)
        out.mkdir(parents=True)
        files = {name: f"{name}.{'safetensors' if name == 'addon' else 'zip' if name == 'sound' else 'wav'}" for name in inputs}
        for name, data in inputs.items():
            write(given / files[name], data)
        job = Job(id=f"noor-1.voice.{kind}.1", avatar="noor-1", place="desktop", kind=kind, step="voice", item="x", name="x", attempt=1, inputs=files, settings=settings or {}, memory_gb=8, minutes=1)
        with mock.patch.object(voice, "ask", ask):
            files, checks = REAL[kind](job, given, out)
        for name in files.values():
            self.assertTrue((out / name).is_file(), name)
        return out, checks

    def test_one_of_four_voices(self):
        ask = Drawn()
        out, checks = self.work("voice.make", ask, {"about": "A calm man", "say": load("voice")["sample_sentence"], "names": ["Eitan"]})
        self.assertEqual((checks[0].ok, ask.asked[0]["about"], ask.asked[0]["like"]), (True, "A calm man", ""))
        self.assertIn(load("spoken")["names"]["Eitan"], ask.asked[0]["say"])

    def test_twenty_sentences_prove_it(self):
        ask = Drawn(Could_you_read_the_last_line=9)
        out, checks = self.work("voice.prove", ask, voice=b"v", addon=b"a")
        self.assertEqual((checks[0].ok, checks[0].value < 1, len(ask.asked), {q["addon"][-17:] for q in ask.asked}), (True, True, 20 + 2, {"addon.safetensors"}), "each once, a bad one twice more")
        told = json.loads((out / "test.json").read_bytes())
        self.assertEqual(([len(r["missing"]) for r in told["sentences"]].count(1), told["first_try"]), (1, checks[0].value))
        out, checks = self.work("voice.prove", Drawn(Could_you_read_the_last_line=1), voice=b"v")
        self.assertEqual((checks[0].value, json.loads((out / "test.json").read_bytes())["first_try"] < 1), (1, True), "the second time it is good, the first number stays")

    def test_a_voice_that_swallows_a_word_is_no_choice(self):
        _, checks = self.work("voice.make", Drawn(value_of=9), {"about": "A calm man", "say": load("voice")["sample_sentence"]})
        self.assertEqual((checks[0].ok, checks[0].say[-2:]), (False, " x"))

    def test_the_training_text_without_the_sentences_that_never_come_right(self):
        text, ask = load("voice")["training_text"], Drawn(**{load("voice")["training_text"][3]["say"][:25].replace(" ", "_"): 9})
        out, checks = self.work("voice.read", ask, voice=b"v")
        with zipfile.ZipFile(out / "reading.zip") as z:
            rows = [json.loads(line) for line in z.read("reading.jsonl").splitlines()]
            self.assertEqual(set(z.namelist()), {"reading.jsonl", *(r["audio"] for r in rows)})
        self.assertEqual((len(rows), [r["n"] for r in json.loads((out / "left_out.json").read_bytes())["left_out"]], checks[0].ok), (len(text) - 1, [4], True))
        self.assertEqual({q["about"] for q in ask.asked}, {sentences.style(row["tone"]) for row in text})

    def test_the_best_state_of_the_add_on_stays(self):
        packed = self.data / "reading.zip"
        with zipfile.ZipFile(packed, "w") as z:
            z.writestr("reading.jsonl", "")
        ask = Drawn()
        out, checks = self.work("voice.train", ask, voice=b"v", sound=packed.read_bytes())
        self.assertEqual(((out / "addon.safetensors").read_bytes(), json.loads((out / "training.json").read_bytes())["chosen"], checks[0].ok), (b"state 2", 2, True))
        self.assertEqual({p.name for p in out.iterdir()}, {"addon.safetensors", "training.json"})

    def test_a_lesson_is_complete_before_it_begins(self):
        write(self.data / "practice/lesson-audio/q1-question.mp3", b"a sound")
        ask = Drawn()
        with mock.patch.object(voice.video, "read_sound", return_value=tone(1)):
            out, checks = self.work("lesson.make", ask, voice=b"v", addon=b"a")
        self.assertTrue(checks[0].ok, checks[0].say)
        told = Lesson.model_validate_json((out / "lesson.json").read_bytes())
        for name in told.sounds():
            self.assertTrue((out / name).is_file(), name)
        for step in (s for s in told.steps if s.parts):  # the hand begins with the words, and is never two parts behind
            whole, rate = sound.open_wav((out / step.audio).read_bytes())
            for part, after in zip(step.parts, [*step.parts[1:], None]):
                begin = whole[round(part.at * rate):round((part.at + 0.1) * rate)]
                self.assertGreater(np.abs(begin).max(), 0.05, (step.id, part.say))
                self.assertGreaterEqual(after.at if after else step.seconds, part.at + part.write_seconds - 0.011)
        self.assertEqual([(b, a) for a, b, why in timeline.silences(timeline.plan(told)) if b - a > timeline.MOST_SILENCE and not why], [])
        own = speech.own_voice(self.data / "job/in/voice.wav", self.data / "job/in/addon.safetensors", None, ["Eitan"])
        always = [*talk.ALWAYS, told.when_not_sure.say, *(t for q in told.questions for t in q.answer)]
        self.assertEqual([t for t in always if own.kept.get(t, sentences.tone_of(t)) is None], [], "these come at once in the live lesson")
        self.assertEqual(len(ask.asked), len({(q["shown"], q["about"]) for q in ask.asked}), "nothing is made twice")


class TheTraining(unittest.TestCase):
    def test_the_order_of_the_signs(self):
        signs, places, begin = voice_train.order([7, 8], 0, 3)
        self.assertEqual((signs, places, begin), ([7, 8, 101, 0, 0, 0, 102], [3, 4, 5], 3))
        signs, places, begin = voice_train.order([7], 2, 2)
        self.assertEqual((signs, places, begin), ([103, 0, 0, 104, 7, 101, 0, 0, 102], [1, 2, 6, 7], 6))

    def test_the_pace_goes_up_and_then_to_nothing(self):
        pace = [voice_train.pace(n, 100) for n in range(100)]
        self.assertEqual((pace[0], max(pace), round(pace[-1], 3)), (0.1, 1.0, 0.0))
        self.assertGreater(voice_train.pace(0, 3), 0)


class ThePlan(unittest.TestCase):
    def test_the_voice_that_i_chose_goes_to_every_step(self):
        a = avatar()
        makes = [job for job in plan(a, "checking", "desktop") if job.kind == "voice.make"]
        self.assertEqual((len(makes), {job.settings["names"][0] for job in makes}), (4, {a.name}))
        finish_all(a, "checking")
        a.voice = "soft"
        mine = next(v.file for v in a.voices if v.id == "soft")
        for job in plan(a, "training", "desktop"):
            if job.kind in ("voice.read", "voice.train", "voice.prove", "lesson.make"):
                self.assertEqual(job.inputs["voice"], mine, job.kind)
        self.assertLessEqual({"voice.make", "voice.read", "voice.train", "voice.prove", "lesson.make"}, set(REAL))


class TheSpeech(Folder):
    """speak(text, tone): what is made already, then the own voice, then the stand-in, then only the text."""

    def setUp(self) -> None:
        super().setUp()
        write(self.data / "voice.wav", b"v")
        self.base = speech.Speech()
        self.speech = self.base.of(speech.own_voice(self.data / "voice.wav", None, None, ["Eitan"]))
        self.addCleanup(self.base.close)

    def test_the_own_voice_or_the_way_out(self):
        own, stand_in = Drawn(Never=9), Drawn()

        def ask(kind, q):
            return own(q) if kind == "own" else stand_in({"shown": q["shown"], "names": []})
        works = mock.patch.object(speech.Speech, "_works", return_value=True)
        with mock.patch.object(speech.Speech, "_ask", side_effect=ask), mock.patch.object(speech.Speech, "there", return_value=True):
            with works:
                first = self.speech.speak("Think of the scale.")
                self.assertEqual((len(own.asked), len(stand_in.asked)), (1, 0))
                self.assertEqual((self.speech.speak("Think of the scale."), len(own.asked)), (first, 1), "made once")
                self.assertTrue(self.speech.speak("This Never works.").sound)
                self.assertEqual((len(own.asked), len(stand_in.asked)), (4, 1), "three tries, then the stand-in")
                self.assertLessEqual(own.asked[-1]["within"], speech.PATIENCE)
            self.assertTrue(self.speech.speak("The card is not free.").sound)
            self.assertEqual((len(own.asked), len(stand_in.asked)), (4, 2))
            self.assertTrue(self.base.speak("Another avatar without a voice.").sound)
            self.assertEqual([self.speech.speak("Think of the scale.", own=o).stand_in for o in (True, False)], [False, True], "the stand-in, although the own voice has it")
        self.assertEqual(self.speech.speak("Nothing is installed here."), speech._without_voice("Nothing is installed here."))

    def test_the_stand_in_says_a_sentence_once_in_a_lesson(self):
        own, stand_in = Drawn(), Drawn()
        ask = lambda kind, q: own(q) if kind == "own" else stand_in({"shown": q["shown"], "names": []})
        with (mock.patch.object(speech.Speech, "_ask", side_effect=ask), mock.patch.object(speech.Speech, "there", return_value=True),
              mock.patch.object(speech.Speech, "_works", return_value=True) as works):
            works.return_value = False  # no room on the card
            first = self.speech.speak("Look at the scale.")
            self.assertIs(self.speech.speak("Look at the scale."), first)
            self.speech.speak("Look at the scale.", "question")
            self.assertEqual(len(stand_in.asked), 2, "once for each tone")
            works.return_value = True
            self.assertFalse(self.speech.speak("Look at the scale.").stand_in, "his own voice comes first again")
            self.assertIs(self.speech.speak("Look at the scale.", own=False), first, "after the stand-in has taken over, his own kept sentence does not slip in")
            self.assertEqual((len(own.asked), len(stand_in.asked)), (1, 2))
            for n in range(speech.MOST_KEPT + 5):
                self.speech.speak(f"Sentence {n}.", own=False)
            self.assertEqual(len(self.speech._stood_in), speech.MOST_KEPT)
            self.base.of(self.speech.own).speak("Look at the scale.", own=False)
            self.assertEqual(len(stand_in.asked), 2 + speech.MOST_KEPT + 5 + 1, "another lesson makes its own")

    def test_another_reading_is_made_anew_and_slower_is_longer(self):
        own = Drawn()
        with (mock.patch.object(speech.Speech, "_ask", side_effect=lambda kind, q: own(q)), mock.patch.object(speech.Speech, "there", return_value=True),
              mock.patch.object(speech.Speech, "_works", return_value=True)):
            first = self.speech.speak("Think of the scale.")
            self.speech.speak("Think of the scale.", take=1)
            self.speech.speak("Think of the scale.", take=1)
            self.assertEqual([q["seed"] for q in own.asked], [1, 11], "another seed, and that reading is kept too")
            slow = self.speech.speak("Think of the scale.", pace=1.18)
        self.assertAlmostEqual(slow.seconds / first.seconds, 1.18, 1)
        self.assertEqual([w for w, _, _ in slow.words], [w for w, _, _ in first.words])

    def test_the_card_is_left_alone(self):
        self.assertEqual(self.base.warm(), "There is no own voice.")
        for works, says in ((True, "A job works"), (False, "Another program")):  # drawn, so that the real card of this PC does not count
            with (mock.patch.object(speech.store, "there", return_value=True), mock.patch.object(speech, "card_is_taken", return_value=works),
                  mock.patch.object(speech, "taken", return_value="Another program takes the graphics card")):
                self.assertIn(says, self.speech.warm())
        self.base.rest()  # nothing runs, nothing happens
        self.assertIs(self.speech._programs, self.base._programs)
        self.assertEqual(TOOLS["voxcpm"].models, ("voice",))


if __name__ == "__main__":
    unittest.main()
