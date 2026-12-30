import json
import unittest
from unittest.mock import patch

import numpy as np

from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend.config import Settings
from uav_backend.llm import FixtureLLM
from uav_backend.live_avatar import StreamingAvatarClient
from uav_backend.sales_motion import CHANNELS, FACE_PROFILE, PROFILE, VOICE_RATE, MotionGate, choose_cue


class RecordingRigClient(StreamingAvatarClient):
    def __init__(self, hello):
        self.hello = hello
        self.messages = []
        self.sound_at, self.picture_at = {}, {}  # the notes of the metrics, as in the real one
    def _send(self, tag, data):
        self.messages.append((tag, data))


def supported():
    return {"fake": False, "motion_profile": PROFILE, "motion_channels": sorted(CHANNELS)}


class SalesMotionTests(unittest.TestCase):
    def test_semantic_cues_are_bounded_and_refusal_has_priority(self):
        self.assertEqual(choose_cue("How does it work?", "open", "open"), "neutral_explain")
        self.assertEqual(choose_cue("Too expensive.", "open", "open"), "price_objection")
        self.assertEqual(choose_cue("The price is fine, but please don't call.", "open", "open"),
                         "respect_refusal")
        self.assertEqual(choose_cue("I've decided to pass.", "open", "declined"), "respect_refusal")

    def test_requires_explicit_non_fixture_full_body_handshake(self):
        for hello in (None, {}, dict(supported(), fake=True), dict(supported(), motion_profile="wrong"),
                      dict(supported(), motion_channels=["face","torso","left_hand"]),
                      dict(supported(), motion_channels=[[]])):
            with self.subTest(hello=hello):
                client = RecordingRigClient(hello)
                client.begin_sales_motion(4, "neutral", "price_objection")
                self.assertEqual(json.loads(client.messages[0][1]), {"turn":4, "emotion":"neutral"})
        client = RecordingRigClient(supported())
        client.begin_sales_motion(4, "neutral", "made_up")
        self.assertNotIn("motion", json.loads(client.messages[-1][1]))

    def test_grounded_turn_sends_only_cue_id_before_audio(self):
        llm=CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        rig=RecordingRigClient(supported())
        conv.avatar=rig
        say(conv, stt, "Could you confirm the UCXO price today?")
        rendered=[(tag,p) for tag,p in rig.messages if tag in {b"B",b"A",b"E"}]
        self.assertEqual([tag for tag,_ in rendered], [b"B",b"A",b"E"])
        begin=json.loads(rendered[0][1])
        self.assertEqual(begin["motion"], {"profile": PROFILE, "cue":"price_objection"})
        self.assertNotIn(b"UCXO", rendered[0][1])
        self.assertFalse(llm.calls)

    def test_face_worker_does_not_require_hand_or_torso_training(self):
        hello = {"fake": False, "motion_profile": FACE_PROFILE, "motion_channels": ["facial_idle", "audio_lips"]}
        client = RecordingRigClient(hello)
        client.begin_sales_motion(1, "neutral", "price_objection")
        self.assertEqual(json.loads(client.messages[0][1])["motion"]["profile"], FACE_PROFILE)
        llm = CaptureLLM(FixtureLLM())
        conv, stt = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        conv.avatar = client
        seen = []
        def timed(text, cancel=None, *, rate_scale):
            seen.append(rate_scale)
            return np.zeros(2400, dtype=np.float32), 0.
        conv.tts.synthesize_styled = timed
        conv.tts.synthesize_cancelable = lambda text, cancel=None: timed(text, cancel, rate_scale=1.0)
        say(conv, stt, "Could you confirm the UCXO price today?")
        self.assertEqual(seen, [VOICE_RATE["price_objection"]])
        self.assertEqual(seen, [1.0])  # an objection is not answered in a slower voice (docs/NANCY_SALES_DELIVERY_STYLE.md)
        with patch.dict(VOICE_RATE, price_objection=0.96):  # a rate that is set still reaches the voice, with a real face only
            say(conv, stt, "Could you confirm the UCXO price today?")
            self.assertEqual(seen[-1], 0.96)
            client.hello["fake"] = True
            say(conv, stt, "Could you confirm the UCXO price today?")
            self.assertEqual(seen[-1], 1.0)

    def test_cancel_before_or_after_begin_does_not_revive_old_turn(self):
        gate=MotionGate()
        gate.cancel(2)
        self.assertFalse(gate.begin(2, "price_objection"))
        self.assertTrue(gate.begin(3, "price_objection"))
        gate.cancel(2)
        self.assertEqual(gate.cue_for(3), "price_objection")
        gate.cancel(3)
        self.assertIsNone(gate.cue_for(3))
        self.assertTrue(gate.begin(4, "respect_refusal"))
        gate.finished(4)
        self.assertFalse(gate.begin(4, "neutral_explain"))
        self.assertIsNone(gate.cue_for(4))
        self.assertFalse(gate.begin(5, []))

