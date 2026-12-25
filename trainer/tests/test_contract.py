"""The contract itself: complete, and every example fits its own schema."""
import re
import unittest

from .. import contract
from ..home import REPO


class Contract(unittest.TestCase):
    calls = contract.CONTRACT["calls"]

    def test_every_call_of_the_plan_is_there(self):
        section = (REPO / "docs/avatar-trainer/PLAN.md").read_text("utf-8").split("## 5. Calls and states")[1].split("States:")[0]
        plan = {f"{verb} {path}" for verb, path in re.findall(r"\b(POST|GET|PATCH|DELETE|WS)\s+(/\S+)", section)}
        plan |= {f"GET {path}" for path in re.findall(r"GET\s+/avatars\s+(/avatars/\{id\})", section)}
        self.assertEqual(plan, {c["call"] for c in self.calls})

    def test_examples(self):
        for c in self.calls:
            with self.subTest(c["call"]):
                if "send" in c:
                    contract.check(c["send"], c["example"])
                if "answer_example" in c:
                    contract.check(c["answer"], c["answer_example"])
                for name, examples in c.get("messages", {}).items():
                    for example in examples:
                        contract.check(name, example)

    def test_every_answer_has_an_example(self):
        shown = {c["answer"] for c in self.calls if "answer_example" in c}
        self.assertEqual({c["answer"] for c in self.calls if "answer" in c}, shown)

    def test_wrong_values_are_named(self):
        for name, value, words in (("train", {"place": "practice", "gpus": 9}, "gpus"), ("train", {"place": "moon", "gpus": 1}, "place"),
                                   ("approve", {"which": "third"}, "this"), ("about", {"nme": "x"}, "nme")):
            with self.subTest(name), self.assertRaisesRegex(contract.Wrong, words):
                contract.check(name, value)
