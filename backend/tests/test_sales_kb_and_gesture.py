import io
import hashlib
import unittest
from zipfile import ZipFile

from tests.preflight_sales_gesture import review
from uav_backend.sales_kb import AVATAR, COVERAGE, DEMO, FORMS, RECORDS, context, lookup
from uav_backend.sales_pilot import grounded_quick_fact


class SalesSourceTests(unittest.TestCase):
    def test_exact_sources_and_ordinary_miss(self):
        self.assertEqual(lookup("What is U C X O?"), (COVERAGE,))
        self.assertEqual(lookup("How do records work in UCXO?"), (RECORDS,))
        self.assertEqual(lookup("What is UAvatar-Live?", "What is UCXO?"), (AVATAR,))
        self.assertEqual(lookup("Where can I request a demo?"), (DEMO,))
        self.assertEqual(lookup("What is the weather today?"), ())
        self.assertEqual(lookup("Can it integrate?", "Tell me about UCXO"), (COVERAGE,))

    def test_source_specific_facts_and_sales_technique(self):
        self.assertEqual(lookup("What about digital forms?", "Tell me about UCXO"), (FORMS,))
        self.assertEqual(lookup("Where are my dental records?"), ())
        self.assertEqual(lookup("What are you CXO digital forms?"), (FORMS,))
        self.assertEqual(lookup("What is UAvatar-AI?"), (AVATAR,))
        self.assertIn("understand the tradeoff", context("It is too expensive."))
        self.assertNotIn("approval workflow automation", context("It is too expensive."))

    def test_quick_fact_does_not_match_a_mixed_or_uncertain_turn(self):
        high = dict(avg_logprob=-0.1, no_speech_prob=0.02)
        reply, source = grounded_quick_fact("What are UCXO digital forms?", **high)
        self.assertIn("digital forms", reply)
        self.assertEqual(source.id, FORMS.id)
        self.assertEqual(grounded_quick_fact("What is U Avatar AI?", **high)[1].id, AVATAR.id)
        self.assertIsNone(grounded_quick_fact("What are UCXO digital forms and are they free?", **high))
        self.assertIsNone(grounded_quick_fact("What are UCXO digital forms?", avg_logprob=-0.6, no_speech_prob=0.02))

    def test_price_and_integration_stay_unconfirmed(self):
        p = context("What is the price and does it integrate with SAP?")
        self.assertIn("I don't have confirmed pricing.", p)
        self.assertIn("I can't confirm a live integration.", p)
        self.assertNotIn("https://", p)


class GestureManifestTests(unittest.TestCase):
    def test_default_deny_and_group_split(self):
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("front.mp4", b"test bytes")
            z.writestr("angle.mp4", b"other test bytes")
        rows = []
        for i, name in enumerate(("front.mp4", "angle.mp4")):
            rows.append({"member":name,"capture_group":"capture_1","split":"train","scenario":"listening",
                         "angle":"front" if i == 0 else "45", "synthetic":False, "status":"cleared_for_training",
                         "permission_ref":"private_test", "ai_training_approval":True, "commercial_approval":True,
                         "same_character_motion_approval":True, "audio_and_likeness_approval":True,
                         "sha256":hashlib.sha256(b"test bytes" if i == 0 else b"other test bytes").hexdigest()})
        with ZipFile(buf) as z:
            self.assertEqual(review(z, [])["checked_cleared_clip_entries"], 0)
            self.assertEqual(review(z, rows)["paired_take_groups"], 1)
            self.assertFalse(review(z, rows)["all_scenarios_have_train_and_eval_pair"])
            with self.assertRaisesRegex(ValueError, "cannot cross"):
                review(z, [rows[0], dict(rows[1], split="eval")])
            with self.assertRaisesRegex(ValueError, "permission"):
                review(z, [dict(rows[0], ai_training_approval=False)])


if __name__ == "__main__":
    unittest.main()
