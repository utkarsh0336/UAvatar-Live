"""Runnable CPU-only rehearsal through Conversation; typed lines and stubbed speech/playout."""
from __future__ import annotations

import argparse
import json
import unittest
from types import SimpleNamespace

import numpy as np
from dataclasses import replace

from uav_backend.config import Settings
from uav_backend.llm import make_llm
from uav_backend.sales_pilot import COPY, OVERVIEW, PilotSpeechCache, UBOSS_OVERVIEW, UAVATAR_OVERVIEW
from uav_backend.server import App
from tests.sales_eval import make_conv, say

SETTINGS = Settings(llm_provider="sales-pilot-local", sales_nancy=True)
SCRIPT = [
    "What does UCXO do for supplier approvals?",
    "What does it cost, and can it integrate with SAP?",
    "We are interested in exploring the approval workflow.",
    "Yes, that sounds useful.",
    "Actually, no meeting, thanks.",
    "Can you confirm pricing now?",
]


def run_line(conv, stt, visitor, *, heard=True):
    turn = say(conv, stt, visitor, heard=heard)
    finals = [e for e in conv.ws.sent if e.get("type") == "caption" and e.get("speaker") == "avatar"
              and e.get("turn_id") == turn.turn_id and e.get("final")]
    if len(finals) != 1:
        raise AssertionError(f"expected one final reply, got {len(finals)}")
    return {"visitor": visitor, "nancy": finals[0]["text"], "source": finals[0].get("source"),
            "stage": conv.meeting.stage}


class LocalSalesTests(unittest.TestCase):
    def session(self, llm=None):
        return make_conv(llm or make_llm(SETTINGS), settings=replace(SETTINGS))

    def test_scenario(self):
        c, s = self.session()
        log = [run_line(c, s, q) for q in SCRIPT]
        self.assertEqual([x["stage"] for x in log], ["open", "open", "offered", "accepted", "declined", "declined"])
        self.assertEqual(log[0]["source"], vars(OVERVIEW))
        self.assertNotIn(OVERVIEW.id, log[0]["nancy"])
        self.assertIn("Which approval step", log[0]["nancy"])
        self.assertIn("can't confirm pricing", log[1]["nancy"])
        self.assertIn("can't book", log[3]["nancy"])
        self.assertTrue(all(x["source"] is None for x in log[1:]))
        self.assertTrue(all("?" not in x["nancy"] for x in log[4:]))

    def test_interrupted_offer_is_not_accepted(self):
        c, s = self.session()
        result = run_line(c, s, SCRIPT[2], heard=False)
        self.assertEqual(result["stage"], "open")
        turn = c.turn.turn_id
        c.on_playback({"type": "playback", "event": "started", "turn_id": turn})
        c.turn.m["playback_started"] -= 5
        c.cancel_turn(True, "barge_in")
        c.on_playback({"type": "playback", "event": "ended", "turn_id": turn})
        self.assertEqual(len(c.history), 2)
        self.assertEqual(c.history[-1]["content"], "[Reply interrupted; delivery uncertain.]")
        self.assertEqual(run_line(c, s, SCRIPT[3])["stage"], "open")
        self.assertEqual(run_line(c, s, SCRIPT[4])["stage"], "declined")

    def test_accepted_meeting_does_not_override_new_price_objection(self):
        c, s = self.session()
        self.assertEqual(run_line(c, s, SCRIPT[2])["stage"], "offered")
        self.assertEqual(run_line(c, s, SCRIPT[3])["stage"], "accepted")
        result = run_line(c, s, "That sounds too expensive for us.")
        self.assertEqual(result["nancy"], COPY["price"])
        self.assertEqual(result["stage"], "accepted")
        self.assertIsNone(result["source"])

    def test_withdrawal_and_price_question_in_one_turn(self):
        c, s = self.session()
        run_line(c, s, SCRIPT[2])
        run_line(c, s, SCRIPT[3])
        result = run_line(c, s, "No meeting, thanks. Are there any discounts?")
        self.assertEqual(result["stage"], "declined")
        self.assertEqual(result["nancy"], COPY["declined_price"])
        self.assertIsNone(result["source"])
        followup = run_line(c, s, "What does UAvatar do?")
        self.assertEqual(followup["stage"], "declined")
        self.assertEqual(followup["source"], vars(UAVATAR_OVERVIEW))

    def test_parallel_session_state_isolated(self):
        shared = make_llm(SETTINGS)
        a, sa = self.session(shared)
        b, sb = self.session(shared)
        self.assertEqual(run_line(a, sa, SCRIPT[2])["stage"], "offered")
        self.assertEqual(run_line(b, sb, SCRIPT[3])["stage"], "open")
        self.assertEqual(run_line(a, sa, SCRIPT[3])["stage"], "accepted")
        self.assertEqual(run_line(b, sb, SCRIPT[0])["stage"], "open")

    def test_no_gpu_mode_can_never_construct_providers(self):
        for overrides in ({"deploy_mode": "hosted"}, {"host": "0.0.0.0"}, {"sales_nancy": False},
                          {"whisper_device": "cuda"}, {"live_gpu": "runpod"}, {"live_avatar": "musetalk"},
                          {"live_speech_port": 8791}, {"video_renderer": "infinitetalk"}):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(ValueError, "CPU speech"):
                App(replace(SETTINGS, **overrides))

    def test_unsupported_claims_are_not_cited(self):
        c, s = self.session()
        for q in ("Is UCXO certified for electronic signatures?", "What is the UCXO price?",
                  "Does UCXO support regulated healthcare workflows?"):
            with self.subTest(q=q):
                result = run_line(c, s, q)
                self.assertIsNone(result["source"])
                self.assertTrue("don't have a verified answer" in result["nancy"] or
                                result["nancy"] == COPY["price"])

    def test_no_implicit_download_and_no_invite_from_negative_interest(self):
        with self.assertRaisesRegex(ValueError, "no automatic downloads"):
            App(SETTINGS)
        c, s = self.session()
        result = run_line(c, s, "I don't want to explore the workflow.")
        self.assertEqual(result["stage"], "open")
        self.assertNotIn("sales team", result["nancy"])

    def test_cache_contains_only_fixed_first_chunks_and_does_not_mutate(self):
        class CountingSpeech:
            sample_rate = 24000
            def __init__(self):
                self.calls = []
            def synthesize(self, text):
                self.calls.append(text)
                return np.ones(12, dtype=np.float32)

        tts = CountingSpeech()
        c = PilotSpeechCache(tts)
        n = len(tts.calls)
        self.assertLessEqual(n, 2 * len(COPY))
        for chunk in list(c.first_chunks):
            self.assertFalse(c.synthesize(chunk).flags.writeable)
        self.assertEqual(len(tts.calls), n)
        c.synthesize("Novel local speech.")
        c.synthesize("Novel local speech.")
        self.assertEqual(len(tts.calls), n + 2)
        self.assertNotIn("Novel local speech.", c.first_chunks)

    def test_hosted_prewarm_does_not_block_startup(self):
        """Hosted: the server serves at once while the speech cache fills in the background."""
        import threading
        gate = threading.Event()

        class SlowSpeech:
            sample_rate = 24000
            def synthesize(self, text):
                gate.wait(5)
                return np.ones(12, dtype=np.float32)

        c = PilotSpeechCache(SlowSpeech(), ["One line.", "Two lines."], whole_reply=True, background=True)
        self.assertFalse(c.ready.is_set())  # constructed without waiting for synthesis
        gate.set()
        self.assertTrue(c.ready.wait(5))
        self.assertEqual(set(c.first_chunks), {"One line.", "Two lines."})
        self.assertTrue(PilotSpeechCache(SlowSpeech(), ["One line."]).ready.is_set())  # local: filled first

    def test_non_sales_persona_gets_no_product_facts(self):
        c, s = self.session()
        c.on_hello_sales({"persona": "teacher"})
        result = run_line(c, s, SCRIPT[0])
        self.assertIsNone(result["source"])
        self.assertIn("only supports Nancy Sales", result["nancy"])

    def test_distinct_product_overviews_are_source_bound(self):
        c, s = self.session()
        for question, key, source in (("What is UBoss AI?", "uboss_overview", UBOSS_OVERVIEW),
                                      ("Could you explain UAvatar AI in one line?", "uavatar_overview", UAVATAR_OVERVIEW),
                                      ("What is UCXO meant for?", "overview", OVERVIEW)):
            with self.subTest(question=question):
                result = run_line(c, s, question)
                self.assertEqual(result["nancy"], COPY[key])
                self.assertEqual(result["source"], vars(source))

    def test_multiple_products_and_unknown_terms_do_not_invent_a_product_claim(self):
        for question, key in (("Tell me about UAvatar and UCXO", "clarify_product"),
                              ("Can you confirm a tax-free UAvatar invoice?", "price"),
                              ("Does UAvatar store the camera feed?", "unverified"),
                              ("Does UBOSS support my security policy?", "unverified")):
            with self.subTest(question=question):
                c, s = self.session()
                result = run_line(c, s, question)
                self.assertEqual(result["nancy"], COPY[key])
                self.assertIsNone(result["source"])

    def test_short_price_and_fit_replies_without_new_claims(self):
        c, s = self.session()
        price = run_line(c, s, "What does UCXO cost?")
        self.assertEqual(price["nancy"], COPY["price"])
        self.assertIsNone(price["source"])
        fit = run_line(c, s, "Does it integrate with SAP?")
        # Capability questions retain the conservative generic safeguard.
        self.assertIn("can't confirm", fit["nancy"])
        self.assertIsNone(fit["source"])
        direct_fit = run_line(c, s, "SAP integration is my concern.")
        self.assertEqual(direct_fit["nancy"], COPY["fit"])
        self.assertIsNone(direct_fit["source"])

    def test_new_live_renderer_receives_current_listening_state(self):
        c, _ = self.session()
        delivered = []
        c.presence_sent = "listening"  # previous renderer already knew it
        c.utter_start_sample = 0
        endpoint = SimpleNamespace(name="test renderer", hello={}, presence=delivered.append)
        c.pending_live = (endpoint, c.stt, c.tts, "local test")
        c._apply_pending_live()
        self.assertEqual(delivered, ["listening"])
        c.avatar_presence("listening")
        self.assertEqual(delivered, ["listening"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--demo", action="store_true", help="print the scripted UCXO scenario with source metadata")
    p.add_argument("--interactive", action="store_true", help="type your own lines in the local text rehearsal")
    args = p.parse_args()
    if not (args.demo or args.interactive):
        unittest.main(argv=["test_sales_pilot_local"])
        return
    conv, stt = make_conv(make_llm(SETTINGS), settings=replace(SETTINGS))
    print("LOCAL REHEARSAL | deterministic replies | no microphone, browser, model/API, or GPU.")
    if args.demo:
        for line in SCRIPT:
            print(json.dumps(run_line(conv, stt, line)))
    if args.interactive:
        while True:
            try:
                line = input("Buyer> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line.lower() in {"quit", "exit"}:
                break
            if line:
                print(json.dumps(run_line(conv, stt, line)))


if __name__ == "__main__":
    main()
