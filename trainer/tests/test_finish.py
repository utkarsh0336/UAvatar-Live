"""Prompt 10, the second half, without a graphics card: from the raw pictures of a video model to a finished clip, and the joins between clips.

The raw pictures are drawn (drawn_clips.raw), so it is known where the edge, the colours and the tip of the stylus really are. A stand-in answers for the three networks."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from ..checks import joins, limit
from ..contract import Avatar, Job
from ..files import write
from ..lists import load
from ..live import timeline
from ..names import TRACK
from ..settings import REPO
from ..steps import clips, finish_stand_in, light
from ..steps import finish as f
from ..tools import HAND, TOOLS, Ended, Tool
from ..video import cv2, read_clip, write_clip
from . import drawn_clips
from .helper import Folder
from .test_desktop import person

GREEN = np.float32(f.GREEN)


class Small:
    """Stands for the small program, with the sums of steps/finish_stand_in.py."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def ask(self, name: str, m: dict) -> dict:
        assert name == "finish"
        self.asked.append(m["do"])
        np.save(m["to"], getattr(self, m["do"])(m))
        return {"memory_gb": 1.0}

    def masks(self, m: dict) -> np.ndarray:
        return finish_stand_in.masks(m)

    def between(self, m: dict) -> np.ndarray:
        return finish_stand_in.between(m)

    def nearest(self, m: dict) -> np.ndarray:
        return np.load(m["layers"])[np.round(m["times"]).astype(int)]

    def follow(self, m: dict) -> np.ndarray:
        self.points = m["points"]
        return finish_stand_in.follow(m)


class TheWholeWayOfAClip(Folder):
    """clip.make from its folder to the finished clip, with real programs on the pipe and no card: what practice at a rented place does. The pictures come from drawn_model.py."""

    def test_two_clips_end_with_two_finished_clips(self) -> None:
        folder = self.folder()
        pose = np.roll(person(), 24, axis=1)
        Image.fromarray(person()).save(folder / "first.png")
        Image.fromarray(pose).save(folder / "last.png")
        tools = {"finish": Tool((), "trainer/steps/finish_stand_in.py", 0.0, small=True), "clips": Tool((), "trainer/tests/drawn_model.py", 0.0, ("clip.make",))}
        with mock.patch.dict(TOOLS, tools):
            try:
                for item, last in (("wait_1", "first.png"), ("to_board_1", "last.png")):
                    way = next(m for m in load("movements")["movements"] if m["id"] == item)
                    job = Job(id=f"noor-1.movements.{item}.1", avatar="noor-1", place="desktop", kind="clip.make", step="movements", item=item, name=item, attempt=1,
                              inputs={"first": "first.png", "last": last}, settings={"text": "x", "frames": 17, "frames_per_second": 16, "size": 320, "seed": 1}, memory_gb=8, minutes=2)
                    self.assertGreater(way["frames"], 0)
                    out = folder / item
                    out.mkdir()
                    files, found = clips.make(job, folder, out)
                    self.assertEqual(files, {"clip": "clip.mp4", "preview": "clip.webp", "track": TRACK})
                    self.assertEqual(len(list(read_clip(out / "clip.mp4"))), round(17 / 16 * 25))
                    self.assertTrue(all((out / name).stat().st_size for name in (*files.values(), clips.RAW)))
                    self.assertGreater(len(found), 5, "the checks look at it as at every clip")
                    if item == "wait_1":
                        self.assertEqual([c.name for c in found if c.ok is False], [])
                self.assertEqual((HAND.name, HAND.small.name), ("clips", "finish"), "both programs stay for the next clip")
            finally:
                HAND.put_down()
                HAND.small.put_down()

    def test_practice_takes_the_stand_in_and_a_real_run_never(self) -> None:
        says = "from trainer.tools import TOOLS; print(TOOLS['finish'].program, len(TOOLS['finish'].models))"
        for on, want in (("1", "trainer/steps/finish_stand_in.py 0"), ("", "trainer/steps/finish_program.py 3")):
            done = subprocess.run([sys.executable, "-c", says], cwd=REPO, env=os.environ | {"TRAINER_CLIPS_STAND_IN": on}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(done.stdout.strip(), want, done.stderr)


class Finishing(Folder):
    def finish(self, item: str, first: np.ndarray, last: np.ndarray | None = None, raw: np.ndarray | None = None, **how):
        """One job from its folder, as run_job does it. Gives the files, the checks by their names, and how far the hand really moved."""
        folder = self.folder()
        (folder / "out").mkdir()
        for name, pose in (("first", first), ("last", first if last is None else last)):
            Image.fromarray(pose).save(folder / f"{name}.png")
        way = next((m for m in load("movements")["movements"] if m["id"] == item))
        job = Job(id=f"noor-1.movements.{item}.1", avatar="noor-1", place="desktop", kind="clip.make", step="movements", item=item, name=item, attempt=1,
                  inputs={"first": "first.png", "last": "last.png"}, settings={"frames": way["frames"], "frames_per_second": 16, "size": 640}, memory_gb=8, minutes=2)
        ways = None
        if raw is None:
            raw, ways = drawn_clips.raw(first, last, **({"frames": 17, "side": 320} | how))
        self.tool = Small()
        with mock.patch.object(f, "HAND", self.tool):
            files, checks = f.finish(raw, job, folder, folder / "out")
        self.out = folder / "out"
        self.assertEqual(files, {"clip": "clip.mp4", "preview": "clip.webp", "track": TRACK})
        return {c.name: c for c in checks}, ways, json.loads((self.out / TRACK).read_text("utf-8"))

    def pictures(self) -> list[np.ndarray]:
        return list(read_clip(self.out / "clip.mp4"))

    def test_loose_scribbles_beside_the_tip_go_and_he_stays(self):
        layer = np.zeros((640, 640, 4), np.uint8)
        layer[200:, 100:400] = layer[200:220, 400:500] = (90, 90, 90, 255)  # he, and his arm
        layer[230:234, 510:540] = (235, 235, 235, 255)  # the end of the stylus, loose from the hand
        clean = layer.copy()
        layer[205:215, 510:518] = (20, 20, 20, 255)
        self.assertTrue(np.array_equal(f.without_scribbles(np.stack([layer, clean]))[..., 3], np.stack([clean, clean])[..., 3]))

    def test_it_begins_and_ends_exactly_in_its_poses_and_has_25_pictures_a_second(self):
        first, last = person(), np.roll(person(), 24, axis=1)
        checks, _, track = self.finish("to_board_1", first, last)
        seen = self.pictures()
        self.assertEqual((len(seen), seen[0].shape), (round(17 / 16 * 25), (640, 320, 3)))
        self.assertEqual((track["rate"], *(len(track[name]) for name in ("tip", "head", "skip"))), (25, len(seen), len(seen), len(seen)))
        for picture, pose in ((seen[0], first), (seen[-1], last)):
            small = f.pose(self._saved(pose), 320)
            shown = np.dstack([picture[:320], picture[320:, :, 0]])  # as the page cuts it out
            self.assertLess(np.abs(f.on_wall(shown[None])[0].astype(int) - f.on_wall(small[None])[0].astype(int)).mean(), 1.5)
            self.assertLess(np.abs(picture[320:, :, 0].astype(int) - small[..., 3].astype(int)).mean(), 1.0)
        self.assertEqual([n for n, c in checks.items() if c.ok is False], [])
        with Image.open(self.out / "clip.webp") as p:
            self.assertEqual((p.size, p.mode), ((240, 240), "RGBA"))

    def _saved(self, pose: np.ndarray) -> Path:
        file = self.folder() / "pose.png"
        Image.fromarray(pose).save(file)
        return file

    def test_a_clip_that_ends_beside_its_pose_goes_there_without_double_edges(self):
        pose, places = f.pose(self._saved(person()), 320), f._here(320)
        moved = np.stack([f._from(pose, places - np.float32([4 * i / 16, 2 * i / 16])) for i in range(17)])
        out = f.joined(moved, pose, pose)
        self.assertTrue((out[0] == pose).all() and (out[-1] == pose).all())
        before, after = (max(int(((p[..., 3] > 30) & (p[..., 3] < 225)).sum()) for p in some) for some in (moved, out))
        self.assertLess(after, 1.25 * before, "two contours instead of one")
        step = np.abs(f.on_wall(out)[1:].astype(int) - f.on_wall(out)[:-1]).mean((1, 2, 3))
        self.assertLess(step.max(), 3 * np.median(step))

    def test_somebody_who_only_breathes_moves_evenly(self):
        """Less than a pixel from picture to picture: RIFE does not see that, and he would stand still and jump in turn."""
        him = person()
        cloth = cv2.GaussianBlur(np.random.default_rng(3).normal(0, 150, him.shape[:2]).astype(np.float32), (0, 0), 3)  # hair, skin and shirts are never flat
        him[..., :3] = np.clip(him[..., :3] + cloth[..., None], 0, 255)
        pose, here = f.pose(self._saved(him), 320), f._here(320)
        ways = 2 * (1 - np.cos(np.arange(17) * math.pi / 8))
        raw = f.on_wall(f.straight(np.stack([f._from(f.weighted(pose), here - np.float32([x, 0]), cv2.INTER_LANCZOS4) for x in ways])))
        with mock.patch.object(Small, "between", Small.nearest):  # so does RIFE with so small a way
            self.finish("wait_1", him, raw=raw)
        masks = [p[320:, :, 0].astype(np.float64) for p in self.pictures()]
        middle = np.array([(m.sum(0) @ np.arange(320)) / m.sum() for m in masks])
        want = np.interp(f.softly(17, len(masks)), np.arange(17), ways)
        self.assertLess(np.abs(middle - middle[0] - want).max(), 0.07, (middle - middle[0]).round(2))

    def test_he_begins_and_stops_softly(self):
        for raw, many in ((81, 127), (17, 27), (5, 8)):
            times, step = f.softly(raw, many), np.diff(f.softly(raw, many))
            self.assertEqual((len(times), times[0]), (many, 0))
            self.assertAlmostEqual(times[-1], raw - 1)
            self.assertLess(max(step[0], step[-1]), 0.25 * step.max())
            self.assertLess(step.max(), 1.4 * (raw - 1) / (many - 1), "in between he is hardly faster")

    def test_a_pale_shred_on_the_wall_goes_and_a_loose_stylus_stays(self):
        layer = np.zeros((160, 160, 4), np.uint8)
        layer[40:, 50:110] = (90, 120, 160, 255)
        layer[39, 50:110] = (30, 40, 50, 90)  # his soft edge
        clean = layer.copy()
        clean[60:64, 120:140] = 230  # a stylus, loose from the hand
        shred = clean.copy()
        shred[120:124, 115:140] = 20
        np.testing.assert_array_equal(f._no_shreds(shred), clean)
        shred[118:126, 109:112] = 20  # and now it hangs on him
        self.assertLess(f._no_shreds(shred)[118:126, 113:, 3].max(), 3)
        self.assertEqual(f._no_shreds(shred)[39, 60, 3], 90, "his soft edge stays")

    def test_a_clip_can_be_made_shorter_where_it_is_not_seen(self):
        """He goes to the side and comes back in 60 pictures. Whatever is left out, he goes on where he was, and the first and the last pictures stay."""
        pose, here = f.pose(self._saved(person()), 320), f._here(320)
        ways = 15 * (1 - np.cos(np.arange(60) * math.tau / 59))
        skip = f.skips(f.straight(np.stack([f._from(f.weighted(pose), here - np.float32([x, 0])) for x in ways])))
        self.assertEqual((len(skip), skip[0]), (60, 59))
        for out in range(4, 50):
            after = skip[out]
            self.assertTrue(f.FADE // 2 <= after and after + 1 + out <= 59 - f.FADE // 2, (out, after))
            self.assertLess(abs(ways[after] - ways[after + 1 + out]), 2, out)
        self.assertTrue(all(0 <= after and after + out <= 59 for out, after in enumerate(skip) if out))

    def test_a_clip_that_ends_in_another_pose_is_refused(self):
        raw, _ = drawn_clips.raw(person(), None, 17, 320)
        checks, *_ = self.finish("wait_1", person(), np.roll(person(), 40, axis=1), raw=raw)
        self.assertEqual((checks["first and last picture"].ok, checks["first and last picture"].say[:39]), (False, "The video model did not begin or end in"))

    def test_only_the_shine_of_the_wall_goes_not_his_own_colour(self):
        pose = np.zeros((64, 64, 4), np.uint8)
        pose[8:56, 8:32], pose[8:56, 32:56] = (150, 175, 205, 255), (190, 150, 120, 255)  # his shirt, his skin
        shone = pose.copy()
        shone[8:56, 8:56, 1] += np.uint8(14)
        shirt, skin = (f.no_green_light(shone[None], pose, pose)[0][32, x, :3].astype(int) for x in (20, 44))
        self.assertLess(abs(shirt - (150, 175, 205)).max(), 6)
        self.assertLess(abs(skin - (190, 150, 120)).max(), 6)
        self.assertLessEqual(np.abs(f.no_green_light(pose[None], pose, pose)[0].astype(int) - pose).max(), 1, "without a shine nothing changes")

    def test_a_hand_that_is_green_in_one_picture_gets_its_colour_back(self):
        """A hand flies to the side. In one picture the video model made it yellow-green, and only there something changes."""
        layers = np.zeros((5, 160, 160, 4), np.uint8)
        layers[:, 60:, 10:60] = (150, 175, 205, 255)  # his shirt
        for i, p in enumerate(layers):
            p[20:50, 20 + 25 * i:50 + 25 * i] = (190, 130, 105, 255)
        green = layers.copy()
        green[2, 20:50, 70:100, :3] = (175, 145, 95)
        done = f.same_skin(green)
        self.assertLess(np.abs(done[2, 35, 85, :3] / done[2, 35, 85, :3].sum() - np.array((190, 130, 105)) / 425).max(), 0.006, done[2, 35, 85])
        self.assertTrue((done[[0, 1, 3, 4]] == green[[0, 1, 3, 4]]).all() and (done[2, 80:] == green[2, 80:]).all())
        self.assertTrue((f.same_skin(layers) == layers).all(), "without a fault nothing changes")

    def test_a_net_in_the_hair_goes_and_his_own_hair_stays(self):
        """Dark hair with fine lines of its own; in the middle picture two groups of lines that cross lie over its left half, as the video model paints them in a turn."""
        y, x = np.mgrid[:320, :320].astype(np.float32)
        own = cv2.GaussianBlur(np.random.default_rng(1).normal(0, 1, (320, 320)).astype(np.float32), (0, 0), sigmaX=1.2, sigmaY=6)
        pose = np.zeros((320, 320, 4), np.uint8)
        pose[40:300, 40:280] = (200, 160, 140, 255)
        pose[60:200, 60:260, :3] = np.clip(50 + 8 * own[60:200, 60:260] / own.std(), 0, 255)[..., None]
        net = 14 * np.cos(math.tau * (x + y) / 6) * np.cos(math.tau * (x - y) / 6)
        turned = pose.copy()
        turned[60:200, 60:160, :3] = np.clip(pose[60:200, 60:160, :3] + net[60:200, 60:160, None], 0, 255)
        clip = np.stack([pose, turned, pose])
        with mock.patch.object(f, "_turned", return_value=np.float32([1, 1, 1])):  # the drawn person has no face
            done = f.no_net(clip, pose, pose)
        middle = np.s_[80:180, 80:140]
        left = [float(((p[..., 0].astype(np.float32) - pose[..., 0]) * net)[middle].mean() / (net ** 2)[middle].mean()) for p in (turned, done[1])]
        self.assertGreater(left[0], 0.95)
        self.assertLess(left[1], 0.5)
        self.assertLess(np.abs(done[0].astype(int) - pose).mean(), 0.1, "without a net nothing changes")
        self.assertLess(np.abs(done[1].astype(int) - turned)[80:180, 200:250].mean(), 0.3, "beside the net nothing changes")
        np.testing.assert_array_equal(f.no_net(clip, pose, pose), clip)  # and where he does not turn, not one pixel changes
        light = cv2.dilate((turned[..., 0] < 150).astype(np.uint8) * turned[..., 3], np.ones((13, 13))) == 0  # his skin, from 6 pixels beside the hair
        np.testing.assert_array_equal(done[1][light], turned[light])
        np.testing.assert_array_equal(done[..., 3], clip[..., 3])

    def test_the_colours_of_the_video_model_go_back_to_those_of_the_pose(self):
        first = person()
        raw, _ = drawn_clips.raw(first, None, 9, 320)
        pose = f.pose(self._saved(first), 320)
        core = cv2.erode((pose[..., 3] == 255).astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        before = [np.abs(p[core].astype(int) - pose[..., :3][core].astype(int)).mean() for p in (raw[0], raw[-1])]
        even = f.colours(raw, pose, pose, np.stack([pose[..., 3]] * 9))
        after = [np.abs(p[core].astype(int) - pose[..., :3][core].astype(int)).mean() for p in even]
        self.assertGreater(min(before), 4)
        self.assertLess(max(after), 2.5, "also in between, where he hardly moves")

    def test_the_edge_is_soft_and_nothing_of_the_wall_stays(self):
        """Dark hair, skin, a light sleeve and a white stylus, each in front of the green wall with a shadow and its shine."""
        true = f.pose(self._saved(person()), 640)
        shade = np.linspace(0.85, 1.05, 640, dtype=np.float32)[None, :, None]
        rgb = f.on_wall(true[None])[0].astype(np.float32)
        near_edge = cv2.GaussianBlur((true[..., 3] < 128).astype(np.float32), (0, 0), 5)[..., None] * (true[..., 3:] > 0)
        rgb = rgb * np.where(true[..., 3:] < 255, shade, 1) + 0.12 * near_edge * GREEN  # the wall shines on him
        seen = Small().masks({"pictures": self._array(np.clip(rgb, 0, 255).astype(np.uint8)[None])})[0]
        layer, around = f._cut(np.clip(rgb, 0, 255), seen.astype(np.float32) / 255)
        self.assertLess(around, 1e-4)
        self.assertLess(np.abs(layer[..., 3].astype(int) - true[..., 3].astype(int)).mean(), 0.8)
        edge = (true[..., 3] > 20) & (true[..., 3] < 235)
        self.assertLess(np.abs(layer[..., 3].astype(int) - true[..., 3].astype(int))[edge].mean(), 26)
        inside = layer[..., 3] > 60
        green = layer[..., 1].astype(int) - np.maximum(layer[..., 0], layer[..., 2]).astype(int)
        self.assertLess(int(np.percentile(green[inside], 99.9)), 6, "no green rim")
        hair = (true[..., :3].max(-1) < 60) & (true[..., 3] > 30)
        self.assertLess(int(np.percentile(layer[..., :3].max(-1)[hair & inside], 99)), 75, "no light dots in dark hair")

    def _array(self, what: np.ndarray) -> str:
        file = self.folder() / "a.npy"
        np.save(file, what)
        return str(file)

    def test_a_gap_between_arm_and_body_stays_open_and_a_shine_in_the_hair_is_no_hole(self):
        true = f.pose(self._saved(person()), 640)
        rgb = f.on_wall(true[None])[0].astype(np.float32)
        cv2.circle(rgb, (150, 480), 14, tuple(map(float, GREEN)), -1)  # the wall between the arm and the body
        cv2.circle(rgb, (200, 180), 12, (24.0, 46.0, 24.0), -1)  # hair in which the wall shines
        layer, _ = f._cut(rgb, np.where(true[..., 3] > 128, 1, 0).astype(np.float32))
        self.assertLess(int(layer[474:486, 144:156, 3].max()), 10)
        self.assertGreater(int(layer[172:188, 192:208, 3].min()), 250)

    def test_something_beside_him_is_found_and_not_shown(self):
        raw, _ = drawn_clips.raw(person(), None, 17, 320)
        for i in range(5, 12):
            cv2.circle(raw[i], (280, 40), 16, (150, 140, 130), -1)
        checks, *_ = self.finish("wait_6", person(), raw=raw)
        self.assertEqual((checks["background"].ok, checks["background"].say), (False, "The video model painted something beside the teacher"))
        self.assertTrue(all(p[320:, 240:, 0][:80].max() < 20 for p in self.pictures()))

    def test_the_tip_of_the_stylus_while_he_writes(self):
        first = person()
        begin = np.array([704, 330]) / 960  # where it is drawn
        checks, ways, track = self.finish("write2_1", first, frames=17, side=480, arm=(0.80, 0.38))
        self.assertTrue(checks["stylus"].ok, checks["stylus"])
        self.assertEqual(set(self.tool.points), {"0", "16"})
        times, far = f.softly(17, len(track["tip"])), []
        for t, tip in zip(times, track["tip"]):
            moved = [np.interp(t, np.arange(17), [w[k] for w in ways]) for k in (0, 1)]
            # the stylus is near the middle of the hand, but not quite in it: there the drawn arm moves a little less
            near = math.exp(-((begin[0] - 0.80) ** 2 + (begin[1] - 0.38) ** 2) / (2 * 0.12 ** 2))
            sway = np.array([0.012 * math.sin(math.pi * t / 16) ** 2 * math.sin(1.7 * t / 16), -0.004 * math.sin(math.pi * t / 16) ** 2])
            far.append(np.linalg.norm(np.array(tip) - begin - sway - near * (np.array(moved) - sway)) * 960)
        self.assertLess(float(np.max(far)), 6, "pixels of the stage: the limit for the tip on the stroke")
        self.assertLess(float(np.median(far)), 3)
        self.assertLess(max(far[0], far[-1]), 1.5, "in both poses it is exactly where the player expects it")

    def test_a_way_that_is_not_that_of_the_stylus_is_refused(self):
        def shirt(_, m: dict) -> np.ndarray:  # the program follows something else that is long and narrow
            out = np.zeros(np.load(m["pictures"]).shape[:3], np.uint8)
            out[:, 280:284, 100:160] = 255
            return out
        with mock.patch.object(Small, "follow", shirt):
            checks, _, track = self.finish("write2_1", person())
        self.assertEqual((checks["stylus"].ok, checks["stylus"].value, set(map(str, track["tip"]))), (False, 0, {"None"}))

    def test_without_a_stylus_the_clip_is_refused(self):
        bare = person()
        bare[:, :, :][(bare[..., :3].min(-1) > 235)] = 0  # nobody holds anything
        checks, _, track = self.finish("write2_1", bare)
        self.assertEqual((checks["stylus"].ok, checks["stylus"].value, set(map(str, track["tip"]))), (False, 0, {"None"}))

    def test_when_he_points_the_tip_is_the_end_that_reaches_furthest(self):
        away, arm = person(), person()
        away[:, 530:] = 0  # the arm hangs down and cannot be seen
        arm = arm[:, ::1]
        raw = [f.on_wall(f.pose(self._saved(p), 320)[None])[0] for p in (away, arm)]
        checks, _, track = self.finish("point_2", away, raw=np.stack([raw[0]] * 4 + [raw[1]] * 9 + [raw[0]] * 4))
        self.assertNotIn("stylus", checks)
        self.assertIsNotNone(track["tip"][len(track["tip"]) // 2])
        self.assertGreater(track["tip"][len(track["tip"]) // 2][0], 0.85)
        self.assertIsNone(track["tip"][0])
        checks, *_ = self.finish("point_2", away)
        self.assertEqual((checks["stylus"].ok, checks["stylus"].say[:18]), (False, "He does not point:"))

    def test_what_the_program_says_reaches_the_job(self):
        class Broken(Small):
            def masks(self, m: dict) -> np.ndarray:
                raise Ended("The graphics memory is not enough")
        with mock.patch(f"{__name__}.Small", Broken), self.assertRaisesRegex(Ended, "memory is not enough"):
            self.finish("wait_1", person())


class TheShoulder(unittest.TestCase):
    """While the arm goes up or down the shoulder goes only one way."""

    def clip(self, rows: list[int]) -> np.ndarray:
        layers = np.zeros((len(rows), 640, 640, 4), np.uint8)
        for layer, row in zip(layers, rows):
            layer[row:, 100:347] = 255
            layer[330:430, 340:500] = 255  # the arm
        return layers

    def test_one_that_comes_up_again_or_sinks_first_is_refused(self):
        sinks = [int(y) for y in np.linspace(330, 362, 20)]
        for rows, ok in ((sinks + [362] * 7, True), (sinks[::-1] + [330] * 7, True), (sinks + [360, 357, 353, 351, 351, 351, 351], False),
                         ([355, 358, 360, 362, 362, *sinks[::-1]], False), (sinks + [361, 360, 360, 360], True)):
            with self.subTest(rows=rows):
                found = f.shoulder(self.clip(rows))
                self.assertEqual((found.ok, bool(found.say)), (ok, not ok), found)


class TheLight(unittest.TestCase):
    """The light on somebody who faces the class goes evenly from pose to pose. The face is drawn: what finds it stands in."""
    HEAD = {"x": 0.5, "y": 0.4, "size": 0.2, "angle": 0.0}

    def him(self, shine: float = 1, shadow: float = 0) -> np.ndarray:
        """`shadow`: so much darker his left half is, softly."""
        layer = np.zeros((640, 640, 4), np.uint8)
        layer[330:, 200:440] = (150, 175, 210, 255)
        cv2.ellipse(layer, (320, 256), (56, 82), 0, 0, 360, (200, 150, 120, 255), -1)
        more = shine * (1 - shadow * np.clip((360 - np.arange(640)) / 80, 0, 1))[None, :, None]
        layer[..., :3] = np.clip(layer[..., :3] * more, 0, 255).round()
        return layer

    def even(self, layers: list[np.ndarray], first: np.ndarray, last: np.ndarray, turn: float = 0.0) -> np.ndarray:
        with mock.patch.object(f, "heads", lambda p: [self.HEAD] * len(p)), mock.patch.object(f, "_turn", lambda p: turn):
            return f.even_light(np.stack(layers), first, last)

    def seen(self, layers: np.ndarray):
        with mock.patch.object(f, "_turn", lambda p: 0.0):
            return f.face_light(np.stack(layers), [self.HEAD] * len(layers))

    def test_light_that_wanders_is_refused_and_goes_even(self):
        him, wave = self.him(), [1, 1.02, 1.05, 1.08, 1.1, 1.1, 1.09, 1.06, 1.03, 1, 0.97, 0.95, 0.94, 0.94, 0.96, 0.98, 1]
        layers = [self.him(w) for w in wave]
        self.assertIs(self.seen(layers).ok, False)
        done = self.even(layers, him, him)
        self.assertTrue(self.seen(done).ok and self.seen(done).value < 2, self.seen(done))
        self.assertTrue((done[..., 3] == him[..., 3]).all(), "his outline stays")

    def test_a_head_that_turns_a_little_is_not_compared(self):
        """Then the cheek gets other light, that is no fault."""
        layers = np.stack([self.him(shadow=0.3 if 4 <= i < 8 else 0) for i in range(12)])
        for turn, ok in ((0.0, False), (0.03, True)):
            with mock.patch.object(f, "_turn", lambda p: 0.0 if np.array_equal(p, layers[0]) else turn):
                self.assertIs(f.face_light(layers, [self.HEAD] * 12).ok, ok)

    def test_in_a_turn_nothing_changes(self):
        layers = [self.him(w) for w in (1, 1.05, 1.1, 1.05, 1)]
        self.assertTrue((self.even(layers, self.him(), self.him(), turn=0.2) == np.stack(layers)).all())
        self.assertTrue((self.even(layers, self.him(), self.him(), turn=math.nan) == np.stack(layers)).all(), "nor where his face is not seen")

    def test_a_fold_that_comes_gives_the_shirt_no_colour(self):
        him, fold = self.him(), self.him()
        fold[330:, 360:440, :3] = (110, 145, 205)  # one side darker and bluer
        done = self.even([him, him, *[fold] * 7, him, him], him, him)[5]
        body, sleeve = ((light._lab(done[..., :3]) - light._lab(fold[..., :3]))[400, x, 1:] for x in (260, 400))
        self.assertLess(np.abs(body - sleeve).max(), 1.5, "both sides get the same change of a and b")

    def test_a_hand_before_the_face_does_not_darken_it(self):
        him, hand = self.him(), self.him()
        cv2.circle(hand, (300, 250), 22, (60, 45, 40, 255), -1)
        done = self.even([him, him, hand, hand, hand, him, him], him, him)
        self.assertLess(np.abs(done[3][200:220, 340:350, :3].astype(int) - him[200:220, 340:350, :3]).max(), 6)

    def test_a_pose_gets_the_light_of_the_other_one_place_by_place(self):
        ready, dark, head = self.him(), self.him(0.95, shadow=0.2), (320.0, 256.0, 128.0)
        made = light.same_light(dark, head, ready, head)
        for x, y in ((290, 270), (350, 270), (320, 210), (300, 400)):
            self.assertLess(np.abs(made[y, x, :3].astype(int) - ready[y, x, :3]).max(), 0.4 * np.abs(dark[y, x, :3].astype(int) - ready[y, x, :3]).max() + 5, (x, y))
        self.assertLess(light.apart(made, head, ready, head), light.apart(dark, head, ready, head))
        self.assertTrue((made[..., 3] == dark[..., 3]).all())

    def test_the_colour_of_the_skin_goes_over_too_and_light_hair_stays_grey(self):
        ready, orange, head = self.him(), self.him(0.85), (320.0, 256.0, 128.0)
        orange[180:330, 260:380, 2] = orange[180:330, 260:380, 2] * 0.8
        for p in (ready, orange):
            p[178:190, 290:350] = (150, 150, 150, 255)  # a grey strand
        made = light.same_light(orange, head, ready, head)
        for y in (230, 270):
            self.assertLess(np.abs(made[y, 320, :3].astype(int) - ready[y, 320, :3]).max(), 8)
        self.assertLess(np.ptp(made[183, 320, :3].astype(int)), 8)


class ASleeveAtTheEdge(unittest.TestCase):
    """While he turns, his elbow touches the left edge for a short time."""

    def clip(self, lefts: list[int]) -> np.ndarray:
        """An elbow as a round, `lefts`: where it would begin in each picture, less than 0 is outside."""
        layers = np.zeros((len(lefts), 640, 640, 4), np.uint8)
        for layer, left in zip(layers, lefts):
            layer[200:, 150:400] = (150, 175, 210, 255)
            cv2.circle(layer, (left + 60, 450), 60, (150, 175, 210, 255), -1)
            layer[400:500, left + 60:200] = (150, 175, 210, 255)
        return layers

    def touches(self, layers: np.ndarray) -> int:
        return int((layers[:, :, :2, 3] > 128).any(2).sum())

    def test_he_gets_free_room_and_a_round_elbow_and_the_ends_stay(self):
        lefts = [30, 25, 20, 14, 9, 5, 2, 0, -2, -3, -2, 1, 4, 8, 13, 18, 24, 30, 33, 35]
        layers = self.clip(lefts)
        self.assertGreater(self.touches(layers), 0)
        free = f.inside(layers)
        self.assertEqual(self.touches(free), 0)
        for i in (0, -1):
            np.testing.assert_array_equal(free[i], layers[i])
        edge = [(row > 128).argmax() for row in free[9, 430:471, :, 3]]
        self.assertGreater(edge[0], edge[20])  # round, not cut straight
        self.assertGreater(edge[-1], edge[20])
        lines = np.array([(p[450, :, 3] > 128).argmax() for p in free]) - np.maximum(lefts, 0)
        self.assertLess(np.abs(np.diff(lines)).max(), 4)  # evenly there and back

    def test_everything_else_stays_as_it_is(self):
        for name, lefts in {"never at the edge": [20] * 20, "too much is missing": [20] * 8 + [-14] * 4 + [20] * 8, "nearly always there": [20] * 3 + [-2] * 14 + [20] * 3,
                            "already in the pose": [-2] * 5 + [20] * 15}.items():
            with self.subTest(name):
                layers = self.clip(lefts)
                self.assertIs(f.inside(layers), layers)


class TheLightInATurn(unittest.TestCase):
    """From a pose that faces the class to one that does not. Everything is drawn: dark hair, a face, a shirt with folds, and a hand with a white stylus. In the middle the shirt shines
    up as much as in the real turn (from 67 to 80), skin and hair get dark all at once."""
    HEAD = {"x": 0.35, "y": 0.35, "size": 0.213, "angle": 0.0}
    OF = light.Shape(192, 136, 35)
    PLACES = {"face": (230, 224), "hand": (530, 352), "hair": (120, 224)}

    @staticmethod
    def him(shirt: float, skin: float, hair: float) -> np.ndarray:
        rgb, mask = np.zeros((640, 640, 3), np.float32), np.zeros((640, 640), np.uint8)
        folds = 1 + 0.22 * np.sin(np.arange(90, 420) / 12.7)[None, :, None]
        rgb[310:, 90:420], mask[310:, 90:420] = np.clip(np.float32([140, 165, 205]) * folds * shirt, 0, 255), 255
        for middle, size, colour in (((224, 200), (62, 100), np.float32([42, 34, 30]) * hair), ((224, 230), (48, 62), np.float32([205, 150, 120]) * skin), ((330, 530), (38, 38), np.float32([200, 145, 118]) * skin)):
            here = cv2.ellipse(np.zeros((640, 640), np.uint8), middle, size, 0, 0, 360, 1, -1) > 0
            rgb[here], mask[here] = colour, 255
        rgb[285:312, 200:248], mask[285:312, 200:248] = np.float32([190, 138, 110]) * skin, 255
        cv2.line(rgb, (310, 478), (352, 582), (250, 248, 250), 7)
        return np.dstack([cv2.GaussianBlur(rgb, (0, 0), 1).round().astype(np.uint8), mask])  # soft edges, as in a real picture

    @classmethod
    def setUpClass(cls):
        cls.layers = np.stack([cls.him(1 + 0.33 * math.exp(-((i - 6) / 1.5) ** 2), 1 if i < 6 else 0.7, 1 if i < 6 else 0.6) for i in range(11)])
        cls.done = np.stack(light.turn(cls.layers, cls.layers[0], cls.layers[-1], cls.OF, True))

    def bright(self, layers: np.ndarray, place: str) -> np.ndarray:
        y, x = self.PLACES[place]
        return np.array([light._lab(p[y - 6:y + 6, x - 6:x + 6, :3])[..., 0].mean() for p in layers])

    def test_the_clothes_go_evenly_and_get_their_folds_back(self):
        before, after = (np.array([light.clothes(p, self.OF) for p in some]) for some in (self.layers, self.done))
        self.assertGreater(np.ptp(before), 10)
        self.assertLess(np.ptp(after), 1.5)
        burnt = np.stack([self.him(1, 1, 1), self.him(1.8, 1, 1), self.him(1, 1, 1)])
        folds = [np.ptp(light._lab(p[400:401, 110:300, :3])[..., 0]) for p in (burnt[1], light.turn(burnt, burnt[0], burnt[2], self.OF, True)[1])]
        self.assertGreater(folds[1], 1.3 * folds[0])
        np.testing.assert_array_equal(self.done[..., 3], self.layers[..., 3], "his outline stays")

    def test_skin_and_hair_get_dark_slowly(self):
        for place in self.PLACES:
            before, after = np.diff(self.bright(self.layers, place)), np.diff(self.bright(self.done, place))
            self.assertLess(-after.min(), 0.5 * -before.min(), place)
            self.assertLess(after.max(), 0.6, place)
            self.assertAlmostEqual(after.sum(), before.sum(), delta=1.5, msg=place)

    def test_the_white_stylus_stays_white_and_the_hand_gets_no_rim(self):
        rows = np.arange(500, 570, 10)
        line = self.done[:, rows, (310 + (rows - 478) * 42 / 104).round().astype(int), :3].astype(int)
        self.assertLess(np.abs(line - (250, 248, 250)).max(), 12)

        def rim(layer: np.ndarray) -> float:
            """How much darker the edge between the shirt and the hand is than both. The drawing has a little of it: blue and skin mix to grey."""
            row = light._lab(layer[530:531, 270:312, :3])[0, :, 0]
            return min(row[:15].min(), row[-10:].min()) - row.min()
        self.assertLess(max(map(rim, self.done)), rim(self.layers[0]) + 1.5)

    def test_only_between_the_class_and_the_board_and_backwards_it_is_the_same(self):
        layers = self.layers
        front, back = layers[0], layers[-1]

        def go(some: np.ndarray, first: np.ndarray, last: np.ndarray, facing: tuple) -> np.ndarray:
            with mock.patch.object(f, "heads", lambda p: [self.HEAD if any(np.array_equal(p[0], q) for q in facing) else None]), mock.patch.object(f, "_turn", lambda p: 0.0):
                return f.even_turn(some, first, last)
        self.assertIs(go(layers, front, back, (front, back)), layers)
        self.assertIs(go(layers, front, back, ()), layers)
        there = go(layers, front, back, (front,))
        self.assertGreater(np.abs(there[6].astype(int) - layers[6]).max(), 20)
        np.testing.assert_array_equal(go(layers[::-1], back, front, (front,))[::-1], there)

    def test_the_check_refuses_a_shirt_that_shines_up(self):
        with mock.patch.object(f, "_to_the_class", lambda p: self.HEAD if p[230, 224, 0] > 180 else None):
            self.assertIs(f.clothes_light(self.layers).ok, False)
            self.assertIs(f.clothes_light(self.done).ok, True)
            self.assertIsNone(f.clothes_light(self.layers[6:]).ok, "it begins and ends at the board: he may look back there")


class AHandThatFlies(unittest.TestCase):
    """What moves too far between two raw pictures is shown as the video model made it, never as two hands in one."""

    def clip(self, hands: list[int]) -> np.ndarray:
        cloth = cv2.GaussianBlur(np.random.default_rng(1).integers(90, 200, (640, 640, 3)).astype(np.float32), (0, 0), 5).astype(np.uint8)
        layers = np.zeros((len(hands), 640, 640, 4), np.uint8)
        for layer, x in zip(layers, hands):
            layer[250:, 100:300] = np.dstack([cloth, np.full((640, 640), 255, np.uint8)])[250:, 100:300]
            cv2.ellipse(layer, (x, 200), (38, 26), x, 0, 360, (200, 130, 90, 255), -1)
            cv2.line(layer, (x, 200), (x + 40, 150), (220, 150, 110, 255), 14)
        return layers

    def test_only_the_fast_part_is_found(self):
        self.assertEqual(f.too_far(self.clip([400 + 2 * i for i in range(8)])), [])
        self.assertEqual(f.too_far(self.clip([330, 332, 334, 336, 420, 505, 590, 592, 594])), [(3, 6)])

    def test_there_every_raw_picture_is_shown_once_and_the_clip_stays_as_long(self):
        usual = f.softly(49, 77)
        times = f.only_real(usual, [(4, 10), (38, 44)])
        self.assertEqual((len(times), times[0], times[-1]), (77, 0, 48))
        self.assertTrue((np.diff(times) > 0).all())
        for begins, ends in ((4, 10), (38, 44)):
            self.assertEqual(times[(times >= begins) & (times <= ends)].tolist(), list(range(begins, ends + 1)))
        np.testing.assert_array_equal(f.only_real(usual, []), usual)  # every other clip stays as it was
        self.assertEqual(len(f.only_real(f.softly(17, 27), [(0, 3), (12, 16)])), 27)

    def test_he_does_not_stop_between_the_two_halves_of_a_turn(self):
        pace = [16, 16, 16, 16, 12, 8, 4, 2, 2, 4, 8, 12, 16, 16, 16, 16]  # so far he goes from picture to picture: slow in the middle
        layers = self.clip([200 + int(x) for x in np.cumsum([0, *pace]) // 2 * 2])
        usual = f.softly(17, 27)
        times = f.without_a_stop(usual, layers)
        self.assertEqual((len(times), times[0], times[-1]), (27, 0, 16))
        self.assertTrue((np.diff(times) > 0).all())
        there = lambda t: float(np.interp(t, np.arange(17), np.cumsum([0, *pace])))
        slowest = [min(there(b) - there(a) for a, b in zip(t[8:18], t[9:19])) for t in (usual, times)]
        self.assertGreater(slowest[1], 1.5 * slowest[0])

    def test_the_picture_of_the_middle_does_not_flash(self):
        way = np.stack([np.full((8, 8, 3), 100 + 2 * i, np.uint8) for i in range(5)])
        frames = np.concatenate([way, way[:1] + 60, way[::-1]])
        calm, _ = f.no_flash(frames, frames[..., 0])
        self.assertEqual((calm[5, 0, 0, 0], frames[5, 0, 0, 0], len(calm)), (108, 160, 11))
        there = np.concatenate([way, way[-2::-1]])
        self.assertIs(f.no_flash(there, there[..., 0])[0], there)


class ThePlayer(unittest.TestCase):
    def test_a_real_pose_is_shown_itself_and_its_own_tip_counts(self):
        """The sample avatar has cut-outs of the kit as stand-ins. A clip begins in the real pose: beside it a stand-in would jump."""
        poses = {id: f"poses/{id}/try-01/pose.png" for id in ("ready", "write1", "write2", "aside")}
        kit = [{"file": "cutouts/write.png", "tip": [766, 275]}, {"file": "cutouts/ready.png"}]
        how = {"top": lambda f: 96, "size": lambda f: (1000, 1000) if "cutouts" in f else (960, 960), "tip": lambda f: (0.8, 0.35)}
        stand_ins = timeline.teacher(poses, kit, True, **how)["poses"]
        self.assertEqual((stand_ins["write2"]["file"], stand_ins["write2"]["tip"], stand_ins["write2"]["frame"]), ("cutouts/write.png", [766, 275], [0, 0, 1000, 1000]))
        real = timeline.teacher(poses, kit, True, **how, real={"write2", "aside"})["poses"]
        self.assertEqual((real["write2"]["file"], real["write2"]["tip"], real["write2"]["frame"]), (poses["write2"], [768.0, 296.0], [0, -40, 960, 960]))
        self.assertEqual((real["write2"]["top"], real["write2"]["below"]), (56, 56))
        self.assertEqual((real["aside"]["file"], real["aside"]["tip"]), (poses["aside"], None), "he looks at the class: nothing has to lie on a stroke")
        self.assertEqual(real["write1"], stand_ins["write1"])


class TheJoins(Folder):
    def clip(self, folder: Path, id: str, move: float = 0, ends: float = 0) -> None:
        """He sways by `move` pixels in the middle, and ends `ends` pixels beside his pose."""
        pose = f.pose(self._pose, 320)
        pictures = [drawn_clips.cv2.warpAffine(pose, np.float32([[1, 0, move * math.sin(math.pi * i / 24) ** 2 + ends * (i == 24)], [0, 1, 0]]), (320, 320)) for i in range(25)]
        (folder / id).mkdir(parents=True)
        write_clip(folder / id / "clip.mp4", (f.both(p) for p in pictures), (320, 640), 25, 16)

    def setUp(self) -> None:
        super().setUp()
        self._pose = self.folder() / "ready.png"
        Image.fromarray(person()).save(self._pose)

    def test_every_pair_that_can_follow(self):
        folder = self.folder()
        for id, move in (("wait_1", 20), ("talk_open", 30), ("to_board_1", 25), ("write2_1", 20)):
            self.clip(folder, id, move)
        found = joins.joins(joins.of_folder(folder))
        self.assertEqual({(j.a, j.b) for j in found}, {(a, b) for a in ("wait_1", "talk_open") for b in ("wait_1", "talk_open", "to_board_1")} | {("write2_1", "write2_1")})
        self.assertTrue(joins.check(joins.of_folder(folder)).ok, found[0])

    def test_a_jump_is_found_and_named(self):
        folder = self.folder()
        self.clip(folder, "wait_1", 20)
        self.clip(folder, "talk_open", 20, ends=25)
        end = joins.check(joins.of_folder(folder))
        self.assertFalse(end.ok)
        self.assertRegex(end.say, "^he jumps from “talk_open” to “(wait_1|talk_open)”: .* times the usual change$")
        self.assertGreater(end.value, limit("clip", "join").max)

    def test_of_an_avatar_with_a_still_picture_for_the_rest(self):
        folder = self.folder()
        self.clip(folder / "clips", "wait_1", 20)
        write(folder / "poses/ready/pose.png", self._pose.read_bytes())
        base = {"tries": 1, "state": "done"}
        a = Avatar.model_validate({"id": "noor-1", "name": "Noor", "person": "ai", "look": "woman", "state": "draft", "created": "2026-12-26T10:00:00Z", "changed": "2026-12-26T10:00:00Z"} | {
            "poses": [{"id": "ready", "name": "Facing the class", "file": "poses/ready/pose.png"} | base],
            "movements": [{"id": "wait_1", "name": "Waiting", "group": "wait", "seconds": 5, "file": "clips/wait_1/clip.mp4"} | base, {"id": "wait_2", "name": "Waiting", "group": "wait", "seconds": 5}]})
        write(folder / "avatar.json", a.model_dump_json().encode())
        found = joins.joins(joins.of_avatar(folder))
        self.assertEqual({(j.a, j.b) for j in found}, {("wait_1", "wait_1"), ("wait_1", "the still picture “ready”"), ("the still picture “ready”", "wait_1")})
        self.assertLessEqual(found[0].times, 1)


if __name__ == "__main__":
    unittest.main()
