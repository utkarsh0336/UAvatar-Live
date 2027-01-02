"""The place "modal" without Modal: the walls, the nets in the code, the proof, the keys. No GPU, no internet, no key."""
from __future__ import annotations

import ast
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trainer.gpu import cloud, keys

APP = Path(cloud.APP)
# Made-up walls: the owner's real ones stay out of git, in the private folder (cloud.walls).
WALLS = {"month": 38.0, "steps": {"a": 2.0, "b": 10.0, "c": 12.0, "d": 8.0, "e": 6.0, "f": 2.0}, "up_to": {"a": 2.0, "b": 12.0, "c": 24.0, "d": 32.0, "e": 38.0},
         "practice": 2.0}
_WALLS_ROOM = None
_FOLDER = mock.Mock()
_FOLDER_PATCH = mock.patch.object(cloud, "folder", _FOLDER)
DAY = f"{cloud.datetime.now():%Y%m%d}"


def setUpModule() -> None:
    import tempfile

    global _WALLS_ROOM
    _WALLS_ROOM = tempfile.TemporaryDirectory()
    file = Path(_WALLS_ROOM.name) / "walls.json"
    file.write_text(json.dumps(WALLS), "utf-8")
    os.environ["TRAINER_MODAL_WALLS"] = str(file)
    _FOLDER.return_value = Path(_WALLS_ROOM.name) / "modal"  # no test ever reads or writes the book in the private folder, also one that forgets to patch it
    _FOLDER_PATCH.start()


def tearDownModule() -> None:
    os.environ.pop("TRAINER_MODAL_WALLS", None)
    _FOLDER_PATCH.stop()
    _WALLS_ROOM.cleanup()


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
        self.assertEqual(made, 12)  # fill, jobs, voices, card, voice_card, speaking, late, measure, fast, beside, idle, Live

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

    def test_the_fill_ends_with_its_deadline_not_its_three_hours(self) -> None:
        limits = [ast.unparse(k.value) for n in ast.walk(self.tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "with_options"
                  and getattr(n.func.value, "id", "") == "fill" for k in n.keywords if k.arg == "timeout"]
        self.assertEqual(limits, ["int(float(order['deadline'])) + SAFE"])  # deadline + 60 s, inside its reservation of deadline + 120 s
        self.assertNotIn("fill.remote(", self.text)  # never with the decorator's 3 hours alone

    def test_the_fill_has_no_gpu(self) -> None:
        fill = _decorators(self.tree)["fill"][0]
        self.assertNotIn("gpu", {k.arg for k in fill.keywords})

    def test_the_base_functions_have_no_gpu(self) -> None:
        for name in ("jobs", "measure", "fast"):
            self.assertNotIn("gpu", {k.arg for k in _decorators(self.tree)[name][0].keywords}, name)


class Walls(unittest.TestCase):
    def book(self, **more) -> dict:
        return {"month": "2026-12", "start": 0.0, "steps": [], "practice": [], "judged": {}} | more

    def test_what_a_step_leaves_goes_to_the_next_never_back(self) -> None:
        a, b, c = ({"step": s, "word": "jobs", "dollars": d} for s, d in (("a", 0.4), ("b", 9.5), ("c", 14.0)))
        self.assertEqual(cloud.wall("a", 0, self.book()), 2.0)
        self.assertAlmostEqual(cloud.wall("a", 0.4, self.book(steps=[a])), 1.6)
        self.assertAlmostEqual(cloud.wall("b", 0.4, self.book(steps=[a])), 11.6)  # b's 10 and what a left
        self.assertAlmostEqual(cloud.wall("b", 9.9, self.book(steps=[a, b])), 2.1)
        self.assertAlmostEqual(cloud.wall("c", 9.9, self.book(steps=[a, b])), 14.1)  # c's 12, and 1.6 + 0.5 left by a and b
        self.assertAlmostEqual(cloud.wall("b", 23.9, self.book(steps=[a, b, c])), 2.1)  # never back: c's use does not change b
        self.assertAlmostEqual(cloud.wall("d", 23.9, self.book(steps=[a, b, c])), 8.1)  # 8 and what a to c left: 32 - 23.9
        self.assertEqual(cloud.wall("e", 23.9, self.book(steps=[a, b, c], judged={"c": "good"})), 6.0)  # e's wall alone, nothing of the others

    def test_the_wall_of_e_always_stays(self) -> None:
        book = self.book(start=0.0, practice=[{"dollars": 0.6}])
        self.assertAlmostEqual(cloud.wall("d", 31.6, book), 0.4)  # 38 - 6 - 31.6
        self.assertEqual(cloud.wall("e", 31.6, book), 0.0)  # not before the judges said "c good"
        book["judged"]["c"] = "good"
        self.assertAlmostEqual(cloud.wall("e", 31.6, book), 6.0)  # its own wall, not what the month leaves
        book["steps"] = [{"step": "e", "word": "live", "dollars": 4.0}]
        self.assertAlmostEqual(cloud.wall("d", 31.6, book), 4.4)  # 38 - (6 - 4) - 31.6: only what is left of e is kept

    def test_the_owners_order(self) -> None:
        done = lambda step, word="jobs": {"step": step, "word": word, "dollars": 0.1, "open": False}  # noqa: E731
        book = self.book()
        self.assertIn("waits for step a", cloud.in_order(book, "b"))
        for step in ("c", "d", "e", "f"):
            self.assertTrue(cloud.in_order(book, step), step)
        book["steps"] = [done("a")]
        self.assertEqual(cloud.in_order(book, "b"), "")
        self.assertIn("waits for step b", cloud.in_order(book, "c"))
        book["chosen"] = {"up_2": "old"}  # the old ones never stand in for b
        self.assertIn("waits for step b", cloud.in_order(book, "c"))
        book["steps"].append(done("b"))
        self.assertIn("choose", cloud.in_order(book, "c"))
        book["judged"]["b"] = "good"
        self.assertIn("choose", cloud.in_order(book, "c"))
        book["chosen_from_b"] = True
        self.assertEqual(cloud.in_order(book, "c"), "")
        self.assertIn("waits for step c", cloud.in_order(book, "d"))
        book["steps"].append(done("c", "measure"))
        for step in ("d", "e", "f"):
            self.assertEqual(cloud.in_order(book, step), "", step)
        self.assertIn("after new tries", cloud.in_order(book, "d", "measure"))

    def test_an_earlier_step_never_runs_again_once_the_next_began(self) -> None:
        line = lambda step, word="jobs", d=0.1: {"step": step, "word": word, "dollars": d, "open": False}  # noqa: E731
        book = self.book(steps=[line("a", d=1.84)])
        self.assertEqual(cloud.in_order(book, "a"), "")  # before b, a may run again with its own rest
        book["steps"].append(line("b", d=8.16))
        self.assertIn("does not run again", cloud.in_order(book, "a"))  # a's rest belongs to b now
        self.assertAlmostEqual(cloud.wall("c", 10.0, book), 14.0)  # c: 12 and what a and b left (0.16 + 1.84); no second a can cut it
        book |= {"judged": {"b": "good"}, "chosen_from_b": True}
        book["steps"].append(line("c", "measure"))
        self.assertIn("does not run again", cloud.in_order(book, "b"))
        book["steps"] += [line("d"), line("d"), line("d", "measure")]
        self.assertIn("does not run again", cloud.in_order(book, "c"))
        self.assertEqual(cloud.in_order(book, "d", "measure"), "")  # d's rounds and its film stay inside d
        self.assertEqual(cloud.in_order(book, "d", "jobs"), "")  # (its wall stops a third round)

    def test_practice_keeps_to_the_month_and_never_touches_e(self) -> None:
        import tempfile

        rates = {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}
        steps = [{"step": s, "word": "jobs", "dollars": d, "open": False} for s, d in (("a", 2.0), ("b", 10.0), ("c", 12.0), ("d", 7.999))]  # 31.999 of 38
        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", return_value=Path(room)), mock.patch.object(cloud, "run_app") as started, \
                mock.patch.object(cloud, "proof", return_value={"nothing_runs": True, "apps_running": [], "containers": 0}), mock.patch.object(cloud, "log"), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=rates), \
                mock.patch.object(cloud, "stored_dollars", return_value=0.0):
            cloud._save(self.book(month=f"{cloud.datetime.now():%Y-%m}", steps=steps))
            self.assertAlmostEqual(cloud.room(cloud.ledger()), 0.001)  # 38 - 6 kept for e - 31.999: less than even the proof of stopping (about 0.002)
            with mock.patch.object(cloud, "practice_wall", return_value=2.0):  # the practice wall alone would allow it
                self.assertRaises(cloud.Refused, cloud.prove_stop, lambda _: None)
            for start in (lambda: cloud.cpu_step("practice", "jobs", {"run": "practice-clips"}),):
                with self.assertRaises(cloud.Refused):
                    start()
            self.assertEqual(cloud.ledger()["practice"], [])  # nothing reserved
        started.assert_not_called()

    def test_f_ends_by_itself_long_before_its_wall(self) -> None:
        import tempfile

        rates = {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}
        seen = {}
        steps = [{"step": s, "word": "jobs", "dollars": 0.5, "open": False} for s in "abc"]  # 1.5 of 38: f's wall is nearly the whole month
        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", return_value=Path(room)), mock.patch.object(cloud, "log"), \
                mock.patch.object(cloud, "proof", return_value={"nothing_runs": True, "apps_running": [], "containers": 0}), \
                mock.patch.object(cloud, "stop_all", return_value=[]), mock.patch.object(cloud, "stored_dollars", return_value=0.0), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 1.5, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=rates), \
                mock.patch.object(cloud, "run_app", side_effect=lambda word, order, *a, **k: seen.update(order) or {"result": {}}):
            cloud._save(self.book(month=f"{cloud.datetime.now():%Y-%m}", steps=steps))
            self.assertGreater(cloud.wall("f", 1.5, cloud.ledger()), 25)
            cloud.gpu_step("f", "voices", {"run": "f-voice"}, lambda _: None)
        self.assertEqual(seen["deadline"], cloud.LONGEST * cloud.ESTIMATE["f"])  # twice its estimate, not the 25 dollars of the month

    def test_c_never_starts_before_b_even_with_its_wall(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", return_value=Path(room)), mock.patch.object(cloud, "run_app") as started, \
                mock.patch.object(cloud, "proof", return_value={"nothing_runs": True, "apps_running": [], "containers": 0}), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), \
                mock.patch.object(cloud, "rates", return_value={"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}):
            cloud._save(self.book(month=f"{cloud.datetime.now():%Y-%m}", steps=[{"step": "a", "word": "jobs", "dollars": 0.5, "open": False}], chosen={"up_2": "old"}))
            with self.assertRaises(cloud.Refused) as said:
                cloud.gpu_step("c", "measure", {"run": "c-live"}, lambda _: None)
        self.assertIn("step b", str(said.exception))
        started.assert_not_called()

    def test_f_only_with_its_wall_left_beyond_e_and_then_what_is_left(self) -> None:
        self.assertEqual(cloud.wall("f", 30.1, self.book()), 0.0)  # 38 - 6 kept for e - 30.1 = 1.9
        self.assertEqual(cloud.wall("f", 30.0, self.book()), 2.0)
        self.assertEqual(cloud.wall("f", 20.0, self.book()), 12.0)  # what is left of the month beyond e

    def test_a_wall_that_is_no_finite_number_stops_everything(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as room:
            for bad in ('"month": NaN', '"month": Infinity', '"month": 1e400', '"month": -1', '"month": "many"'):
                text = json.dumps(WALLS).replace('"month": 38.0', bad)
                (Path(room) / "w.json").write_text(text, "utf-8")
                with mock.patch.dict(os.environ, TRAINER_MODAL_WALLS=str(Path(room) / "w.json")), self.assertRaises(cloud.Refused, msg=bad):
                    cloud.wall("b", 0, self.book())
            broken = dict(WALLS, steps={"a": 1.0})  # a step without its wall
            (Path(room) / "w.json").write_text(json.dumps(broken), "utf-8")
            with mock.patch.dict(os.environ, TRAINER_MODAL_WALLS=str(Path(room) / "w.json")), self.assertRaises(cloud.Refused):
                cloud.walls()

    def test_without_the_private_walls_nothing_starts(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, TRAINER_MODAL_WALLS=str(Path(room) / "none.json")):
            with self.assertRaises(cloud.Refused):
                cloud.wall("a", 0, self.book())
            with self.assertRaises(cloud.Refused):
                cloud.MONTH  # noqa: B018
        text = (Path(cloud.__file__)).read_text("utf-8") + (Path(cloud.__file__).parent / "prompt14.py").read_text("utf-8")
        for real in ("MONTH = 27", '"b": 8.0', '"e": 3.0'):
            self.assertNotIn(real, text)  # the owner's walls are not in the code

    def test_d_at_most_two_rounds_and_the_film_after_them(self) -> None:
        done = [{"step": s, "word": "jobs", "dollars": d} for s, d in (("a", 1.0), ("b", 9.0), ("c", 11.0), ("d", 0.1), ("d", 0.1))]
        self.assertEqual(cloud.wall("d", 21.2, self.book(steps=done), word="jobs"), 0.0)
        self.assertAlmostEqual(cloud.wall("d", 21.2, self.book(steps=done), word="measure"), 10.8)  # the film again, within d's wall: 32 - 21.2

    def test_nothing_beyond_the_month(self) -> None:
        self.assertEqual(cloud.wall("b", 38.5, self.book()), 0.0)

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
        self.assertEqual(stopped, [("app", "stop", "--yes", "ap-1"), ("container", "stop", "--yes", "ta-1")])  # without --yes Modal asks, and nothing would stop
        # the app first: a container stopped alone hands its inputs to a new container (modal 1.7.1), so a fresh card could start

    def test_an_app_that_does_not_stop_keeps_its_containers_untouched(self) -> None:
        def cli(*w, **k):
            if w[:2] == ("app", "stop"):
                raise cloud.Refused("timeout")
            done.append(w)

        done, said = [], []
        with mock.patch.object(cloud, "apps", return_value=[{"app_id": "ap-1", "description": "uavatar-m01", "state": "ephemeral"}]), \
                mock.patch.object(cloud, "containers", return_value=[{"container_id": "ta-1", "app_id": "ap-1"}]), mock.patch.object(cloud, "cli", side_effect=cli), \
                mock.patch.object(cloud, "log", side_effect=said.append):
            cloud.stop_all()
        self.assertEqual(done, [])  # never container by container: that would give its input to a fresh card
        self.assertIn("did not stop", said[-1])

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

    def test_what_stays_is_kept_for_until_the_end_of_the_month(self) -> None:
        now = cloud.datetime(2026, 12, 27, 13, 0)
        st = cloud.storage(self.book(), 0.09, now)
        a_day = 0.09 / cloud.A_MONTH_DAYS
        self.assertAlmostEqual(st["so_far"], 143.0 * a_day * 0.5, places=2)
        self.assertAlmostEqual(st["to_come"], 143.0 * a_day * (4 + 11 / 24), places=2)  # until 1 January: nobody deletes it any more

    def test_in_the_next_month_only_the_days_of_that_month_count(self) -> None:
        a_day = 0.09 / cloud.A_MONTH_DAYS
        st = cloud.storage(self.book(month="2027-01"), 0.09, cloud.datetime(2027, 1, 2, 12, 0))  # filled in December
        self.assertAlmostEqual(st["so_far"], 143.0 * a_day * 1.5, places=2)
        self.assertAlmostEqual(st["to_come"], 143.0 * a_day * 29.5, places=2)

    def test_a_bill_that_says_nothing_yet_counts_as_the_month_before_ended(self) -> None:
        rates, silent = {"storage": 0.09}, {"all": 0.0, "volumes": 0.0, "volumes_given_back": 0.0}
        self.assertGreater(cloud.stored_dollars(self.book(), rates, silent), 0)
        free = self.book(storage_free=True)
        self.assertEqual(cloud.stored_dollars(free, rates, silent), 0.0)
        self.assertGreaterEqual(cloud.stored_dollars(free, rates, silent | {"volumes": 1.2}), 1.2)  # as soon as the bill shows a cost that it keeps, that counts
        with mock.patch.object(cloud, "walls", return_value=cloud.walls() | {"STORAGE_FREE": True}):
            self.assertEqual(cloud.stored_dollars(self.book(), rates, silent), 0.0)

    def test_deleted_parts_cost_no_more_and_late_ones_a_day_more(self) -> None:
        now = cloud.datetime(2026, 12, 29, 12, 0)
        late = cloud.storage(self.book(), 0.09, now)
        gone = cloud.storage(self.book(deleted={"wan": "2026-12-27 20:00:00"}), 0.09, now)
        self.assertGreater(late["to_come"], gone["to_come"] + 117.5 * 0.09 / cloud.A_MONTH_DAYS * 0.99)
        self.assertLess(gone["so_far"], late["so_far"])

    def test_storage_that_the_bill_gives_back_costs_nothing(self) -> None:
        said = {"metered_cost": "19.5", "metered_cost_breakdown": {"volumes": "3.2"}, "adjustments": {"free_storage": "-3.2"}}
        rates = {"storage": 0.09}
        with mock.patch.object(cloud, "_json", return_value=said):
            parts = cloud.bill_parts()
        self.assertEqual(parts, {"all": 19.5, "volumes": 3.2, "volumes_given_back": 3.2})
        self.assertEqual(cloud.stored_dollars(self.book(), rates, parts), 0.0)
        for less in ({"volumes_given_back": 3.0}, {"volumes_given_back": 0.0}):  # only a part of it, or nothing: all of it counts
            self.assertGreaterEqual(cloud.stored_dollars(self.book(), rates, parts | less), 3.2)
        self.assertGreater(cloud.stored_dollars(self.book(), rates, {"all": 0.0, "volumes": 0.0}), 0.0)  # a bill that says nothing of it yet

    def test_the_month_keeps_the_volumes(self) -> None:
        book = self.book()
        self.assertEqual(cloud.wall("e", 37.0, book), 1.0)
        self.assertEqual(cloud.wall("e", 37.0, book, stored=0.75), 0.25)
        self.assertEqual(cloud.wall("d", 25.0, book, stored=1.2), 38 - 6 - 25 - 1.2)  # the step walls stay, the month gives less
        self.assertEqual(cloud.wall("f", 29.0, book, stored=1.2), 0.0)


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
        book = cloud.ledger()
        book["steps"].append({"id": "a-jobs-0", "step": "a", "word": "jobs", "dollars": 0.5, "open": False})  # a came first
        cloud._save(book)
        with mock.patch.object(cloud, "proof", return_value=quiet), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.5, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=self._rates()), \
                mock.patch.object(cloud, "run_app", side_effect=run):
            done = cloud.gpu_step("b", "jobs", {"run": "b-twelve"}, lambda _: None)
        during = seen["during"][-1]
        self.assertTrue(during["open"])
        self.assertEqual(during["dollars"], during["reserved"])
        hourly = cloud.per_hour(self._rates(), gpu=True)
        self.assertEqual(during["wall"], round(min(11.5, cloud.LONGEST * cloud.ESTIMATE["b"] / 3600 * hourly / cloud.SHARE), 2))  # b's 10 and a's 1.5, at most its time limit
        self.assertLessEqual(during["deadline_s"], cloud.LONGEST * cloud.ESTIMATE["b"])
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


    def test_step_e_from_the_page_stops_and_proves_in_its_thread(self) -> None:
        """The page runs e in a thread of its own: no signal there, and the page shows Modal's real list, not a sentence."""
        import time as clock

        from trainer.gpu import talk

        book = cloud.ledger()
        book["judged"] = {"c": "good"}
        book["steps"] = [{"id": "c-measure-0", "step": "c", "word": "measure", "dollars": 0.0, "open": False}]  # e comes after c
        cloud._save(book)
        stops = []
        quiet = {"nothing_runs": True, "apps_running": [], "containers": 0}
        with mock.patch.object(cloud, "proof", return_value=quiet), mock.patch.object(cloud, "stop_all", side_effect=lambda: stops.append(1) or []), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=self._rates()), \
                mock.patch.object(cloud, "run_app", return_value={"live": "ended"}), mock.patch.object(talk.Talk, "_pages", return_value=""):
            page = talk.Talk()
            page.start()
            for _ in range(100):
                if page.state in ("ended", "unproved"):
                    break
                clock.sleep(0.05)
        self.assertEqual(page.state, "ended")
        self.assertTrue(page.show()["proof"]["nothing_runs"])
        self.assertEqual(stops, [1])
        line = cloud.ledger()["steps"][-1]
        self.assertEqual((line["step"], line["word"], line["open"], line["nothing_runs"]), ("e", "live", False, True))

    def test_the_page_says_so_when_the_proof_fails(self) -> None:
        import time as clock

        from trainer.gpu import talk

        running = {"nothing_runs": False, "apps_running": ["uavatar-m01 ephemeral"], "containers": 1}
        with mock.patch.object(cloud, "proof", return_value=running), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), mock.patch.object(cloud, "rates", return_value=self._rates()), \
                mock.patch.object(cloud, "run_app") as started, mock.patch.object(talk.Talk, "numbers", return_value={"allowed": True}):
            page = talk.Talk()
            page.start()
            for _ in range(100):
                if page.state in ("ended", "unproved"):
                    break
                clock.sleep(0.05)
        self.assertEqual(page.state, "unproved")
        started.assert_not_called()  # something ran already: e did not begin


class Upload(unittest.TestCase):
    def test_only_what_the_run_needs_leaves_this_pc(self) -> None:
        import tempfile

        from trainer.gpu import prompt14

        with tempfile.TemporaryDirectory() as room:
            a = Path(room) / "eitan"
            for f in ("avatar.json", "events.jsonl", "consent/form.pdf", "photos/head_front.png", "photos/body_45_left.png", "photos/board_closeup.png",
                      "poses/face/try-01/pose.png", "clips/up_2/try-01/clip.mp4", "clips/up_2/try-01/raw.mkv", "lesson/try-01/s01.wav", "voices/calm/voice.wav"):
                (a / f).parent.mkdir(parents=True, exist_ok=True)
                (a / f).write_text("x")
            sent = []

            def upload(word, order, seconds, shown, **k):
                sent.extend(str(f.relative_to(order["from"])).replace("\\", "/") for f in Path(order["from"]).rglob("*") if f.is_file())
                return {}

            with mock.patch.object(cloud, "run_app", side_effect=upload), mock.patch.object(prompt14, "SAMPLE", ()):
                prompt14.upload_avatar(a, lambda _: None)
        self.assertEqual(sorted(sent), ["avatar.json", "clips/up_2/try-01/clip.mp4", "lesson/try-01/s01.wav", "photos/board_closeup.png", "photos/head_front.png",
                                        "poses/face/try-01/pose.png", "voices/calm/voice.wav"])


class MiddlesFirst(unittest.TestCase):
    """b: the picture model makes every middle first, then the video model is loaded once (part 4: one run, the model loaded only once)."""

    def test_the_middle_becomes_an_input_and_the_clip_asks_no_picture(self) -> None:
        import tempfile

        from trainer.contract import Job
        from trainer.steps import clips

        with tempfile.TemporaryDirectory() as room:
            given = Path(room) / "in"
            given.mkdir()
            for name in ("first.png", "front.png", "looking.png"):
                (given / name).write_bytes(b"x")
            made = Path(room) / "made.png"
            made.write_bytes(b"middle")
            job = Job(id="j", avatar="eitan", place="modal", kind="clip.make", step="movements", item="back_2", name="back", attempt=1, needs=[],
                      inputs={"first": "first.png", "front": "front.png", "looking": "looking.png"}, settings={"there_and_back": True, "seed": 3, "frames": 49},
                      memory_gb=80, minutes=1)
            with mock.patch.object(clips.look_back, "make", return_value=made) as make:
                self.assertTrue(clips.middle_first(job, given))
                self.assertFalse(clips.middle_first(job, given))  # once only
            self.assertEqual(make.call_count, 1)
            self.assertEqual(job.inputs["middle"], "middle.png")
            self.assertEqual((given / "middle.png").read_bytes(), b"middle")
            back = Job(id="k", avatar="eitan", place="modal", kind="clip.make", step="movements", item="to_class_1", name="turn", attempt=1, needs=[],
                       inputs={"first": "first.png", "turn": "turn.mkv"}, settings={"seed": 1, "frames": 49}, memory_gb=80, minutes=1)
            self.assertFalse(clips.middle_first(back, given))


class Steps(unittest.TestCase):
    def test_the_film_is_the_speaking_face_then_his_clips_before_the_classroom(self) -> None:
        import subprocess
        import tempfile

        import imageio_ffmpeg
        import numpy as np

        from trainer.gpu import live_measure

        ff = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as room:
            speaking, clip, out = Path(room) / "face.mp4", Path(room) / "clip.mp4", Path(room) / "film.mp4"
            subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=128x128:rate=25:duration=1", "-f", "lavfi", "-i", "sine=duration=1",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(speaking)], check=True)
            writer = imageio_ffmpeg.write_frames(str(clip), (64, 128), fps=25, macro_block_size=8)
            writer.send(None)
            for n in range(10):
                f = np.zeros((128, 64, 3), np.uint8)
                f[:64] = (0, 175, 63)
                f[64 + 16:64 + 48, 16:48] = 255  # the mask below: the person in the middle
                writer.send(f.tobytes())
            writer.close()
            live_measure.joined(speaking, [clip], Path(room) / "none.png", out)
            frames, seconds = imageio_ffmpeg.count_frames_and_secs(str(out))
            raw = subprocess.run([ff, "-v", "error", "-i", str(out), "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE, check=True).stdout
        self.assertAlmostEqual(seconds, 1.4, delta=0.15)
        self.assertGreaterEqual(frames, 33)
        corner = np.frombuffer(raw, np.uint8).reshape(-1, live_measure.HIGH, live_measure.WIDE)[:, 14:46, 14:130]  # "AI teacher" on every picture, white on dark
        self.assertTrue(all(c.max() > 200 and np.median(c) < 60 for c in corner), "the label is on every picture of the film")

    def test_a_again_for_its_clip_only_uses_the_rest_of_its_wall_and_no_live_container(self) -> None:
        from trainer.gpu import prompt14

        with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(), Path("."))), mock.patch.object(prompt14, "clip_jobs"), mock.patch.object(prompt14, "upload_jobs"), \
                mock.patch.object(prompt14, "upload_avatar") as avatar_up, mock.patch.object(prompt14, "live") as live, \
                mock.patch.object(prompt14.cloud, "ledger", return_value={"steps": [], "practice": []}), mock.patch.object(prompt14.cloud, "gpu_step", return_value={"ok": True}) as started:
            prompt14.step("a", lambda _: None, clip_only=True)
        started.assert_called_once()
        self.assertEqual((started.call_args.args[:3], started.call_args.kwargs), (("a", "jobs", {"run": f"a-clip-{DAY}"}), {}))  # no dollars given: the wall of a decides
        live.assert_not_called(), avatar_up.assert_not_called()

    def test_the_film_shows_only_clips_that_passed_and_were_accepted(self) -> None:
        import tempfile

        from trainer.gpu import live_measure

        def clip(id, **more):
            return mock.Mock(**({"id": id, "file": f"clips/{id}/try-01/clip.mp4", "practice": False, "wrong": "", "word": "good", "state": "done", "checks": []} | more))

        movements = [clip("to_board_1", word="", file="clips/to_board_1/try-04/clip.mp4"), clip("write2_1")]  # try-04 waits for the owner (he refused it)
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room)
            for m in movements:
                (folder / m.file).parent.mkdir(parents=True)
                (folder / m.file).write_bytes(b"x")
            (folder / "avatar.json").write_text("{}")
            said, used = {}, []
            avatar = mock.Mock(movements=movements)
            with mock.patch("trainer.contract.Avatar.model_validate_json", return_value=avatar), mock.patch("trainer.steps.face.spoken", return_value=([], "his own")), \
                    mock.patch("trainer.steps.face.film", return_value={"seconds": 1.0}), mock.patch.object(live_measure, "joined", side_effect=lambda s, c, *a: used.extend(c)):
                live_measure.film(folder, folder, said)
            self.assertEqual(used, [folder / "clips/write2_1/try-01/clip.mp4"])
            self.assertEqual(said["film"]["left_out"], {"to_board_1": "not accepted: waits for the owner"})
            for bad, why in ((dict(wrong="green strips"), "not accepted: green strips"), (dict(practice=True), "a stand-in of practice"),
                             (dict(checks=[mock.Mock(ok=False)]), "a check did not pass"), (dict(file="clips/none.mp4"), "no file")):
                self.assertEqual(live_measure.not_for_the_film(clip("write2_1", **bad), folder), why)

    def test_without_the_turn_and_the_writing_he_waits_instead_and_the_film_says_so(self) -> None:
        import tempfile

        from trainer.gpu import live_measure

        def clip(id, **more):
            return mock.Mock(**({"id": id, "file": f"clips/{id}/try-01/clip.mp4", "practice": False, "wrong": "", "word": "good", "state": "done", "checks": []} | more))

        movements = [clip("to_board_1", word="again", wrong="green strips", state="waiting"), clip("write2_1", word="again", wrong="frozen", state="waiting"), clip("wait_1")]
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room)
            for m in movements:
                (folder / m.file).parent.mkdir(parents=True)
                (folder / m.file).write_bytes(b"x")
            (folder / "avatar.json").write_text("{}")
            said, used = {}, []
            with mock.patch("trainer.contract.Avatar.model_validate_json", return_value=mock.Mock(movements=movements)), mock.patch("trainer.steps.face.spoken", return_value=([], "his own")), \
                    mock.patch("trainer.steps.face.film", return_value={"seconds": 1.0}), mock.patch.object(live_measure, "joined", side_effect=lambda s, c, *a: used.extend(c)):
                live_measure.film(folder, folder, said)
        self.assertEqual(used, [folder / "clips/wait_1/try-01/clip.mp4"])
        self.assertIn("wait_1", said["film"]["instead"])
        self.assertEqual(set(said["film"]["left_out"]), {"to_board_1", "write2_1"})

    def test_what_the_judges_saw_as_made_goes_back_through_the_trainers_own_word(self) -> None:
        from trainer.gpu import prompt14

        with tempfile.TemporaryDirectory() as room, mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(id="eitan"), Path(room))), \
                mock.patch("trainer.service.store.Store") as store, mock.patch("trainer.service.avatars.Service.look", autospec=True) as look:
            (Path(room) / "avatar.json").write_text('{"movements": [{"id": "back_2"}, {"id": "ask_1"}]}', "utf-8")
            said = prompt14.send_back({"back_2": "forward, then exactly backwards", "ask_1": "mittens"})
        self.assertEqual(said, {"back_2": "again", "ask_1": "again"})
        words = [(c.args[1], c.args[2].item, c.args[2].word, c.args[2].wrong) for c in look.call_args_list]
        self.assertEqual(words, [("eitan", "movements/back_2", "again", "forward, then exactly backwards"), ("eitan", "movements/ask_1", "again", "mittens")])
        store.return_value.begin.assert_not_called()  # nothing unfinished of a running service is thrown away

    def test_a_changed_clip_ends_its_sentences_as_the_plan_does_and_may_make_its_way_back(self) -> None:
        from trainer.gpu import prompt14
        from trainer.lists import load

        rest = load("movements")["add_to_every_text"]
        got = prompt14.changed({"text": "old", "seed": 1, "frames": 81}, {"text": "The man turns slowly.", "seed": 11,
                                                                          "settings": {"both_ways": True, "back_text": "He turns back.", "frames": 999}})
        self.assertEqual((got["text"], got["back_text"], got["seed"], got["both_ways"], got["frames"]), (f"The man turns slowly. {rest}", f"He turns back. {rest}", 11, True, 81))

    def test_a_clip_that_is_another_backwards_does_not_begin_without_it(self) -> None:
        text = APP.read_text("utf-8")
        check, copy = text.index("that clip was not made"), text.index('shutil.copyfile(root / "done" / other')
        self.assertLess(check, copy)  # b: to_class_1 ran without the turn of to_board_1 and ffmpeg broke

    def test_the_model_works_at_960_and_every_picture_is_made_small_again_with_an_area_filter(self) -> None:
        import numpy as np

        from trainer.steps import clips_full_program as full

        self.assertEqual(full.inside(640, [0, 0, 640, 640]), (960, [0, 0, 960, 960]))
        work, window = full.inside(640, [112, 48, 528, 640])
        self.assertEqual((work, window), (960, [160, 64, 800, 960]))  # outwards to 16, never beyond 960
        self.assertTrue(all(e % 16 == 0 for e in window))
        self.assertEqual(full.inside(640, [112, 48, 528, 640], larger=False), (640, [112, 48, 528, 640]))
        clip = np.zeros((2, 960, 960, 3), np.uint8)
        clip[:, :, 1::2] = 255  # lines one pixel wide: an area filter gives their mean, never a jagged pick
        small = full.smaller(clip, 640)
        self.assertEqual(small.shape, (2, 640, 640, 3))
        self.assertTrue(100 < small[0, 10, 10:20, 0].mean() < 155)

    def test_when_960_does_not_fit_the_reader_leaves_then_640_and_the_answer_says_so(self) -> None:
        import tempfile
        import types

        import numpy as np
        from PIL import Image

        from trainer.steps import clips_full_program as full

        class Full(Exception):
            pass

        sizes = []

        class Pipe:
            text_encoder = mock.Mock(device="cuda")
            vae = mock.Mock()

            def encode_prompt(self, **k):
                return "words", "against"

            def __call__(self, **k):
                sizes.append((k["height"], k["width"], "prompt_embeds" in k, self.text_encoder is None))
                if k["height"] > 640:
                    raise Full("CUDA out of memory")
                return types.SimpleNamespace(frames=[np.full((k["num_frames"], k["height"], k["width"], 3), 0.5, np.float32)])

        fake = types.SimpleNamespace(Generator=lambda where: mock.Mock(manual_seed=lambda s: s), cuda=types.SimpleNamespace(OutOfMemoryError=Full))
        with tempfile.TemporaryDirectory() as room, mock.patch.object(full, "torch", fake), mock.patch.object(full, "STAND_IN", False), mock.patch.object(full, "LARGER", True):
            for name in ("a", "b"):
                Image.new("RGBA", (960, 960), (200, 150, 120, 255)).save(Path(room) / f"{name}.png")
            clips = full.Clips.__new__(full.Clips)
            clips.pipe, clips.load = Pipe(), 1.0
            said = clips.make({"text": "t", "first": str(Path(room) / "a.png"), "last": str(Path(room) / "b.png"), "frames": 5, "size": 640, "seed": 1,
                               "to": str(Path(room) / "raw.npy")})
            made = np.load(Path(room) / "raw.npy")
        self.assertEqual(sizes, [(960, 960, False, False), (960, 960, True, True), (640, 640, False, False)])  # as it is, then the reader away, then 640
        self.assertEqual((said["made_at"], made.shape), (640, (5, 640, 640, 3)))
        self.assertIsNotNone(Pipe.text_encoder)  # the reader is back for the next clip
        self.assertEqual(len(said["spent"]["not_fitted"]), 2)

    def test_the_plan_counts_a_clip_at_960_for_the_wall(self) -> None:
        from trainer.jobs import plan

        self.assertGreaterEqual(plan.seconds("clip.make", "modal"), 3 * 115)  # the model at 960: 3 to 3.5 times as long as at 640
        self.assertEqual(plan.seconds("clip.make", "desktop"), plan.ON_DESKTOP["clip.make"])

    def test_d_pictures_have_their_own_wall_are_no_round_and_keep_the_old_refusals(self) -> None:
        from trainer.gpu import prompt14

        book = {"steps": [{"step": "c", "word": "measure", "dollars": 1.0, "open": False}], "practice": [], "judged": {"c": "good"}}
        with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(), Path("."))), mock.patch.object(prompt14, "middle_jobs") as jobs, \
                mock.patch.object(prompt14, "upload_jobs"), mock.patch.object(prompt14.cloud, "ledger", return_value=book), \
                mock.patch.object(prompt14.cloud, "gpu_step", return_value={"ok": True}) as started:
            with mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0}}):
                self.assertRaisesRegex(prompt14.cloud.Refused, "d_pictures", prompt14.step, "d", lambda _: None, pictures=["talk_open"])
            with mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0, "d_pictures": 2.0}}):
                prompt14.step("d", lambda _: None, pictures=["talk_open", "ask_1"])
                self.assertRaisesRegex(prompt14.cloud.Refused, "needs the clips", prompt14.step, "d", lambda _: None)  # as before
        self.assertEqual((started.call_args.args[:3], started.call_args.kwargs), (("d", "pictures", {"run": f"d-pictures-{DAY}", "clips": ["talk_open", "ask_1"]}), {"dollars": 2.0}))
        book["steps"].append({"step": "d", "word": "pictures", "run": f"d-pictures-{DAY}", "dollars": 0.2, "open": False, "answer": {"result": {"01-talk_open": "done in 9 s"}}})
        with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(), Path("."))), mock.patch.object(prompt14, "middle_jobs"), mock.patch.object(prompt14, "upload_jobs"), \
                mock.patch.object(prompt14.cloud, "ledger", return_value=book), mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0, "d_pictures": 2.0}}), \
                mock.patch.object(prompt14.cloud, "gpu_step", return_value={"ok": True}) as again:
            prompt14.step("d", lambda _: None, pictures=["up_2"])
        self.assertEqual(again.call_args.args[2], {"run": f"d-pictures-{DAY}-2", "clips": ["up_2"]})  # the first candidates stay where they are
        book["steps"].pop()
        jobs.assert_called_once()
        book["steps"].append({"step": "d", "word": "pictures", "dollars": 0.5, "open": False})
        self.assertEqual(cloud.in_order(book, "d", "jobs"), "")
        with mock.patch.object(cloud, "walls", return_value={"MONTH": 38.0, "STEPS": {"a": 2, "b": 10, "c": 12, "d": 8, "e": 6, "f": 2}, "PRACTICE": 2.0}):
            self.assertGreater(cloud.wall("d", 1.5, book, word="jobs"), 0)  # pictures are not one of the two rounds
        book["judged"] = {}
        book["steps"] = []
        self.assertIn("waits for step c", cloud.in_order(book, "d", "pictures"))
        self.assertRaises(prompt14.cloud.Refused, prompt14.middle_jobs, mock.Mock(), Path("."), ["write2_1"])

    def test_d_talk_has_its_own_wall_is_no_round_and_loads_everything_first(self) -> None:
        import tempfile
        from types import SimpleNamespace

        from trainer.gpu import live_measure, prompt14

        book = {"steps": [{"step": "c", "word": "measure", "dollars": 1.0, "open": False}], "practice": [], "judged": {"c": "bad"}}
        with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(), Path("."))), mock.patch.object(prompt14, "upload_avatar") as brought, \
                mock.patch.object(prompt14.cloud, "ledger", return_value=book), mock.patch.object(prompt14.cloud, "gpu_step", return_value={"ok": True}) as started:
            with mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0}}):
                self.assertRaisesRegex(prompt14.cloud.Refused, "d_talk", prompt14.step, "d", lambda _: None, talk=True)
            brought.assert_not_called()
            with mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0, "d_talk": 0.5}}):
                prompt14.step("d", lambda _: None, talk=True)
        self.assertEqual((started.call_args.args[:3], started.call_args.kwargs), (("d", "talk", {"run": f"d-talk-{DAY}", "minutes": 0, "only": "talk"}), {"dollars": 0.5}))
        book["steps"].append({"step": "d", "word": "talk", "run": f"d-talk-{DAY}", "dollars": 0.5, "open": False})
        with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(), Path("."))), mock.patch.object(prompt14, "upload_avatar"), \
                mock.patch.object(prompt14.cloud, "ledger", return_value=book), mock.patch.object(prompt14.cloud, "gpu_step", return_value={"ok": True}) as started, \
                mock.patch.object(prompt14.cloud, "walls", return_value={"STEPS": {"d": 8.0, "d_talk": 0.5}}):
            prompt14.step("d", lambda _: None, talk=True)
        self.assertEqual(started.call_args.args[2]["run"], f"d-talk-{DAY}-2", "a folder of its own: the recordings that were judged stay as they are")
        with mock.patch.object(cloud, "walls", return_value={"MONTH": 38.0, "STEPS": {"a": 2, "b": 10, "c": 12, "d": 8, "e": 6, "f": 2}, "PRACTICE": 2.0}):
            self.assertGreater(cloud.wall("d", 1.5, book, word="jobs"), 0)  # not one of the two rounds
        call = next(n for n in ast.parse(APP.read_text("utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "_call")  # Modal itself is not installed here
        on_the_card = mock.Mock()
        parts = {"jobs": mock.Mock(), "speaking": mock.Mock(), "late": mock.Mock(), "beside": mock.Mock(), "fast": mock.Mock(), "voices": mock.Mock(), "card": mock.Mock(), "voice_card": mock.Mock(), "os": os, "measure": on_the_card, "GPU": "g", "CPU": 4, "MEMORY": 32, "SAFE": 60}
        exec(compile(ast.Module([call], []), "modal_app", "exec"), parts)
        parts["_call"]("talk", {"run": "d-talk", "deadline": 700, "gpu": True, "minutes": 0, "only": "talk"})
        options = on_the_card.with_options.call_args.kwargs
        self.assertEqual((options["env"]["TRAINER_MEASURE_ONLY"], options["timeout"]), ("talk", 760))  # it ends by itself
        on_the_card.with_options.return_value.spawn.assert_called_once_with("d-talk", 700.0, 0)

        a = SimpleNamespace(voice="calm", voices=[SimpleNamespace(id="calm", file="voices/calm/voice.wav", practice=False)], others=[])
        order: list = []
        with tempfile.TemporaryDirectory() as room, mock.patch("trainer.contract.Avatar.model_validate_json", return_value=a), \
                mock.patch.object(live_measure, "STAND_IN", False), mock.patch.object(live_measure, "ONLY", "talk"), \
                mock.patch.object(live_measure, "_avatar", return_value=Path(room)), mock.patch.object(live_measure, "_answers_ready", side_effect=lambda: order.append("server")), \
                mock.patch.object(live_measure, "warm", side_effect=lambda *_: order.append("answer model") or {"load": 39.0}), \
                mock.patch.object(live_measure, "recording", side_effect=lambda folder, root, left, said: order.append(round(left, -1))), \
                mock.patch.object(live_measure, "answers", side_effect=lambda *_: order.append("answers")):
            (Path(room) / "avatar.json").write_text("{}")
            command = live_measure.recorder(Path(room), Path(room) / "out")
            live_measure.measure(Path(room), 0, 700)
        self.assertEqual((command[command.index("--only") + 1], "--model" in command), ("talk", True))
        self.assertEqual(order, ["server", "answer model", 600], "nothing else runs, and everything is loaded first")

    def test_a_chosen_middle_goes_into_the_job_and_the_clip_goes_there_and_back(self) -> None:
        import tempfile

        from trainer.gpu import prompt14

        with tempfile.TemporaryDirectory() as room:
            chosen, into = Path(room) / "3.png", Path(room) / "in"
            chosen.write_bytes(b"png")
            into.mkdir()
            settings = {"text": "t"}
            self.assertEqual(prompt14.with_middle({"middle": str(chosen)}, settings, into), {"middle": "middle.png"})
            self.assertEqual(((into / "middle.png").read_bytes(), settings["there_and_back"], settings["both_ways"]), (b"png", True, True))
            self.assertEqual(prompt14.with_middle({}, settings, into), {})
            self.assertRaises(prompt14.cloud.Refused, prompt14.with_middle, {"middle": str(Path(room) / "none.png")}, {}, into)

    def test_middles_are_planned_for_the_clips_of_round_1(self) -> None:
        from trainer.gpu import prompt14

        self.assertLessEqual({"talk_open", "ask_1", "listen_3", "to_board_1", "up_2", "point_2", "back_2", "step_aside"}, set(prompt14.MIDDLES))
        self.assertEqual(prompt14.MIDDLES["to_board_1"][2], ("half", "writing", "last"))  # the same pictures as make_half
        self.assertIn("out of sight", prompt14.MIDDLES["back_2"][0])
        self.assertIn("no breast pocket", prompt14.MIDDLES["point_2"][0])

    def test_a_middle_between_two_poses_is_the_place_on_the_way(self) -> None:
        import tempfile

        from trainer.gpu import prompt14
        from trainer.steps import clips as clips_

        with tempfile.TemporaryDirectory() as room:
            chosen, into = Path(room) / "2.png", Path(room) / "in"
            chosen.write_bytes(b"png")
            into.mkdir()
            settings = {}
            prompt14.with_middle({"middle": str(chosen)}, settings, into, same=False)
        self.assertEqual(settings, {"through_middle": True})  # no there_and_back: first -> middle -> last
        job = mock.Mock(item="up_2", settings={"through_middle": True, "frames": 17, "seed": 11}, inputs={"first": "first.png", "last": "last.png", "middle": "middle.png"})
        with mock.patch.object(clips_, "_through", return_value={"seconds": 1}) as through, mock.patch.object(clips_.HAND, "ask") as asked:
            clips_.film(job, Path("in"), Path("out/raw.npy"))
        asked.assert_not_called()
        self.assertEqual(through.call_args.args[:2], ([Path("in/first.png"), Path("in/middle.png"), Path("in/last.png")], 9))

    def test_choose_says_good_through_the_service_so_a_later_again_leaves_it(self) -> None:
        import tempfile

        from trainer.gpu import prompt14

        with tempfile.TemporaryDirectory() as room:
            private, folder = Path(room) / "private", Path(room) / "eitan"
            out = private / "runs/d1-again/came/done/01-talk_open/out"
            out.mkdir(parents=True)
            (out / "clip.mp4").write_bytes(b"mp4")
            (out / "notes.txt").write_text("Retouched: two spots at the tip.")
            folder.mkdir()
            (folder / "avatar.json").write_text(json.dumps({"movements": [{"id": "talk_open", "word": "again"}]}))
            book = {"steps": [{"step": "b", "word": "jobs", "dollars": 1.0, "open": False}], "judged": {"b": "bad"}, "practice": []}
            (private / "runs/b-twelve/came").mkdir(parents=True)
            with mock.patch.object(prompt14, "avatar", return_value=(mock.Mock(id="eitan"), folder)), mock.patch.object(prompt14.cloud, "folder", return_value=private), \
                    mock.patch.object(prompt14.cloud, "ledger", return_value=book), mock.patch.object(prompt14.cloud, "_save"), \
                    mock.patch.object(prompt14.cloud, "ran", return_value=True), mock.patch.object(prompt14, "_service") as service:
                said = prompt14.choose(["talk_open=d1-again,wait_1=old"])
            m = json.loads((folder / "avatar.json").read_text())["movements"][0]
        self.assertEqual(said["wait_1"], "old")
        looked = service.return_value.look.call_args_list
        self.assertEqual([(c.args[0], c.args[1].item, c.args[1].word) for c in looked], [("eitan", "movements/talk_open", "good")])
        self.assertEqual((m["word"], m["again"]), ("good", "Retouched: two spots at the tip."))

    def test_the_candidates_of_a_middle_are_all_kept_with_their_measures(self) -> None:
        import tempfile

        from PIL import Image

        from trainer.steps import look_back

        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, {"TRAINER_CLIPS_STAND_IN": "1"}):
            given, out = Path(room) / "in", Path(room) / "out"
            given.mkdir(), out.mkdir()
            pose = Image.new("RGBA", (960, 960), (0, 0, 0, 0))
            pose.paste((90, 120, 170, 255), (380, 150, 580, 960))
            pose.save(given / "first.png")
            Image.new("RGB", (64, 64), (200, 150, 120)).save(given / "front.png")
            job = mock.Mock(inputs={"first": "first.png", "front": "front.png"}, settings={"text": "x", "seeds": [1, 2, 3], "candidates": True})
            files, checks = look_back.candidates(job, given, out)
            measures = json.loads((out / "measures.json").read_text("utf-8"))
        self.assertEqual((checks, set(measures)), ([], {"1", "2", "3"}))  # nothing refused, one line of measures for each seed
        self.assertTrue(all("stylus" in m or "unclear" in m for m in measures.values()))

    def test_the_answer_model_is_loaded_apart_and_one_late_answer_hides_no_other(self) -> None:
        import tempfile

        from trainer.gpu import live_measure
        from trainer.live import knowledge

        reply = mock.Mock(sentences=["Five is taken away first."], sure=True)
        with tempfile.TemporaryDirectory() as room, mock.patch.object(live_measure, "QUICK", True), \
                mock.patch.object(live_measure, "warm", return_value={"load": 41.0, "on_card": True}) as warmed, \
                mock.patch.object(knowledge.Local, "ask", side_effect=[knowledge.NoAnswer("timed out"), reply]), \
                mock.patch("trainer.contract.Avatar.model_validate_json"), mock.patch("trainer.steps.face._own_voice", return_value=b"RIFF"):
            (Path(room) / "avatar.json").write_text("{}")
            said = {}
            live_measure.answers(Path(room), said)
        warmed.assert_called_once()
        a = said["answers"]
        self.assertEqual((a["model"], a["answered"], a["rows"][0]["problem"]), ({"load": 41.0, "on_card": True}, 1, "NoAnswer: timed out"))
        self.assertEqual(a["rows"][1]["first_sentence"], "Five is taken away first.")

    def test_warm_waits_long_for_the_first_load_and_says_where_the_model_sits(self) -> None:
        import io

        from trainer.gpu import live_measure

        waited = []

        def opened(request, timeout):
            waited.append(timeout)
            body = b'{"models": [{"name": "qwen3.5:4b", "size_vram": 3400000000}]}' if str(getattr(request, "full_url", request)).endswith("/api/ps") else b"{}"
            return mock.MagicMock(__enter__=lambda s: io.BytesIO(body), __exit__=lambda *a: False)

        with mock.patch.object(live_measure.urllib.request, "urlopen", side_effect=opened):
            out = live_measure.warm("qwen3.5:4b")
        self.assertEqual((waited[0], out["on_card"]), (live_measure.LOAD_SECONDS, True))
        self.assertGreater(live_measure.LOAD_SECONDS, 30)  # longer than the 30 s that the door of the lesson waits for one answer

    def test_f_reads_then_trains_100_steps_in_one_run(self) -> None:
        import tempfile
        from types import SimpleNamespace

        from trainer.gpu import prompt14

        a = SimpleNamespace(id="eitan")
        read, train = SimpleNamespace(id="voice_text", name="text", tries=0), SimpleNamespace(id="voice_addon", name="add-on", tries=0)
        rows = [("voice", "voice.read", read, [], {"voice": "voices/calm/voice.wav"}, {}),
                ("voice", "voice.train", train, ["others/voice_text"], {"voice": "voices/calm/voice.wav", "sound": ""}, {})]
        with tempfile.TemporaryDirectory() as room:
            folder = Path(room) / "eitan"
            (folder / "voices/calm").mkdir(parents=True)
            (folder / "voices/calm/voice.wav").write_bytes(b"x")
            with mock.patch.object(prompt14.plan, "_training", return_value=rows), mock.patch.object(cloud, "folder", return_value=Path(room) / "modal"):
                root = prompt14.voice_jobs(a, folder, "f-voice")
            second = json.loads((root / "02-voice_addon/job.json").read_text("utf-8"))
            self.assertEqual(second["settings"]["exact"], 100)
            self.assertEqual(second["inputs"]["sound"], "reading.zip")
            self.assertEqual(json.loads((root / "02-voice_addon/needs.json").read_text("utf-8")), {"reading.zip": "01-voice_text/out/reading.zip"})
            self.assertTrue((root / "01-voice_text/in/voice.wav").is_file())
        from trainer.steps import voice_train

        lessons, rounds, batch = 124, 3, 8  # Eitan: 135 sentences, 124 to learn from
        self.assertEqual(voice_train.count(lessons, rounds, batch, most=100), 48)  # a cap alone gave 48 steps
        self.assertEqual(voice_train.count(lessons, rounds, batch, **{k: v for k, v in second["settings"].items() if k in ("most", "exact")}), 100)
        said = (Path(voice_train.__file__).parent / "voice.py").read_text("utf-8") + (Path(voice_train.__file__).parent / "voice_program.py").read_text("utf-8")
        self.assertIn('"exact": job.settings.get("exact", 0)', said)  # it reaches the training
        self.assertIn('m.get("exact", 0))', said)

    def test_c_waits_for_the_recorder_and_for_the_choice(self) -> None:
        import tempfile

        from trainer.gpu import prompt14

        with tempfile.TemporaryDirectory() as room, mock.patch.object(prompt14, "avatar", return_value=(None, Path(room))), \
                mock.patch.object(prompt14, "REPO", Path(room)), mock.patch.object(cloud, "gpu_step") as started:
            with self.assertRaises(cloud.Refused) as said:
                prompt14.step("c")
            self.assertIn("students.py", str(said.exception))
            (Path(room) / "trainer/live").mkdir(parents=True)
            (Path(room) / "trainer/live/students.py").write_text("")
            with mock.patch.object(cloud, "ledger", return_value={"steps": [], "practice": []}), self.assertRaises(cloud.Refused) as said:
                prompt14.step("c")
            self.assertIn("step b", str(said.exception))
            b_done = {"steps": [{"step": "a", "word": "jobs", "open": False}, {"step": "b", "word": "jobs", "open": False}], "practice": [], "judged": {"b": "good"}}
            with mock.patch.object(cloud, "ledger", return_value=b_done), self.assertRaises(cloud.Refused) as said:
                prompt14.step("c")
            self.assertIn("choose", str(said.exception))
        started.assert_not_called()

    def test_c_records_his_talk_in_the_same_container(self) -> None:
        import tempfile
        from types import SimpleNamespace

        from trainer.gpu import live_measure

        self.assertTrue(live_measure.RECORDER.is_file())  # M20's recorder is in this copy
        a = SimpleNamespace(voice="calm", voices=[SimpleNamespace(id="calm", file="voices/calm/voice.wav", practice=False)], others=[])
        with tempfile.TemporaryDirectory() as room, mock.patch("trainer.contract.Avatar.model_validate_json", return_value=a):
            (Path(room) / "avatar.json").write_text("{}")
            with mock.patch.object(live_measure, "STAND_IN", False):
                real = live_measure.recorder(Path(room), Path(room) / "out")
            with mock.patch.object(live_measure, "STAND_IN", True):
                practice = live_measure.recorder(Path(room), Path(room) / "out")
        self.assertEqual(real[real.index("--only") + 1], "step c")
        self.assertEqual((real[real.index("--voices") + 1], Path(real[real.index("--voice-file") + 1]).name), ("gpu", "voice.wav"))
        self.assertIn("--text", practice)
        self.assertNotIn("--voices", practice)

    def test_a_hanging_recorder_ends_at_its_own_limit(self) -> None:
        import sys
        import tempfile
        import time as clock

        from trainer.gpu import live_measure

        said: dict = {}
        with tempfile.TemporaryDirectory() as room, mock.patch.object(live_measure, "RECORD_SECONDS", 2), \
                mock.patch.object(live_measure, "recorder", return_value=[sys.executable, "-c", "import time; time.sleep(60)"]):
            began = clock.monotonic()
            live_measure.recording(Path(room), Path(room), 5000, said)  # the rest of the wall would be long: its own limit counts
            self.assertLess(clock.monotonic() - began, 20)
        self.assertIn("its own limit", said["recording"]["ended"])
        self.assertNotEqual(said["recording"]["exit"], 0)

    def test_f_says_why_the_look_waits(self) -> None:
        from trainer import tools
        from trainer.gpu import prompt14

        kinds = {k for t in tools.TOOLS.values() for k in t.kinds}
        self.assertIn("voice.train", kinds)  # the voice add-on has its trainer: f runs it
        self.assertNotIn("look.train", kinds)  # the look add-on has none: f says so
        self.assertIn("look.train", prompt14.LOOK_WAITS)


class TalkPage(unittest.TestCase):
    def test_the_buttons_are_found_by_id_and_hidden_means_hidden(self) -> None:
        import re

        from trainer.gpu import talk

        script = talk.PAGE.split("<script>")[1]
        ids = re.findall(r'id="(\w+)"', talk.PAGE)
        self.assertIn("endBtn", ids)
        for name in ids + ["stop", "start"]:  # an element is never reached by its id as a global name: window.stop() is not the button
            self.assertIsNone(re.search(rf"(?<![\w.$\"']){name}\.", script), name)
        self.assertIn("[hidden]{display:none!important}", talk.PAGE)
        self.assertIn('go.removeAttribute("href")', script)  # no stale address after the end

    def test_every_text_in_three_languages_and_every_reason_said(self) -> None:
        import re

        from trainer.gpu import talk

        self.assertEqual(set(talk.TEXTS["en"]), set(talk.TEXTS["he"]))
        self.assertEqual(set(talk.TEXTS["en"]), set(talk.TEXTS["ar"]))
        code = Path(talk.__file__).read_text("utf-8")
        for why in set(re.findall(r'"(judges|walls|wall|order|numbers|refused|lost|broken|time)"', code)):
            self.assertIn(f"why_{why}", talk.TEXTS["he"])
        for lang in ("en", "he", "ar"):
            self.assertIn("GPU", talk.TEXTS[lang]["price"])  # a graphics card, not a ticket
            self.assertIn("AI", talk.TEXTS[lang]["ai"] + talk.TEXTS[lang]["photo"]) if lang != "ar" else self.assertIn("الذكاء الاصطناعي", talk.TEXTS[lang]["ai"])

    def test_the_page_says_that_he_is_made_by_ai(self) -> None:
        from trainer.gpu import talk

        for lang, true, false in (("en", "made by AI, not a real person", ("photos", "consent")), ("he", "נוצר בבינה מלאכותית, לא אדם אמיתי", ("מתמונות", "בהסכמתו")),
                                  ("ar", "صُنع بالذكاء الاصطناعي، وليس شخصًا حقيقيًا", ("صور", "بموافقته"))):
            self.assertIn(true, talk.TEXTS[lang]["photo"])
            for word in false:
                self.assertNotIn(word, " ".join(talk.TEXTS[lang].values()), lang)

    def _ended(self, live, proof=None) -> "talk.Talk":
        import time as clock

        from trainer.gpu import talk

        quiet = proof or {"nothing_runs": True, "apps_running": [], "containers": 0}
        with mock.patch.object(cloud, "proof", return_value=quiet), mock.patch.object(cloud, "stop_all", return_value=[]), \
                mock.patch.object(talk.Talk, "numbers", return_value={"allowed": True}), mock.patch.object(talk.Talk, "_live", live), \
                mock.patch.object(talk.Talk, "_pages", return_value="http://127.0.0.1:1/#teacher/eitan"):
            page = talk.Talk()
            page.start()
            for _ in range(200):
                if page.state in ("ended", "unproved"):
                    break
                clock.sleep(0.02)
            return page

    def test_a_lost_line_a_refusal_and_a_failed_proof_are_said(self) -> None:
        def lost(self, looked):
            looked("Open: the service on the card answers at http://127.0.0.1:5999, the face at 127.0.0.1:6000.")
            raise RuntimeError("the tunnel broke: connection reset")

        def refused(self, looked):
            raise cloud.Refused("Step e does not begin.")

        def gone(self, looked):
            looked("Open: the service on the card answers at http://127.0.0.1:5999, the face at 127.0.0.1:6000.")
            return {"proof": {"nothing_runs": True}}

        page = self._ended(lost)
        self.assertEqual((page.state, page.why), ("ended", "lost"))
        self.assertIn("connection reset", page.show()["detail"])
        self.assertEqual(page.show()["page"], "")  # the address of the stopped pages is gone
        page = self._ended(refused)
        self.assertEqual((page.state, page.why, page.detail), ("ended", "refused", "Step e does not begin."))
        page = self._ended(gone)  # the card went away without the button: said, not hidden
        self.assertEqual((page.state, page.why), ("ended", "lost"))
        page = self._ended(lost, proof={"nothing_runs": False, "apps_running": ["x"], "containers": 1})
        self.assertEqual(page.state, "unproved")  # never "ended" without Modal's proof

    def test_end_now_ends_and_is_never_ended_before_the_proof(self) -> None:
        import threading
        import time as clock

        from trainer.gpu import talk

        gate = threading.Event()

        def live(self, looked):
            looked("Open: the service on the card answers at http://127.0.0.1:5999, the face at 127.0.0.1:6000.")
            self._wait()
            gate.wait(5)  # stopping and the proof take a while
            return {"proof": {"nothing_runs": True}}

        with mock.patch.object(cloud, "proof"), mock.patch.object(cloud, "stop_all"), mock.patch.object(talk.Talk, "numbers", return_value={"allowed": True}), \
                mock.patch.object(talk.Talk, "_live", live), mock.patch.object(talk.Talk, "_pages", return_value="http://127.0.0.1:1/#teacher/eitan"):
            page = talk.Talk()
            page.start()
            for _ in range(100):
                if page.state == "ready":
                    break
                clock.sleep(0.02)
            self.assertEqual(page.show()["page"], "http://127.0.0.1:1/#teacher/eitan")
            page.stop()
            clock.sleep(1.5)
            self.assertEqual(page.state, "ending")  # not "ended" before the proof
            gate.set()
            for _ in range(100):
                if page.state == "ended":
                    break
                clock.sleep(0.02)
        self.assertEqual((page.state, page.asked, page.why), ("ended", "stop", ""))

    def test_practice_says_so_and_shows_no_price(self) -> None:
        from trainer.gpu import talk

        with mock.patch.object(talk.Talk, "numbers", return_value={"allowed": True, "hourly": 4.0, "spent": 1.0, "left": 2.0, "most": 0.5}):
            seen = talk.Talk(practice=True).show()
            real = talk.Talk().show()
        self.assertTrue(seen["practice"])
        self.assertEqual([seen[k] for k in ("hourly", "spent", "left", "most")], [None] * 4)
        self.assertEqual(real["hourly"], 4.0)
        for lang in ("en", "he", "ar"):
            for key in ("banner", "title_p", "pill_p", "ready_p", "starting_p"):
                self.assertTrue(talk.TEXTS[lang][key], (lang, key))
        self.assertIn("Practice", talk.TEXTS["en"]["banner"])
        self.assertIn('id="banner"', talk.PAGE)

    def test_missing_walls_are_named_on_the_page(self) -> None:
        import tempfile

        from trainer.gpu import talk

        with tempfile.TemporaryDirectory() as room, mock.patch.dict(os.environ, TRAINER_MODAL_WALLS=str(Path(room) / "none.json")), \
                mock.patch.object(cloud, "ledger", return_value={"steps": [], "practice": [], "judged": {"c": "good"}, "start": 0.0}), \
                mock.patch.object(cloud, "rates", return_value={"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0}), mock.patch.object(cloud, "stored_dollars", return_value=0.0):
            said = talk.Talk().show()
        self.assertEqual((said["allowed"], said["why"]), (False, "walls"))

    def test_spent_shows_an_open_line_and_what_it_reserves(self) -> None:
        import contextlib
        import io
        import tempfile

        from trainer.gpu import __main__ as gpu

        with tempfile.TemporaryDirectory() as room, mock.patch.object(cloud, "folder", return_value=Path(room)), \
                mock.patch.object(cloud, "bill_parts", return_value={"all": 0.2, "volumes": 0.0}), \
                mock.patch.object(cloud, "rates", return_value={"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}):
            cloud._save({"month": f"{cloud.datetime.now():%Y-%m}", "start": 0.0, "judged": {}, "steps": [], "practice": [
                {"id": "practice-live-1", "what": "practice: the way of e", "word": "live", "open": True, "reserved": 0.05, "dollars": 0.05, "began": "2026-12-27 04:46:42"}]})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(gpu.main(["spent"]), 0)
        said = json.loads(out.getvalue())
        self.assertEqual(said["reserved_while_open"], 0.05)
        self.assertIsNone(said["practice"][0]["seconds"])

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
