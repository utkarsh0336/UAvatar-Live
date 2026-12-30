"""The list of ready.py, with the made-up cards of the backend tests. With KNOWLEDGE_DIR set also: none of the real cards stands in this repository."""
import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

from benchmark.voices import ready
from benchmark.voices.ready_make import RATE, wrong

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "backend" / "tests"))
from test_brain import RAW  # noqa: E402
from uav_backend import brain, profiles, safety  # noqa: E402
from uav_backend.knowledge import Pack  # noqa: E402
from uav_backend.voices import Voiced  # noqa: E402


class List(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packs, cls.people = [Pack("norvelo", RAW)], profiles.load()
        cls.rows = ready.plan(cls.people, cls.packs)
        cls.of = {a: [r for r in cls.rows if r["avatar"] == a] for a in ready.AVATARS}

    def test_no_card_is_missing_and_none_is_there_twice(self):
        for avatar, rows in self.of.items():
            keys = [r["key"] for r in rows]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertEqual(len(keys), len({r["file"] for r in rows}))
            self.assertLessEqual({ready.key_of(c.say) for p in self.packs for c in p.cards}, set(keys), avatar)

    def test_the_call_finds_them_by_their_key(self):
        class Voice:
            sample_rate = RATE
        for avatar, rows in self.of.items():
            b, keys = brain.Brain(self.people[avatar], self.packs), {r["key"] for r in rows}
            self.assertLessEqual({ready.key_of(x) for x in b.fixed_lines()}, keys)
            call = Voiced(Voice(), "v", frozenset(keys))
            self.assertIn(ready.key_of(b.decide("what is the shelf life of the morra syringe").sentences[0]), call.cards)

    def test_every_fixed_sentence_of_the_core_is_there(self):
        """Also one that somebody writes into brain.py tomorrow. Only what is put together with a name or a product may be missing."""
        texts = {r["text"] for r in self.of["nancy"]}
        for call in ast.walk(ast.parse(Path(brain.__file__).read_text("utf-8"))):
            if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "Said" and len(call.args) > 1 and isinstance(call.args[1], ast.Tuple):
                for x in call.args[1].elts:
                    if isinstance(x, ast.Constant):
                        self.assertIn(x.value, texts)
        self.assertLessEqual({safety.CARE, safety.URGENT, safety.NOT_THIS, safety.NO_ADVICE, *brain.REGRET, *brain.ONCE_MORE, *(w for ways in brain.WAYS.values() for w in ways)}, texts)

    def test_the_order_of_use(self):
        for avatar, rows in self.of.items():
            self.assertEqual(rows[0]["text"], brain.Brain(self.people[avatar], self.packs).profile.welcome())
            parts = [r["part"] for r in rows]
            self.assertEqual(parts, sorted(parts, reverse=True))  # talk before card
            codes = [r["text"] for r in rows if r["text"] in {c.say for c in self.packs[0].cards if c.field == "codes"}]
            self.assertEqual({r["text"] for r in rows[-1:]} - set(codes), set())
        self.assertEqual([r["avatar"] for r in self.rows[:20]], ["eitan"] * 10 + ["nancy"] * 10)

    def test_no_real_card_is_in_the_repository(self):
        if not (folder := os.environ.get("KNOWLEDGE_DIR")):
            self.skipTest("KNOWLEDGE_DIR is not set")
        files = subprocess.run(["git", "ls-files", "benchmark/voices"], cwd=REPO, capture_output=True, text=True).stdout.split()
        whole = " ".join((REPO / f).read_text("utf-8") for f in files) + Path(__file__).read_text("utf-8")
        for name in ("spm", "uboss"):
            self.assertEqual([c.id for c in Pack.load(name, Path(folder)).cards if c.say in whole], [])
        self.assertFalse([f for f in files if f.endswith((".flac", ".wav", ".json"))])


class Heard(unittest.TestCase):
    ROW = {"text": "Zorra-Vein 22G has the code ZX220 and keeps for 5 years.", "say": "Zorra-Vane 22 gauge has the code Z X two two zero and keeps for 5 years.", "names": ["zorra vein"]}

    def bad(self, heard, seconds=5.0, sound=None):
        return wrong(self.ROW, heard, seconds, np.full(int(RATE * seconds), .1, np.float32) if sound is None else sound)

    def test_right(self):
        self.assertEqual(self.bad("Zorravane 22-gauge has the code ZX-220 and keeps for five years."), "")
        self.assertEqual(self.bad("Zorra Vane 22 gauge has the code ZX22O and keeps for 5 years"), "")

        self.assertEqual(wrong({"text": "Zorra-Vein WIN is for venous access.", "say": "Zorra-Vane Win is for venous access.", "names": ["zorra vein"]}, "ZorraVane Win is for Venus access.", 3.0, np.full(3 * RATE, .1, np.float32)), "")

    def test_wrong(self):
        self.assertIn("numbers", self.bad("Zorra vane 22 gauge has the code ZX230 and keeps for five years."))
        self.assertIn("name", self.bad("Zorra vine 22 gauge has the code ZX220 and keeps for five years."))
        self.assertIn("words", self.bad("Zorra vane 22 of ZX220 for 5."))
        self.assertIn("words", self.bad("Zorra vane 22 gauge has the code ZX220 and keeps for five years.", 40.0))
        hole = np.concatenate([np.full(RATE, .1), np.zeros(2 * RATE), np.full(RATE, .1)]).astype(np.float32)
        self.assertIn("silence", self.bad("Zorra vane 22 gauge has the code ZX220 and keeps for five years.", 4.0, hole))


if __name__ == "__main__":
    unittest.main()
