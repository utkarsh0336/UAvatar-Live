"""Runnable CPU-only rehearsal through Conversation; typed lines and stubbed speech/playout."""
from __future__ import annotations

import argparse
import json
import unittest

import numpy as np
from dataclasses import replace

from uav_backend.config import Settings
from uav_backend.llm import make_llm
from uav_backend.sales_pilot import COPY, OVERVIEW, PilotSpeechCache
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
                self.assertIn("don't have a verified answer", result["nancy"])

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
        self.assertLessEqual(n, len(COPY))
        for chunk in list(c.first_chunks):
            self.assertFalse(c.synthesize(chunk).flags.writeable)
        self.assertEqual(len(tts.calls), n)
        c.synthesize("Novel local speech.")
        c.synthesize("Novel local speech.")
        self.assertEqual(len(tts.calls), n + 2)
        self.assertNotIn("Novel local speech.", c.first_chunks)

    def test_non_sales_persona_gets_no_product_facts(self):
        c, s = self.session()
        c.on_hello_sales({"persona": "teacher"})
        result = run_line(c, s, SCRIPT[0])
        self.assertIsNone(result["source"])
        self.assertIn("only supports Nancy Sales", result["nancy"])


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
