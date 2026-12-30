"""Sounds and words that come while Jarvis or Nancy speaks (owner, 30 December 2026: "the whole sentence is not completed ... and it takes noise").
The ear is a stand-in that writes what the test says; the real ear with real sounds was measured apart (docs/STATUS.md)."""
import time
import unittest

import numpy as np

from tests.test_brain_call import call
from uav_backend.conversation import _STOP_NOW, Turn, now
from uav_backend.speech import Transcript

ANSWER = "The Brisk syringe has a shelf life of four years. It is packed in a blister."


class Ear:
    def __init__(self):
        self.says, self.asked = Transcript(""), 0

    def transcribe(self, pcm, sr, **_):
        self.asked += 1
        return self.says


class SoundOverAnswer(unittest.TestCase):
    def setUp(self):
        self.conv, _, self.model, _ = call()
        self.ear = Ear()
        self.conv.stt = self.conv.local_stt = self.ear
        self.turn = turn = Turn(1)
        turn.said_text, turn.chunks_sent, turn.audio_done, turn.user_text = ANSWER, 2, True, "How long can I keep it?"
        turn.utter = np.zeros(16000, np.float32)
        turn.m["playback_started"] = now()
        self.conv.nancy_text = ANSWER
        self.conv.turn, self.conv.turn_seq = turn, 1
        self.conv.set_state("speaking")
        self.start = len(self.conv.ws.sent)
        self.addCleanup(setattr, self.conv, "closed", True)

    def kinds(self):
        return [m["type"] for m in self.conv.ws.sent[self.start:]]

    def until(self, check, seconds=4.0):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            time.sleep(0.02)
        return check()

    def begins(self, text, sure=-0.2, no_speech=0.05):
        self.ear.says = Transcript(text, sure, 1.0, no_speech)
        self.conv.audio.clear()
        self.conv.audio.append(np.full(16000, 0.01, np.float32))
        self.conv.audio_start_sample, self.conv.samples_in = 0, 16000
        self.conv.on_speech_start(1000)

    def ends(self, voiced_ms=900):
        self.conv.on_speech_end(15000, voiced_ms=voiced_ms)

    def sentence_over(self):
        """What the page reports when the sentence has been heard to its end."""
        self.conv.on_playback({"event": "ended", "turn_id": 1})

    def test_a_long_noise_does_not_stop_him(self):
        for text, sure, no_speech in (("", 0.0, 0.0), ("I sadly don't", -0.93, 0.35), ("Thank you.", -0.4, 0.3), ("[music]", -0.3, 0.2), ("you", -0.3, 0.1), ("We are here", -0.6, 0.7)):
            asked = self.ear.asked
            self.begins(text, sure, no_speech)
            self.assertTrue(self.until(lambda: self.ear.asked > asked + 1), text)  # looked twice while the sound went on
            ignored = self.turn.m.get("barge_ignored", 0)
            self.ends()
            self.assertTrue(self.until(lambda: self.turn.m.get("barge_ignored", 0) > ignored), text)
            self.assertIs(self.conv.turn, self.turn, text)
        self.assertNotIn("interrupt", self.kinds())
        self.assertNotIn("finish", self.kinds())

    def test_a_question_waits_until_the_sentence_is_said(self):
        self.begins("What are the codes of the Brisk syringe?")
        self.assertTrue(self.until(lambda: "finish" in self.kinds()))
        self.ends()
        time.sleep(0.3)
        self.assertFalse(self.turn.cancel.is_set())
        self.assertEqual(self.conv.turn_seq, 1)
        self.sentence_over()
        self.assertTrue(self.until(lambda: any(m["type"] == "table" and m["rows"][0][-1] == "QX7B5" for m in self.conv.ws.sent[self.start:])))
        self.assertNotIn("interrupt", self.kinds())
        self.assertEqual(self.kinds().count("finish"), 1)

    def test_a_short_question_too(self):
        self.begins("Which codes?")
        self.ends(300)
        self.assertTrue(self.until(lambda: "finish" in self.kinds()))
        self.sentence_over()
        self.assertTrue(self.until(lambda: self.conv.turn_seq == 2))
        self.assertNotIn("interrupt", self.kinds())

    def test_stop_stops_at_once(self):
        self.begins("Wait, wait a moment")
        self.assertTrue(self.until(self.turn.cancel.is_set, 2.0))  # while the caller still speaks
        self.assertIn("interrupt", self.kinds())

    def test_a_glance_never_cuts_the_welcome(self):
        """The welcome says that he is an AI avatar: "sorry?" or "no" over it does not end it."""
        class Quick(Ear):
            def glance(self, pcm):
                return "Stop.", 0.0
        self.conv.stt, self.turn.fallback = Quick(), "local_greeting"
        self.begins("Stop.")
        self.assertFalse(self.conv._glance(self.turn))
        self.assertIs(self.conv.turn, self.turn)
        self.turn.fallback = None
        self.assertTrue(self.conv._glance(self.turn))

    def test_words_before_he_is_heard_belong_to_the_question(self):
        del self.turn.m["playback_started"]
        self.begins("and the ten millilitre one")
        self.assertTrue(self.until(self.turn.cancel.is_set, 2.0))
        self.assertIsNotNone(self.conv.carry_audio)

    def test_his_echo_is_no_question(self):
        self.begins("It is packed to")  # the ear has only half of it
        self.assertTrue(self.until(lambda: self.ear.asked > 1))
        self.assertNotIn("finish", self.kinds())
        self.ear.says = Transcript("It is packed in a blister.", -0.1, 1.0, 0.0)
        self.ends()
        self.assertTrue(self.until(lambda: self.turn.m.get("barge_ignored")))
        self.assertIs(self.conv.turn, self.turn)

    def test_two_lines_over_one_sentence_are_one_question(self):
        self.begins("What are the codes")
        self.ends()
        self.assertTrue(self.until(lambda: len(self.conv.said_over) == 1))
        self.begins("of the Brisk syringe?")
        self.ends()
        self.assertTrue(self.until(lambda: len(self.conv.said_over) == 2))
        self.sentence_over()
        self.assertTrue(self.until(lambda: self.conv.turn_seq == 2))
        time.sleep(0.2)
        self.assertEqual(self.conv.turn_seq, 2)
        self.assertEqual(self.conv.said_over, [])

    def test_the_words_never_reach_the_log(self):
        lines = []
        self.conv.log = lines.append
        self.begins("My number is private")
        self.ends()
        self.assertTrue(self.until(lambda: any("words" in x for x in lines)))
        self.assertFalse(any("private" in x for x in lines))


class WhileHeListens(unittest.TestCase):
    def setUp(self):
        self.conv, _, self.model, _ = call()
        self.ear = Ear()
        self.conv.stt = self.conv.local_stt = self.ear
        self.conv.vad.speaker_db = -14.0
        self.addCleanup(setattr, self.conv, "closed", True)

    def line(self, text, db=-14.0, sure=-0.1, no_speech=0.05):
        """The last outcome after a line of the caller, None when it is answered."""
        self.ear.says = Transcript(text, sure, 1.0, no_speech)
        self.conv.cancel_turn(notify=False)
        self.conv.carry_audio = None
        start = len(self.conv.ws.sent)
        self.conv.start_turn(np.full(24000, 0.01, np.float32), now(), 1200, level_db=db)
        end = time.monotonic() + 4
        while time.monotonic() < end:
            new = self.conv.ws.sent[start:]
            done = [m["outcome"] for m in new if m["type"] == "metrics" and str(m.get("outcome")).startswith("ignored")]
            if done or any(m["type"] == "caption" and m["speaker"] == "avatar" and m["final"] for m in new):
                return done[-1] if done else None
            time.sleep(0.02)
        return "nothing happened"

    def test_the_caller_is_answered(self):
        self.assertIsNone(self.line("What are the codes of the Brisk syringe?"))
        self.assertIsNone(self.line("Is it sterile?", db=-20.0))  # a softer line of the same person

    def test_many_voices_in_the_room_are_no_question(self):
        self.assertEqual(self.line("I said that he was on the tunnel", sure=-0.99, no_speech=0.41), "ignored_noise")
        self.assertEqual(self.line("I'm Bethany", sure=-0.61, no_speech=0.41), "ignored_noise")

    def test_an_unclear_line_is_asked_again_by_the_small_ear_and_left_alone_by_the_large_one(self):
        self.assertIsNone(self.line("blorp snee waffa", sure=-0.9, no_speech=0.05))  # an accent the small ear does not get
        self.conv.stt = Ear()  # the one at the GPU
        self.conv.stt.says = Transcript("blorp snee waffa", -0.9, 1.0, 0.0)
        self.assertEqual(self.line("(the other ear)"), "ignored_noise")

    def test_somebody_else_in_the_room_is_no_question(self):
        self.assertEqual(self.line("and bring the boxes to the other house", db=-26.0), "ignored_far")

    def test_a_caller_who_has_moved_away_is_heard_the_second_time(self):
        self.assertEqual(self.line("Is it sterile?", db=-26.0), "ignored_far")
        self.assertIsNone(self.line("Is it sterile?", db=-26.0))

    def test_the_first_line_of_a_call_is_never_too_quiet(self):
        self.conv.vad.speaker_db = None
        self.assertIsNone(self.line("Is it sterile?", db=-30.0))


class Words(unittest.TestCase):
    def test_what_stops_at_once(self):
        for text in ("Stop.", "Okay, stop.", "Wait a moment", "No, the other one", "Jarvis, stop please", "Hold on", "Sorry, what was that?"):
            self.assertTrue(_STOP_NOW.match(text), text)
        for text in ("Stop cock price", "What is the wait time?", "Stopcocks, do you have them?", "Is there no other size?", "Another question"):
            self.assertFalse(_STOP_NOW.match(text), text)


if __name__ == "__main__":
    unittest.main()
