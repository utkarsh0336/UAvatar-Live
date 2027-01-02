"""The check of a reading (live/reading.py), with made sounds of the same shapes as the ones that three judges heard. No sound of a person is in here."""
from __future__ import annotations

import base64
import random
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np

from ..live import reading, sentences, sound, speech, turns

RATE = 24000


def voice(words: str, low: float = 95, high: float = 175, word: float = 0.28, gap: float = 0.0, after: int = 0, whisper: bool = False) -> tuple[bytes, tuple]:
    """Tones with overtones, from `low` up to `high` and down again; `gap` seconds of nothing after the word number `after`."""
    said, out, at, times = words.split(), [np.zeros(720)], 0.03, []
    many, rng, phase = len(said), np.random.default_rng(1), 0.0
    for i, w in enumerate(said):
        n = int(word * RATE)
        place = (i + np.arange(n) / n) / many
        hertz = low * (high / low) ** np.sin(np.pi * place)
        phases = phase + 2 * np.pi * np.cumsum(hertz) / RATE
        phase = phases[-1]
        x = sum(np.sin(k * phases) / k for k in range(1, 8)) * (0.6 + 0.4 * np.sin(np.pi * np.arange(n) / n))
        if whisper:
            x = 0.6 * np.diff(rng.normal(size=n + 1))
        out.append(0.1 * x)
        times.append((w, round(at, 3), word))
        at += word
        if gap and i + 1 == after:
            out.append(np.zeros(int(gap * RATE)))
            at += gap
    x = np.concatenate([*out, np.zeros(2400)]).astype(np.float32)
    return sound.wav(x, RATE), tuple(times)


class TheReading(unittest.TestCase):
    def why(self, text: str, middle: float = 120, **how) -> list[str]:
        data, times = voice(text, **how)
        return reading.breaks_out(reading.measured(data, times), text, middle)

    def test_the_height_is_found(self):
        x, rate = sound.open_wav(voice("one two three four", 118, 122)[0])
        h = reading.heights(x, rate)
        self.assertAlmostEqual(float(np.median(h[h > 0])), 121, delta=4)

    def test_what_the_judges_heard(self):
        self.assertEqual(self.why("Put your number in place of x."), [])
        self.assertEqual(self.why("Put your number in place of x.", whisper=True), ["whispered"])
        self.assertEqual(self.why("What shall we look at?", low=230, high=340), ["head voice"])
        self.assertEqual(self.why("You are welcome.", gap=0.25, after=2), ["a hole"])
        self.assertEqual(self.why("Goodbye, Noa. Well done today.", low=110, high=125), ["flat"])

    def test_what_belongs_to_a_sentence_is_no_fault(self):
        self.assertEqual(self.why("Goodbye, Noa. Well done today.", gap=0.4, after=2), [], "a full stop")
        self.assertEqual(self.why("Three x means three times x.", gap=0.22, after=3), [], "he stops before the explanation")
        self.assertEqual(self.why("We take five from both sides.", low=110, high=125), [], "an explanation may be even")
        self.assertEqual(self.why("What shall we look at?", middle=0, low=230, high=340), [], "his usual height is not known yet")


class OnlyWhatIsHis(unittest.TestCase):
    """live/speech.py: a reading that breaks out is made again before anybody hears it, and what lies on the disk is measured once."""

    def setUp(self):
        self.asked: list[int] = []
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        like = Path(folder.name) / "like.wav"
        like.write_bytes(voice("this is he")[0])
        patch = mock.patch.object(sentences, "folder_of", lambda print_: Path(folder.name) / "spoken" / print_)
        patch.start()
        self.addCleanup(patch.stop)
        self.speech = speech.Speech().of(speech.own_voice(like, None, None, ("Eitan",)))
        self.speech._works = lambda kind: True
        self.speech._ask = self.ask
        self.bad = 1  # so many readings break out before a good one comes

    def ask(self, kind: str, q: dict) -> dict:
        if kind == "hear":  # where the ear is installed, a talk warms it up too
            return {"text": "", "sure": 0.0}
        self.asked.append(q["seed"])
        data, times = voice(q["shown"], whisper=len(self.asked) <= self.bad)
        return {"wav": base64.b64encode(data).decode(), "seconds": 2.0, "words": times, "understood": 1.0, "missing": [], "heard": q["shown"]}

    def test_a_whispered_reading_is_never_heard(self):
        said = self.speech.speak("Put your number in place of x.")
        self.assertEqual(len(self.asked), 2)
        self.assertNotEqual(self.asked[0], self.asked[1], "another reading, not the same again")
        self.assertEqual(reading.breaks_out(reading.measured(said.sound, said.words), "Put your number in place of x.", 0), [])
        self.speech.speak("Put your number in place of x.")
        self.assertEqual(len(self.asked), 2, "made once, measured once")

    def test_it_ends_after_three(self):
        self.bad = 99
        self.assertTrue(self.speech.speak("Put your number in place of x.").sound, "better this one than silence")
        self.assertEqual(len(self.asked), speech.READINGS)
        self.speech.speak("Put your number in place of x.")
        self.assertEqual(len(self.asked), speech.READINGS, "it is not tried again every time")

    def test_what_lay_on_the_disk_before_is_measured_once(self):
        kept = self.speech.own.kept
        data, times = voice("Put your number in place of x.", whisper=True)
        kept.put("Put your number in place of x.", "calm", sentences.Made(data, 2.0, times))
        self.bad = 0
        self.speech.speak("Put your number in place of x.")
        self.assertEqual(len(self.asked), 1, "the old one was whispered")
        self.assertEqual(kept.get("Put your number in place of x.", "calm").out, ())

    def test_several_readings_of_the_greeting(self):
        self.bad = 0
        said = self.speech.warm_talk(["What is your name?", "Hm."], often=["What is your name?"])
        self.assertEqual(said["ready"], 2)
        self.assertEqual((self.speech.readings("What is your name?", "question"), self.speech.readings("Hm.")), (3, 1))


class Slowly(unittest.TestCase):
    def test_pauses_lie_between_the_words(self):
        data, times = voice("Three x means three times x.", word=0.25)
        x, rate = sound.open_wav(data)
        self.assertEqual(turns.places("Three x means three times x."), [3])
        out, put = sound.spaced(x, rate, [(times[3][1], 0.2)])
        self.assertAlmostEqual(len(out) / rate, len(x) / rate + 0.2, 2)
        self.assertAlmostEqual(put[0][0], times[3][1], delta=0.09)
        a, b = int(put[0][0] * rate), int((put[0][0] + 0.2) * rate)
        self.assertEqual(float(np.abs(out[a + 1:b]).max()), 0.0)
        for text in ("Yes.", "It fits!", "Look here.", "If we take five from only one side, the scale tips over."):
            at = turns.places(text)
            self.assertTrue(all(b - a >= 2 for a, b in zip([0, *at], [*at, len(text.split())])) or not at, (text, at))

    def test_the_scale_again_only_when_there_was_one(self):
        self.assertEqual(turns.first_time("Think of the scale again.", {"hello"}), "Think of a scale.")
        self.assertEqual(turns.first_time("Think of the scale again.", {"scale"}), "Think of the scale again.")
        self.assertEqual(turns.first_time("Look at the board again.", set()), "Look at the board again.")

    def test_never_the_same_sign_of_the_head_twice(self):
        signs = turns.Signs(random.Random(3))
        seen = [s[0] for i in range(300) if not (s := signs.next(answer_of_student=i % 3 == 0, silent=i % 2 == 0))[1]]
        self.assertFalse([a for a, b in zip(seen, seen[1:]) if a == b])
