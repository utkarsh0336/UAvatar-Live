"""The place "modal" without Modal: the walls, the nets in the code, the proof, the keys. No GPU, no internet, no key."""
from __future__ import annotations

import ast
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from trainer.gpu import cloud, keys

APP = Path(cloud.APP)


def _decorators(tree: ast.Module) -> dict[str, list[ast.Call]]:
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            found[node.name] = [d for d in node.decorator_list if isinstance(d, ast.Call)]
    return found


class TheCodeHasItsNets(unittest.TestCase):
    def setUp(self) -> None:
        self.text = APP.read_text("utf-8")
        self.tree = ast.parse(self.text)

    def test_every_function_has_a_time_limit_and_one_container(self) -> None:
        made = 0
        for name, calls in _decorators(self.tree).items():
            for call in calls:
                if getattr(call.func, "attr", "") in ("function", "cls"):
                    words = {k.arg for k in call.keywords}
                    self.assertIn("timeout", words, name)
                    self.assertIn(None, words, f"{name}: **LIMITS")  # max_containers=1, scaledown_window=2, retries=0
                    self.assertFalse(words & {"min_containers", "buffer_containers", "region", "keep_warm"}, name)
                    made += 1
        self.assertEqual(made, 4)
        self.assertIn("LIMITS = dict(max_containers=1, scaledown_window=2, retries=0)", self.text)

    def test_every_address_asks_for_a_proxy_token(self) -> None:
        webs = [c for calls in _decorators(self.tree).values() for c in calls if getattr(c.func, "attr", "").endswith(("_app", "_endpoint", "web_server"))]
        self.assertTrue(webs)
        for call in webs:
            self.assertTrue(any(k.arg == "requires_proxy_auth" and getattr(k.value, "value", False) is True for k in call.keywords))

    def test_no_shared_endpoints_or_model_apis(self) -> None:
        code = self.text.split('"""', 2)[2]  # without the words of the first lines, which name what is never used
        for word in ("modal endpoint", "Endpoint(", "deploy(", ".deploy", "min_containers", "keep_warm", "region="):
            self.assertFalse(word in code, word)

    def test_the_fill_has_no_gpu(self) -> None:
        fill = _decorators(self.tree)["fill"][0]
        self.assertNotIn("gpu", {k.arg for k in fill.keywords})

    def test_the_base_functions_have_no_gpu(self) -> None:
        for name in ("jobs", "measure"):
            self.assertNotIn("gpu", {k.arg for k in _decorators(self.tree)[name][0].keywords}, name)


class Walls(unittest.TestCase):
    def book(self, **more) -> dict:
        return {"month": "2026-12", "start": 0.0, "steps": [], "practice": [], "judged": {}} | more

    def test_each_step_its_wall_and_the_rest_goes_on(self) -> None:
        self.assertEqual(cloud.wall("a", 0, self.book()), 1.0)
        self.assertAlmostEqual(cloud.wall("b", 0.4, self.book()), 8.6)  # what a left over goes to b
        self.assertAlmostEqual(cloud.wall("c", 9.0, self.book()), 9.0)
        self.assertAlmostEqual(cloud.wall("d", 20.0, self.book()), 4.0)

    def test_three_dollars_always_stay_for_e(self) -> None:
        book = self.book(start=0.0, practice=[{"dollars": 0.6}])
        self.assertAlmostEqual(cloud.wall("d", 23.6, book), 0.4)  # 27 - 3 - 23.6
        self.assertEqual(cloud.wall("e", 23.6, book), 0.0)  # not before the judges said "c good"
        book["judged"]["c"] = "good"
        self.assertAlmostEqual(cloud.wall("e", 23.6, book), 3.4)

    def test_f_only_with_one_and_a_half_dollars_left(self) -> None:
        self.assertEqual(cloud.wall("f", 22.6, self.book()), 0.0)
        self.assertEqual(cloud.wall("f", 22.5, self.book()), 1.5)

    def test_d_at_most_two_rounds(self) -> None:
        done = [{"step": "d", "word": "jobs", "dollars": 0.1}] * 2
        self.assertEqual(cloud.wall("d", 10, self.book(steps=done)), 0.0)

    def test_nothing_beyond_the_month(self) -> None:
        self.assertEqual(cloud.wall("b", 27.5, self.book()), 0.0)

    def test_seconds_of_a_wall(self) -> None:
        hourly = cloud.per_hour({"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}, gpu=True)
        self.assertAlmostEqual(hourly, 3.9632, places=3)
        self.assertEqual(cloud.seconds_for(8.0, hourly), int(8 * 0.85 / hourly * 3600))

    def test_the_bill_is_counted_when_it_is_higher(self) -> None:
        book = self.book(start=0.1, steps=[{"dollars": 1.0}])
        self.assertAlmostEqual(cloud.spent(book, now=0.5), 1.1)
        self.assertAlmostEqual(cloud.spent(book, now=2.0), 2.0)


class TheProof(unittest.TestCase):
    def test_nothing_runs(self) -> None:
        with mock.patch.object(cloud, "apps", return_value=[{"app_id": "ap-1", "description": "uavatar-m01", "state": "stopped"}]), \
                mock.patch.object(cloud, "containers", return_value=[]), mock.patch.object(cloud, "log"):
            self.assertTrue(cloud.proof(tries=1)["nothing_runs"])

    def test_something_runs(self) -> None:
        with mock.patch.object(cloud, "apps", return_value=[{"app_id": "ap-2", "description": "other", "state": "deployed"}]), \
                mock.patch.object(cloud, "containers", return_value=[{"task_id": "ta-1"}]), mock.patch.object(cloud, "log"), mock.patch.object(cloud.time, "sleep"):
            said = cloud.proof(tries=2)
        self.assertFalse(said["nothing_runs"])
        self.assertEqual(said["containers"], 1)

    def test_only_ours_are_stopped_and_also_after_an_error(self) -> None:
        stopped = []
        listed = [{"app_id": "ap-1", "description": "uavatar-m01", "state": "ephemeral"}, {"app_id": "ap-2", "description": "someone else", "state": "deployed"}]
        with mock.patch.object(cloud, "apps", return_value=listed), mock.patch.object(cloud, "containers", return_value=[]), \
                mock.patch.object(cloud, "cli", side_effect=lambda *w, **k: stopped.append(w)), mock.patch.object(cloud, "log"), \
                mock.patch.object(cloud, "proof", return_value={"nothing_runs": True}):
            with self.assertRaises(RuntimeError):
                with cloud.afterwards_nothing_runs("test"):
                    raise RuntimeError("broken")
        self.assertEqual(stopped, [("app", "stop", "--yes", "ap-1")])  # without --yes Modal asks, and nothing would stop


class Keys(unittest.TestCase):
    def setUp(self) -> None:
        self.env = mock.patch.dict(os.environ, {"TRAINER_KEYS": "memory"})
        self.env.start()
        keys._MEMORY.clear()

    def tearDown(self) -> None:
        keys._MEMORY.clear()
        self.env.stop()

    def test_a_key_never_shows(self) -> None:
        keys.put("modal-token-secret", "as-abcdefghijklmnopqrstuv")
        said = keys.hide("modal said: as-abcdefghijklmnopqrstuv and wk-AAAABBBBCCCCDDDD ws-0123456789abcdef")
        self.assertNotIn("abcdefghijklmnop", said)
        self.assertNotIn("AAAABBBBCCCC", said)
        self.assertNotIn("0123456789ab", said)

    def test_without_a_key_nothing_starts(self) -> None:
        with self.assertRaises(cloud.Refused):
            cloud.environment()

    def test_the_key_goes_only_into_the_environment(self) -> None:
        keys.put("modal-token-id", "ak-111122223333444455")
        keys.put("modal-token-secret", "as-111122223333444455")
        env = cloud.environment()
        self.assertEqual(env["MODAL_TOKEN_ID"], "ak-111122223333444455")
        self.assertTrue(env["MODAL_CONFIG_PATH"].endswith("no-config.toml"))  # not ~/.modal.toml

    def test_unknown_names_are_refused(self) -> None:
        with self.assertRaises(KeyError):
            keys.put("password", "x")

    def test_the_token_moves_out_of_the_file_only_after_it_worked(self) -> None:
        import tempfile

        from trainer.gpu import __main__ as gpu
        with tempfile.TemporaryDirectory() as room:
            file = Path(room) / "modal.toml"
            file.write_text('[me]\ntoken_id = "ak-111122223333444455"\ntoken_secret = "as-111122223333444455"\nactive = true\n', "utf-8")
            with mock.patch.object(cloud, "apps", side_effect=cloud.Refused("no answer")):
                with self.assertRaises(cloud.Refused):
                    gpu.move_from_file(file)
            self.assertIn("token_secret", file.read_text("utf-8"))  # it did not work: the file keeps it
            with mock.patch.object(cloud, "apps", return_value=[]), mock.patch.object(cloud, "bill", return_value=0.0):
                gpu.move_from_file(file)
            self.assertNotIn("token", file.read_text("utf-8"))
            self.assertIn("active = true", file.read_text("utf-8"))
            self.assertEqual(keys.get("modal-token-secret"), "as-111122223333444455")


class Order(unittest.TestCase):
    def test_a_turn_comes_before_the_one_that_plays_it_backwards(self) -> None:
        from trainer.gpu import prompt14
        ids = prompt14.twelve()
        self.assertEqual(len(ids), 12)
        self.assertLess(ids.index("to_board_1"), ids.index("to_class_1"))

    def test_a_ledger_line_has_no_key(self) -> None:
        line = json.dumps({"answer": keys.hide("token ak-zzzzzzzzzzzzzzzzzz")})
        self.assertNotIn("zzzzzzzzzzzz", line)


if __name__ == "__main__":
    unittest.main()
