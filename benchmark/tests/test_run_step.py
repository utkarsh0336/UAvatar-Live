"""Tests for the worker step runner. Commands are trivial local Python one-liners;
the FlashHead-style log lines are SYNTHETIC text used only to test the parser."""

import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import BENCH_DIR

sys.path.insert(0, str(BENCH_DIR / "pod"))

import run_step  # noqa: E402

from uavbench.events import read_events  # noqa: E402
from uavbench.summarize import gpu_samples, step_durations, summarize, upstream_chunks  # noqa: E402

PY = sys.executable


class RunStepTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.events = Path(self._tmp.name) / "events.jsonl"

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, step, code, *extra):
        return run_step.run(["--events", str(self.events), "--run-id", "synthetic-run", "--clock-id", "test-clock",
                             "--step", step, *extra, "--", PY, "-c", code])

    def test_success_and_failure_exit_codes(self):
        self.assertEqual(self._run("ok_step", "print('hi')"), 0)
        self.assertEqual(self._run("bad_step", "import sys; sys.exit(3)"), 3)
        events, errors = read_events([self.events])
        self.assertEqual(errors, [])
        steps = {s["step"]: s for s in step_durations(events)["steps"]}
        self.assertEqual(steps["ok_step"]["exit_code"], 0)
        self.assertEqual(steps["bad_step"]["exit_code"], 3)
        self.assertGreaterEqual(steps["ok_step"]["duration_s"], 0)

    def test_timeout_recorded(self):
        rc = self._run("slow_step", "import time; time.sleep(30)", "--timeout", "0.5")
        self.assertEqual(rc, 124)
        events, _ = read_events([self.events])
        s = step_durations(events)["steps"][0]
        self.assertTrue(s["timed_out"])
        self.assertLess(s["duration_s"], 10)

    def test_missing_command_binary(self):
        rc = run_step.run(["--events", str(self.events), "--run-id", "synthetic-run", "--clock-id", "c",
                           "--step", "nope", "--", "definitely-not-a-real-binary-uav"])
        self.assertEqual(rc, 127)

    def test_flashhead_chunk_lines_parsed_as_upstream(self):
        code = ("print('Data preparation done. Start to generate video...');"
                "print('Generate video chunk-0 done, cost time: 2.5s');"
                "print('Generate video chunk-1 done, cost time: 1.4s');"
                "print('Generate video chunk-2 done, cost time: 1.0s')")
        self.assertEqual(self._run("generate_run1", code, "--flashhead-chunks", "--run-label", "run1",
                                   "--frames-per-chunk", "28"), 0)
        events, _ = read_events([self.events])
        up = upstream_chunks(events)
        self.assertIn("upstream-reported", up["label"])
        self.assertEqual(up["phases"]["run1:first_chunk_in_process"]["chunk_cost_s"]["n"], 1)
        steady = up["phases"]["run1:later_chunks_in_process"]["chunk_generation_fps"]
        self.assertEqual(steady["n"], 2)
        self.assertAlmostEqual(steady["max"], 28.0)
        self.assertAlmostEqual(steady["min"], 20.0)

    def test_step_pair_on_different_clocks_refused(self):
        self._run("x", "pass")
        events, _ = read_events([self.events])
        for e in events:
            if e["event"] == "step_end":
                e["clock_id"] = "other-clock"
        self.assertEqual(step_durations(events)["steps"], [])
        self.assertIn("cross-clock", step_durations(events)["unavailable"][0]["reason"])


class GpuCsvTests(unittest.TestCase):
    def test_parse_samples(self):
        csv = ("2026/12/11 10:00:00.000, SYNTHETIC GPU, 1000, 32607, 5\n"
               "2026/12/11 10:00:00.500, SYNTHETIC GPU, 9000, 32607, 97\n"
               "garbage line\n")
        g = gpu_samples(csv)
        self.assertEqual(g["peak_memory_used_mib"], 9000)
        self.assertEqual(g["peak_utilization_pct"], 97)
        self.assertEqual(g["malformed_lines"], 1)
        self.assertEqual(gpu_samples("")["status"].split(":")[0], "not measured")

    def test_summary_includes_gpu_when_supplied(self):
        s = summarize([], gpu_csv_text="t, G, 10, 100, 1\n")
        self.assertEqual(s["gpu"]["status"], "measured")
        self.assertEqual(summarize([])["gpu"]["status"], "not supplied")


if __name__ == "__main__":
    unittest.main()
