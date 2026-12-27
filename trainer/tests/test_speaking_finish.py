"""The finishing of his raw speaking films, each part on made-up pictures: no GPU, no internet, no person, and no model that finds a face."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from trainer.steps import clips, speaking_finish as finish
from trainer.steps.speaking_program import FIRST, NEXT
from trainer.video import cv2

HIGH, WIDE = 200, 160
MIDDLE = np.float32([80, 100])  # of his mouth
SKIN, LIPS, TEETH, DARK_ = (200, 150, 120), (190, 90, 85), (225, 215, 200), (30, 14, 12)


def face(open_: float = 0.2, eyes: float = 0.3, down: float = 0.0) -> np.ndarray:
    """468 points of a drawn face, 40 pixels from eye to eye. `open_`: his mouth; `eyes`: the height of an eye in shares of its width."""
    p = np.full((468, 2), MIDDLE, np.float32)
    around = np.linspace(0, np.pi, 11)
    half, thick = 20 * open_, 5
    for n, a in enumerate(around):
        x = -16 * np.cos(a)
        for line, y in ((finish.UPPER, -half * np.sin(a)), (finish.LOWER, half * np.sin(a))):
            p[line[n]] = MIDDLE + (x, y)
    ring = np.linspace(np.pi, -np.pi, 20, endpoint=False)
    for id, a in zip(finish.OUTER, ring):
        p[id] = MIDDLE + (22 * np.cos(a), -(half + thick) * np.sin(a))
    for (above, below, out, in_), lids, x in zip(finish.OPEN, finish.LIDS, (-20, 20)):
        for id, a in zip(lids, np.linspace(0, 2 * np.pi, len(lids), endpoint=False)):
            p[id] = MIDDLE + (x * 0.8 - np.sign(x) * -8 * np.cos(a), -40 - 8 * eyes * np.sin(a))
        p[above], p[below] = MIDDLE + (x * 0.8, -40 - 8 * eyes), MIDDLE + (x * 0.8, -40 + 8 * eyes)
        p[out], p[in_] = MIDDLE + (x * 0.8 + np.sign(x) * 8, -40), MIDDLE + (x * 0.8 - np.sign(x) * 8, -40)
    p[33], p[263] = MIDDLE + (-20, -40), MIDDLE + (20, -40)
    p[finish.BROW], p[finish.CHIN], p[finish.NOSE], p[234], p[454] = [MIDDLE + v for v in ((0, -70), (0, 30), (0, -20), (-35, -20), (35, -20))]
    return p + np.float32([0, down])


def drawn(points: np.ndarray, teeth: tuple = TEETH, lips: tuple = LIPS, gap: tuple = DARK_, lid: bool = False) -> np.ndarray:
    """The picture for these points: skin, lips, a dark mouth with a row of teeth, two eyes."""
    rgb = np.zeros((HIGH, WIDE, 3), np.uint8) + np.uint8(SKIN)
    inner = np.round(points[list(finish.INNER)]).astype(np.int32)
    cv2.fillPoly(rgb, [np.round(points[list(finish.OUTER)]).astype(np.int32)], lips)
    cv2.fillPoly(rgb, [inner], gap)
    hole = np.zeros(rgb.shape[:2], np.uint8)
    cv2.fillPoly(hole, [inner], 1)
    top, bottom = inner[:, 1].min(), inner[:, 1].max()
    row = np.zeros_like(hole)
    row[top:top + max(1, (bottom - top + 1) * 2 // 3)] = 1
    rgb[(hole & row) > 0] = teeth
    for lids in finish.LIDS:
        cv2.fillPoly(rgb, [np.round(points[list(lids)]).astype(np.int32)], (170, 120, 95) if lid else (40, 30, 25))
    return cv2.GaussianBlur(rgb, (0, 0), 0.6)


def green(rgb: np.ndarray, points: np.ndarray) -> float:
    """How much greener than the skin allows the inside of the mouth is, at most."""
    part = finish.Part.of(rgb, points[list(finish.OUTER)], 4)
    lab, inner = finish._lab(part.rgb), part.mask(points[list(finish.INNER)], soft=0.4) > 0.8
    return float(np.percentile(-lab[inner][:, 1], 95))


def seen(pictures: list[np.ndarray], points: list[np.ndarray]) -> finish.Found:
    """`look`, with the drawn points instead of the small model."""
    def watched(some, each=lambda n, p, q: None):
        for n, (rgb, p) in enumerate(zip(some, points)):
            each(n, rgb, p)
        return np.stack(points)
    with mock.patch.object(finish, "watched", watched):
        return finish.look(pictures)


class TheMouth(unittest.TestCase):
    def film(self, bad: dict[int, dict], many: int = 60) -> tuple[list[np.ndarray], list[np.ndarray], finish.Found]:
        points = [face(0.2 + 0.06 * np.sin(n / 4)) for n in range(many)]
        pictures = [drawn(p, **bad.get(n, {})) for n, p in enumerate(points)]
        return pictures, points, seen(pictures, points)

    def test_green_teeth_and_neon_lips_get_the_colours_of_the_good_pictures(self) -> None:
        bad = {n: {"teeth": (190, 235, 205)} for n in range(20, 28)} | {40: {"lips": (235, 60, 160)}}
        pictures, points, found = self.film(bad)
        self.assertEqual(found.slips, {})  # eight pictures in a row: only the colours
        out = list(finish.better(pictures, found))
        self.assertGreater(green(pictures[23], points[23]), 8)
        for n in range(20, 28):
            self.assertLess(green(out[n], points[n]), 1.5, n)
        part = [finish._lab(p[int(MIDDLE[1]) + 8:int(MIDDLE[1]) + 10, 76:84]).mean((0, 1)) for p in (pictures[40], out[40], pictures[41])]
        self.assertGreater(np.linalg.norm(part[0][1:] - part[2][1:]), 25)
        self.assertLess(np.linalg.norm(part[1][1:] - part[2][1:]), 15)

    def test_good_mouths_and_everything_beside_the_lips_stay(self) -> None:
        pictures, points, found = self.film({15: {"teeth": (190, 235, 205)}})  # far from a seam
        out = list(finish.better(pictures, found))
        for n in (10, 15):
            beside = np.ones((HIGH, WIDE), np.uint8)
            cv2.fillPoly(beside, [np.round(points[n][list(finish.OUTER)]).astype(np.int32)], 0)
            beside = cv2.erode(beside, np.ones((9, 9))) > 0
            before, after = (cv2.GaussianBlur(p, (0, 0), 2)[beside].astype(int) for p in (pictures[n], out[n]))
            self.assertLessEqual(np.abs(before - after).max(), 1, n)
        self.assertLess(np.abs(pictures[10].astype(int) - out[10]).mean(), 0.6)

    def test_a_lost_mouth_gets_the_inside_of_a_good_picture_with_the_same_lips(self) -> None:
        pictures, points, found = self.film({30: {"teeth": (20, 60, 140), "gap": (20, 60, 140)}, 31: {"teeth": (20, 140, 90), "gap": (20, 140, 90)}})
        self.assertEqual(sorted(found.slips), [30, 31])
        self.assertEqual(len(set(found.slips.values())), 1)  # one for both: his teeth do not jump
        out = list(finish.better(pictures, found))
        for n in (30, 31):
            wanted = drawn(points[n])
            box = np.s_[int(MIDDLE[1]) - 4:int(MIDDLE[1]) + 4, 70:90]
            self.assertLess(np.abs(out[n][box].astype(int) - wanted[box]).mean(), 14, n)
            self.assertGreater(np.abs(pictures[n][box].astype(int) - wanted[box]).mean(), 60, n)

    def test_a_mouth_that_is_nearly_closed_gives_nothing_to_an_open_one(self) -> None:
        lost = {"teeth": (20, 140, 90), "gap": (20, 140, 90)}
        points = [face(0.3 if n == 5 else 0.16) for n in range(12)]
        parts = [finish.Part.of(drawn(p, **(lost if n == 5 else {})), p[list(finish.OUTER)], 6) for n, p in enumerate(points)]
        lips, points = finish.opening(np.stack(points)), np.stack(points)
        his = finish.Colours.of([p for n, p in enumerate(parts) if n != 5], [p for n, p in enumerate(points) if n != 5])
        with mock.patch.object(finish, "ALIKE", 1):
            self.assertEqual(finish.slips(parts, points, lips, his), {})
            with mock.patch.object(finish, "AS_OPEN", 0.3):
                self.assertEqual(list(finish.slips(parts, points, lips, his)), [5])

    def test_a_long_run_keeps_its_shapes_but_for_the_worst_pictures(self) -> None:
        wrong = np.zeros(40)
        wrong[3], wrong[10:13], wrong[13], wrong[14], wrong[20:30], wrong[24:26] = 3.9, 6.0, 2.5, 1.0, 6.0, 10.0
        self.assertEqual(finish._broken(wrong), [[10, 11, 12, 13], [21, 22, 23, 24, 25]])


class AfterTheLatePass(unittest.TestCase):
    def test_in_the_named_pictures_the_mouth_is_the_one_from_before_and_the_rest_stays(self) -> None:
        points = face(0.4)
        before = drawn(points)
        after = np.clip(drawn(points, teeth=(90, 90, 90)).astype(int) + 12, 0, 255).astype(np.uint8)  # grey teeth, and a little more light everywhere
        with tempfile.TemporaryDirectory() as folder:
            a, b, to = (Path(folder) / f"{n}.mkv" for n in "abc")
            clips.keep_raw(a, np.stack([after] * 8), 25)
            clips.keep_raw(b, np.stack([before] * 8), 25)
            with mock.patch.object(finish, "watched", lambda some: np.stack([points for _ in some])):
                self.assertEqual(finish.mouths(a, b, [[3, 4]], to), 4)
            out, was = (np.stack(list(finish.read_clip(f))).astype(int) for f in (to, a))
        x, y = 80, 96  # a tooth
        self.assertEqual(len(out), 8)
        self.assertLess(np.abs(out[3:5, y, x] - before[y, x] - 12).max(), 9)
        self.assertLess(np.abs(out[2, y, x] - (out[3, y, x] + was[0, y, x]) / 2).max(), 9)  # half of it beside them
        self.assertLess(np.abs(out[[0, 1, 6, 7]] - was[[0, 1, 6, 7]]).mean(), 1.5)  # only what it costs to write them again
        beside = np.ones(out.shape[1:3], bool)
        beside[60:140, 40:120] = False
        self.assertLess(np.abs(out[3] - was[3])[beside].mean(), 1.5)


class TheSeams(unittest.TestCase):
    def test_a_jump_is_found_beside_his_own_movement_and_spread_until_nobody_sees_it(self) -> None:
        at = np.arange(finish.BEFORE + finish.AFTER) - finish.BEFORE
        own = 0.3 + 0.05 * at + 0.01 * at**2
        jumps = np.array([0.8 * finish.FALLS[n] if 0 <= n < len(finish.FALLS) else 0 for n in at])
        self.assertAlmostEqual(finish.jump(own + jumps, 0.45, 0.3), 0.8, delta=0.03)
        self.assertAlmostEqual(finish.jump(np.full(len(at), np.nan), 0.45, 0.3), 0.45)  # nothing to see there: what is usual
        way = finish.spread(100, {FIRST: 0.8})
        fell = np.cumsum([0.8 * finish.FALLS[n - FIRST] if 0 <= n - FIRST < len(finish.FALLS) else 0 for n in range(100)])
        whole = way + fell  # what is seen in the end
        self.assertLess(np.abs(np.diff(whole)).max(), 0.08)
        self.assertLess(max(abs(way[0]), abs(way[-1])), 1e-6)

    def test_in_a_film_that_jumps_at_every_seam_the_chest_goes_down_softly(self) -> None:
        many = FIRST + NEXT + 12
        cloth = cv2.GaussianBlur(np.random.default_rng(3).integers(60, 230, (HIGH, WIDE, 3), np.uint8), (0, 0), 1.6)
        points, pictures, down = [], [], 0.0
        small = face()
        for n in range(many):
            if n in finish.seams(many):
                down += 0.7
            shift = np.float32([[1, 0, 0], [0, 1, down]])
            p = small.copy()
            p = (p - MIDDLE) * 0.5 + (80, 50 + down)
            points.append(p.astype(np.float32))
            pictures.append(cv2.warpAffine(cloth, shift, (WIDE, HIGH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
        found = seen(pictures, points)
        with mock.patch.object(finish, "FALLS", np.float32([1, 0, 0, 0])):
            found = seen(pictures, points)
        out = list(finish.better(pictures, found))
        k = FIRST
        box = (30, 95, 130, 160)
        self.assertGreater(finish._fallen(*(cv2.cvtColor(p, cv2.COLOR_RGB2GRAY) for p in pictures[k - 1:k + 1]), box), 0.6)
        self.assertLess(abs(finish._fallen(*(cv2.cvtColor(p, cv2.COLOR_RGB2GRAY) for p in out[k - 1:k + 1]), box)), 0.25)


class TheEyes(unittest.TestCase):
    def test_only_blinks_that_come_too_soon_go(self) -> None:
        eyes = np.full(300, 0.3)
        for a in (20, 60, 140, 150):
            eyes[a:a + 4] = 0.05
        all_ = finish.shut(eyes)
        self.assertEqual(all_, [(20, 23), (60, 63), (140, 143), (150, 153)])
        self.assertEqual(finish.too_many(all_), [(60, 63), (150, 153)])

    def test_his_open_eyes_take_the_place_of_the_closed_ones(self) -> None:
        opened, closed = face(), face(eyes=0.05, down=2)
        around = drawn(opened)
        here = drawn(closed, lid=True)
        part = lambda rgb, p: finish.Part.of(rgb, np.concatenate([p[list(finish.LIDS[0])], p[list(finish.LIDS[1])]]), 12)  # noqa: E731
        now = part(here, closed)
        out = finish.awake(now, closed, [(part(around, opened), opened, 1.0)])
        wanted = part(drawn(face(down=2)), closed).rgb
        self.assertGreater(np.abs(now.rgb.astype(int) - wanted).max(), 80)
        self.assertLess(np.abs(out - wanted).mean(), 2.5)
        self.assertLess(np.abs(out - wanted).max(), 60)
        self.assertLess(np.abs(out[:3] - now.rgb[:3]).max(), 1.5)  # softly: nothing at the border


class TheSecondHalf(unittest.TestCase):
    def test_every_picture_comes_one_later_and_none_is_lost_at_either_end(self) -> None:
        self.assertEqual(list(finish.later(range(6), 5)), [0, 0, 1, 2, 3, 4, 5])
        self.assertEqual(list(finish.later(range(6), 3)), [0, 0, 1, 2, 3])

    def test_it_ends_where_his_hands_rest_and_never_in_a_word_or_in_a_new_gesture(self) -> None:
        many = 340  # as the first film of the second try: the last word ends at picture 282, a new gesture begins at 330
        hands = np.full(many, 0.2)
        hands[270:300], hands[330:] = 3.0, 4.0
        lips, eyes = np.full(many, 0.01), np.full(many, 0.3)
        eyes[318:322] = 0.05
        last = finish.ends(hands, lips, eyes, 282)
        self.assertTrue(322 <= last < 329, last)
        self.assertEqual(finish.ends(hands, np.full(many, np.nan), eyes, 282), many - 1)  # nobody is seen: nothing is cut away
        self.assertEqual(finish.ends(hands[:284], lips[:284], eyes[:284], 282), 283)

    def test_the_last_word_and_the_wall_behind_a_clip(self) -> None:
        self.assertEqual(finish.spoken({"sentences": [{"at": 0.8, "seconds": 1.0}, {"at": 7.0, "seconds": 4.28}]}), 282)
        self.assertEqual(finish.spoken({"sentences": []}), 0)
        both = np.zeros((4, 2, 3), np.uint8) + np.uint8(100)
        both[2:, 0], both[2:, 1] = 255, 0
        self.assertEqual(finish.before(both, (10, 20, 30))[0].tolist(), [[100, 100, 100], [10, 20, 30]])


class AWholeRun(unittest.TestCase):
    def test_from_raw_film_to_raw_film_as_long_and_as_large_and_what_is_done_stays(self) -> None:
        with tempfile.TemporaryDirectory() as room:
            run = Path(room) / "run"
            for id, many in (("one", 5), ("two", 4)):
                here = run / "came/done" / id
                here.mkdir(parents=True)
                clips.keep_raw(here / "raw.mkv", np.random.default_rng(1).integers(0, 255, (many, 64, 48, 3), np.uint8), 25)
                (here / "result.json").write_text(json.dumps({"id": id, "pictures": 5, "of": 5}), "utf-8")
            (run / "jobs").mkdir()
            (run / "jobs/pieces.json").write_text(json.dumps([{"id": id} for id in ("one", "two", "three")]), "utf-8")
            said: list[str] = []
            with mock.patch.object(finish, "ProcessPoolExecutor", __import__("concurrent.futures").futures.ThreadPoolExecutor), mock.patch.object(finish.seeing, "faces", return_value=[]):
                made = {m["piece"]: m for m in finish.main("raw", run, run / "repaired", [], shown=said.append)}
                self.assertEqual((made["one"]["pictures"], "holds 4 pictures instead of 5" in made["two"]["problem"]), (5, True))
                film = cv2.VideoCapture(str(run / "repaired/one/raw.mkv"))
                self.assertEqual([int(film.get(v)) for v in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)], [48, 64])
                film.release()
                self.assertFalse((run / "repaired/two/raw.mkv").exists())
                self.assertEqual([m["piece"] for m in finish.main("raw", run, run / "repaired", [], shown=said.append)], ["two"])
                self.assertRaisesRegex(SystemExit, "never written over", finish.main, "raw", run, run / "came/done", [])
                self.assertRaisesRegex(SystemExit, "no piece four", finish.main, "raw", run, run / "repaired", ["four"])


if __name__ == "__main__":
    unittest.main()
