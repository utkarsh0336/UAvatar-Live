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
from ..live import knowledge, knowledge_server, session, talk, turns, windows
from ..live.call import Call, CallNews, Hands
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
        self.assertTrue(all(0.14 <= m.pause <= 0.24 for m in made[1:-1]), [m.pause for m in made])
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

            def speak(text: str, tone: str) -> Spoken:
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
            call = Call(Hands(hear=lambda sound: ("fly do we've", 0.5), think=Mind(), speak=lambda t, tone: Spoken(b"", 0.5, ()), practice="test"),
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
                              speak=lambda t, tone: Spoken(b"", 0.2, ()), lessons=lambda: False, practice="test"), self._send, seed=2)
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
                              speak=lambda t, tone: Spoken(b"", 0.05, ()), lessons=lambda: lessons, practice="test"), self._send, seed=1)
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

    def practice(self) -> str:
        return "none"

    def hear_sure(self, sound, hint=""):
        return None, 0.0

    def speak(self, text, tone="calm", own=True):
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
