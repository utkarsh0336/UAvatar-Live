"""Event/metric tests. All events are SYNTHETIC fixtures with hand-chosen times."""

import json
import math
import tempfile
import unittest
from pathlib import Path

from _helpers import ev

from uavbench.events import EVENT_SCHEMA, EventWriter, read_events, validate_event
from uavbench.summarize import (PAIR_METRICS, compute_cost, describe, pair_durations, percentile,
                                render_text, summarize)

METRIC = {m.name: m for m in PAIR_METRICS}


class EventFormatTests(unittest.TestCase):
    def test_invalid_events(self):
        good = ev("user_speech_end", 0)
        self.assertEqual(validate_event(good), [])
        bad = dict(good, event="made_up_event")
        self.assertTrue(validate_event(bad))
        bad = dict(good, session_id=None)  # turn without session
        self.assertTrue(validate_event(bad))
        bad = dict(good, t_mono_ns=True)
        self.assertTrue(validate_event(bad))
        bad = dict(good, meta={"nested": {"x": 1}})
        self.assertTrue(validate_event(bad))

    def test_writer_roundtrip_and_malformed_line(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "events.jsonl"
            w = EventWriter(path, run_id="synthetic-run", clock_id="worker-proc-1")
            w.emit("model_load_start", synthetic=True)
            w.emit("model_load_end", synthetic=True)
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("{broken\n")
            events, errors = read_events([path])
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0]["schema"], EVENT_SCHEMA)
            self.assertLessEqual(events[0]["t_mono_ns"], events[1]["t_mono_ns"])
            self.assertEqual(len(errors), 1)


class PairingTests(unittest.TestCase):
    def test_missing_end_event(self):
        vals, unavailable = pair_durations([ev("user_speech_end", 100)], METRIC["eos_to_first_audio_ms"])
        self.assertEqual(vals, [])
        self.assertIn("missing end event", unavailable[0]["reason"])

    def test_missing_start_event(self):
        vals, unavailable = pair_durations([ev("client_first_audio_played", 100)], METRIC["eos_to_first_audio_ms"])
        self.assertEqual(vals, [])
        self.assertIn("missing start event", unavailable[0]["reason"])

    def test_cross_clock_rejected(self):
        events = [ev("user_speech_end", 1000, clock="client-browser"),
                  ev("client_first_audio_played", 5, clock="gpu-worker")]
        vals, unavailable = pair_durations(events, METRIC["eos_to_first_audio_ms"])
        self.assertEqual(vals, [])
        self.assertIn("cross-clock pair refused", unavailable[0]["reason"])

    def test_end_before_start(self):
        events = [ev("user_speech_end", 500), ev("client_first_audio_played", 400)]
        vals, unavailable = pair_durations(events, METRIC["eos_to_first_audio_ms"])
        self.assertEqual(vals, [])
        self.assertIn("precedes", unavailable[0]["reason"])

    def test_turns_and_sessions_kept_separate(self):
        events = [
            ev("user_speech_end", 0, session="s1", turn="t1"), ev("client_first_audio_played", 800, session="s1", turn="t1"),
            ev("user_speech_end", 10_000, session="s1", turn="t2"), ev("client_first_audio_played", 11_200, session="s1", turn="t2"),
            # same turn id in a different session must not pair with s1/t1
            ev("user_speech_end", 50, session="s2", turn="t1"), ev("client_first_audio_played", 950, session="s2", turn="t1"),
        ]
        vals, unavailable = pair_durations(events, METRIC["eos_to_first_audio_ms"])
        self.assertEqual(unavailable, [])
        self.assertEqual(sorted(round(v, 6) for v in vals), [800.0, 900.0, 1200.0])

    def test_first_end_after_start_used(self):
        events = [ev("interruption_detected", 100), ev("client_playback_stopped", 300),
                  ev("client_playback_stopped", 900)]
        vals, _ = pair_durations(events, METRIC["interrupt_to_playback_stop_ms"])
        self.assertEqual([round(v, 6) for v in vals], [200.0])

    def test_warm_metric_requires_phase_label(self):
        events = [ev("audio_chunk_received", 0, clock="w", turn="t1"), ev("first_frame_generated", 300, clock="w", turn="t1"),
                  ev("audio_chunk_received", 0, clock="w", turn="t2"), ev("first_frame_generated", 9000, clock="w", turn="t2", phase="cold"),
                  ev("audio_chunk_received", 0, clock="w", turn="t3"), ev("first_frame_generated", 250, clock="w", turn="t3", phase="warm")]
        vals, unavailable = pair_durations(events, METRIC["warm_audio_to_first_frame_ms"])
        self.assertEqual([round(v, 6) for v in vals], [250.0])
        reasons = " ".join(u["reason"] for u in unavailable)
        self.assertIn("unlabelled", reasons)
        self.assertIn("cold", reasons)

    def test_backend_cancel_per_component(self):
        events = [ev("interrupt_received", 0, clock="tts", component="tts"),
                  ev("cancellation_acknowledged", 40, clock="tts", component="tts"),
                  ev("interrupt_received", 0, clock="w", component="avatar"),
                  ev("cancellation_acknowledged", 120, clock="w", component="avatar")]
        vals, _ = pair_durations(events, METRIC["backend_cancel_ms"])
        self.assertEqual(sorted(round(v, 6) for v in vals), [40.0, 120.0])


class StatisticsTests(unittest.TestCase):
    def test_percentile_method(self):
        xs = [float(i) for i in range(1, 11)]
        self.assertAlmostEqual(percentile(xs, 0.5), 5.5)
        self.assertAlmostEqual(percentile(xs, 0.95), 9.55)
        self.assertEqual(percentile([7.0], 0.95), 7.0)
        with self.assertRaises(ValueError):
            percentile([], 0.5)

    def test_p95_sample_count_policy(self):
        self.assertIsNone(describe([1.0] * 19)["p95"])
        self.assertIn("insufficient", describe([1.0] * 19)["p95_status"])
        self.assertIn("exploratory", describe([1.0] * 20)["p95_status"])
        self.assertIn("exploratory", describe([1.0] * 49)["p95_status"])
        self.assertIn("reported", describe([1.0] * 50)["p95_status"])
        self.assertEqual(describe([])["n"], 0)


class CostTests(unittest.TestCase):
    def test_cost_from_explicit_runtime(self):
        c = compute_cost(2.0, 1.5, storage_usd=0.25)
        self.assertAlmostEqual(c["estimated_compute_cost_usd"], 3.0)
        self.assertAlmostEqual(c["estimated_total_usd"], 3.25)
        self.assertIsNone(c["provider_reported_cost_usd"])
        self.assertIn("not a provider charge", c["status"])

    def test_provider_cost_kept_separate(self):
        c = compute_cost(2.0, 1.0, provider_billed_usd=2.37)
        self.assertAlmostEqual(c["estimated_compute_cost_usd"], 2.0)
        self.assertAlmostEqual(c["provider_reported_cost_usd"], 2.37)

    def test_cost_unavailable_without_runtime_or_rate(self):
        self.assertIsNone(compute_cost(2.0, None)["estimated_compute_cost_usd"])
        self.assertIsNone(compute_cost(None, 1.0)["estimated_compute_cost_usd"])

    def test_invalid_cost_inputs(self):
        for rate, hours in ((-1, 1), (0, 1), (math.nan, 1), (math.inf, 1), (2, -1), (2, math.nan)):
            with self.assertRaises(ValueError):
                compute_cost(rate, hours)


class SummaryTests(unittest.TestCase):
    def test_summary_categories_and_synthetic_label(self):
        events = [
            ev("model_load_start", 0, clock="w", session=None, turn=None),
            ev("model_load_end", 42_000, clock="w", session=None, turn=None),
            ev("user_speech_end", 100_000), ev("client_first_audio_played", 100_900),
            ev("client_video_stats", 110_000, frames_displayed=250, frames_dropped=3, window_ms=10_000),
            ev("stale_chunk_rejected", 120_000),
        ]
        s = summarize(events, compute_cost(2.0, 0.5))
        self.assertIn("SYNTHETIC", s["label"])
        m = s["metrics"]
        self.assertAlmostEqual(m["cold_startup"]["model_load_s"]["values"][0], 42.0)
        self.assertAlmostEqual(m["conversation"]["eos_to_first_audio_ms"]["values"][0], 900.0)
        self.assertNotIn("model_load_s", m["conversation"])
        self.assertEqual(m["warm_inference"]["warm_audio_to_first_frame_ms"]["n"], 0)
        self.assertTrue(m["warm_inference"]["warm_audio_to_first_frame_ms"]["status"].startswith("not measured"))
        self.assertAlmostEqual(m["delivery"]["delivered_fps"]["values"][0], 25.0)
        self.assertEqual(m["interruption"]["stale_chunks"]["rejected"], 1)
        self.assertAlmostEqual(s["cost"]["estimated_compute_cost_usd"], 1.0)
        json.dumps(s)  # serialisable
        self.assertIn("SYNTHETIC", render_text(s))


if __name__ == "__main__":
    unittest.main()
