"""While a class of the school runs: one sentence now, a spoken question, and the live face on the clock of the school (trainer/live/school.py, trainer/service/lessons.py)."""
from __future__ import annotations

import asyncio
import io
import json
import os
import time
from unittest import mock

import numpy as np
from PIL import Image

from ..live import reactions, school, windows
from ..live.face import PER_SECOND, Picture
from ..live.sound import open_wav, wav
from ..live.speech import Speech
from .helper import Folder, drawn
from .test_lessons import Spoke


def spoken(seconds: float) -> bytes:
    """A sound in the form that the face takes, so that no test waits for a program that converts it."""
    return wav(0.3 * np.sin(np.arange(int(16000 * seconds)) / 9).astype(np.float32), 16000)


class Face:
    """A face that needs no picture of a person: it says for every picture which sentence it belongs to."""

    label = "Practice face"

    def __init__(self) -> None:
        self.now, self.stopped = "neutral", 0

    def start(self, pictures) -> None: ...  # noqa: ANN001
    def speak(self, sound: bytes, begin: float = 0.0):  # noqa: ANN201
        stopped = self.stopped
        for k in range(int(begin * PER_SECOND), len(sound) // 2 * PER_SECOND // 16000):
            if stopped != self.stopped:
                return
            yield Picture(k / PER_SECOND, b"jpeg", self.now)

    def expression(self, id: str) -> None:
        self.now = id

    def stop(self) -> None:
        self.stopped += 1


class TestSay(Spoke):
    def post(self, what: str, **more):
        return self.ask.http.post(f"/avatars/{self.id}/{what}", **more)

    def test_one_sentence_now(self) -> None:
        got = self.post("say", json={"text": "Good question, Maya."})
        self.assertEqual((got.status_code, got.headers["x-practice"], got.headers["content-type"]), (200, "1", "audio/wav"))
        sound, rate = open_wav(got.content)
        self.assertAlmostEqual(len(sound) / rate, float(got.headers["x-seconds"]), delta=0.01)
        slow = self.post("say", json={"text": "Good question, Maya.", "pace": 1.25})
        self.assertAlmostEqual(float(slow.headers["x-seconds"]) / float(got.headers["x-seconds"]), 1.25, delta=0.06)
        self.assertEqual(self.post("say", json={"text": "שאלה טובה."}).status_code, 204, "no voice here reads it: the class reads it")
        self.assertEqual(self.post("say", json={"text": ""}).status_code, 422)
        self.assertEqual(self.ask.http.post("/avatars/nobody/say", json={"text": "Hello."}).status_code, 404)

    def test_the_manner_of_the_moment_only_with_the_switch(self) -> None:
        tones: list[str] = []
        with mock.patch.object(Speech, "_stand_in", lambda _, text, tone_, take=0: tones.append(tone_) or self.say(text)):
            for switch in ("0", "1"):
                with mock.patch.dict(os.environ, {reactions.ON: switch}):
                    for manner in ("", "warm", "clear"):
                        self.assertEqual(self.post("say", json={"text": "It is the same on both sides.", "manner": manner}).status_code, 200)
            self.assertEqual(self.post("say", json={"text": "Hello.", "manner": "angry"}).status_code, 422)
        self.assertEqual(tones, ["calm", "calm", "calm", "calm", "calm+warm", "calm+clear"])

    def test_what_he_hears_is_not_kept(self) -> None:
        before = sorted(f.name for f in self.data.rglob("*") if f.is_file())
        with mock.patch.object(Speech, "there", lambda _: True), mock.patch.object(Speech, "hear_sure", lambda _, sound, hint="", language="en": ("what is x", 0.8)), \
                mock.patch.object(windows.Windows, "voice_for", lambda _, language: "David" if language == "en" else ""):
            self.assertEqual(self.ask.http.get(f"/avatars/{self.id}/class").json(), {"voice": "windows", "speaks": ["en"], "hears": ["en"]})
            self.assertEqual(self.post("hear?language=en", content=bytes(32000)).json(), {"text": "what is x", "sure": 0.8, "room": ""})
            self.assertEqual(self.post("hear?language=he", content=bytes(32000)).status_code, 409, "this ear knows no Hebrew: the student types")
            self.assertEqual(self.post("hear", content=b"").status_code, 422)
            self.assertEqual(self.post("hear", content=bytes(31 * 32000)).status_code, 422)
        self.assertEqual(sorted(f.name for f in self.data.rglob("*") if f.is_file()), before)


class TestFace(Folder):
    def setUp(self) -> None:
        super().setUp()
        (self.data / "a").mkdir()
        for name, seconds in (("a/one.wav", 1.2), ("a/two.wav", 2.2), ("a/answer.wav", 1.7)):
            (self.data / name).write_bytes(spoken(seconds))

    def play(self, *said: dict | bytes | float, maker=None) -> list[tuple[float, dict]]:
        """What the class says, with waits between; gives what it gets, with the second at which it came."""
        got: list[tuple[float, dict]] = []

        async def go() -> None:
            began, left = time.monotonic(), list(said)

            async def receive():
                while left and isinstance(left[0], float):
                    await asyncio.sleep(left.pop(0))
                return None if not left else m if isinstance(m := left.pop(0), bytes) else json.dumps(m)

            async def send(m: dict, jpeg: bytes) -> None:
                got.append((time.monotonic() - began, m))
            with mock.patch.object(school, "maker", lambda _: maker or Face):
                await school.run(receive, send, lambda: {"neutral": Image.new("RGB", (8, 8))}, self.data)
        asyncio.run(go())
        return got

    PLAN = {"type": "plan", "folder": "a/", "sounds": [{"id": "s1", "file": "one.wav", "at": 0, "seconds": 1.2, "expression": "smile"}, {"id": "s2", "file": "two.wav", "at": 1.6, "seconds": 2.2},
                                                       {"id": "s3", "file": "two.wav", "at": 40, "seconds": 2.2}]}
    HELLO = {"type": "hello", "face": "practice"}

    def test_a_phone_gets_every_second_picture_in_a_small_size(self) -> None:
        large = drawn((512, 512))

        class Real(Face):
            def speak(self, sound: bytes, begin: float = 0.0):  # noqa: ANN201
                for p in super().speak(sound, begin):
                    yield Picture(p.at, large, p.expression)
        got = self.play(self.HELLO | {"small": True}, self.PLAN, {"type": "clock", "t": 0, "playing": True}, 1.0, maker=Real)
        full, half = ([m["at"] for _, m in got if m.get("sound") == "s1" and bool(m.get("small")) is is_small] for is_small in (False, True))
        self.assertGreater(len(full), 20)
        even = [a for a in full if round(a * PER_SECOND) % 2 == 0]
        self.assertEqual(half, even[:len(half)])
        self.assertLessEqual(len(even) - len(half), 1, "the line ended in the middle of a picture")
        self.assertEqual(Image.open(io.BytesIO(school.small(large))).size, (school.SMALL, school.SMALL))

    def test_the_pictures_of_the_lesson_come_ahead_of_the_clock_of_the_school(self) -> None:
        got = self.play(self.HELLO, self.PLAN, {"type": "clock", "t": 0, "playing": False}, {"type": "clock", "t": 0, "playing": True}, 1.0)
        of = {id: [m["at"] for _, m in got if m.get("sound") == id] for id in ("s1", "s2", "s3")}
        self.assertEqual((of["s2"][0], of["s3"]), (0, []), "the two sentences of the next three seconds, and nothing that is far away")
        self.assertLess(of["s1"][0], 0.2, "a picture whose moment has passed before it was made is left out: on a slow PC that is the first one or two")
        self.assertEqual(of["s1"], sorted(of["s1"]))
        self.assertEqual(next(m for _, m in got if m.get("sound") == "s1")["expression"], "smile")
        self.assertLess(next(at for at, m in got if m.get("sound") == "s2"), 1.0)

    def test_an_answer_goes_first_and_the_lesson_goes_on_after_it(self) -> None:
        got = self.play(self.HELLO, self.PLAN, {"type": "clock", "t": 1.6, "playing": True, "wait": 1.5}, {"type": "answer", "id": "q1:0"}, spoken(1.7),
                        {"type": "answer", "id": "q1:1", "file": "a/answer.wav"}, {"type": "answer", "id": "q1:2", "file": "../secret.wav"}, 1.2)
        order = list(dict.fromkeys(m["sound"] for _, m in got))
        self.assertIn("q1:0", order)
        self.assertLess(order.index("q1:0"), order.index("q1:1"))
        self.assertIn("s2", order, "what comes after the answer is made while he answers")
        self.assertNotIn("q1:2", order, "no sound from outside of his folder")

    def test_the_look_of_a_checked_answer_only_with_the_switch_and_never_cheerful_in_a_serious_lesson(self) -> None:
        """The school says it after it has checked the answer (school/modules/classroom/answers.py). Until TRAINER_REACTIONS=1 the live face stays calm, as before."""
        for switch, mood, look in (("0", "cheerful", "neutral"), ("1", "cheerful", "big_smile"), ("1", "serious", "serious")):
            with self.subTest(switch=switch, mood=mood), mock.patch.dict(os.environ, {reactions.ON: switch}):
                got = self.play(self.HELLO, self.PLAN | {"mood": mood}, {"type": "clock", "t": 30, "playing": False}, {"type": "answer", "id": "right", "expression": "big_smile"}, spoken(1.7),
                                {"type": "answer", "id": "plain"}, spoken(1.7), 1.0)
                self.assertEqual({m["expression"] for _, m in got if m.get("sound") == "right"}, {look})
                self.assertEqual({m["expression"] for _, m in got if m.get("sound") == "plain"}, {"serious" if mood == "serious" else "neutral"}, "the next sentence is calm again")

    def test_stopped_means_nothing_more_comes(self) -> None:
        got = self.play(self.HELLO, self.PLAN, {"type": "clock", "t": 30, "playing": False}, {"type": "answer", "id": "long"}, spoken(9.0),
                        1.0, {"type": "hush"}, 0.8)
        last = max(at for at, m in got if m.get("sound") == "long")
        self.assertLess(last, 1.5)
        self.assertLess(max(m["at"] for _, m in got if m.get("sound") == "long"), 5.5, "an answer comes in the pace of speaking, not all at once")

    def test_the_face_server_goes_away_and_comes_back(self) -> None:
        tries: list[int] = []

        def maker():
            tries.append(1)
            if len(tries) == 2:
                raise OSError("nobody listens there")
            return Broken() if len(tries) == 1 else Face()

        class Broken(Face):
            def speak(self, sound: bytes, begin: float = 0.0):
                yield from list(super().speak(sound, begin))[:5]
                raise OSError("the line was cut")
        with mock.patch("trainer.live.faces.AGAIN", 0.2):
            got = self.play(self.HELLO, self.PLAN, {"type": "clock", "t": 0, "playing": True}, 1.5, maker=maker)
        self.assertEqual([m["say"] for _, m in got if m.get("type") == "away"], ["the line was cut", "nobody listens there"])
        last = max(i for i, (_, m) in enumerate(got) if m.get("type") == "away")
        self.assertTrue(got[last + 1:], "the lesson goes on with the face after the line is back")
        self.assertGreater(got[last + 1][1]["at"] + (1.6 if got[last + 1][1]["sound"] == "s2" else 0), 0.1, "and not from the beginning")

    def test_words_that_nobody_knows_are_left_out(self) -> None:
        self.assertEqual(self.play({"type": "what"}, b"sound without a word", {"type": "hello", "face": "http://evil/"}, {"type": "hello", "face": ""}, self.PLAN, 0.1), [])
