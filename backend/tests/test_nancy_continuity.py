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

    def _speaking(self, conv, said="UCXO helps manage business workflows."):
        """Nancy is audibly mid-reply; the caller's audio buffer holds one second of sound."""
        turn = Turn(1)
        turn.said_text, turn.chunks_sent = said, 1
        turn.m["playback_started"] = now()
        conv.turn, conv.turn_seq = turn, 1
        conv.set_state("speaking")
        conv.audio.clear()
        conv.audio.append(np.full(16000, 0.01, dtype=np.float32))
        conv.audio_start_sample, conv.samples_in = 0, 16000
        return turn

    @staticmethod
    def _until(check, timeout=5.0):
        import time
        end = time.monotonic() + timeout
        while not check() and time.monotonic() < end:
            time.sleep(0.02)
        return check()

    @staticmethod
    def _fill(conv):
        conv.audio.clear()
        conv.audio.append(np.full(16000, 0.01, dtype=np.float32))
        conv.audio_start_sample, conv.samples_in = 0, 16000

    def _short_sound(self, conv, stt, text, turn):
        """A short caller sound while Nancy talks; returns once the check (off the audio thread) is done."""
        before = turn.m.get("barge_ignored", 0)
        self._fill(conv)  # each endpoint clears the buffer; every sound needs its own audio
        stt.text = text
        conv.on_speech_start(1000)
        conv.on_speech_end(9000, voiced_ms=300)
        self._until(lambda: turn.cancel.is_set() or turn.m.get("barge_ignored", 0) > before)

    def test_backchannel_or_cough_does_not_cut_nancy_off(self):
        """Owner, 2026-12-23: replies were cut off mid-sentence. "Mm-hmm" or a cough must not stop her."""
        conv, stt, _ = self.make_local()
        turn = self._speaking(conv)
        for text in ("Mm-hmm.", "Yeah.", "Okay.", ""):
            self._short_sound(conv, stt, text, turn)
            self.assertFalse(turn.cancel.is_set(), text)
            self.assertIs(conv.turn, turn)
        self.assertFalse(any(x.get("type") == "interrupt" for x in conv.ws.sent))
        self.assertEqual(turn.m.get("barge_ignored"), 4)

    def test_words_or_long_speech_still_stop_nancy(self):
        import time
        from uav_backend.conversation import BARGE_CONFIRM_S
        conv, stt, _ = self.make_local()
        turn = self._speaking(conv)
        self._short_sound(conv, stt, "Stop.", turn)
        self.assertTrue(turn.cancel.is_set())
        self.assertTrue(any(x.get("type") == "interrupt" for x in conv.ws.sent))
        conv2, _, _ = self.make_local()
        turn2 = self._speaking(conv2, said="Would you like me to go a bit deeper?")
        conv2.on_speech_start(1000)  # the caller keeps talking past the confirm window
        time.sleep(BARGE_CONFIRM_S / 2)
        self.assertFalse(turn2.cancel.is_set())  # not yet: it could still be "mm-hmm"
        self.assertTrue(self._until(turn2.cancel.is_set))
        conv3, stt3, _ = self.make_local()
        turn3 = self._speaking(conv3, said="Would you like me to go a bit deeper?")
        self._short_sound(conv3, stt3, "Yes.", turn3)  # an answer to her question, not a backchannel
        self.assertTrue(turn3.cancel.is_set())

    def test_welcome_is_not_cut_off_and_words_over_it_are_answered_after(self):
        """Owner, 2026-12-23: the welcome showed in the transcript but was never heard (cut off at call start)."""
        import time
        from uav_backend.conversation import BARGE_CONFIRM_S
        conv, stt, _ = self.make_local()
        turn = self._speaking(conv, said="Hello! Thanks for stopping by. I'm Nancy, UBOSS's AI sales avatar. "
                                         "What would you like to know?")
        turn.fallback = "local_greeting"
        conv.set_state("thinking")  # not audible yet: the old code cut it off here at once
        for text in ("Hello?", "Hi Nancy.", "Mm-hmm.", "Yes.", ""):
            self._short_sound(conv, stt, text, turn)
            self.assertFalse(turn.cancel.is_set(), text)
        self._fill(conv)
        conv.on_speech_start(1000)  # long speech, or an echo the browser did not cancel yet
        time.sleep(BARGE_CONFIRM_S + 0.2)
        self.assertFalse(turn.cancel.is_set())
        stt.text = "I want to know about UCXO."
        conv.on_speech_end(9000, voiced_ms=900)
        self.assertTrue(self._until(lambda: turn.m.get("words_over_welcome")))
        self.assertFalse(turn.cancel.is_set())  # she finishes the welcome first
        self.assertEqual(conv.turn_seq, 1)
        with conv.lock:
            conv.turn = None  # the welcome ends
        self.assertTrue(self._until(lambda: conv.turn_seq == 2))  # then the caller's words are answered
        self.assertFalse(any(x.get("type") == "interrupt" for x in conv.ws.sent))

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


if __name__ == "__main__":
    unittest.main()
