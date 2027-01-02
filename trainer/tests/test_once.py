"""The same order twice at the same time is one job (trainer/live/speech.py, `Once`; trainer/service/lessons.py, the key of an order). Under full load the school does not get its
answer in time and orders again: the second order waits for the first and gets the same. No GPU, no internet."""
from __future__ import annotations

import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from ..live import speech as live_speech
from ..live.speech import Speech, Spoken
from .test_lessons import Spoke, lesson


class TestOnce(Spoke):
    def say(self, text: str) -> Spoken | None:
        made = super().say(text)
        time.sleep(0.4)  # the voice works on it: time enough for a second order
        return made

    def both(self, *orders: dict) -> list:
        with ThreadPoolExecutor(len(orders)) as pool:
            return list(pool.map(lambda o: self.ask.http.post(f"/avatars/{self.id}/{o.pop('at', 'say')}", json=o), orders))

    def test_one_sentence_ordered_twice_at_once_is_made_once(self) -> None:
        one, two = self.both({"text": "Good question."}, {"text": "Good question."})
        self.assertEqual((one.status_code, two.status_code), (200, 200))
        self.assertEqual(one.content, two.content)
        self.assertEqual(self.made, ["Good question."])

    def test_other_words_and_another_tone_are_other_orders(self) -> None:
        self.both({"text": "Good question."}, {"text": "Look here."}, {"text": "Good question.", "tone": "praise"})
        self.assertEqual(sorted(self.made), ["Good question.", "Good question.", "Look here."])

    def test_another_pace_is_the_same_reading_and_not_the_same_sound(self) -> None:
        quick, slow = self.both({"text": "Good question."}, {"text": "Good question.", "pace": 1.25})
        self.assertEqual(self.made, ["Good question."])
        self.assertGreater(float(slow.headers["x-seconds"]), float(quick.headers["x-seconds"]))

    def test_one_lesson_ordered_twice_at_once_is_one_job(self) -> None:
        answers = self.both(*({"at": "lessons/l1", "lesson": lesson(), "key": "one"} for _ in range(4)))
        self.assertEqual({a.status_code for a in answers}, {202})
        self.assertEqual(len({a.json()["folder"] for a in answers}), 1)
        self.done()
        self.assertEqual(len(self.made), len(set(self.made)), "no sentence twice")


class TestTheJob(unittest.TestCase):
    def test_a_job_that_fails_fails_for_both_and_can_be_ordered_again(self) -> None:
        once, began, tries = live_speech.Once(), threading.Barrier(2), []

        def breaks() -> None:
            tries.append(1)
            time.sleep(0.2)
            raise OSError("ended")

        def order(_: int) -> str:
            began.wait()
            try:
                return once("key", breaks) or ""
            except OSError as e:
                return str(e)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(order, range(2))), ["ended", "ended"])
        self.assertEqual(len(tries), 1)
        self.assertEqual(once("key", lambda: "there"), "there")

    def test_two_avatars_never_get_the_voice_of_the_other(self) -> None:
        speech, made = Speech(), []

        def own(self, text: str, tone: str, take: int = 0) -> Spoken:
            made.append(self.own.like)
            time.sleep(0.2)
            return Spoken(self.own.like.encode(), 1.0, ())
        one, two = (speech.of(mock.Mock(like=name, addon="", kept=mock.Mock(folder=name))) for name in ("noor", "eitan"))
        with mock.patch.object(Speech, "_own", own), ThreadPoolExecutor(4) as pool:
            sounds = list(pool.map(lambda s: s.speak("Hello.").sound, (one, two, one, two)))
        self.assertEqual(sounds, [b"noor", b"eitan", b"noor", b"eitan"])
        self.assertEqual(sorted(made), ["eitan", "noor"])
