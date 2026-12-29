import unittest
from unittest.mock import patch
from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend.config import Settings
from uav_backend.llm import FixtureLLM
from uav_backend.sales_coaching import SKILLS
from uav_backend.local_sales_refs import practice_topic


class CoachingTests(unittest.TestCase):
    def test_all_eight_coaching_topics_on_real_turn_path(self):
        llm = CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local",sales_nancy=True))
        questions = ("How do I cold call?", "What is B2B discovery?", "Explain B2C sales.",
                     "What is a product demo?", "What is objection handling?",
                     "Explain sales negotiation.", "How do I close a deal?", "Explain sales follow-up.")
        for q, skill in zip(questions, SKILLS, strict=True):
            with self.subTest(question=q):
                turn = say(conv,stt,q)
                self.assertEqual(turn.llm.model,"local-sales-coaching")
                self.assertEqual(turn.reply_full,skill.reply)
                self.assertEqual(turn.chunks_sent,1)
        self.assertFalse(llm.calls)
        self.assertEqual({n for s in SKILLS for n in s.references}, {f"DS{i:02d}" for i in range(4,30)})

    def test_private_example_lookup_has_no_provider_or_raw_text(self):
        llm = CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local",sales_nancy=True))
        self.assertIsNone(practice_topic("What can UCXO do for retail?"))
        with patch("uav_backend.local_sales_refs.locate", return_value=("02", 132)) as lookup:
            with patch.dict("os.environ", {"SALES_FULL_REFERENCE_INDEX": "fixture-index"}):
                turn = say(conv,stt,"Find retail examples about refunds.")
            lookup.assert_called_once_with("fixture-index","refunds",practice="retail")
        self.assertIn("row 132",turn.reply_full)
        self.assertFalse(llm.calls)
        self.assertFalse(conv.history)

    def test_trained_coach_on_unseen_requests_through_call(self):
        from tests.train_nancy_live_coach import HOLD
        from uav_backend.sales_coaching import PRACTICE_REPLIES, PRACTICE_CLARIFY
        llm = CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local",sales_nancy=True))
        for expected, utterance in HOLD:
            with self.subTest(utterance=utterance):
                # a call of its own: a line that was heard before begins with "As I mentioned," (sales_flow.py)
                conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local",sales_nancy=True))
                turn = say(conv,stt,utterance)
                self.assertEqual(turn.llm.model,"local-trained-sales-coach")
                self.assertEqual(turn.reply_full,PRACTICE_REPLIES[expected])
                self.assertEqual(turn.chunks_sent,1)
        unclear = say(conv,stt,"Coach me on cooking fried rice.")
        self.assertEqual(unclear.reply_full,PRACTICE_CLARIFY)
        self.assertFalse(llm.calls)
        price = say(conv,stt,"Can UCXO connect to SAP, and what does UCXO cost?")
        self.assertEqual(price.llm.model,"local-sales-grounded")
        self.assertIn("can't confirm pricing or a live integration",price.reply_full)
        self.assertFalse(llm.calls)
