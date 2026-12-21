import unittest

import numpy as np

from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend.config import Settings
from uav_backend.conversation import Turn, now
from uav_backend.llm import FixtureLLM
from uav_backend.sales_pilot import everyday_definition
from uav_backend.speech import SentenceChunker


class NancyContinuity(unittest.TestCase):
    def make_local(self):
        llm = CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        return conv, stt, llm

    def test_early_audible_barge_in_drops_old_utterance_and_defines_the_new_word(self):
        conv, stt, llm = self.make_local()
        turn = Turn(1)
        turn.utter = np.zeros(16000, dtype=np.float32)
        turn.user_text = "What is UAvatar-Live?"
        turn.spoken_text.append("UAvatar AI is a digital avatar.")
        turn.chunks_sent = 1
        turn.m["playback_started"] = now()
        conv.turn, conv.turn_seq = turn, 1
        conv.cancel_turn(notify=True, reason="barge_in")
        self.assertTrue(turn.cancel.is_set())
        self.assertIsNone(conv.carry_audio)
        self.assertTrue(any(x.get("type") == "interrupt" for x in conv.ws.sent))
        say(conv, stt, "What is avatar?")
        self.assertFalse(llm.calls)
        self.assertTrue(any("your character in a video game" in x.get("text", "") for x in conv.ws.sent))

    def test_before_playback_original_speech_is_still_preserved(self):
        conv, _, _ = self.make_local()
        turn = Turn(1)
        turn.utter = np.zeros(16000, dtype=np.float32)
        conv.turn = turn
        conv.cancel_turn(notify=True, reason="barge_in")
        self.assertIsNotNone(conv.carry_audio)

    def test_sentence_is_not_split_at_short_comma_or_word_boundary(self):
        c = SentenceChunker(sentence_first=True)
        self.assertEqual(c.feed("For a simple example, think of your character in a"), [])
        self.assertEqual(c.feed(" game. "), ["For a simple example, think of your character in a game."])
        self.assertEqual(c.feed("That's an avatar."), [])
        self.assertEqual(c.flush(), ["That's an avatar."])

    def test_general_definition_is_not_a_catch_all(self):
        args = {"avg_logprob": -.1, "no_speech_prob": .01}
        self.assertIn("digital representation", everyday_definition("What does avatar mean?", **args))
        self.assertIsNone(everyday_definition("What is an avatar in Hinduism?", **args))
        self.assertIsNone(everyday_definition("What is UAvatar-Live?", **args))
