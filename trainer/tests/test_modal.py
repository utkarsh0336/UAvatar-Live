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
        self.assertEqual(made, 5)  # fill, jobs, measure, idle, Live

    def test_every_processor_has_a_limit(self) -> None:
        """A plain number is a request only: Modal then allows 16 cores more and bills what is used (modal/_resources.py)."""
        for name, calls in _decorators(self.tree).items():
            for call in calls:
                for k in call.keywords:
                    if k.arg in ("cpu", "memory"):
                        self.assertTrue(isinstance(k.value, (ast.Tuple, ast.Name, ast.IfExp)), f"{name}: {k.arg} needs a limit")
        import importlib.util

        spec = importlib.util.spec_from_file_location("constants", APP)
        text = APP.read_text("utf-8")
        for line in ("CPU = (4.0, 4.0)", "FILL_CPU = (2.0, 2.0)", "MEMORY = (32768, 49152)", "SMALL_MEMORY = (8192, 12288)"):
            self.assertIn(line, text)
        self.assertIsNotNone(spec)
        self.assertEqual((cloud.CPU, cloud.MEMORY_GIB, cloud.FILL_CPU), (4.0, 48.0, 2.0))  # the walls count what is set as the limit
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
            self.assertTrue(cloud.proof(tries=1, volumes=False)["nothing_runs"])

    def test_something_runs(self) -> None:
        with mock.patch.object(cloud, "apps", return_value=[{"app_id": "ap-2", "description": "other", "state": "deployed"}]), \
                mock.patch.object(cloud, "containers", return_value=[{"container_id": "ta-1"}]), mock.patch.object(cloud, "log"), mock.patch.object(cloud.time, "sleep"):
            said = cloud.proof(tries=2, volumes=False)
        self.assertFalse(said["nothing_runs"])
        self.assertEqual(said["containers"], 1)

    def test_only_ours_are_stopped_and_also_after_an_error(self) -> None:
        stopped = []
        listed = [{"app_id": "ap-1", "description": "uavatar-m01", "state": "ephemeral"}, {"app_id": "ap-2", "description": "someone else", "state": "deployed"}]
        boxes = [{"container_id": "ta-1", "app_id": "ap-1", "start_time": "x"}, {"container_id": "ta-2", "app_id": "ap-2", "start_time": "x"}]  # modal 1.7.1 --json
        with mock.patch.object(cloud, "apps", return_value=listed), mock.patch.object(cloud, "containers", return_value=boxes), \
                mock.patch.object(cloud, "cli", side_effect=lambda *w, **k: stopped.append(w)), mock.patch.object(cloud, "log"), \
                mock.patch.object(cloud, "proof", return_value={"nothing_runs": True}):
            with self.assertRaises(RuntimeError):
                with cloud.afterwards_nothing_runs("test"):
                    raise RuntimeError("broken")
        self.assertEqual(stopped, [("container", "stop", "--yes", "ta-1"), ("app", "stop", "--yes", "ap-1")])  # without --yes Modal asks, and nothing would stop

    def test_a_container_that_ended_meanwhile_does_not_break_the_stopping(self) -> None:
        def cli(*w, **k):
            if w[0] == "container":
                raise cloud.Refused("not found")
            done.append(w)

        done = []
        with mock.patch.object(cloud, "apps", return_value=[{"app_id": "ap-1", "description": "uavatar-m01", "state": "ephemeral"}]), \
                mock.patch.object(cloud, "containers", return_value=[{"container_id": "ta-1", "app_id": "ap-1"}]), mock.patch.object(cloud, "cli", side_effect=cli), \
                mock.patch.object(cloud, "log"):
            cloud.stop_all()
        self.assertEqual(done, [("app", "stop", "--yes", "ap-1")])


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


class Storage(unittest.TestCase):
    """The Volumes cost every day: the wall of the month keeps what they will cost until their planned deletion."""

    def book(self, **more) -> dict:
        fill = {"word": "fill", "began": "2026-12-27 01:00:00", "dollars": 0.0}
        return {"month": "2026-12", "start": 0.0, "steps": [], "practice": [fill], "judged": {"c": "good"}} | more

    def test_wan_until_after_d_and_the_rest_until_the_end_of_december(self) -> None:
        now = cloud.datetime(2026, 12, 27, 13, 0)
        st = cloud.storage(self.book(), 0.09, now)
        a_day = 0.09 / cloud.A_MONTH_DAYS
        self.assertAlmostEqual(st["so_far"], 143.0 * a_day * 0.5, places=2)
        self.assertAlmostEqual(st["to_come"], 117.5 * a_day * 11 / 24 + 25.5 * a_day * (4 + 11 / 24), places=2)

    def test_deleted_parts_cost_no_more_and_late_ones_a_day_more(self) -> None:
        now = cloud.datetime(2026, 12, 29, 12, 0)
        late = cloud.storage(self.book(), 0.09, now)
        gone = cloud.storage(self.book(deleted={"wan": "2026-12-27 20:00:00"}), 0.09, now)
        self.assertGreater(late["to_come"], gone["to_come"] + 117.5 * 0.09 / cloud.A_MONTH_DAYS * 0.99)
        self.assertLess(gone["so_far"], late["so_far"])

    def test_the_month_keeps_the_volumes(self) -> None:
        book = self.book()
        self.assertEqual(cloud.wall("e", 26.0, book), 1.0)
        self.assertEqual(cloud.wall("e", 26.0, book, stored=0.75), 0.25)
        self.assertEqual(cloud.wall("d", 17.0, book, stored=1.2), 27 - 3 - 17 - 1.2)  # the step walls stay, the month gives less
        self.assertEqual(cloud.wall("f", 22.0, book, stored=1.2), 0.0)


class OneAtATime(unittest.TestCase):
    """Never two cards: a lock on this PC, nothing running at Modal before a start, the ledger line with the whole wall before the start."""

    def setUp(self) -> None:
        import tempfile

        self.folder = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(cloud, "folder", return_value=self.folder), mock.patch.object(cloud, "log")]
        for p in self.patches:
            p.start()
        cloud._save({"month": f"{cloud.datetime.now():%Y-%m}", "start": 0.0, "steps": [], "practice": [], "judged": {}})

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()

    def test_a_second_start_on_this_pc_is_refused(self) -> None:
        with cloud.one_at_a_time():
            with self.assertRaises(cloud.Refused):
                with cloud.one_at_a_time():
                    pass
        with cloud.one_at_a_time():  # freed again
            pass

    def test_nothing_begins_while_something_runs(self) -> None:
        running = {"nothing_runs": False, "apps_running": ["uavatar-m01 ephemeral"], "containers": 1}
        with mock.patch.object(cloud, "proof", return_value=running), mock.patch.object(cloud, "run_app") as started:
            with self.assertRaises(cloud.Refused):
                cloud.gpu_step("b", "jobs", {"run": "b-twelve"})
            with self.assertRaises(cloud.Refused):
                cloud.cpu_step("practice", "jobs", {"run": "practice-clips"})
        started.assert_not_called()

    def _rates(self):
        return {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}

    def test_the_whole_wall_is_in_the_ledger_before_the_start_and_settled_after(self) -> None:
        seen = {}

        def run(word, order, seconds, shown, secret=False):
            book = cloud.ledger()
            seen["during"] = [dict(e) for e in book["steps"]]
            shown('{"call": "fc-123"}')
            return {"result": {}}

        quiet = {"nothing_runs": True, "apps_running": [], "containers": 0}
        with mock.patch.object(cloud, "proof", return_value=quiet), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.5, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=self._rates()), \
                mock.patch.object(cloud, "run_app", side_effect=run):
            done = cloud.gpu_step("b", "jobs", {"run": "b-twelve"}, lambda _: None)
        during = seen["during"][0]
        self.assertTrue(during["open"])
        self.assertEqual(during["dollars"], during["reserved"])
        self.assertEqual(during["dollars"], 9.0 - 0.5)  # what a left over goes on to b
        self.assertFalse(done["open"])
        self.assertLess(done["dollars"], 0.01)
        self.assertEqual(done["call_id"], "fc-123")

    def test_a_lost_driver_is_followed_and_never_started_again(self) -> None:
        lost = {"id": "b-jobs-1", "step": "b", "word": "jobs", "run": "b-twelve", "call": "1", "call_id": "fc-9", "began": f"{cloud.datetime.now():%Y-%m-%d %H:%M:%S}",
                "deadline_s": 6000, "hourly": 3.963, "dollars": 8.0, "reserved": 8.0, "open": True}
        book = cloud.ledger()
        book["steps"].append(lost)
        cloud._save(book)
        words = []
        states = iter([{"nothing_runs": False, "apps_running": ["uavatar-m01 ephemeral"], "containers": 1}] + [{"nothing_runs": True, "apps_running": [], "containers": 0}] * 5)
        with mock.patch.object(cloud, "proof", side_effect=lambda *a, **k: next(states)), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(cloud, "run_app", side_effect=lambda word, *a, **k: words.append(word) or {"result": {}}):
            done = cloud.gpu_step("b", "jobs", {"run": "b-twelve"}, lambda _: None)
        self.assertEqual(words, ["follow"])  # followed, not started
        self.assertTrue(done["followed"])
        self.assertFalse(done["open"])
        self.assertEqual(len(cloud.ledger()["steps"]), 1)

    def test_a_lost_run_that_ended_is_settled_from_its_watch_before_the_next(self) -> None:
        lost = {"id": "a-jobs-1", "step": "a", "word": "jobs", "run": "a-clip", "call": "1", "began": "2026-12-27 05:00:00", "deadline_s": 500, "hourly": 3.963,
                "dollars": 0.6, "reserved": 0.6, "open": True}
        book = cloud.ledger()
        book["steps"].append(lost)
        cloud._save(book)
        with mock.patch.object(cloud, "proof", return_value={"nothing_runs": True, "apps_running": [], "containers": 0}), \
                mock.patch.object(cloud, "run_app", return_value={"text": json.dumps({"seconds": 120.0})}):
            self.assertIsNone(cloud._before_a_start(cloud.ledger(), "b", "jobs"))
        settled = cloud.ledger()["steps"][0]
        self.assertFalse(settled["open"])
        self.assertAlmostEqual(settled["dollars"], 300 / 3600 * 3.963, places=3)


    def test_an_error_is_settled_by_the_proof_not_left_with_its_whole_wall(self) -> None:
        quiet = {"nothing_runs": True, "apps_running": [], "containers": 0}
        with mock.patch.object(cloud, "proof", return_value=quiet), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=self._rates()), \
                mock.patch.object(cloud, "run_app", side_effect=RuntimeError("no network")):
            done = cloud.gpu_step("a", "jobs", {"run": "a-clip"}, lambda _: None, dollars=0.6)
        self.assertFalse(done["open"])
        self.assertLess(done["dollars"], 0.01)
        self.assertIn("no network", done["answer"]["problem"])


class TalkPage(unittest.TestCase):
    def test_only_this_page_starts_the_card(self) -> None:
        from trainer.gpu import talk

        good = {"Host": "127.0.0.1:8797", "Origin": "http://127.0.0.1:8797"}
        self.assertTrue(talk.allowed(good, "/start?t=abc", 8797, "abc"))
        self.assertFalse(talk.allowed(good, "/start", 8797, "abc"))
        self.assertFalse(talk.allowed(good, "/start?t=abd", 8797, "abc"))
        self.assertFalse(talk.allowed({"Host": "evil.example:8797"}, "/start?t=abc", 8797, "abc"))  # DNS rebinding
        self.assertFalse(talk.allowed({"Host": "127.0.0.1:8797", "Origin": "https://evil.example"}, "/start?t=abc", 8797, "abc"))


class ModalWords(unittest.TestCase):
    def test_only_looking_words_pass(self) -> None:
        from trainer.gpu import __main__ as gpu

        with mock.patch.object(cloud, "cli", return_value="[]") as cli:
            for words in (["run", "x.py"], ["deploy", "x.py"], ["serve", "x.py"], ["shell"], ["app", "stop", "ap-1"], ["volume", "rm", "x", "/"]):
                self.assertEqual(gpu.main(["modal", *words]), 1, words)
            self.assertEqual(gpu.main(["modal", "app", "list"]), 0)
        self.assertEqual(cli.call_count, 1)


if __name__ == "__main__":
    unittest.main()
