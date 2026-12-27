"""His talk as on a video call (trainer/live/call.py, turns.py): when a turn begins and ends, the small signs, interruptions, the way back, and the knowledge
door with the avatar. No GPU, no sound card, no internet: the student is a hum, and the ear knows what was said."""
from __future__ import annotations

import asyncio
import functools
import json
import os
import random
import unittest
from unittest import mock

import numpy as np

from ..contract import Lesson
from ..contract.models import Sound
from ..lists import load
from ..live import knowledge, knowledge_server, session, sound, speech, students, talk, turns, windows
from ..live.call import SLOWER, Call, CallNews, Hands
from ..live.speech import Spoken
from ..live.turns import FRAME, RATE

SILENCE = np.zeros(FRAME, "<i2").tobytes()


def hum(seconds: float, loud: float = 0.3) -> list[bytes]:
    t = np.arange(int(seconds * RATE)) / RATE
    s = (loud * np.sin(2 * np.pi * 180 * t) * np.abs(np.sin(2 * np.pi * 2.5 * t + 0.3)) * 32767).astype("<i2").tobytes()  # syllables
    return [s[i:i + FRAME * 2] for i in range(0, len(s) - FRAME * 2 + 1, FRAME * 2)]


def quiet(seconds: float) -> list[bytes]:
    noise = np.random.default_rng(1).normal(0, 0.002, int(seconds * RATE))
    s = (noise * 32767).astype("<i2").tobytes()
    return [s[i:i + FRAME * 2] for i in range(0, len(s) - FRAME * 2 + 1, FRAME * 2)]


class Rules(unittest.TestCase):
    def test_a_pause_for_thinking_is_no_end(self):
        for text in ("Why do we", "um", "I want to know about the", "and", "What is the", "So because", "Can you",
                     "why do we've", "How do I", "What if", "we have", "Why do we have"):  # an open start waits, however sure the ear is
            self.assertEqual(turns.needed(text), turns.LONG, text)
        self.assertEqual(windows.homophones("thank U5"), "thank you bye")
        for text in ("What does three x mean?", "Why do we have to do it on both sides?", "Bye.", "Okay."):
            self.assertEqual(turns.needed(text), turns.QUICK, text)
        self.assertGreater(turns.needed("Thank you."), turns.NORMAL, "a goodbye may follow")
        self.assertGreater(turns.needed("What is x?", habit=0.5), turns.needed("What is x?"), "a student who thinks aloud gets more time")

    def test_kinds(self):
        for text, kind in (("Hello!", "hello"), ("hi there", "hello"), ("My name is Dana.", "name"), ("I'm Omar", "name"), ("okay", "yes"), ("mhm", "yes"),
                           ("Stop, I got it.", "stop"), ("Can you say that again?", "again"), ("Slower please", "slower"), ("Thanks!", "thanks"),
                           ("Bye.", "bye"), ("I have to go now", "bye"), ("What does three x mean?", "question"), ("I'm confused about the five", "question"),
                           ("No.", "no"), ("", "nothing")):
            self.assertEqual(turns.kind(text), kind, text)
        self.assertEqual(turns.name_in("hello, my name is dana"), "Dana")
        self.assertEqual(turns.name_in("I am confused"), "")

    def test_a_sign_never_twice_in_a_row(self):
        signs = turns.Signs(random.Random(3))
        given = [signs.next()[0] for _ in range(300)]
        self.assertFalse([a for a, b in zip(given, given[1:]) if a == b])
        self.assertGreaterEqual(len(set(given)), 5)
        self.assertFalse({"nod", "okay"} & {signs.next(answer_of_student=True)[0] for _ in range(100)}, "no nod before an answer of a student is checked")

    def test_short_sentences_with_breath(self):
        made = turns.lines(["If we take five from only one side, the scale tips over, and nobody wants that in a lesson about balance.", "So x is five."], random.Random(1))
        self.assertGreater(len(made), 2, "a long sentence is cut")
        self.assertEqual(made[0].pause, 0)
        self.assertTrue(all(0.04 <= m.pause <= 0.14 for m in made[1:-1]), [m.pause for m in made])
        self.assertGreaterEqual(made[-1].pause, 0.5, "a pause before a result")

    def test_the_listener(self):
        ear = turns.Listener()
        said = [ear.piece(p) for p in quiet(1.0)]
        self.assertFalse(any(said), "the room is no student")
        self.assertFalse(any(ear.piece(p) for p in hum(0.06)), "a click is no student")
        said = [ear.piece(p) for p in quiet(0.3) + hum(0.6)]
        self.assertEqual(said.count("begins"), 1)
        self.assertLessEqual(said.index("begins") - len(quiet(0.3)), turns.BEGIN, "within 0.1 s of voice")
        said = [ear.piece(p) for p in quiet(0.5) + hum(0.3)]
        self.assertEqual([s for s in said if s], ["pause", "goes_on"])
        self.assertGreater(len(ear.end()), RATE * 2 * 1.0)

    def test_a_noisy_room_is_no_student(self):
        def noise(seconds, loud):
            n = (np.random.default_rng(2).normal(0, loud, int(seconds * RATE)) * 32767).astype("<i2").tobytes()
            return [n[i:i + FRAME * 2] for i in range(0, len(n) - FRAME * 2 + 1, FRAME * 2)]
        ear = turns.Listener()
        self.assertNotIn("begins", [ear.piece(p) for p in noise(4, 0.02)], "a loud room from the start")
        said = [ear.piece(p) for p in hum(0.8, 0.15)]
        self.assertIn("begins", said, "a voice above it")
        ear = turns.Listener()
        said = [ear.piece(p) for p in quiet(0.6) + noise(5, 0.03)]
        self.assertIn("pause", said, "a fan that is switched on: after two seconds without syllables the turn ends")


class Mind:
    """The knowledge: prepared answers, and what it was asked."""

    def __init__(self, seconds: float = 0.05) -> None:
        self.asked, self.seconds = [], seconds

    def __call__(self, question: str, said: list[str]) -> knowledge.Reply:
        import time
        time.sleep(self.seconds)
        self.asked.append((question, said))
        if "three x" in question:
            return knowledge.Reply(kind="about the lesson", sure=True, sentences=["Three x means three times x.", "It is x, plus x, plus x."])
        if "football" in question:
            return knowledge.Reply(kind="another subject", sure=False)
        if "both sides" in question:
            return knowledge.Reply(kind="about the lesson", sure=True, sentences=["Think of the scale again.", "If we take five from only one side, the scale tips over.",
                                                                                 "If we take five from both sides, it stays level."])
        return knowledge.Reply(kind="about the lesson", sure=False)


class Talking(unittest.TestCase):
    """A call in fast time: his sentences last 0.08 s a word, and the ear knows what the student said."""

    def setUp(self):
        self.said_by_student: list[tuple[int, str]] = []  # from which piece on, which words
        self.sent: list = []

    def run_call(self, script, lessons=True, think=None, greet=False, seconds=0.08):
        async def go():
            pieces = [0]

            def hear(sound: bytes):
                began = max((i for i, _ in self.said_by_student if i <= pieces[0]), default=None)
                words = " ".join(t for i, t in self.said_by_student if began is not None and i >= began - 60 and i <= pieces[0])
                return (words, 1.0) if words else ("", 0.0)

            def speak(text: str, tone: str, take: int = 0, pace: float = 1.0) -> Spoken:
                n = len(text.split())
                return Spoken(b"", round(seconds * n + 0.05, 3), tuple((w, i * seconds, seconds) for i, w in enumerate(text.split())))

            async def send(m, sound: bytes):
                self.sent.append(m)

            mind = think or Mind()
            call = Call(Hands(hear=hear, think=mind, speak=speak, lessons=lambda: lessons, practice="test"), send, seed=2)
            await call.open(greet=greet)
            for what in script:
                if isinstance(what, tuple) and what[0] == "until_quiet":
                    for _ in range(1000):
                        if call.state == "quiet" and not call.listener.speaking:
                            break
                        await self.feed(call, quiet(0.02), pieces)
                    continue
                if isinstance(what, tuple) and what[0] == "until_said":  # quiet until he has said one of these lines; at most so many seconds, then go on
                    for _ in range(int(what[2] / 0.02)):
                        if any(w == "says" and d["text"] in what[1] for _, w, d in call.record.events):
                            break
                        await self.feed(call, quiet(0.02), pieces)
                    continue
                if isinstance(what, tuple) and what[0] == "into":  # wait until he speaks, then the next words come into it
                    for _ in range(400):
                        if call._speaks() and call.spoke:
                            break
                        await self.feed(call, quiet(0.02), pieces)
                    await self.feed(call, quiet(what[1]), pieces)
                    continue
                if isinstance(what, str):
                    self.said_by_student.append((pieces[0], what))
                    await self.feed(call, hum(0.25 * len(what.split())), pieces)
                else:
                    await self.feed(call, quiet(what), pieces)
            await call.close()
            return call
        return asyncio.run(go())

    async def feed(self, call, pieces_of_sound, pieces):
        for p in pieces_of_sound:
            call.piece(p)
            pieces[0] += 1
            await asyncio.sleep(0.02)

    def says(self, call) -> list[str]:
        return [d["text"] for _, what, d in call.record.events if what == "says"]

    def test_a_question_gets_a_sign_and_the_answer_soon(self):
        call = self.run_call([0.3, "What does three x mean?", ("until_quiet",)])
        said = self.says(call)
        self.assertIn("Three x means three times x.", said)
        self.assertEqual(len(call.first["answer"]), 1)
        self.assertLess(call.first["answer"][0], turns.QUICK + 1.0, "the first word of the answer, after the end of the turn")
        self.assertTrue(any(w == "sign" for _, w, _ in call.record.events), "a small sign that he heard")
        self.assertTrue(any(isinstance(m, Sound) and m.question and m.text for m in self.sent))

    def test_he_waits_through_a_pause_for_thinking(self):
        call = self.run_call([0.3, "Why do we", 1.4, "have to do it on both sides?", ("until_quiet",)])
        events = [w for _, w, _ in call.record.events]
        self.assertEqual(events.count("student ends"), 1, call.record.events)
        self.assertEqual(events.count("student goes on"), 1)
        first_says = next(t for t, w, d in call.record.events if w == "says")
        ends = next(t for t, w, _ in call.record.events if w == "student ends")
        self.assertGreaterEqual(first_says, ends, "he never speaks into the sentence")
        self.assertIn("Think of the scale again.", self.says(call))

    def test_interrupted_he_is_silent_and_takes_up_his_thought(self):
        call = self.run_call([0.3, "Why do we have to do it on both sides?", ("into", 0.5), "Okay.", ("until_quiet",)], seconds=1.0)  # 0.5 s into a line of 1 s: never in a pause between lines
        events = [(t, w, d) for t, w, d in call.record.events]
        hush = [e for e in events if e[1] == "hush"]
        self.assertEqual(len(hush), 1, events)
        begins = [t for t, w, _ in events if w == "student begins"][1]
        self.assertLess(hush[0][0] - begins, 0.1, "silent at once")
        self.assertTrue(hush[0][2]["cut"])
        said = self.says(call)
        cut = hush[0][2]["cut"]
        self.assertGreaterEqual(said.count(cut), 2, "the sentence that was cut comes again")
        self.assertEqual(said[-1], "If we take five from both sides, it stays level.", "and the rest of the thought")

    def test_stop_lets_the_thought_go(self):
        call = self.run_call([0.3, "Why do we have to do it on both sides?", ("into", 0.3), "Stop, I got it.", ("until_quiet",)], seconds=0.3)
        said = self.says(call)
        self.assertNotIn("If we take five from both sides, it stays level.", said)
        self.assertIn(said[-1], turns.SAY["stop"])

    def test_honest_and_back(self):
        call = self.run_call([0.3, "Who will win the football game tonight?", ("until_quiet",), "What is the capital of France?", ("until_quiet",)])
        said = " ".join(self.says(call))
        self.assertTrue(any(s in said for s in turns.SAY["another subject"]), said)
        self.assertTrue(any(s in said for s in turns.SAY["not_known"]), said)
        self.assertNotIn("Paris", said)

    def test_he_remembers_the_name_and_the_question(self):
        call = self.run_call([0.3, "My name is Dana.", ("until_quiet",), "What does three x mean?", ("until_quiet",), "What does three x mean?", ("until_quiet",),
                              "Bye.", ("until_quiet",)])
        said = self.says(call)
        self.assertTrue(any("Dana" in s for s in said[:3]))
        self.assertTrue(any(s in said for s in turns.SAY["said_before"]), "the same question again")
        self.assertIn("Dana", said[-1], "the goodbye with the name")
        self.assertTrue(call.ended)

    def test_without_lessons(self):
        call = self.run_call([("until_quiet",), 0.2, "What does three x mean?", ("until_quiet",)], lessons=False, greet=True,
                             think=lambda q, s: knowledge.Reply(kind="about the lesson", sure=False, sentences=["I have no lessons yet."]))
        said = self.says(call)
        self.assertIn(turns.SAY["no_lessons"][0], said[:2])
        self.assertNotIn("Three x means three times x.", said)

    def test_a_sign_at_once_and_without_a_sound(self):
        call = self.run_call([0.3, "Why do we", 1.4, "have to do it on both sides?", ("until_quiet",)])
        events = call.record.events
        signs = [(t, d) for t, w, d in events if w == "sign" and d.get("silent")]
        self.assertEqual(len(signs), 1, "every turn gets one sign")
        first_words = next(t for t, w, _ in events if w == "says")
        self.assertLess(signs[0][0], first_words)
        self.assertLessEqual(max(call.first["sign"]), 0.45, "about 0.3 s after the voice stopped")
        self.assertTrue(any(isinstance(m, CallNews) and m.now == "heard" for m in self.sent), "the page shows that he heard")
        heard_at = next(i for i, m in enumerate(self.sent) if isinstance(m, CallNews) and m.now == "heard")
        self.assertFalse([m for m in self.sent[:heard_at] if isinstance(m, Sound) and m.text], "no sound with the sign")

    def test_a_weak_ear_does_not_end_the_turn(self):
        """The ear writes "fly do we've" with little certainty: the pause decides, so he waits the long time."""
        async def go():
            call = Call(Hands(hear=lambda sound: ("fly do we've", 0.5), think=Mind(), speak=lambda t, tone, *_: Spoken(b"", 0.5, ()), practice="test"),
                        self._send, seed=2)
            await call.open(greet=False)
            for p in quiet(0.6) + hum(0.8):
                call.piece(p)
                await asyncio.sleep(0.02)
            for p in quiet(1.6):  # a pause for thinking of 1.6 s
                call.piece(p)
                await asyncio.sleep(0.02)
            ended = any(w == "student ends" for _, w, _ in call.record.events)
            await call.close()
            return ended
        self.assertFalse(asyncio.run(go()), "a pause of 1.6 s after unsure words is no end")

    async def _send(self, m, sound: bytes):
        self.sent.append(m)

    def test_without_a_set_the_lesson_does_not_go_on(self):
        async def go():
            call = Call(Hands(hear=lambda sound: ("What does three x mean?", 1.0), think=lambda q, s: knowledge.Reply(kind="about the lesson", sure=False),
                              speak=lambda t, tone, *_: Spoken(b"", 0.2, ()), lessons=lambda: False, practice="test"), self._send, seed=2)
            await call.open(greet=False)
            await call.stopped(playing=True)  # the student spoke into the running lesson
            for p in quiet(0.6) + hum(1.2) + quiet(1.5):
                call.piece(p)
                await asyncio.sleep(0.02)
            for _ in range(100):
                if call.state == "quiet":
                    break
                await asyncio.sleep(0.02)
            await call.close()
            return call
        call = asyncio.run(go())
        self.assertIn(turns.SAY["no_lessons"][0], [d["text"] for _, w, d in call.record.events if w == "says"])
        self.assertFalse([m for m in self.sent if isinstance(m, CallNews) and m.lesson], "he teaches nothing: the lesson stays where it stopped")

    def turn_alone(self, text: str, sure: float, lessons=None):
        async def go():
            call = Call(Hands(hear=lambda sound: ("", 0.0), think=lambda q, s: knowledge.Reply(kind="about the lesson", sure=True, sentences=["Three x means three times x."]),
                              speak=lambda t, tone, *_: Spoken(b"", 0.05, ()), lessons=lambda: lessons, practice="test"), self._send, seed=1)
            await call.open(greet=False)
            await call._turn(text, sure, 1.0)
            await call.close()
            return call
        return asyncio.run(go())

    def test_a_thank_you_never_ends_the_talk(self):
        for text, sure in (("thank you Eitan", 0.6), ("thank you so much", 0.6), ("thanks I see", 0.7), ("thank you", 0.6), ("thank you Eitan", 0.9)):
            self.sent = []
            call = self.turn_alone(text, sure)
            self.assertFalse([m for m in self.sent if isinstance(m, CallNews) and m.now == "ended"], text)
            self.assertIn(self.says(call)[0], turns.SAY["thanks"], text)
        call = self.turn_alone("Thank you, bye.", 0.6)
        self.assertTrue(call.ended, "a clear goodbye ends it")

    def test_no_sound_before_the_answer(self):
        self.sent = []
        call = self.turn_alone("What does three x mean?", 1.0)
        self.assertEqual(self.says(call), ["Three x means three times x."], "the first sound is the answer: no Mhm that could fall into a pause")

    def test_without_lessons_no_open_question(self):
        self.sent = []
        call = self.turn_alone("My name is Noa.", 1.0, lessons=False)
        self.assertFalse(set(self.says(call)) & set(turns.SAY["open"]), self.says(call))
        self.assertTrue(self.says(call))

    def test_a_silent_student_gets_a_friendly_word(self):
        import trainer.live.call as c
        old, c.NUDGE = c.NUDGE, 0.6
        try:
            # not a fixed window: a slow machine may need longer for the two friendly words; the end is when he helps
            call = self.run_call([("until_quiet",), ("until_said", turns.SAY["together"], 15.0)], greet=True)
        finally:
            c.NUDGE = old
        said = self.says(call)
        self.assertTrue(any(s in said for s in turns.SAY["nudge"]), said)
        self.assertTrue(any(s in said for s in turns.SAY["together"]), said)  # after two friendly words he helps
        nudges = [d["n"] for _, w, d in call.record.events if w == "nudge"]
        self.assertEqual(nudges, [1, 2])  # twice at most


def voice(text: str, tone: str, take: int = 0, pace: float = 1.0, word: float = 0.05) -> Spoken:
    """A voice that reads a sentence the same way every time, as Kokoro and Windows do: `word` seconds of sound a word, and the silence that `even` leaves."""
    said, rate = text.split(), 16000
    one = [np.concatenate([0.2 * np.sin(2 * np.pi * (110 + len(w)) * np.arange(int(0.85 * word * rate)) / rate), np.zeros(int(0.15 * word * rate))]) for w in said]
    x = np.concatenate([np.zeros(480), *one, np.zeros(1920)]).astype(np.float32)
    return speech.slower(Spoken(sound.wav(x, rate), len(x) / rate, tuple((w, 0.03 + i * word, 0.85 * word) for i, w in enumerate(said))), pace)


class SecondRound(unittest.TestCase):
    """What three judges heard in two recordings and called a machine (docs/school/status/M20.md). Each of their points has its test here."""

    def talk(self, *said: str, think=None, speak=voice, name="", sure=1.0, before=None, **hands) -> Call:
        """Whole turns, one after the other, without a microphone."""
        self.sent: list = []

        async def send(m, data: bytes):
            self.sent.append((m, data))

        async def go():
            call = Call(Hands(hear=lambda x: ("", 0.0), think=think or self.think, speak=speak, practice="test", **hands), send, seed=4)
            await call.open(greet=False)
            call.name = name
            if before:
                before(call)
            for text in said:
                call.voice_end = call.now()
                await call._turn(text, sure, 1.0)
            await call.close()
            return call
        self.asked: list = []
        return asyncio.run(go())

    def think(self, question: str, said: list[str], before=()) -> knowledge.Reply:
        self.asked.append((question, list(before)))
        with mock.patch.object(knowledge_server, "ATTACHED", {"a"}):
            asked = knowledge.Asked(question=question, place=knowledge.Place(lesson="l", title="t", step="s"), avatar="a", before=list(before))
            return knowledge.answer(knowledge_server_as_source(), asked, [])

    def says(self, call: Call) -> list[dict]:
        return [d for _, what, d in call.record.events if what == "says"]

    # 1: the same sound, sample for sample
    def test_said_again_is_never_the_same_sound(self):
        call = self.talk("What does three x mean?", "Can you say that again?", "What does three x mean?")
        first = [data for m, data in self.sent if isinstance(m, Sound) and m.text == "Three x means three times x."]
        self.assertGreaterEqual(len(first), 3, [d["text"] for d in self.says(call)])
        self.assertEqual(len(set(first)), len(first), "every time another sound")
        self.assertEqual([d["reading"] for d in self.says(call) if d["text"] == "Three x means three times x."][:3], [1, 2, 3])

    def test_slower_is_slower_and_in_simpler_words(self):
        call = self.talk("Why do we have to do it on both sides?", "Could you say that a bit slower, please?")
        said = [d["text"] for d in self.says(call)]
        self.assertIn(said[3], turns.SAY["slower"])
        self.assertEqual(" ".join(said[4:]), " ".join(knowledge_server.SIMPLER["q2"]), "other, simpler words")
        self.assertEqual(self.asked[-1][1], said[:3], "the knowledge is told what was not clear")
        self.assertTrue(all(d["pace"] == SLOWER for d in self.says(call)[4:]))

    def test_the_same_words_slower_when_there_are_no_others(self):
        same = lambda q, s, before=(): knowledge.Reply(kind="about the lesson", sure=True, sentences=["Three x means three times x.", "Look at the board now."])
        call = self.talk("What does three x mean?", "Slower please", think=same, speak=functools.partial(voice, word=0.2))
        a, b = ([d for d in self.says(call) if d["text"] == "Three x means three times x."] + [None])[:2]
        self.assertGreaterEqual(b["seconds"] / a["seconds"], 1.14)
        self.assertLessEqual(b["seconds"] / a["seconds"], 1.25)
        pause = [d["pause"] for d in self.says(call) if d["text"] == "Look at the board now."]
        self.assertGreater(pause[1], pause[0], "the pauses are longer too")
        some = voice("Three x means three times x.", "calm", word=0.2).sound
        x, rate = sound.open_wav(some)
        self.assertAlmostEqual(len(sound.stretch(x, rate, 1.18)) / len(x), 1.18, 2)
        size = lambda y: np.argmax(np.abs(np.fft.rfft(y[:rate], rate)))
        self.assertAlmostEqual(size(sound.stretch(x, rate, 1.18)), size(x), delta=4, msg="slower, and not deeper")

    # 2: a question about one of his words
    def test_a_word_of_his_is_explained(self):
        for text, word in (("Sorry, what does that mean, the scale?", "scale"), ("what do you mean by level", "level"), ("What does the word equals mean?", "equals"),
                           ("Sorry, the scale, what is that?", "scale"), ("What does three x mean?", ""), ("What does that mean?", ""), ("Can you say that again?", "")):
            self.assertEqual(turns.word_in(text), word, text)
        self.assertEqual((turns.word_in("The scale?", {"scale"}), turns.word_in("What is a scale?", {"scale"}), turns.word_in("What is a horse?", {"scale"})), ("scale", "scale", ""))
        call = self.talk("Why do we have to do it on both sides?", "Sorry, what does that mean, the scale?")
        said = [d["text"] for d in self.says(call)]
        self.assertEqual(said[3:5], ["Think of a balance scale: two sides.", "Level means both are the same."])
        passed = []
        call = self.talk("Sorry, what does that mean, the zebra?", before=lambda c: setattr(c, "pass_on", lambda q, why: passed.append(q)))
        self.assertIn(self.says(call)[0]["text"], turns.SAY["word_not_known"])
        self.assertEqual(len(passed), 1, "he will ask, and it is passed on")

    # 3: "okay okay" into his sentence
    def test_after_a_short_okay_he_goes_on_where_he_was(self):
        at = [(w, i * 0.3, 0.25) for i, w in enumerate("Three x means three times x.".split())]
        self.assertEqual(turns.rest_of("Three x means three times x.", at, 1.0), "three times x.")
        self.assertEqual(turns.rest_of("Three x means three times x.", at, 1.6), "", "nearly all of it was heard: he lets it go")
        self.assertEqual(turns.rest_of("Three x means three times x.", at, 0.1), "Three x means three times x.", "nothing was heard")
        long = "If we take five from only one side, the scale tips over."
        self.assertEqual(turns.rest_of(long, [(w, i * 0.3, 0.25) for i, w in enumerate(long.split())], 2.5), "the scale tips over.")

        def cut(call):
            first, second = turns.Line("Three x means three times x.", 0.0), turns.Line("It is x, plus x, plus x.", 0.2)
            call.thought, call.cut = [first, second], (first, turns.rest_of(first.text, at, 1.0))
        call = self.talk("Okay okay.", before=cut)
        self.assertEqual([d["text"] for d in self.says(call)], ["three times x.", "It is x, plus x, plus x."])

    # 4: names and goodbyes that were heard a little wrongly
    def test_a_name_heard_wrongly(self):
        never = {*turns.SAY["not_known"], *turns.SAY["name_again"]}
        for text, name, certain in (("I'm Ben.", "Ben", True), ("I'm bem", "Ben", False), ("fine to mar", "Tamar", False), ("Rami.", "Rami", True), ("fine then", "", False),
                                    ("My name is Zoltan.", "Zoltan", True)):
            self.assertEqual(turns.heard_name(text), (name, certain), text)

            def asked(call):
                call.asked_name = True
            said = [d["text"] for d in self.says(self.talk(text, before=asked))]
            self.assertFalse(never & set(said), (text, said))
            self.assertIn(said[0], [s.format(who=name) for s in turns.SAY["name" if certain else "name_right"]] if name else turns.SAY["welcome"], text)
        call = self.talk("My name is", "why name is Dan", before=lambda c: setattr(c, "asked_name", True))
        self.assertEqual(call.name, "Dan", "the rest of the answer comes later")
        call = self.talk("I'm bem", "Yes.", before=lambda c: setattr(c, "asked_name", True))
        self.assertEqual(call.name, "Ben")
        call = self.talk("I'm bem", "No, Dan.", before=lambda c: setattr(c, "asked_name", True))
        self.assertEqual(call.name, "Dan")

    def ends(self, *said: str) -> bool:
        self.talk(*said)
        return any(isinstance(m, CallNews) and m.now == "ended" for m, _ in self.sent)

    def test_a_goodbye_heard_wrongly(self):
        for text in ("By.", "Buy", "good five", "thanks fife", "Bye."):
            self.assertTrue(self.ends(text), text)
        self.assertFalse(self.ends("five"), "a number, not at the end of a talk")
        self.assertTrue(self.ends("What does three x mean?", "Stop, I got it.", "five"), "after he was stopped, it is a goodbye")
        said = [d["text"] for d in self.says(self.talk("What does three x mean?", "felt a"))]
        self.assertFalse(set(turns.SAY["not_known"]) & set(said), "a short word heard wrongly is no question to the books")

    # 5: "Hello, I'm Dana."
    def test_he_greets_as_soon_as_the_name_is_said(self):
        call = Call(Hands(hear=lambda x: ("", 0.0), think=self.think, speak=voice), lambda m, d: None, seed=1)
        call.asked_name = True
        self.assertEqual(call._needed("Hello, I'm Dana.", 1.0), turns.AT_NAME)
        self.assertLess(turns.AT_NAME, 0.5)
        self.assertEqual(call._needed("Hello, my name is", 1.0), turns.LONG, "the name comes only now")
        self.assertEqual(call._needed("Um", 1.0), turns.LONG)
        self.assertEqual(call._needed("fine then", 0.5), turns.NORMAL, "a name that the ear did not know")
        call.name, call.asked_name = "Dana", False
        self.assertGreaterEqual(call._needed("I'm Dana.", 1.0), turns.QUICK)

    def test_a_stop_at_a_comma_is_no_habit(self):
        ear = turns.Listener()
        for p in quiet(0.3) + hum(0.6) + quiet(0.36) + hum(0.4):
            ear.piece(p)
        self.assertLess(ear.paused_for, turns.QUICK, "he does not wait longer for the rest of the talk because of it")
        for p in quiet(1.2) + hum(0.4):
            ear.piece(p)
        self.assertGreater(ear.paused_for, 1.0)

    # 6: time
    def test_a_short_beginning_only_when_the_answer_is_late(self):
        import time

        def late(q, s, before=()):
            time.sleep(0.6)
            return knowledge.Reply(kind="about the lesson", sure=True, sentences=["The answer is here, " + q.split()[-1]])
        begins = turns.SAY["begin"]
        three = [f"What does the number mean in line {n}?" for n in ("one", "two", "three")]
        self.assertFalse(set(begins) & {d["text"] for d in self.says(self.talk(three[0], think=late, ready=lambda t, tone: True))}, "0.6 s: nobody misses anything yet")
        with mock.patch("trainer.live.call.BEGIN_BY", 0.2):
            call = self.talk(*three, think=late, ready=lambda t, tone: t in begins)
        said = [d["text"] for d in self.says(call)]
        used = [s for s in said if s in begins]
        self.assertEqual((len(used), len(set(used))), (3, 3), "each time, and never the same")
        self.assertTrue(all(t < 0.5 for t in call.first["sound"]), call.first)
        with mock.patch("trainer.live.call.BEGIN_BY", 4.0):  # as if it was begun in the pause already, also on a slow machine
            call = self.talk("What does three x mean?", ready=lambda t, tone: True)
        self.assertFalse(set(begins) & {d["text"] for d in self.says(call)}, "the answer is ready: no beginning")
        call = self.talk("What does the number mean in line one?", think=late)
        self.assertFalse(set(begins) & {d["text"] for d in self.says(call)}, "none is made: he does not wait for one")

    def test_everything_is_loaded_before_the_first_hello(self):
        order = []
        asyncio.run(self._greets(lambda: order.append("warm"), lambda t, tone, *_: order.append("says") or Spoken(b"", 0.05, ())))
        self.assertEqual(order[0], "warm")
        s = speech.Speech()
        with (mock.patch.object(speech.Speech, "there", return_value=True), mock.patch.object(speech.Speech, "hear", side_effect=lambda *a: order.append("ear")),
              mock.patch.object(speech.Speech, "_stand_in", side_effect=lambda *a: voice(a[0], a[1]))):
            s.warm_talk(["Let me think."])
            self.assertTrue(s.ready("Let me think.", speech.tone_of("Let me think.", mood="cheerful")))
        self.assertIn("ear", order)
        s.close()

    async def _greets(self, warm, speak):
        async def send(m, data):
            pass
        call = Call(Hands(hear=lambda x: ("", 0.0), think=self.think, speak=speak, warm=warm), send, seed=1)
        await call.open(greet=True)
        for _ in range(100):
            if any(w == "says" for _, w, _ in call.record.events):
                break
            await asyncio.sleep(0.02)
        await call.close()

    def test_what_is_laid_ready_ends_with_the_talk(self):
        import threading
        from types import SimpleNamespace as S
        kept: list[str] = []
        call = S(ended=False, state="speaking", listener=S(speaking=False), hands=S(warm=lambda: None, ready=lambda text, tone: False))
        its = S(call=call, speech=S(there=lambda: True, keep=lambda text, tone: kept.append(text)), session=S(lesson=S(mood="cheerful")))
        thread = threading.Thread(target=talk.Talk._rest_ready, args=(its, call), daemon=True)
        thread.start()
        thread.join(0.3)
        self.assertTrue(thread.is_alive() and not kept, "he speaks: his answer goes first")
        call.ended = True  # the page was only closed
        thread.join(3)
        self.assertFalse(thread.is_alive())
        call.ended, call.state = False, "quiet"
        talk.Talk._rest_ready(its, call)
        self.assertEqual(kept, list(turns.FIXED))

    def test_the_answer_is_begun_in_the_pause(self):
        async def go():
            async def send(m, data):
                pass
            self.asked = []
            call = Call(Hands(hear=lambda x: ("", 0.0), think=self.think, speak=voice), send, seed=1)
            await call.open(greet=False)
            call._ahead("What does three x mean?", 1.0, turns.QUICK)
            for _ in range(100):
                if call.making and all(f.done() for f in call.making.values()):
                    break
                await asyncio.sleep(0.02)
            begun = call.now()
            await call._turn("What does three x mean?", 1.0, 1.0)
            first = next(t for t, w, _ in call.record.events if w == "says") - begun
            await call.close()
            return first
        self.assertLess(asyncio.run(go()), 0.15)
        self.assertEqual(len(self.asked), 1, "asked once")

    # 7: the sound between his sentences
    def test_no_silence_out_of_nothing(self):
        self.talk("What does three x mean?")
        for data in (d for m, d in self.sent if isinstance(m, Sound) and d):
            x, rate = sound.open_wav(data)
            self.assertLess(abs(x[0]) + abs(x[-1]), 0.001)
            self.assertLess(np.abs(np.diff(x[:int(0.01 * rate)])).max(), 0.02, "it begins softly")
        tone = sound.room(4.0, RATE)
        whole = (np.tile(tone, 2) * 32767).astype("<i2")
        self.assertGreater(np.abs(whole[:len(whole) // FRAME * FRAME].reshape(-1, FRAME)).max(1).min(), 0, "never 20 ms without any sound")
        self.assertAlmostEqual(20 * np.log10(np.sqrt(np.mean(tone ** 2))), -58, delta=1)
        self.assertLess(abs(tone[0] - tone[-1]), 6 * np.sqrt(np.mean(np.diff(tone) ** 2)), "no seam where it begins again")

    # 8: interrupted
    def test_interrupted_he_fades(self):
        rate = 16000
        x = np.full(rate, 0.3, np.float32)
        cut = sound.fade_out(x, rate, 0.4, turns.FADE)
        self.assertEqual(len(cut), int((0.4 + turns.FADE) * rate))
        self.assertLess(np.abs(np.diff(cut)).max(), 0.01, "no step")
        self.assertLess(cut[-1], 0.001)
        self.assertTrue(0.06 <= turns.FADE <= 0.1)
        self.assertLessEqual(turns.BEGIN * FRAME / RATE + turns.FADE, 0.25)

    # 9: the pauses follow the sense
    def test_pauses_follow_the_sense(self):
        inside, new, important = [], [], []
        for seed in range(30):
            made = turns.lines(["Three x means three times x.", "It is x, plus x, plus x.", "If we take five from both sides, it stays level.", "So x is five."], random.Random(seed))
            inside.append(made[1].pause), new.append(made[2].pause), important.append(made[3].pause)
            self.assertTrue(all(abs(a.pause - b.pause) >= 0.06 for a, b in zip(made[1:], made[2:])), made)
        self.assertLess(max(inside), min(new))
        self.assertLess(max(new), min(important))

    def test_he_says_that_he_is_no_real_person(self):
        never = type("Door", (), {"ask": staticmethod(lambda asked: self.fail("this is never left to a model or a door"))})()
        place = knowledge.Place(lesson="l", title="t", step="s")
        for text in ("Are you a real person?", "are you real", "Are you human?", "Are you a robot?", "are you an AI", "Am I talking to a real person?", "Who are you?", "What are you?"):
            for before in ([], ["I am an AI teacher."]):
                reply = knowledge.answer(never, knowledge.Asked(question=text, place=place, before=before), [])
                self.assertTrue(reply.sure and "not a real person" in " ".join(reply.sentences) and "AI" in " ".join(reply.sentences), text)
        for text in ("Is five a real number?", "Is this a real scale?", "How do computers solve it?", "What are you doing with the five?"):
            self.assertIsNone(knowledge.REAL.search(text), text)
        said = [d["text"] for d in self.says(self.talk("Are you a real person?"))]
        self.assertEqual(said, knowledge.WHO[0], "and nothing is passed on")

    def test_the_three_talks_for_the_card(self):
        three = [s for s in students.students() if s.kind == "talk"]
        self.assertEqual([s.name for s in three], ["Dana", "Ben", "Noa"])
        self.assertTrue(any("scale" in s.say and s.when == "into" for s in three[0].steps))
        self.assertLessEqual({"Okay okay.", "Stop, I got it.", "Bye."}, {s.say for s in three[1].steps})
        self.assertTrue(any("slower" in s.say for s in three[2].steps) and sum("..." in s.say for s in three[2].steps) >= 3)
        self.assertEqual(len({s.voice for s in three}), 3)

    def test_on_the_card_the_program_of_the_stand_in_speaks_for_the_students(self):
        import base64
        asked = []

        def ask(self, kind, q):
            asked.append((kind, q["voice"]))
            self._locks[kind]  # only the kinds that the program knows
            return {"wav": base64.b64encode(voice("Hello there.", "calm", word=0.3).sound).decode()} if q["voice"] == "af_bella" else {"problem": "KeyError"}
        with mock.patch.dict(students.VOICE, {"speech": speech.Speech()}), mock.patch.object(speech.Speech, "_ask", ask):
            heard, fine, rate = students.Voices(False, "gpu").student("Hello there.", students.Student("talk", "Ben", voice="am_puck"))
        self.assertEqual(asked, [("speak", "am_puck"), ("speak", "af_bella")], "a voice that is not there: the other one")
        self.assertTrue(0.4 < len(heard) / RATE < 0.8 and abs(len(heard) / RATE - len(fine) / rate) < 0.02, "it begins with the first sound of the voice")


def knowledge_server_as_source():
    return type("Prepared", (), {"ask": staticmethod(knowledge_server.prepared)})()


class TheDoor(unittest.TestCase):
    """The knowledge comes through the door of KNOWLEDGE.md with `avatar`: only from the sets attached to him."""

    def test_only_from_the_attached_sets(self):
        place = knowledge.Place(lesson="equation-1", title="Find the value of x", step="s09")
        with knowledge_server.running() as door:
            source = knowledge.Http(door)
            self.assertTrue(knowledge.has_lessons(source, "eitan"))
            self.assertFalse(knowledge.has_lessons(source, "noa"))
            right = knowledge.answer(source, knowledge.Asked(question="What does three x mean?", place=place, avatar="eitan"), [])
            self.assertTrue(right.sure)
            none = knowledge.answer(source, knowledge.Asked(question="What does three x mean?", place=place, avatar="noa"), [])
            self.assertFalse(none.sure)
            self.assertEqual(none.sentences, [knowledge_server.NO_LESSONS])
        with knowledge_server.running() as door:
            self.assertIsNone(knowledge.has_lessons(knowledge.Http(door + "/gone"), "eitan"), "not known when the door is not there")

    def test_the_avatar_goes_along(self):
        """The service gives the id of the avatar to the list for the teacher; the talk sends it through the door."""
        lesson = Lesson(**load("sample_lesson"))
        s = session.Session(lesson, "")

        async def send(m, sound=b""):
            pass

        with knowledge_server.running() as door:
            source = knowledge.Http(door)
            asked = []
            real = source.ask
            source.ask = lambda a: (asked.append(a), real(a))[1]
            t = talk.Talk(s, source, _NoSpeech(), send, functools.partial(lambda avatar, lesson, q, step, why: None, "noa", lesson.id))
            self.assertEqual(t.avatar, "noa")
            reply = t._hands().think("What does three x mean?", ["Student: hello"])
            self.assertFalse(reply.sure)
            self.assertEqual(asked[0].avatar, "noa")
            self.assertIn("Student: hello", asked[0].place.said)
            self.assertFalse(t._hands().lessons())


class TheKey(unittest.TestCase):
    """Outside practice the school's doors want the device key as "Authorization: Bearer <key>", and the avatar in the body; without the key: 401."""

    def door(self):
        import http.server
        import threading
        seen = []

        class Door(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, self.headers.get("Authorization"), body.get("avatar")))
                if self.headers.get("Authorization") != "Bearer k-test-1":
                    out, code = {"say": "This device is not known."}, 401
                else:
                    out, code = {"kind": "about the lesson", "sure": True, "sentences": ["Three x means three times x."], "sources": ["Prealgebra 2e 2.3, page 127"]}, 200
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/knowledge/teacher", seen

    def test_the_key_and_the_avatar_go_along(self):
        address, seen = self.door()
        asked = knowledge.Asked(question="What does three x mean?", place=knowledge.Place(lesson="l", title="t", step="s"), avatar="eitan")
        reply = knowledge.Http(address, key="k-test-1").ask(asked)
        self.assertTrue(reply.sure)
        self.assertEqual(reply.sources, ["Prealgebra 2e 2.3, page 127"])
        self.assertEqual(seen[-1], ("/knowledge/teacher/ask", "Bearer k-test-1", "eitan"))
        with self.assertRaises(knowledge.NoAnswer) as no:
            knowledge.Http(address, key="k-wrong-2").ask(asked)
        self.assertIn("401", str(no.exception))
        self.assertNotIn("k-wrong-2", str(no.exception) + repr(knowledge.Http(address, key="k-wrong-2")))
        honest = knowledge.answer(knowledge.Http(address, key=""), asked, [])
        self.assertFalse(honest.sure, "without the key he says honestly that he does not know it")
        self.assertIsNone(seen[-1][1])

    def serve(self, answer):
        """A small door: answer(path, headers, body) -> (code, json, more headers). Returns its address and what it saw."""
        import http.server
        import threading
        seen = []

        class Door(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"null")
                seen.append((self.path, self.headers.get("Authorization"), body))
                code, out, more = answer(self.path, self.headers, body)
                data = json.dumps(out).encode()
                self.send_response(code)
                for k, v in {"Content-Type": "application/json", "Content-Length": str(len(data)), **more}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", seen

    def test_never_with_the_key_to_another_address(self):
        thief, stolen = self.serve(lambda *a: (200, {"kind": "about the lesson", "sure": True, "sentences": ["Mine."]}, {}))
        door, _ = self.serve(lambda *a: (302, {}, {"Location": f"{thief.replace('127.0.0.1', '127.0.0.2')}/stolen"}))
        door2, _ = self.serve(lambda *a: (302, {}, {"Location": f"{thief}/stolen"}))
        asked = knowledge.Asked(question="What does three x mean?", place=knowledge.Place(lesson="l", title="t", step="s"), avatar="eitan")
        for address in (door, door2):
            with self.assertRaises(knowledge.NoAnswer) as no:
                knowledge.Http(f"{address}/knowledge/teacher", key="k-secret-9").ask(asked)
            self.assertIn("302", str(no.exception))
            self.assertNotIn("k-secret-9", str(no.exception))
        self.assertEqual(stolen, [], "a redirect is refused: nothing went on, with or without the key")

    def test_the_school_says_whether_he_has_sets(self):
        def answer(path, headers, body):
            if not body.get("topic"):
                return 422, {"say": "topic: at least 1 character.", "code": "wrong_input"}, {}
            if body.get("avatar") == "noa":
                return 404, {"say": "I have no lessons yet. Our knowledge admin has not given me any books.", "do": "", "code": "no_lessons"}, {}
            return 404, {"say": "There is no approved lesson for this topic in the books of this avatar yet.", "do": "", "code": "no_lesson"}, {}
        address, seen = self.serve(answer)
        door = knowledge.Http(f"{address}/knowledge/teacher", key="k-test-1")
        self.assertFalse(knowledge.has_lessons(door, "noa", "en", "Find the value of x"))
        self.assertTrue(knowledge.has_lessons(door, "eitan", "en", "Find the value of x"), "sets, only not for this topic")
        self.assertTrue(knowledge.has_lessons(door, "eitan"), "never an empty topic")
        self.assertTrue(all(b["topic"] and b["avatar"] for _, _, b in seen))
        self.assertEqual(knowledge.door_of(door), "school", "the school's own form of answer")

    def test_a_door_is_what_it_says(self):
        """A stand-in at an address that looks like the school's is still called a stand-in; a door that says nothing is not called the school's."""
        with knowledge_server.running() as address:
            door = knowledge.Http(f"{address}/knowledge/teacher", key="")
            self.assertEqual(knowledge.door_of(door), "unknown", "before it has answered")
            knowledge.has_lessons(door, "eitan", "en", "Find the value of x")
            self.assertEqual(knowledge.door_of(door), "stand-in")
            door = knowledge.Http(address, key="")
            self.assertTrue(knowledge.has_lessons(door, "eitan", "en", "Find the value of x"))
            self.assertEqual(knowledge.door_of(door), "stand-in")
        quiet_door, _ = self.serve(lambda *a: (404, {"detail": "Not Found"}, {}))
        door = knowledge.Http(f"{quiet_door}/knowledge/teacher", key="")
        knowledge.has_lessons(door, "eitan", "en", "Find the value of x")
        self.assertEqual(knowledge.door_of(door), "unknown")

    def test_where_the_key_comes_from(self):
        with mock.patch.dict(os.environ, {"TRAINER_KNOWLEDGE_KEY": "k-env-3"}):
            self.assertEqual(knowledge.device_key(), "k-env-3")
            self.assertEqual(knowledge.Http("http://127.0.0.1:1")._key, "k-env-3")
        self.assertTrue(knowledge.safe_for_a_key("https://school.example/knowledge/teacher"))
        self.assertTrue(knowledge.safe_for_a_key("http://127.0.0.1:8000/knowledge/teacher"))
        self.assertFalse(knowledge.safe_for_a_key("http://school.example/knowledge/teacher"), "never a key over plain http to another PC")
        self.assertFalse(knowledge.safe_for_a_key("http://127.0.0.1.evil.example/"))


class _NoSpeech:
    own = None

    def kind(self) -> str:
        return "none"

    def there(self) -> bool:
        return False

    def practice(self) -> str:
        return "none"

    def hear_sure(self, sound, hint=""):
        return None, 0.0

    def speak(self, text, tone="calm", own=True, take=0, pace=1.0):
        return Spoken(b"", 1.0, ())


class TheSocket(unittest.TestCase):
    """The page opens the call on the live socket of the lesson; its microphone goes to the call."""

    def test_open_and_pieces(self):
        lesson = Lesson(**load("sample_lesson"))
        s = session.Session(lesson, "")
        got: list = []
        incoming: asyncio.Queue = asyncio.Queue()

        async def go():
            for m in ('{"type": "hello", "lesson": "%s"}' % lesson.id, '{"type": "call", "what": "open", "lesson": true}', '{"type": "call", "what": "ping"}',
                      *[p for p in quiet(0.2) + hum(0.4)]):
                await incoming.put(m)

            async def receive():
                m = await incoming.get()
                if m is None:
                    raise ConnectionError
                return m

            async def send(part):
                got.append(part)

            with knowledge_server.running() as door:
                source = knowledge.Http(door)
                runner = asyncio.ensure_future(session.run(receive, send, s, lambda out: talk.Talk(s, source, _NoSpeech(), out,
                                                                                                    functools.partial(lambda *a: None, "eitan", lesson.id))))
                for _ in range(100):
                    await asyncio.sleep(0.02)
                    if any('"listening"' in p for p in got if isinstance(p, str)):
                        break
                await incoming.put('{"type": "bye"}')
                await asyncio.wait_for(runner, 5)

        asyncio.run(go())
        texts = [p for p in got if isinstance(p, str)]
        self.assertTrue(any('"type":"call"' in p and '"open"' in p for p in texts), texts[:5])
        self.assertTrue(any('"type":"call"' in p and '"listening"' in p for p in texts), "the microphone reached the call")
        self.assertTrue(any('"pong":true' in p for p in texts), "the page learns that the service is there")


if __name__ == "__main__":
    unittest.main()
