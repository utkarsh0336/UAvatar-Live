import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tests.evaluate_nancy_qwen_pair import BASE, HOLDOUT, SEED, verified_cases


class EvalIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.root = Path(self.d.name)
        self.case = {"id": "heldout-1", "prompt": "User opens with: Is that booked?",
                     "rubric": "Answer directly.", "hard_fail": "Invent a booking."}

    def write_snapshot(self, train_prompt, heldout=None):
        files = {}
        data = {HOLDOUT: heldout if heldout is not None else [self.case],
                SEED: [{"id": "train-1", "messages": [{"role": "user", "content": train_prompt}]}]}
        for name, rows in data.items():
            blob = "".join(json.dumps(row)+"\n" for row in rows).encode()
            (self.root/name).write_bytes(blob)
            files[name] = {"rows":len(rows), "sha256":hashlib.sha256(blob).hexdigest()}
        (self.root/"preflight.json").write_text(json.dumps({"base":BASE,"files":files}), encoding="utf8")

    def test_strips_eval_metadata(self):
        self.write_snapshot("Is your team free?")
        self.assertEqual(verified_cases(self.root)[0]["prompt"], "Is that booked?")

    def test_rejects_overlap_and_duplicate(self):
        self.write_snapshot("is that booked")
        with self.assertRaisesRegex(ValueError, "overlap"):
            verified_cases(self.root)
        self.write_snapshot("Other", [self.case, {**self.case,"id":"x"}])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            verified_cases(self.root)

    def test_rejects_changed_inputs(self):
        self.write_snapshot("Other")
        with (self.root/HOLDOUT).open("ab") as f:
            f.write(b" ")
        with self.assertRaisesRegex(ValueError, "changed"):
            verified_cases(self.root)

