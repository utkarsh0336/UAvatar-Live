"""Questions in the live lesson: the sums, the door for contents, and the order of a question. No GPU, no language model, no sound."""
from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

from ..contract import Lesson
from ..lists import load
from ..live import knowledge, knowledge_server, session, sums, talk
from ..live.speech import Spoken
from ..files import write
from ..settings import Wrong, settings
from .helper import Folder

LESSON = ["Three x plus five equals twenty.", "3x + 5 = 20", "3x = 15", "x = 15 ÷ 3", "x = 5"]


class Sums(unittest.TestCase):
    def test_right_ones(self):
        for text in ("Three x means three times x.", "It is x, plus x, plus x.", "3x = x + x + x", "Three times five plus five equals twenty.", "15 ÷ 3 = 5", "x is five.",
                     "Fifteen divided by three is five.", "Twenty minus five equals fifteen, which is three times five.", "3 · 5 + 5 = 20", "2.5 + 2.5 = 5",
                     "Twenty-five minus five is twenty.", "Two squared is four.", "3(x + 1) = 3x + 3", "Five is a number.", "This is our answer.", "1,000 + 1 = 1,001",
                     "If x is four, then three times four plus five is seventeen.",
                     "Because three x means three parts together.", "Let us try four times a number plus ten equals twenty-two."):
            self.assertEqual(sums.wrong([text], LESSON), [], text)

    def test_wrong_ones(self):
        for text in ("Three times five equals sixteen.", "x is six.", "15 ÷ 3 = 4", "3x = x + x", "Twenty minus five is sixteen.", "x + 5 = 20", "Five plus five is eleven and so we go on.", "If x is four, then three times four is thirteen."):
            self.assertEqual(sums.wrong([text], LESSON), [text], text)

    def test_percent_degrees_and_parts(self):
        angles = ["55° + 82° + x = 180°"]
        for text in ("50% of 20 is 10.", "3/5 = 60/100 = 60%", "1/4 of 20 = 5", "A quarter of 20 is 5.", "Three and four makes seven.", "The sum of 3 and 4 is 7.", "4/3 = 1.333...", "20 is 50% of 40."):
            self.assertEqual(sums.wrong([text], LESSON), [], text)
        for text in ("50% of 20 is 11.", "3/5 = 65%", "1/4 of 20 = 6", "90° + 45° = 130°"):
            self.assertEqual(sums.wrong([text], LESSON), [text], text)
        self.assertEqual(sums.wrong(["x = 43°", *angles], angles), [])
        self.assertEqual(sums.wrong(["x = 44°"], angles), ["x = 44°"])
        self.assertEqual(sums.wrong(["x is five and three times five is sixteen."], LESSON), ["x is five and three times five is sixteen."])

    def test_an_example_of_its_own(self):
        self.assertEqual(sums.wrong(["Take 2y + 1 = 7.", "Then y is three."], LESSON), [])
        self.assertEqual(sums.wrong(["Take x + 2 = 6.", "Then x is four."], LESSON), [])
        self.assertTrue(sums.wrong(["Take x + 2 = 6.", "Then x is three."], LESSON))

    def test_nothing_of_the_text_is_run(self):
        for text in ("__import__('os').getcwd() = 1", "9 ^ 9 ^ 9 ^ 9 = 1", "9 ^ 999999999 = 1", "1 / 0 = 5", "(((((((((( = 3"):
            sums.wrong([text], LESSON)


class Known:
    """A stand-in for the knowledge: what it says stands in the test."""

    name = "stand-in"

    def __init__(self, *replies) -> None:
        self.replies, self.asked = list(replies), []

    def ask(self, asked):
        self.asked.append(asked)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply.model_copy(deep=True)


def reply(*sentences, kind="about the lesson", sure=True, note=""):
    return knowledge.Reply(kind=kind, sure=sure, sentences=list(sentences), side_note=note)


RIGHT = reply("Three x means three times x.", "It is x, plus x, plus x.", note="3x = x + x + x")


class Answers(unittest.TestCase):
    def ask(self, *replies, question="What does three x mean?"):
        self.source = Known(*replies)
        return knowledge.answer(self.source, knowledge.Asked(question=question, place=knowledge.Place(lesson="l", title="t", step="s09")), LESSON)

    def test_a_right_one(self):
        self.assertEqual(self.ask(RIGHT), RIGHT)

    def test_a_wrong_sum_is_made_again_once(self):
        wrong = reply("Three times five equals sixteen.")
        self.assertTrue(self.ask(wrong, RIGHT).sure)
        self.assertEqual(self.source.asked[1].wrong, ["Three times five equals sixteen."])
        self.assertFalse(self.ask(wrong, wrong).sure)
        self.assertEqual(len(self.source.asked), 2)
        self.assertFalse(self.ask(reply("That is right.", note="3x = 16")).sure, "the side note is checked too")

    def test_what_he_does_not_answer(self):
        for kind in ("another subject", "personal", "an order"):
            got = self.ask(reply("Something.", kind=kind))
            self.assertEqual((got.sure, got.sentences, got.kind), (False, [], kind))
        self.assertFalse(self.ask(reply("Perhaps.", sure=False)).sure)
        self.assertFalse(self.ask(knowledge.NoAnswer("down")).sure)
        self.assertFalse(self.ask(reply("One.", "Two.", "Three.", "Four.", "Five.")).sure, "five sentences are too many")
        self.assertFalse(self.ask(reply()).sure)

    def test_the_two_versions_give_the_same(self):
        with knowledge_server.running() as address:
            http = knowledge.Http(address)
            self.assertEqual(http.lesson("equations", "beginner", "en"), Lesson(**load("sample_lesson")))
            got = knowledge.answer(http, knowledge.Asked(question="What does three x mean?", place=knowledge.Place(lesson="l", title="t", step="s09")), LESSON)
            self.assertEqual((got.sure, got.side_note), (True, "3x = x + x + x"))
            self.assertFalse(knowledge.answer(http, knowledge.Asked(question="Who wins tonight?", place=knowledge.Place(lesson="l", title="t", step="s09")), LESSON).sure)
        self.assertFalse(knowledge.answer(http, knowledge.Asked(question="Gone?", place=knowledge.Place(lesson="l", title="t", step="s09")), LESSON).sure, "the server is gone")


class NoSpeech:
    """Says nothing, hears what the test wants."""

    def __init__(self, hears="") -> None:
        self.hears, self.fails, self.asked = hears, "", []

    def there(self):
        return True

    def speak(self, text, tone="calm", own=True):
        self.asked.append((text, own))
        return Spoken(b"RIFF", 0.01, ((text.split()[0], 0.0, 0.01),), stand_in=not own or text == self.fails)

    def hear(self, sound, hint=""):
        return self.hears


class TheAddress(Folder):
    def test_only_a_safe_address(self):
        self.assertIsInstance(knowledge.knowledge(), knowledge.Local)
        for address, ok in (("https://knowledge.example.com/teacher", True), ("http://127.0.0.1:8801", True), ("http://knowledge.example.com", False),
                            ("https://user:key@example.com", False), ("https://example.com/?key=1", False), ("file:///etc", False)):
            write(self.data / "trainer.toml", f'[knowledge]\naddress = "{address}"\n'.encode())
            with self.subTest(address):
                if ok:
                    self.assertEqual(knowledge.knowledge().address, address)
                else:
                    self.assertRaises(Wrong, settings)


class TheLanguageModel(unittest.TestCase):
    def test_it_goes_back_to_the_card(self):
        """Ollama keeps one copy for half an hour. Loaded while a job had the card, it would stay on the processor for all that time."""
        for on_the_card, a_job, room, goes in ((0, False, "", True), (0, True, "", False), (0, False, "Another program takes the graphics card.", False), (3 << 30, False, "", False)):
            asked = []

            def post(address, body, seconds):
                asked.append("leaves" if body and body.get("keep_alive") == 0 else address.rsplit("/", 1)[-1])
                return {"models": [{"name": "qwen3.5:4b", "size_vram": on_the_card}]} if body is None else {"message": {"content": "{}"}}
            with (self.subTest(on_the_card=on_the_card, a_job=a_job, room=room), mock.patch.object(knowledge, "_post", post),
                  mock.patch.object(knowledge, "card_is_taken", return_value=a_job), mock.patch.object(knowledge, "taken", return_value=room)):
                self.assertEqual(knowledge.Local().stands_aside(), goes)
                asked.clear()
                knowledge.Local().warm()
                self.assertEqual(("leaves" in asked, asked[-1]), (goes, "chat"))
        with mock.patch.object(knowledge, "_post", side_effect=knowledge.NoAnswer("there is none")), mock.patch.object(knowledge, "card_is_taken", return_value=False):
            self.assertFalse(knowledge.Local().stands_aside())


class InTheLesson(unittest.IsolatedAsyncioTestCase):
    """A browser that is only two queues, and the whole way of a question between them."""

    async def asyncSetUp(self):
        self.up, self.down, self.passed_on, self.speech = asyncio.Queue(), asyncio.Queue(), [], NoSpeech()
        self.lesson = Lesson(**load("sample_lesson"))

    async def begin(self, *replies):
        self.source = Known(*replies)
        s = session.Session(self.lesson, "")
        self.run_ = asyncio.create_task(session.run(self.up.get, self.down.put, s, lambda send: talk.Talk(s, self.source, self.speech, send, lambda *row: self.passed_on.append(row))))
        self.addAsyncCleanup(self.end)
        self.tell(type="hello", lesson=self.lesson.id)

    async def end(self):
        self.run_.cancel()
        await asyncio.gather(self.run_, return_exceptions=True)

    def tell(self, **m):
        self.up.put_nowait(json.dumps(m))

    def question(self, text="What does three x mean?", id="q1", **more):
        self.tell(type="question", id=id, at={"step": "s09", "part": 2, "stroke": 1}, text=text, **more)

    async def until(self, wanted):
        """Everything up to the message that is wanted. A sound comes directly behind its message."""
        got = []
        while True:
            m = await asyncio.wait_for(self.down.get(), 5)
            if isinstance(m, bytes):
                self.assertEqual(got[-1]["type"], "sound")
                continue
            got.append(json.loads(m))
            if wanted(got[-1]):
                return got

    CLEAR = staticmethod(lambda m: m["type"] == "status" and m["say"] == talk.CLEAR)
    TEACHES = staticmethod(lambda m: m["type"] == "status" and m["now"] == "teaching")

    async def test_the_order(self):
        await self.begin(RIGHT)
        await self.until(self.TEACHES)
        self.question()
        got = await self.until(self.CLEAR)
        said = [m["text"] for m in got if m["type"] == "sound" and m["question"]]
        self.assertEqual(said, [talk.READY[0], *RIGHT.sentences, talk.CLEAR])
        self.assertLess([m["type"] for m in got].index("sound"), [m["type"] for m in got].index("answer"), "a ready sentence at once, before the answer is there")
        self.assertEqual([m["text"] for m in got if m["type"] == "side_note"], ["3x = x + x + x"])
        self.assertEqual(self.source.asked[0].place.said[-1], "Three x plus five minus five equals twenty minus five.")
        self.tell(type="clear", question="q1", clear=True)
        got = await self.until(self.TEACHES)
        self.assertEqual([m["text"] for m in got if m["type"] == "sound" and m["question"]], [talk.GO_ON])
        self.assertEqual(self.passed_on, [])

    async def test_one_answer_keeps_its_voice(self):
        some = ["It is a scale.", "Both sides are level.", "So it stays level."]
        await self.begin(reply(*some))
        self.speech.fails = some[1]  # the own voice is too slow here
        self.question()
        await self.until(self.CLEAR)
        self.tell(type="clear", question="q1", clear=True)
        await self.until(self.TEACHES)
        self.assertEqual([own for text, own in self.speech.asked if text in some], [True, True, False], "the stand-in speaks the rest")
        self.assertIn((talk.CLEAR, True), self.speech.asked)
        self.speech.asked, self.speech.fails = [], ""
        self.question(id="q2")
        await self.until(self.CLEAR)
        self.assertEqual([own for _, own in self.speech.asked], [True] * 5, "the next answer begins with the own voice")

    async def test_not_clear_twice_and_then_the_teacher(self):
        await self.begin(RIGHT)
        self.question()
        for turn in range(3):
            await self.until(self.CLEAR)
            self.assertEqual(len(self.source.asked[-1].before), 2 * turn, "another way: he knows what was not clear")
            self.tell(type="clear", question="q1", clear=False)
        got = await self.until(self.TEACHES)
        self.assertEqual([m["text"] for m in got if m["type"] == "sound" and m["question"]], [talk.TO_THE_TEACHER])
        self.assertEqual(self.passed_on, [("What does three x mean?", "s09", "not clear")])

    async def test_not_sure_goes_to_the_teacher_and_the_lesson_goes_on(self):
        await self.begin(reply(kind="another subject", sure=False))
        await self.until(self.TEACHES)
        self.question("Who will win tonight?")
        got = await self.until(self.TEACHES)
        answer = next(m for m in got if m["type"] == "answer")
        self.assertEqual((answer["sure"], answer["passed_on"], answer["about_lesson"]), (False, True, False))
        self.assertEqual([m["text"] for m in got if m["type"] == "sound" and m["question"]][-1], self.lesson.when_not_sure.say)
        self.assertEqual(self.passed_on, [("Who will win tonight?", "s09", "another subject")])

    async def test_more_questions_wait(self):
        await self.begin(RIGHT)
        self.question()
        self.question(id="q2", text="And what is x?")
        got = await self.until(self.CLEAR)
        self.assertIn("1 question waiting.", [m.get("say") for m in got])
        self.tell(type="clear", question="q1", clear=True)
        got = await self.until(self.CLEAR)
        self.assertEqual({m["question"] for m in got if m["type"] == "answer"}, {"q2"})
        self.assertNotIn("teaching", [m.get("now") for m in got])

    async def test_a_spoken_question(self):
        self.speech.hears = "What does 3x mean?"
        await self.begin(RIGHT)
        self.question("", sound="begins")
        self.up.put_nowait(bytes(3200))
        self.question("", sound="ends")
        got = await self.until(self.CLEAR)
        self.assertEqual(next(m["heard"] for m in got if m["type"] == "answer"), "What does 3x mean?")
        self.tell(type="clear", question="q1", clear=True)
        await self.until(self.TEACHES)
        self.speech.hears = ""
        self.question("", sound="begins", id="q2")
        self.question("", sound="ends", id="q2")
        got = await self.until(self.TEACHES)
        self.assertIn(talk.NOT_HEARD, [m.get("text") for m in got])
        self.assertEqual(self.passed_on, [])

    async def test_go_on_ends_an_answer(self):
        await self.begin(RIGHT)
        self.question()
        await self.until(self.CLEAR)
        self.tell(type="go_on")
        await self.until(self.TEACHES)
        self.question(id="q2")
        self.assertTrue([m for m in await self.until(self.CLEAR) if m["type"] == "answer"], "and the next question works")

    async def test_a_place_that_does_not_exist(self):
        await self.begin(RIGHT)
        self.tell(type="question", id="q1", at={"step": "s99"}, text="Why?")
        got = await self.until(lambda m: m["type"] == "problem")
        self.assertIn("s99", got[-1]["problem"]["say"])
