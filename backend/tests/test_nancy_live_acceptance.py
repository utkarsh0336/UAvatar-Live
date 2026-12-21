import unittest
from tests.nancy_live_acceptance import review, SCENARIOS


def synthetic_gate_input():
    # Pure contract unit-test data, never persisted as real acceptance evidence.
    return {"mode":"real_live_video","fixture":False,"motion_profile":"nancy-sales-face-v1",
            **dict.fromkeys(("source_rights_verified","fixed_nancy_identity","verified_heldout_motion",
            "identity_review_pass","gesture_review_pass","natural_lips_review_pass",
            "verified_heldout_face_expression","speaking_style_review_pass","natural_hands_torso_review_pass"), True),
            "scenarios":dict.fromkeys(SCENARIOS,True),"first_audio_ms":[990]*20,
            "stop_ms":[230]*10,"fps":[25]*4,"abs_av_ms":[80]*20}


class MotionAcceptanceGateTests(unittest.TestCase):
    def test_synthetic_contract_boundary_only(self):
        self.assertTrue(review(synthetic_gate_input())["motion_acceptance_pass"])
        self.assertFalse(review({**synthetic_gate_input(),"fixture":True})["motion_acceptance_pass"])
        self.assertFalse(review({**synthetic_gate_input(),"mode":"video_rehearsal"})["motion_acceptance_pass"])

    def test_no_rights_drift_errors_or_insufficient_sample(self):
        for changes in ({"source_rights_verified":False},{"identity_review_pass":False},{"speaking_style_review_pass":False},
                        {"natural_hands_torso_review_pass":False},{"motion_profile":"legacy"},
                        {"gesture_review_pass":False},{"first_audio_ms":[990]*19},
                        {"first_audio_ms":[1001]*20},{"stop_ms":[230]*9+[251]},
                        {"fps":[25,25,25,24.99]},{"abs_av_ms":[101]*20},
                        {"fps":[25,25,25,float("nan")]},{"scenarios":{}}):
            with self.subTest(changes=changes):
                self.assertFalse(review({**synthetic_gate_input(),**changes})["motion_acceptance_pass"])

