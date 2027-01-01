"""The lessons of a school in the voice of an avatar (trainer/service/lessons.py). The voice is a tone here: no program for a voice runs in a test."""
from __future__ import annotations

import io
import threading
import time
import wave
from unittest import mock

import numpy as np

from ..contract import Lesson
from ..files import gone
from ..live import windows
from ..live.sound import wav
from ..live.speech import Speech, Spoken
from ..live.spoken import spoken, tongue
from ..service import lessons
from .helper import WithService, small_eitan

STEPS = [{"id": "s1", "event": "lesson.start", "say": "Hello, class.", "audio": "", "seconds": 2},
         {"id": "s2", "event": "board.write", "say": "", "audio": "", "seconds": 4, "line": 1, "height": 1, "color": "white",
          "parts": [{"say": "three x", "write": "3x", "at": 0, "speech_seconds": 1, "write_seconds": 1.1}, {"say": "plus five", "write": " + 5", "at": 1, "speech_seconds": 1, "write_seconds": 1.2}]},
         {"id": "s3", "event": "ask.class", "say": "What is x?", "audio": "", "seconds": 2, "wait": 3}]
QUESTION = {"id": "q1", "student": "", "at": {"step": "s2"}, "about": "the lesson", "question": "What does three x mean?", "answer": ["Three times x."], "then": "Is it clear now?", "question_audio": "",
            "answer_audio": [], "seconds": 3}


def lesson(language: str = "en", **more) -> dict:
    return {"id": "small", "title": "Small", "teacher": "Eitan", "language": language, "direction": "ltr" if language == "en" else "rtl", "mood": "cheerful", "sound_minutes": 0,
            "when_not_sure": {"say": "I am not sure.", "audio": ""}, "steps": STEPS, "questions": [QUESTION]} | more


def tone(text: str) -> Spoken:
    """Half a second of sound for each word, with a breath between two parts of a line."""
    rate, parts = 8000, text.split(", ")
    sound = np.concatenate([np.concatenate([0.3 * np.sin(np.arange(4000 * len(p.split())) / 5), np.zeros(1600)]) for p in parts]).astype(np.float32)
    return Spoken(wav(sound, rate), round(len(sound) / rate, 3), tuple((w, n / 2, 0.5) for n, w in enumerate(text.split())), stand_in=True)


class Spoke(WithService):
    """`self.english`: this device has a voice for English only, as most PCs."""

    def setUp(self) -> None:
        super().setUp()
        self.made: list[str] = []
        self.id = self.ask.new("Noor")
        for change in (mock.patch.object(Speech, "_stand_in", lambda _, text, tone_, take=0: self.say(text)), mock.patch.object(Speech, "kind", lambda s: "own" if s.own else "windows")):
            change.start()
            self.addCleanup(change.stop)
        self.school = lessons.add(self.ask.running.server.config.app, self.ask.running.service)
        self.addCleanup(self.school.close)

    def say(self, text: str) -> Spoken | None:
        self.made.append(text)
        return tone(text) if tongue(text) == "en" else None

    def order(self, key: str = "one", status: int = 202, id: str = "", at: str = "l1", **more) -> dict:
        body = {"lesson": lesson(), "key": key} | more
        answer = self.ask.http.post(f"/avatars/{id or self.id}/lessons/{at}", json=body)
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def done(self, at: str = "l1", state: str = "done") -> dict:
        end = time.monotonic() + 20
        while (now := self.ask.http.get(f"/avatars/{self.id}/lessons/{at}").json())["state"] != state:
            assert time.monotonic() < end and now["state"] != "failed", now
            time.sleep(0.02)
        return now

    def get(self, path: str):
        return self.ask.http.get(f"/avatars/{self.id}/files/{path}")

    def length(self, path: str) -> float:
        with wave.open(io.BytesIO(self.get(path).content)) as w:
            return w.getnframes() / w.getframerate()


class TestLessons(Spoke):
    def test_every_sentence_has_its_sound_and_every_stroke_its_time(self) -> None:
        self.order(also=["Well done!", "Hello, class."])
        state = self.done()
        self.assertEqual((state["done"], state["of"], state["silent"], state["voice"], state["practice"]), (7, 7, 0, "windows", True))
        made = Lesson.model_validate_json(self.get(state["folder"] + "lesson.json").content)
        self.assertEqual(len(made.sounds()), 6, "three steps, an answer, what comes after it, and the sentence when he is not sure")
        for step in made.steps:
            self.assertAlmostEqual(self.length(state["folder"] + step.audio), step.seconds, delta=0.15)
        first, second = made.steps[1].parts
        self.assertEqual(first.at, 0)
        self.assertGreaterEqual(second.at, first.write_seconds, "the second part waits until the hand has written the first")
        self.assertEqual(made.steps[2].wait, 3)
        self.assertEqual(made.practice_voice, "windows")
        self.assertEqual(self.made.count("Hello, class."), 1, "a sentence that comes twice is made once")
        said = [self.get(f"{state['folder']}{f}").content for f in made.questions[0].answer_audio]
        self.assertTrue(said and said[0][:4] == b"RIFF")
        folder = self.data / "avatars" / self.id / state["folder"]
        self.assertEqual(len(list((folder / "spoken").glob("*.wav"))), 7)
        self.assertEqual(self.ask.http.get(f"/avatars/{self.id}/lessons").json()[0]["lesson"], "l1")
        self.nothing_unfinished()

    def test_the_same_order_again_changes_nothing_and_a_change_makes_a_new_try(self) -> None:
        self.order()
        first = self.done()
        self.made.clear()
        self.assertEqual(self.order()["state"], "done")
        self.assertEqual(self.made, [])
        for key in ("two", "three"):
            self.order(key)
            last = self.done()
        self.assertEqual([first["folder"], last["folder"]], ["school/l1/try-01/", "school/l1/try-03/"])
        self.assertEqual(sorted(f.name for f in (self.data / "avatars" / self.id / "school/l1").iterdir()), ["try-02", "try-03"], "a class that runs still has the one before")
        self.assertEqual(self.order("two")["folder"], "school/l1/try-02/", "the words as they were before: that try is still there")

    def test_slower_by_the_speed_of_the_avatar(self) -> None:
        self.order()
        self.order(at="l2", pace=1.2)
        usual, slow = self.done(), self.done("l2")
        seconds = lambda s: Lesson.model_validate_json(self.get(s["folder"] + "lesson.json").content).steps[0].seconds  # noqa: E731
        self.assertAlmostEqual(seconds(slow) / seconds(usual), 1.2, delta=0.06)

    def test_hebrew_and_arabic_go_the_same_way(self) -> None:
        for language, say, part in (("he", "שלום כיתה.", "שלוש איקס"), ("ar", "مرحبا يا صف.", "ثلاثة إكس")):
            steps = [STEPS[0] | {"say": say}, STEPS[1] | {"parts": [STEPS[1]["parts"][0] | {"say": part}, STEPS[1]["parts"][1] | {"say": part}]}]
            self.order(at=language, lesson=lesson(language, steps=steps, questions=[], when_not_sure={"say": say, "audio": ""}))
            state = self.done(language)
            made = Lesson.model_validate_json(self.get(state["folder"] + "lesson.json").content)
            self.assertEqual((state["voice"], state["silent"], state["of"], made.sounds()), ("none", 2, 2, []), "no voice here reads it: the class reads the words")
            self.assertGreater(made.steps[0].seconds, 0.7)
            self.assertGreaterEqual(made.steps[1].parts[1].at, made.steps[1].parts[0].write_seconds)
            self.assertGreaterEqual(made.steps[1].seconds, made.steps[1].parts[1].at + made.steps[1].parts[1].write_seconds)

    def test_a_job_that_broke_off_goes_on_where_it_stopped(self) -> None:
        self.order()
        state = self.done()
        folder = self.data / "avatars" / self.id / state["folder"]
        (folder / "lesson.json").unlink()
        (folder / "state.json").write_text(lessons.State(**state | {"state": "speaking"}).model_dump_json(), "utf-8")
        for sound in sorted((folder / "spoken").glob("*.wav"))[:2]:
            sound.unlink()
        self.school.states.clear()
        broke = self.ask.http.get(f"/avatars/{self.id}/lessons/l1").json()
        self.assertEqual((broke["state"], broke["why"]), ("failed", "broke off"))
        self.made.clear()
        self.assertEqual(self.order()["folder"], state["folder"])
        self.done()
        self.assertEqual(len(self.made), 2, "what was there is not made again")

    def test_never_half_by_one_voice_and_half_by_another(self) -> None:
        kept = {"Hello, class."}
        own = mock.Mock(like="x", addon="", names=())
        own.kept.get = lambda text, tone_, take=0: text in kept or None
        with mock.patch.object(type(self.ask.running.service), "_voice", lambda *_: own), mock.patch.object(Speech, "warm", lambda _: "The model of the voice is not on this device."):
            self.order()
            state = self.done()
        self.assertEqual((state["voice"], len(self.made)), ("windows", 6), "his own voice has only one of the six sentences: the stand-in speaks them all")
        with mock.patch.object(type(self.ask.running.service), "_voice", lambda *_: own), mock.patch.object(Speech, "warm", lambda _: ""), \
                mock.patch.object(Speech, "_own", lambda _, text, tone_, take=0: Spoken(tone(text).sound, 1, ())):
            self.order("own")
            state = self.done()
        self.assertEqual((state["voice"], state["practice"]), ("own", False))

    def test_a_deleted_avatar_does_not_come_back(self) -> None:
        begun, go = threading.Event(), threading.Event()

        def slow(text: str) -> Spoken:
            begun.set()
            go.wait(10)
            return tone(text)
        self.say = slow
        self.order()
        self.assertTrue(begun.wait(10))
        self.ask("delete", self.id, json={"name": "Noor"})
        go.set()
        end = time.monotonic() + 10
        while self.school.orders and time.monotonic() < end:
            time.sleep(0.02)
        self.assertFalse((self.data / "avatars" / self.id).exists())

    def test_what_is_refused(self) -> None:
        self.order(status=404, id="nobody")
        self.order(status=404, at="..x")
        self.order("a key with spaces", status=422)
        self.order(status=422, lesson={"id": "x"})
        self.assertEqual(self.ask.http.get(f"/avatars/{self.id}/lessons/l9").status_code, 404)


class TestTongues(Spoke):
    def test_a_sum_in_hebrew_and_arabic_is_not_read_in_english(self) -> None:
        self.assertEqual([tongue(t) for t in ("Hello", "שלום", "مرحبا", "3x")], ["en", "he", "ar", "en"])
        self.assertEqual(spoken("נבדוק: 3x + 5 = 20."), "נבדוק: שלוש איקס ועוד חמש שווה עשרים.", "numbers too, in the right gender: an English voice would read figures in English")
        self.assertEqual(spoken("لدينا 7 - 2 = 5"), "لدينا سبعة ناقص اثنين يساوي خمسة")
        self.assertEqual(spoken("3x + 5"), "three x plus five")

    def test_windows_uses_a_voice_that_can_read_the_language(self) -> None:
        w, asked = windows.Windows(), []

        def program(kind: str, question: dict) -> dict:
            asked.append(question)
            return {"voices": [{"name": "Microsoft David Desktop", "culture": "en-US"}, {"name": "Microsoft Hoda Desktop", "culture": "ar-EG"}]} if "voices" in question else {
                "wav": __import__("base64").b64encode(tone("x").sound).decode(), "seconds": 0.5}
        with mock.patch.object(w, "_ask", program):
            w.speak("مرحبا")
            self.assertEqual(asked[-1]["voice"], "Microsoft Hoda Desktop")
            w.speak("Hello")
            self.assertEqual(asked[-1]["voice"], "Microsoft David Desktop")
            with self.assertRaises(OSError):
                w.speak("שלום")
