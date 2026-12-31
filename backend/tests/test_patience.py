"""How long the caller may think before he is answered (patience.py), and that the call keeps to it. The real ear with real pauses: tests/turns_by_ear.py."""
import time
import unittest

import numpy as np

from tests.test_brain_call import call
from tests.test_sound_over_answer import Ear
from uav_backend.patience import MAYBE, OPEN, WHOLE, patience
from uav_backend.speech import Transcript

IN_THE_AIR = """I want to know about
We use gloves, what is the
I need it for a child, can you
can you tell me
What is the shelf life of the
So the thing...
My question is...
um
I was wondering if...
Do you have
Which sizes of
I am looking for something to
What is the difference between
How long can I
Where is your
Uh, let me think.
Okay, so
Who is
We are a hospital in Delhi and...
Can I?
Actually...
Yes, and
Well, you know,
I would like
Maybe you can.
Could you please
What happens if
Because...
I think
What does the
If I order today.
Does the software
The other thing.
Sorry, I mean
I need gloves, masks,
And also""".split("\n")
PERHAPS = """I have a question.
I have one more question.
Which certificates?
How many?
How is the syringe?
We need syringes.
I am calling from a hospital.
It is for my father.
Do you make tubes for""".split("\n")[:-1]
SAID = """What is the shelf life of the insulin syringe?
I wanted to ask about the IV cannula, which sizes does it come in?
Wait. Is the suction catheter sterile?
I have a question. How long can I keep it?
Who is the managing director?
What do you make?
What is it for?
Where are you from?
Who do you work for?
What are you waiting for?
What material is it made of?
Which certificates do you have?
What does it do?
Is it sterile?
Tell me more.
Tell me about the company.
Thank you.
Okay, thank you.
Yes, please.
Yes.
No.
Hello.
Good morning.
Goodbye.
How are you?
How much is it?
How much?
Why?
What is that?
Who are you?
That is all, thank you.
Can you repeat that?
Can you hear me?
Do you export to Europe?
Yes, we do.
Yes, it is.
How big is it?
Do you know what it is?
Stop.
Really?
Is it safe for children?
What is UCXO?""".split("\n")


class Words(unittest.TestCase):
    def test_a_line_that_stops_in_the_air_gets_time(self):
        for line in IN_THE_AIR:
            self.assertEqual(patience(line), OPEN, line)

    def test_a_line_that_often_goes_on_gets_a_little(self):
        for line in PERHAPS:
            self.assertEqual(patience(line), MAYBE, line)

    def test_a_whole_question_waits_for_nothing(self):
        for line in SAID:
            self.assertEqual(patience(line), WHOLE, line)

    def test_the_name_of_a_product_is_no_question(self):
        name = lambda t: t.replace("insulin syringe", "it now")  # noqa: E731
        self.assertEqual(patience("is the insulin syringe", name), OPEN)
        self.assertEqual(patience("Is the insulin syringe sterile?", name), WHOLE)

    def test_no_mark_at_the_end(self):
        self.assertEqual(patience("How much does it cost"), MAYBE)
        self.assertEqual(patience("How much does it cost?"), WHOLE)
        self.assertEqual(patience("yes please"), WHOLE)

    def test_nobody_waits_longer_than_said(self):
        self.assertTrue(WHOLE == 0 < 0.6 < MAYBE < OPEN <= 2.5)


class InTheCall(unittest.TestCase):
    def setUp(self):
        self.conv, *_ = call()
        self.ear = Ear()
        self.conv.stt = self.conv.local_stt = self.ear
        self.addCleanup(setattr, self.conv, "closed", True)

    def says(self, text, sure=-0.2, no_speech=0.05):
        """A line that ended 0.6 s ago; returns when its first sound went out, None if it did not within 3 s."""
        self.ear.says, begin = Transcript(text, sure, 1.0, no_speech), len(self.conv.ws.sent)
        t0 = time.perf_counter()
        self.conv.start_turn(np.full(16000, 0.01, np.float32), t0 - 0.6, 900)
        self.turn = self.conv.turn
        while time.perf_counter() - t0 < 3:
            if self.turn.chunks_sent:
                return time.perf_counter() - t0 + 0.6
            time.sleep(0.01)

    def kinds(self):
        return [m["type"] for m in self.conv.ws.sent]

    def test_it_waits_as_long_as_the_words_say(self):
        self.assertLess(self.says("What do you make?"), 1.2)
        self.setUp()
        self.assertGreater(self.says("I want to know about"), OPEN - 0.05)
        self.assertAlmostEqual(self.turn.m["unfinished_hold_s"], 1.8, delta=0.1)  # measured, so a busy computer moves it a little

    def test_the_way_to_the_caller_counts_as_waiting(self):
        """With a live face the answer is heard long after it is sent: who goes on before that is caught, so it may leave earlier."""
        self.conv.ways = [2.2, 1.9, 1.8]  # the shortest counts
        self.assertAlmostEqual(self.conv.head_start(), 1.3)
        self.assertLess(self.says("Which certificates?"), 1.2)
        self.setUp()
        self.conv.ways = [1.3]
        self.assertTrue(OPEN - 0.85 < self.says("I want to know about") < OPEN - 0.3)

    def test_who_goes_on_before_he_hears_the_answer_is_caught(self):
        self.conv.ways = [1.8]
        for line, heard, caught in (("Do I need a", False, True), ("Which certificates?", False, True), ("Which certificates?", True, False), ("What do you make?", False, False)):
            self.assertIsNotNone(self.says(line), line)
            first = self.turn
            if heard:
                self.conv.on_playback({"type": "playback", "event": "started", "turn_id": first.turn_id})
            self.conv.on_speech_start(self.conv.samples_in)
            self.assertEqual(first.cancel.is_set(), caught, (line, heard))  # the others: only words stop him (_confirm_barge)
            if caught:
                self.assertEqual(first.m["outcome"], "merged_into_next")
                self.assertEqual(len(self.conv.carry_audio[0]), 16000)
                self.assertFalse(self.conv.onset_near_nancy)
            self.setUp()
            self.conv.ways = [1.8]

    def test_the_ear_stays_open_until_the_answer_is_heard(self):
        self.conv.ways = [1.8]
        self.says("What do you make?")
        self.assertTrue(self.conv.vad.strict)  # a whole question: only a clear voice counts from now on
        self.setUp()
        self.conv.ways = [1.8]
        self.says("Which certificates?")
        self.assertEqual((self.conv.state, self.conv.vad.strict), ("speaking", False))
        self.conv.on_playback({"type": "playback", "event": "started", "turn_id": self.turn.turn_id})
        self.assertTrue(self.conv.vad.strict)

    def test_noise_does_not_take_it_back_for_ever(self):
        from uav_backend.conversation import TAKEN_BACK
        self.conv.ways = [1.8]
        for n in range(TAKEN_BACK + 1):
            self.assertIsNotNone(self.says("Which certificates?"))
            self.conv.on_speech_start(self.conv.samples_in)
            self.assertEqual(self.turn.cancel.is_set(), n < TAKEN_BACK, n)
        self.conv.on_playback({"type": "playback", "event": "started", "turn_id": self.turn.turn_id})
        self.assertEqual(self.conv.taken_back, 0)

    def test_without_a_face_nothing_leaves_earlier(self):
        self.assertEqual(self.conv.head_start(), 0)  # nothing was heard yet
        self.conv.ways = [0.4, 1.9]
        self.assertEqual(self.conv.head_start(), 0)

    def test_the_way_is_measured(self):
        for _ in range(5):
            self.says("What do you make?")
            time.sleep(0.1)
            self.conv.on_playback({"type": "playback", "event": "started", "turn_id": self.turn.turn_id})
        self.assertEqual(len(self.conv.ways), 3)
        self.assertTrue(all(0.05 < w < 1 for w in self.conv.ways), self.conv.ways)

    def test_a_question_back_waits_a_little(self):
        self.assertTrue(MAYBE - 0.05 < self.says("What is the shelf life?") < OPEN)

    def test_he_goes_on_and_no_word_is_lost(self):
        self.ear.says = Transcript("Can you tell me", -0.2, 1.0, 0.05)
        self.conv.start_turn(np.full(16000, 0.01, np.float32), time.perf_counter() - 0.6, 900)
        first = self.conv.turn
        time.sleep(0.5)
        self.assertEqual(self.conv.state, "listening")  # the face listens on
        self.conv.on_speech_start(self.conv.samples_in)
        self.assertTrue(first.cancel.is_set())
        self.assertEqual(first.chunks_sent, 0)
        self.assertEqual(len(self.conv.carry_audio[0]), 16000)  # his first words come before the next ones
        self.assertNotIn("caption", self.kinds())

    def test_the_mood_comes_with_the_words(self):
        for text, mood in (("Thank you so much!", "glad"), ("The box arrived broken.", "serious"), ("What do you make?", "neutral")):
            self.setUp()
            self.says(text)
            self.assertEqual([m["mood"] for m in self.conv.ws.sent if m["type"] == "mood"], [mood], text)
            self.assertLess(self.kinds().index("mood"), self.kinds().index("caption"), text)

    def test_the_mood_comes_before_he_has_finished(self):
        self.ear.says = Transcript("Hello, how are you?", -0.2, 1.0, 0.05)
        self.conv.start_turn(np.full(16000, 0.01, np.float32), time.perf_counter(), 900, spec_sample=16000)
        time.sleep(0.3)
        self.assertEqual([m["mood"] for m in self.conv.ws.sent if m["type"] == "mood"], ["glad"])
        self.assertNotIn("caption", self.kinds())
        self.conv.drop_speculative()

    def test_no_mood_for_a_noise_or_his_echo(self):
        for text, sure, no_speech, echo in (("", 0.0, 0.0, False), ("I sadly don't", -1.3, 0.6, False), ("It is packed in a blister.", -0.1, 0.0, True)):
            self.setUp()
            if echo:
                self.conv.nancy_text = "It is packed in a blister."
                self.conv.onset_near_nancy = True
            self.ear.says = Transcript(text, sure, 1.0, no_speech)
            self.conv.start_turn(np.full(16000, 0.01, np.float32), time.perf_counter() - 0.6, 900)
            time.sleep(0.3)
            self.assertNotIn("mood", self.kinds(), text)

    def test_asked_for_a_moment(self):
        self.assertIsNotNone(self.says("One minute please."))  # "Of course, take your time."
        self.setUp()
        self.conv.onset_near_nancy = True
        self.assertIsNone(self.says("Wait."))  # said over an answer: he is silent


class AShortWordFirst(unittest.TestCase):
    """"Let me see." only when the answer of the language model is late."""

    def talk(self, first_after, fails=False, face=None):
        from uav_backend.conversation import Turn
        from uav_backend.llm import LLMError
        conv, *_ = call()
        self.addCleanup(setattr, conv, "closed", True)
        conv.live_avatar = face
        said = []

        def answer():
            time.sleep(first_after)
            if fails:
                raise LLMError("no answer")
            yield "Cats rest to save strength."
            yield "So do lions."

        turn = Turn(1)
        turn.m["speech_end"] = time.perf_counter() - 0.7
        conv.brain.free = lambda *_: answer()
        conv.speak_stream = lambda turn, reply, sentences=None, spoken=None: said.extend(sentences)
        conv.brain_turn(turn, "Why do cats sleep so long every day?")
        return said, conv.brain.leads, conv.brain.failed()

    def test_an_answer_in_time_has_none(self):
        self.assertEqual(self.talk(0.1)[0], ["Cats rest to save strength.", "So do lions."])

    def test_a_late_answer_has_one(self):
        said, leads, _ = self.talk(1.2)
        self.assertIn(said[0], leads)
        self.assertEqual(said[1:], ["Cats rest to save strength.", "So do lions."])

    def test_a_model_that_fails_is_still_said(self):
        self.assertEqual(len(self.talk(0.1, fails=True)[0]), 1)
        said, leads, _ = self.talk(1.0, fails=True)
        self.assertIn(said[0], leads)
        self.assertEqual(len(said), 2)

    def test_none_in_a_video_call(self):
        self.assertEqual(self.talk(1.2, face=object())[0], ["Cats rest to save strength.", "So do lions."])


class GlanceEar(Ear):
    quick = ("", 0.0)

    def glance(self, audio):
        return self.quick


class AtAGlance(unittest.TestCase):
    """The quick look at a short word over an answer."""

    def over(self, quick, full, silent=3):
        from uav_backend.conversation import Turn, now
        conv, *_ = call()
        self.addCleanup(setattr, conv, "closed", True)
        ear = GlanceEar()
        ear.quick, ear.says = quick, Transcript(full, -0.2, 1.0, 0.05)
        conv.stt = conv.local_stt = ear
        turn = Turn(1)
        turn.said_text = conv.nancy_text = "The Brisk syringe has a shelf life of four years."
        turn.chunks_sent, turn.audio_done, turn.utter = 1, True, np.zeros(16000, np.float32)
        turn.m["playback_started"] = now()
        conv.turn, conv.turn_seq = turn, 1
        conv.set_state("speaking")
        conv.audio.append(np.full(16000, 0.01, np.float32))
        conv.audio_start_sample, conv.samples_in = 0, 16000
        conv.on_speech_start(9000)
        conv.vad.in_speech, conv.vad.silent_run, conv.vad.last_voiced_end = True, silent, 15000
        t0 = time.perf_counter()
        conv.vad.feed = lambda pcm: []
        conv.on_audio(np.zeros(320, "<i2").tobytes())
        while time.perf_counter() - t0 < 1.0 and not turn.cancel.is_set():
            time.sleep(0.01)
        return turn.cancel.is_set() and time.perf_counter() - t0

    def test_stop_stops_before_the_line_is_over(self):
        for word in ("Stop.", "Wait", "No, no.", "Hold on."):
            self.assertTrue(0 < self.over((word, -0.5), word) < 0.3, word)
        self.assertTrue(0 < self.over(("Wait", -1.4), "Wait.") < 0.3)  # nothing else sounds like it

    def test_only_such_a_word_and_only_a_sure_one(self):
        for quick in (("Mm-hmm.", -0.2), ("Okay.", -0.1), ("What about the price?", -0.1), ("the", -4.0), ("Stop.", -2.0), ("No", -1.4), ("Stopcock", -0.2), ("", 0.0)):
            self.assertFalse(self.over(quick, "Okay."), quick)


if __name__ == "__main__":
    unittest.main()
