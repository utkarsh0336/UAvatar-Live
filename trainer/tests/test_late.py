"""The late pass over his speaking films: the chunks and the strength, the part that is made, the orders, the walls, and what the container does when something breaks.
No GPU, no internet, no model. What needs torch runs only where torch is (the Python of the clips): the colours."""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import imageio_ffmpeg
import numpy as np
from PIL import Image

from trainer import store
from trainer.gpu import __main__ as words, cloud, late, prompt14, speaking
from trainer.steps import clips, late_program as program

APP = Path(cloud.__file__).with_name("modal_app.py")
RATES = {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}
STEPS = {"a": 2.0, "b": 10.0, "c": 12.0, "d": 8.0, "e": 6.0, "f": 2.0}  # made up: the real walls are private
WALLS = {"MONTH": 38.0, "PRACTICE": 2.0, "STEPS": STEPS | {"d_late_try": 1.1, "d_late": 3.0}}
GREEN = (0, 177, 64)


def film(many: int = 30, size: tuple[int, int] = (160, 160), him: tuple[int, int, int, int] = (40, 30, 90, 160), moves: int = 10) -> np.ndarray:
    """A drawn figure before the green wall, which goes a little to the right."""
    out = np.zeros((many, size[1], size[0], 3), np.uint8) + np.uint8(GREEN)
    left, top, right, bottom = him
    for n, picture in enumerate(out):
        x = moves * n // many
        picture[top:bottom, left + x:right + x] = (120, 150, 200)
    return out


class ThePlan(unittest.TestCase):
    def test_every_picture_is_made_once_and_neighbours_share_five(self) -> None:
        for many in (1, 2, 5, 81, 82, 157, 158, 250, 313, 750):
            plan = program.chunks(many, 81, 5)
            self.assertTrue(all(n <= 81 and n % 4 == 1 for _, n in plan), plan)
            for (a, n), (b, _) in zip(plan, plan[1:]):
                self.assertEqual(a + n - b, 5)
            self.assertTrue(0 <= plan[-1][0] + plan[-1][1] - many < 4 * len(plan), (many, plan))
            self.assertLessEqual(max(n for _, n in plan) - min(n for _, n in plan), 4)
        self.assertEqual(program.chunks(157, 81, 5), [(0, 81), (76, 81)])  # the first look: two whole chunks

    def test_the_strength_is_where_it_begins_and_the_steps_are_what_is_paid(self) -> None:
        for begin, steps in ((0.25, 4), (0.4, 5), (0.55, 6)):
            way = program.sigmas(begin, steps, 3.0)
            self.assertAlmostEqual(way[0], begin)
            self.assertEqual((len(way), way[-1]), (steps + 1, 0.0))
            self.assertTrue(all(a > b for a, b in zip(way, way[1:])))
            for s in way[:-1]:  # what the scheduler of the makers does with what it gets
                x = program.before_shift(s, 3.0)
                self.assertAlmostEqual(3.0 * x / (1 + 2.0 * x), s)
        for begin in (0.0, 0.9, 1.0):  # the first half of the model is not loaded
            self.assertRaises(ValueError, program.sigmas, begin, 5)

    def test_only_the_part_in_which_he_is_is_made(self) -> None:
        share = program.around(film())
        self.assertEqual(share[1:], (30 / 160, 99 / 160, 1.0))
        left, top, right, bottom = program.box(share, (960, 960))
        self.assertTrue(left <= 240 - program.ROOM and top <= 180 - program.ROOM and right >= 594 + program.ROOM and bottom == 960)
        self.assertFalse(any(edge % 16 for edge in (left, top, right, bottom)))
        room = np.full((3, 160, 160, 3), 90, np.uint8)  # no wall: everything
        self.assertEqual(program.box(program.around(room), (832, 832)), [0, 0, 832, 832])
        soft = program.border((960, 960), [left, top, right, bottom])
        self.assertEqual(soft.shape, (bottom - top, right - left, 1))
        self.assertTrue(soft[-1, 100] == 1 and soft[0, 100] < 0.1 and soft[100, 0] < 0.1 and soft[100, 100] == 1)  # it ends softly at the wall, not at the edge of the picture
        self.assertEqual([program.larger(s, 960) for s in ((640, 640), (704, 592), (416, 720))], [(960, 960), (960, 800), (560, 960)])

    def test_the_cost_goes_with_the_size_and_the_steps(self) -> None:
        a = program.film_seconds((672, 848), 157, 5)
        self.assertGreater(program.film_seconds((672, 848), 157, 6), a)
        self.assertGreater(program.film_seconds((960, 960), 157, 5), 1.5 * a)
        self.assertGreater(program.film_seconds((672, 848), 157, 5, guide=True), 1.5 * a)

    def test_a_start_picture_that_shows_something_else_is_not_taken(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            first, other = film(1)[0], film(1, him=(20, 60, 70, 160))[0]
            Image.fromarray(first).save(Path(room) / "same.png")
            Image.fromarray(255 - other).save(Path(room) / "other.png")
            self.assertIsNot(program.begins_with(str(Path(room) / "same.png"), first, (160, 160))[0], first)
            self.assertIs(program.begins_with(str(Path(room) / "other.png"), first, (160, 160))[0], first)
            self.assertIs(program.begins_with("", first, (160, 160))[0], first)

    @unittest.skipIf(program.torch is None, "torch is only in the Python of the clips")
    def test_the_colours_of_the_film_come_back(self) -> None:
        his = program.torch.from_numpy(film(3)).float()
        out = program.matched(his * 0.95 + 8, his)
        self.assertLess(float((out - his).abs().mean()), 0.5)


class InAFolder(unittest.TestCase):
    def setUp(self) -> None:
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)
        self.pose = self.folder / "avatar/pose.png"
        for patch in (mock.patch.object(cloud, "folder", return_value=self.folder / "modal"), mock.patch.object(cloud, "rates", return_value=RATES)):
            patch.start()
            self.addCleanup(patch.stop)

    def came(self, id: str, pictures: np.ndarray, run: str = "speaking-try-2", **more) -> Path:
        to = self.folder / f"modal/runs/{run}/came/done/{id}"
        to.mkdir(parents=True)
        clips.keep_raw(to / "raw.mkv", pictures, 25)
        (to / "result.json").write_text(json.dumps({"id": id, "word": "", "pictures": len(pictures), "of": len(pictures), "practice": False} | more), "utf-8")
        return to


class WithFilms(InAFolder):
    """A run of films that has come: one before the wall in a window, one head and chest, and an avatar as far as the start pictures need it."""

    def setUp(self) -> None:
        super().setUp()
        self.jobs = self.folder / "modal/runs/speaking-try-2/jobs"
        self.jobs.mkdir(parents=True)
        self.pose.parent.mkdir()
        figure = Image.new("RGBA", (960, 960))
        figure.paste((120, 150, 200, 255), (240, 180, 540, 960))
        figure.save(self.pose)
        small = Image.fromarray(film(1, (640, 640), (160, 120, 360, 640))[0])
        small.crop((0, 48, 512, 640)).save(self.jobs / "start-board.png")
        Image.new("RGB", (704, 592), (90, 80, 70)).save(self.jobs / "start-close.png")
        says = {"sentence": "A teacher is talking to the class.", "seed": 21, "samples": 1000}
        self.pieces = [says | {"id": "board-21", "picture": "start-board.png", "size": [512, 592], "whole": {"side": 640, "window": [0, 48, 512, 640]}},
                       says | {"id": "close-21", "picture": "start-close.png", "size": [704, 592]},
                       says | {"id": "waits-21", "sentence": "The teacher listens, the lips stay closed.", "picture": "start-board.png", "size": [512, 592],
                               "whole": {"side": 640, "window": [0, 48, 512, 640]}}]
        (self.jobs / "pieces.json").write_text(json.dumps(self.pieces), "utf-8")
        self.came("board-21", film(20, (640, 640), (160, 120, 360, 640)))
        self.came("close-21", np.full((8, 592, 704, 3), 90, np.uint8))


class TheOrders(WithFilms):
    def test_the_first_look_and_its_start_pictures(self) -> None:
        orders = late.first_look("speaking-try-2", "man")
        self.assertEqual([o["id"] for o in orders], ["board-21-s40", "close-21-s40", "board-21-s55", "close-21-s55", "board-21-s25", "passes"])
        self.assertEqual((orders[0]["film"], orders[0]["size"], orders[0]["many"]), ("speaking-try-2/done/board-21/raw.mkv", [640, 640], 20))
        self.assertFalse(any(edge % 16 for o in orders[:-1] for edge in o["made"]))
        self.assertIn("fingers", orders[0]["sentence"])
        self.assertFalse("fingers" in orders[1]["sentence"] or any("stylus" in o["sentence"] for o in orders[:-1]))  # no hands are to be seen there, and he holds nothing
        root = late.write("speaking-try-2", "late-speaking-try-2", orders, (self.folder / "none.png", self.pose))
        kept = json.loads((root / "late.json").read_text("utf-8"))
        with Image.open(root / kept[0]["start"]) as p:
            self.assertEqual((p.size, p.getpixel((239, 500)), p.getpixel((241, 500))), ((960, 960), GREEN, (120, 150, 200)))  # the large original, sharp: not the small copy made large
        with Image.open(root / kept[1]["start"]) as p:
            self.assertEqual(p.size, (832, 704))

    def test_a_pose_that_is_another_one_now_is_not_taken(self) -> None:
        Image.new("RGBA", (960, 960), (250, 10, 10, 255)).save(self.pose)
        made = late.start_picture(self.pieces[0], "speaking-try-2", (self.pose,), (960, 960))
        self.assertGreater(made.getpixel((900, 900))[1], 150)  # the wall of the film, not the red

    def test_what_is_not_on_this_pc_or_not_whole_is_not_ordered(self) -> None:
        self.assertEqual([p["id"] for p in late.source("speaking-try-2")], ["board-21", "close-21"])  # waits-21 has not come
        self.assertRaisesRegex(cloud.Refused, "waits-21", late.chosen, "speaking-try-2", ["waits-21"], {}, 0.4, 5, 960, "man")
        self.assertRaisesRegex(cloud.Refused, "no run", late.source, "speaking-lesson-09")
        self.came("waits-21", film(5, (640, 640)), word="cut short")
        self.assertRaisesRegex(cloud.Refused, "waits-21", late.chosen, "speaking-try-2", ["waits-21"], {}, 0.4, 5, 960, "man")

    def test_the_lesson_first_and_only_what_it_plays(self) -> None:
        pieces = [{"id": f"{f}-{s}", "film": f, "seed": s, "cameras": c} for s in (11, 12) for f, c in (("s01-close", [2]), ("s01-board", [1]), ("s02-board", [1, 2]), ("waits-1-board", [1, 2]))]
        ids = lambda lesson: [p["id"] for p in late.of_the_lesson(pieces, lesson)]  # noqa: E731
        self.assertEqual(ids({}), ["s01-close-11", "s02-board-11", "waits-1-board-11"])
        self.assertEqual(ids({"cameras": 1, "films": [{"id": "s02-board", "seed": 12}, {"id": "waits-1-board", "seed": 11, "word": "again"}]}), ["s01-board-11", "s02-board-12"])

    def test_quiet_films_keep_their_lips_closed(self) -> None:
        self.assertIn("lips stay closed", late.sentence(self.pieces[2], "man"))
        self.assertNotIn("talks", late.sentence(self.pieces[2], "man"))
        self.assertIn("stylus", late.sentence(self.pieces[0], "woman", stylus=True))

    def test_a_film_that_this_pc_has_repaired_goes_up_and_is_another_film(self) -> None:
        choose = lambda mended: late.chosen("speaking-try-2", ["board-21", "close-21"], {}, 0.4, 5, 960, "man", mended)  # noqa: E731
        raw = choose(False)[0]
        self.assertEqual([o["high"] for o in choose(False)], [960, late.NEAR])  # each camera at its own size
        self.assertRaisesRegex(cloud.Refused, "None of these films", choose, True)
        mine = self.jobs.parent / "repaired/board-21/raw.mkv"
        mine.parent.mkdir(parents=True)
        clips.keep_raw(mine, film(19, (640, 640), (160, 120, 360, 640)), 25)
        self.assertRaisesRegex(cloud.Refused, "not the same film.*19 pictures", choose, True)  # one picture less: his voice would not fit any more
        clips.keep_raw(mine, film(20, (640, 640), (160, 120, 360, 640), moves=0), 25)
        board, close = choose(True)
        self.assertEqual([late.expected(o)["of_them_repaired"] for o in ([board, close], choose(False))], [1, 0])  # --cost says it before anything begins
        self.assertEqual((board["film"], close["film"]), ("late-speaking-try-2/jobs/films/board-21.mkv", "speaking-try-2/done/close-21/raw.mkv"))
        self.assertEqual([o["film"] == board["film"] for o in late.first_look("speaking-try-2", "man", mended=True)[:-1]], [True, False, True, False, True])
        root = late.write("speaking-try-2", "late-speaking-try-2", [board, close])
        self.assertEqual((self.folder / "modal/runs" / board["film"]).read_bytes(), mine.read_bytes())  # where the card looks for it
        self.assertEqual([f.name for f in (root / "films").iterdir()], ["board-21.mkv"])
        result = {"word": "", "pictures": 20, "of": 20, "order": {k: raw[k] for k in late.KEEP if k in raw}}
        self.assertEqual((late.same(raw, result), late.same(board, result)), (True, False))  # what was made from the raw film is not taken for it

    def test_made_is_made_and_other_settings_are_made_again(self) -> None:
        order = late.chosen("speaking-try-2", ["board-21"], {}, 0.4, 5, 960, "man")[0]
        result = {"word": "", "pictures": 20, "of": 20, "order": {k: order[k] for k in late.KEEP if k in order}}
        self.assertTrue(late.same(order, result))
        for other in ({"word": "cut short"}, {"problem": "x"}, {"practice": True}):
            self.assertFalse(late.same(order, result | other))
        self.assertFalse(late.same(order | {"sigma": 0.5}, result))

    def test_the_cost_is_measured_as_soon_as_a_film_has_come(self) -> None:
        orders = late.first_look("speaking-try-2", "man")
        before = late.expected(orders)
        self.assertIn("an estimate", before["from"])
        self.came("a", film(5, (640, 640)), "late-speaking-try-2", passes=10, steps=5, chunks=[81, 81], box=[0, 0, 672, 848], seconds=60.0, spent={"network": 40.0})
        after = late.expected(orders)
        self.assertIn("measured", after["from"])
        self.assertLess(after["seconds_on_the_card"], before["seconds_on_the_card"])
        rows = late.table("speaking-try-2", orders)
        self.assertLess(rows[-1]["dollars_a_second"], rows[2]["dollars_a_second"])
        self.assertEqual(late.reaches(orders, 0.1)["films"], 0)
        self.assertEqual(late.reaches(orders, 1.1)["films"], 6)


class TheWall(WithFilms):
    def book(self, *steps: dict) -> dict:
        return {"month": "2026-12", "start": 0.0, "practice": [], "judged": {}, "steps": [{"step": "c", "word": "measure", "dollars": 1.0, "open": False}, *steps]}

    def start(self, book: dict, walls: dict = WALLS, **how):
        sent, a = [], (types.SimpleNamespace(look="man", poses=[types.SimpleNamespace(id="ready", file="pose.png")]), self.pose.parent)
        (self.pose.parent / "lesson/try-01/lesson-audio").mkdir(parents=True, exist_ok=True)
        (self.pose.parent / "lesson/try-01/lesson-audio/s01.wav").write_bytes(b"")
        with mock.patch.object(cloud, "walls", return_value=walls), mock.patch.object(cloud, "ledger", return_value=book), mock.patch.object(cloud, "gpu_step", return_value={}) as card, \
                mock.patch.object(prompt14, "avatar", return_value=a), mock.patch.object(prompt14, "upload_jobs", side_effect=lambda r, _: sent.append(r)):
            said = late.step(lambda _: None, **how)
        return card.call_args, sent, said

    def test_two_words_in_d_each_with_its_own_wall(self) -> None:
        call, sent, _ = self.start(self.book(), first=True, run="speaking-try-2")
        self.assertEqual((call.args[:3], call.kwargs, sent), (("d", "late_try", {"run": "late-speaking-try-2"}), {"dollars": 1.1}, ["late-speaking-try-2"]))
        call, *_ = self.start(self.book({"step": "d", "word": "late", "dollars": 2.0, "open": False}), run="speaking-try-2", films=["board-21"])
        self.assertEqual((call.args[1], call.kwargs["dollars"]), ("late", 1.0))  # all its runs together stay in one wall
        kept = json.loads((self.folder / "modal/runs/late-speaking-try-2/jobs/late.json").read_text("utf-8"))
        self.assertEqual([o["id"] for o in kept], ["board-21"])
        with mock.patch.object(cloud, "walls", return_value=WALLS):
            self.assertGreater(cloud.wall("d", 3.0, self.book({"step": "d", "word": "late", "dollars": 0.4}), word="jobs"), 0)  # and it is none of d's two rounds

    def test_nothing_begins_without_its_wall_before_c_or_for_a_strength_that_needs_the_other_half(self) -> None:
        self.assertRaisesRegex(cloud.Refused, "d_late_try", self.start, self.book(), WALLS | {"STEPS": STEPS}, first=True, run="speaking-try-2")
        self.assertRaisesRegex(cloud.Refused, "waits for step c", self.start, self.book() | {"steps": []}, run="speaking-try-2")
        self.assertRaises(ValueError, self.start, self.book(), run="speaking-try-2", sigma=0.95)
        self.assertRaisesRegex(cloud.Refused, "--from", self.start, self.book())

    def test_the_cost_alone_starts_and_sends_nothing(self) -> None:
        call, sent, said = self.start(self.book(), WALLS | {"STEPS": STEPS}, run="speaking-try-2", only_cost=True)
        self.assertEqual((call, sent), (None, []))
        self.assertGreater(said[0]["dollars"], 0)
        self.assertEqual(len(said[1]["sizes"]), 16)

    def test_a_lost_driver_is_followed_and_nothing_is_sent_again(self) -> None:
        call, sent, _ = self.start(self.book({"step": "d", "word": "late", "dollars": 3.0, "open": True}), run="speaking-try-2")
        self.assertEqual((call.args[1], call.kwargs["dollars"], sent), ("late", 0.0, []))

    def test_the_words_of_the_command(self) -> None:
        self.assertEqual(words.late_words(["--try", "--from", "speaking-try-2"]), {"first": True, "run": "speaking-try-2"})
        self.assertEqual(words.late_words(["--from", "x", "--films", "a,b", "--sigma", "0.3", "--steps", "4", "--high", "832", "--near", "704", "--repaired", "--cost"]),
                         {"run": "x", "films": ["a", "b"], "sigma": 0.3, "steps": 4, "high": 832, "near": 704, "mended": True, "only_cost": True})
        for bad in (["--sigma", "much"], ["--fast"], ["--from"]):
            self.assertRaises(cloud.Refused, words.late_words, bad)

    def test_the_function_at_modal_ends_by_itself(self) -> None:
        call = next(n for n in ast.parse(APP.read_text("utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "_call")
        on_the_card = mock.Mock()
        parts = dict.fromkeys(("jobs", "speaking", "measure", "fast", "beside", "voices", "card", "voice_card"), mock.Mock()) | {
            "late": on_the_card, "GPU": "g", "CPU": 4, "MEMORY": 32, "SAFE": 60, "os": os}
        exec(compile(ast.Module([call], []), "modal_app", "exec"), parts)
        for word, gpu in (("late", True), ("late_try", True), ("late_try", False)):
            parts["_call"](word, {"run": "late-x", "deadline": 700, "gpu": gpu})
            options = on_the_card.with_options.call_args.kwargs
            self.assertEqual((options["timeout"], options.get("gpu"), options["env"].get("TRAINER_CLIPS_STAND_IN")), (760, "g" if gpu else None, None if gpu else "1"))


PROGRAM = '''
import json, os, sys
from pathlib import Path
print(json.dumps({"ready": True, "load": 1.0}), flush=True)
for line in sys.stdin:
    m = json.loads(line)
    if "passes" in m:
        print(json.dumps({"passes": [{"seconds": [1.0]}]}), flush=True)
        continue
    name = Path(m["film"]).parent.name
    if name == os.environ.get("BREAK") and not Path(m["to"], "again").exists():
        Path(m["to"], "again").write_text("")
        print("Something ended here", file=sys.stderr, flush=True)
        sys.exit(7)
    Path(m["to"], "raw.mkv").write_bytes(b"x")
    print(json.dumps({"word": "", "pictures": m["many"], "of": m["many"], "left": m["left"]}), flush=True)
'''


class InTheContainer(InAFolder):
    def go(self, there: bool = True, left: float = 100, **env) -> tuple[dict, list, Path]:
        root, kept = self.folder / "volume/runs/late-x", []
        if not (root / "jobs").is_dir():
            (root / "jobs").mkdir(parents=True)
            orders = [{"id": id, "of": id, "film": f"x/done/{id}/raw.mkv", "size": [64, 64], "first": 0, "many": 20, "start": "", "source": "as the card made it", "sentence": "s", "sigma": 0.4, "steps": 5, "seed": 1, "high": 960}
                      for id in ("one", "two", "three")]
            (root / "jobs/late.json").write_text(json.dumps([*orders, {"id": "passes", "passes": [[64, 64, 9, 1]]}]), "utf-8")
        (self.folder / "drawn_program.py").write_text(PROGRAM, "utf-8")
        with mock.patch.object(store, "there", return_value=there), mock.patch.object(store, "python", return_value=Path(sys.executable)), \
                mock.patch.object(late.program, "__file__", str(self.folder / "drawn_program.py")), mock.patch.dict(os.environ, env):
            said = late.on_the_card(root, left, [], lambda: kept.append(1), lambda _: None)
        self.assertEqual(json.loads((root / "measured.json").read_text("utf-8")), said)
        return said, kept, root

    def test_every_film_stands_in_the_volume_at_once_and_done_stays_done(self) -> None:
        said, kept, root = self.go()
        self.assertEqual(list(said["films"]), ["one", "two", "three", "passes"])
        self.assertNotIn("problem", said)
        self.assertGreaterEqual(len(kept), 6)  # after the start, after each one, at the end
        self.assertEqual(json.loads((root / "done/two/result.json").read_text("utf-8"))["order"]["sigma"], 0.4)
        self.assertEqual(self.go()[0]["films"], {})

    def test_a_film_that_ends_the_program_does_not_stop_the_next(self) -> None:
        said, _, root = self.go(BREAK="two")
        self.assertIn("Something ended here", said["films"]["two"]["problem"])
        self.assertEqual((said["films"]["one"]["pictures"], said["films"]["three"]["pictures"]), (20, 20))
        self.assertEqual(list(self.go()[0]["films"]), ["two"])  # what broke is tried again, and only that

    def test_when_the_time_is_over_nothing_begins(self) -> None:
        said, *_ = self.go(left=10)
        self.assertEqual({f["word"] for f in said["films"].values()}, {"not begun"})
        self.assertNotIn("ready", said)  # not even the model was loaded

    def test_without_the_model_it_says_what_to_do(self) -> None:
        self.assertIn("gpu fill clips-full", self.go(there=False)[0]["problem"])


class IntoTheLesson(InAFolder):
    def test_the_finished_films_take_the_place_of_the_others_and_nothing_is_lost(self) -> None:
        run, folder = "speaking-lesson-01", self.pose.parent
        (folder / "lesson/try-01/lesson-audio").mkdir(parents=True)
        (folder / "lesson/try-01/lesson-audio/s01.wav").write_bytes(b"")
        root = self.folder / "modal/runs" / run
        (root / "jobs").mkdir(parents=True)
        (root / "jobs/pieces.json").write_text(json.dumps([{"id": f"{f}-11", "film": f, "seed": 11} for f in ("s01-close", "s02-board", "s03-board")]), "utf-8")
        for id in ("s01-close-11", "s02-board-11", "s03-board-11"):
            self.came(id, film(4), run)
        self.came("s01-close-11", film(4, moves=0), "late-" + run)
        self.came("s02-board-11", film(2), "late-" + run, word="cut short", of=4)
        with mock.patch.object(prompt14, "avatar", return_value=(None, folder)), mock.patch("trainer.steps.speaking_lesson.take_in", return_value={"films": [1, 2, 3]}) as taken:
            for bad in (["s03-board"], ["--cameras", "3"]):
                self.assertRaises(cloud.Refused, late.films, bad, lambda _: None)
            said = late.films(["s03-board=again", "--cameras", "1"], lambda _: None)
        self.assertEqual(said, {"with_the_late_pass": ["s01-close"], "films": 3})
        (done, *rest), chosen, marked = taken.call_args.args[2:5]
        self.assertEqual((chosen, marked, taken.call_args.args[6]), ({"s01-close": 11}, {"s03-board": "again"}, 1))
        new, old = (Path(d) / "s01-close-11/raw.mkv" for d in (self.folder / f"modal/runs/late-{run}/came/done", root / "came/done"))
        self.assertEqual((done / "s01-close-11/raw.mkv").read_bytes(), new.read_bytes())
        self.assertNotEqual(old.read_bytes(), new.read_bytes())  # the film of the first run stays as it is
        self.assertEqual(rest, [root / "repaired", root / "came/done"])  # without a late pass: the film that this PC has repaired, else the one of the card
        self.assertFalse((done / "s02-board-11").exists())  # half a late pass is not taken
        # Named pictures keep the mouth from before the late pass. The film is laid once, and again when other pictures are named.
        said, laid = [], lambda film, other, spans, to: (to.write_bytes(film.read_bytes() + b"x"), said.append(spans))[0]
        with mock.patch.object(prompt14, "avatar", return_value=(None, folder)), mock.patch("trainer.steps.speaking_lesson.take_in", return_value={"films": []}), mock.patch("trainer.steps.speaking_finish.mouths", laid):
            for spans in ([[1, 2]], [[1, 2]], [[2, 2]]):
                (done.parent / late.MOUTHS).write_text(json.dumps({"s01-close-11": spans}), "utf-8")
                late.films([], lambda _: None)
            self.assertEqual(said, [[[1, 2]], [[2, 2]]])
            (done.parent / late.MOUTHS).unlink()
            late.films([], lambda _: None)
        self.assertEqual((done / "s01-close-11/raw.mkv").read_bytes(), new.read_bytes())


class TheFiles(InAFolder):
    def test_two_files_at_once_with_the_right_colours(self) -> None:
        pictures, exe = np.repeat(film(12, (160, 160)).repeat(2, 1).repeat(2, 2), 1, 0), imageio_ffmpeg.get_ffmpeg_exe()
        out = program.Film(exe, self.folder, (320, 320), (160, 160))
        out.add(pictures[:8])
        out.add(pictures[8:])
        out.close()
        for name, size, like in (("large.mkv", (320, 320), pictures), ("raw.mkv", (160, 160), film(12, (160, 160)))):
            back = np.stack(list(program.pictures_of(exe, self.folder / name, size)))
            self.assertEqual(back.shape, like.shape)
            self.assertLess(np.abs(back.astype(int) - like).mean(), 2)
        some = list(program.pictures_of(exe, self.folder / "large.mkv", (160, 160), 3, 5))
        self.assertEqual(len(some), 5)


if __name__ == "__main__":
    unittest.main()
