import json
import math
import tempfile
import unittest
from pathlib import Path

from _helpers import CORPUS, complete_config, load_example_config

from uavbench import config as C


class ConfigLoadTests(unittest.TestCase):
    def test_malformed_json_raises(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            p.write_text("{ not json", encoding="utf-8")
            with self.assertRaises(C.ConfigError):
                C.load_json(p)

    def test_missing_file_raises(self):
        with self.assertRaises(C.ConfigError):
            C.load_json(Path(tempfile.gettempdir()) / "definitely-missing-uav.json")

    def test_root_must_be_object(self):
        res = C.validate_config([1, 2], mode="prepare")
        self.assertFalse(res.ok)


class PrepareModeTests(unittest.TestCase):
    def test_example_config_valid_for_preparation(self):
        res = C.validate_config(load_example_config(), mode="prepare")
        self.assertEqual(res.errors, [])

    def test_bad_values_rejected_even_in_prepare_mode(self):
        for path, value in [
            (("budget", "complete_worker_hourly_rate_usd"), -1.0),
            (("budget", "complete_worker_hourly_rate_usd"), math.nan),
            (("budget", "complete_worker_hourly_rate_usd"), math.inf),
            (("budget", "max_cost_usd"), 0),
            (("budget", "max_worker_runtime_hours"), -0.5),
            (("budget", "max_cost_usd"), True),       # bool is not a number here
            (("budget", "max_cost_usd"), "10"),
            (("environment", "gpu_count"), 0),
            (("run_id",), "bad id with spaces"),
            (("model", "weights_sha256"), "XYZ"),
        ]:
            cfg = load_example_config()
            target = cfg
            for part in path[:-1]:
                target = target[part]
            target[path[-1]] = value
            res = C.validate_config(cfg, mode="prepare")
            self.assertTrue(res.errors, f"{path}={value!r} should be rejected")

    def test_credential_like_keys_rejected(self):
        cfg = load_example_config()
        cfg["environment"]["ssh_private_key"] = "x"
        cfg["api_token"] = "y"
        res = C.validate_config(cfg, mode="prepare")
        joined = " ".join(res.errors)
        self.assertIn("environment.ssh_private_key", joined)
        self.assertIn("api_token", joined)


class ExecuteModeTests(unittest.TestCase):
    def test_example_config_not_ready_and_lists_required_fields(self):
        res = C.validate_config(load_example_config(), mode="execute")
        self.assertFalse(res.ok)
        for required in ("environment.gpu_type", "environment.gpu_count",
                         "budget.complete_worker_hourly_rate_usd", "budget.max_cost_usd",
                         "budget.max_worker_runtime_hours", "authorization.authorization_reference",
                         "inputs.avatar_asset_manifest_file", "inputs.audio_manifest_file"):
            self.assertIn(required, res.missing)
        self.assertTrue(any("paid_execution_authorized must be true" in e for e in res.errors))

    def test_complete_config_ready(self):
        with tempfile.TemporaryDirectory() as d:
            res = C.validate_config(complete_config(Path(d)), mode="execute", base_dir=d)
            self.assertEqual((res.errors, res.missing), ([], []))
            self.assertTrue(res.ok)

    def test_missing_input_paths_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = complete_config(Path(d))
            cfg["inputs"]["audio_manifest_file"] = "nope/audio_manifest.json"
            res = C.validate_config(cfg, mode="execute", base_dir=d)
            self.assertFalse(res.ok)
            self.assertTrue(any("file not found" in e for e in res.errors))

    def test_each_spend_field_required(self):
        with tempfile.TemporaryDirectory() as d:
            for section, key in (("budget", "max_cost_usd"), ("budget", "max_worker_runtime_hours"),
                                 ("budget", "complete_worker_hourly_rate_usd"), ("environment", "gpu_type")):
                cfg = complete_config(Path(d))
                cfg[section][key] = None
                res = C.validate_config(cfg, mode="execute", base_dir=d)
                self.assertIn(f"{section}.{key}", res.missing)

    def test_licence_status_must_support_evaluation(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = complete_config(Path(d))
            cfg["model"]["licence_review_status"] = "blocked"
            res = C.validate_config(cfg, mode="execute", base_dir=d)
            self.assertFalse(res.ok)

    def test_cap_inconsistency_warns(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = complete_config(Path(d))
            cfg["budget"].update(max_worker_runtime_hours=10, complete_worker_hourly_rate_usd=2.0, max_cost_usd=5)
            res = C.validate_config(cfg, mode="execute", base_dir=d)
            self.assertTrue(any("USD cap will bind first" in w for w in res.warnings))

    def test_readiness_has_no_side_effect_api(self):
        # The validator returns data only; the disclaimer states it is not authorization.
        self.assertIn("did not start a worker", C.READINESS_DISCLAIMER)


class CorpusTests(unittest.TestCase):
    def test_real_corpus_valid(self):
        res, ids = C.validate_corpus(json.loads(CORPUS.read_text(encoding="utf-8")))
        self.assertTrue(res.ok, res.errors)
        self.assertIn("A04-en-interruptible", ids)
        self.assertIn("B03-en-long-answer-interrupt", ids)

    def test_duplicate_and_missing_fields(self):
        corpus = {"corpus_version": "x", "speaking_instruction": "y", "suites": {"A_fixed_audio": {"cases": [
            {"id": "A1", "language": "en", "purpose": "p", "text": "t"},
            {"id": "A1", "language": "en", "purpose": "p", "text": "t"},
            {"id": "A2", "language": "en", "purpose": "p"},
        ]}}}
        res, _ = C.validate_corpus(corpus)
        joined = " ".join(res.errors)
        self.assertIn("duplicate id", joined)
        self.assertIn("text", joined)

    def test_procedure_cases_checked_against_corpus(self):
        _, ids = C.validate_corpus(json.loads(CORPUS.read_text(encoding="utf-8")))
        cfg = load_example_config()
        cfg["procedure"]["cases"] = ["A01-en-short", "Z99-unknown"]
        res = C.validate_config(cfg, mode="prepare", corpus_case_ids=ids)
        self.assertTrue(any("Z99-unknown" in e for e in res.errors))


if __name__ == "__main__":
    unittest.main()
