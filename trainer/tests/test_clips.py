"""Prompt 10, points 1, 2 and 5, without a graphics card and without a model: the names in the files of the video model, one try, the order of the night work."""
from __future__ import annotations

import http.server
import json
import math
import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from .. import store
from ..checks import result
from ..checks.clips import _border, _inside
from ..contract import Job
from ..jobs.plan import movements_in_order, plan
from ..lists import load
from ..steps import clips, clips_names, figure, look_back
from ..tools import Ended
from .helper import Folder, drawn
from .test_desktop import Page
from .test_jobs import avatar, finish_all

TORCH = store.python("clips")  # before a test puts another folder in its place


class NothingFromTheInternet(unittest.TestCase):
    """Step a on Modal, 27 December: transformers 5 turns hub kernels on by itself and, offline, stopped at the reader of the text of the video model."""

    def test_every_program_with_transformers_keeps_its_kernels_at_home(self):
        steps = Path(__file__).resolve().parents[1] / "steps"
        for program in sorted(steps.glob("*_program.py")):
            text = program.read_text("utf-8")
            if "from transformers" in text:
                with self.subTest(program.name):
                    self.assertIn('"HF_HUB_OFFLINE": "1"', text)
                    self.assertIn('"USE_HUB_KERNELS": "NO"', text)


class TheNames(unittest.TestCase):
    """The model is written with the names of its makers, the add-on too, and diffusers has others."""

    def test_every_kind_of_weight_finds_its_place(self):
        for old, new in {
            "blocks.7.self_attn.q.weight": "blocks.7.attn1.to_q.weight", "blocks.7.self_attn.o.bias": "blocks.7.attn1.to_out.0.bias",
            "blocks.7.self_attn.norm_k.weight": "blocks.7.attn1.norm_k.weight", "blocks.39.cross_attn.v.weight": "blocks.39.attn2.to_v.weight",
            "blocks.0.norm3.bias": "blocks.0.norm2.bias", "blocks.0.ffn.0.weight": "blocks.0.ffn.net.0.proj.weight", "blocks.0.ffn.2.bias": "blocks.0.ffn.net.2.bias",
            "blocks.12.modulation": "blocks.12.scale_shift_table", "head.modulation": "scale_shift_table", "head.head.weight": "proj_out.weight",
            "patch_embedding.weight": "patch_embedding.weight", "text_embedding.0.weight": "condition_embedder.text_embedder.linear_1.weight",
            "time_embedding.2.bias": "condition_embedder.time_embedder.linear_2.bias", "time_projection.1.weight": "condition_embedder.time_proj.weight",
        }.items():
            self.assertEqual(clips_names.renamed(old, clips_names.VIDEO), new)
        for old, new in {
            "enc.blk.3.attn_q.weight": "block.3.layer.0.SelfAttention.q.weight", "enc.blk.3.attn_rel_b.weight": "block.3.layer.0.SelfAttention.relative_attention_bias.weight",
            "enc.blk.3.attn_norm.weight": "block.3.layer.0.layer_norm.weight", "enc.blk.3.ffn_gate.weight": "block.3.layer.1.DenseReluDense.wi_0.weight",
            "enc.blk.3.ffn_up.weight": "block.3.layer.1.DenseReluDense.wi_1.weight", "enc.blk.3.ffn_down.weight": "block.3.layer.1.DenseReluDense.wo.weight",
            "enc.blk.3.ffn_norm.weight": "block.3.layer.1.layer_norm.weight", "enc.output_norm.weight": "final_layer_norm.weight",
        }.items():
            self.assertEqual(clips_names.renamed(old, clips_names.TEXT), new)

    def test_the_add_on_for_four_steps(self):
        a = clips_names.addon_names
        self.assertEqual(a("blocks.1.ffn.0.weight"), ("blocks.1.ffn.0.lora_up.weight", "blocks.1.ffn.0.lora_down.weight", "blocks.1.ffn.0.diff"))
        self.assertEqual((a("blocks.1.ffn.0.bias"), a("blocks.1.modulation"), a("head.modulation")), (("", "", "blocks.1.ffn.0.diff_b"), ("", "", "blocks.1.diff_m"), ("", "", "head.diff_m")))
        much = clips_names.noise()
        self.assertEqual([round(n, 4) for n in much], [1.0, 0.9796, 0.9412, 0.8421, 0.0])  # as its makers do it for two pictures: shift 16, steps 1000, 750, 500 and 250
        self.assertEqual([round(n, 4) for n in clips_names.noise(5)], [1.0, 0.9375, 0.8333, 0.625, 0.0])
        self.assertEqual((clips_names.ROUGH, len(clips_names.STEPS)), (2, 4))  # two steps for each half of the model


class OneTry(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.frames = np.random.default_rng(1).integers(0, 256, (17, 64, 64, 3), np.uint8)
        self.asked, self.finished = {}, []
        for name in ("in", "out"):
            (self.data / name).mkdir()
        for name in ("a.png", "b.png"):
            Image.new("RGBA", (96, 96)).save(self.data / "in" / name)
        self.job = Job(id="noor-1.movements.up_2.3", avatar="noor-1", place="desktop", kind="clip.make", step="movements", item="up_2", name="Up 2", attempt=3, memory_gb=8, minutes=1,
                       inputs={"first": "a.png", "last": "b.png"}, settings={"text": "The woman writes.", "frames": 17, "frames_per_second": 16, "size": 64, "seed": 3})

        def ask(tool: str, question: dict) -> dict:
            self.asked = {"tool": tool} | question
            np.save(question["to"], self.frames)
            return {"seconds": 1, "memory_gb": 5}

        def finish(frames, job, given, out):
            self.finished.append((frames, job.item))
            (out / "clip.mp4").write_bytes(b"a clip")
            return {"clip": "clip.mp4"}, []

        for change in (mock.patch.object(clips, "HAND", mock.Mock(ask=ask)), mock.patch.object(clips, "finish", finish)):
            change.start()
            self.addCleanup(change.stop)

    def test_the_number_of_the_try_is_the_seed_and_the_raw_pictures_stay_without_loss(self):
        given, out = self.data / "in", self.data / "out"
        self.assertEqual(clips.make(self.job, given, out), ({"clip": "clip.mp4"}, []))
        self.assertEqual({k: self.asked[k] for k in ("tool", "text", "frames", "size", "seed", "first", "last")}, {
            "tool": "clips", "text": "The woman writes.", "frames": 17, "size": 64, "seed": 3, "first": str(given / "a.png"), "last": str(given / "b.png")})
        self.assertEqual(self.asked["window"], [0, 0, 64, 64])  # these pictures are empty
        self.assertEqual({p.name for p in out.iterdir()}, {"clip.mp4", clips.RAW})
        for frames in (self.finished[0][0], clips.read_raw(out / clips.RAW)):
            self.assertTrue(np.array_equal(frames, self.frames))  # also after the way through the file

    def test_there_and_back_is_the_way_there_and_the_same_backwards(self):
        Image.new("RGBA", (96, 96)).save(self.data / "in" / "c.png")
        self.job.inputs["middle"] = "c.png"
        self.job.settings |= {"there_and_back": True, "frames": 33}
        clips.make(self.job, self.data / "in", self.data / "out")
        self.assertEqual((self.asked["frames"], self.asked["last"]), (17, str(self.data / "in" / "c.png")))  # half of the work, and it ends in the middle
        made = self.finished[0][0]
        self.assertEqual(len(made), 33)
        self.assertTrue(np.array_equal(made[:17], self.frames) and np.array_equal(made[16:], self.frames[::-1]))

    def test_the_hands_come_together_before_he_points(self):
        given = self.data / "in"
        for name in ("c.png", "d.png"):
            Image.new("RGBA", (96, 96)).save(given / name)
        asked, ask = [], clips.HAND.ask
        self.job.inputs |= {"middle": "c.png", "low": "d.png"}
        self.job.settings |= {"there_and_back": True, "frames": 65}
        with mock.patch.object(clips.HAND, "ask", side_effect=lambda tool, how: asked.append(how) or ask(tool, how)):
            clips.make(self.job, given, self.data / "out")
        self.assertEqual([(Path(a["first"]).name, Path(a["last"]).name, a["frames"]) for a in asked], [("a.png", "d.png", 17), ("d.png", "c.png", 17)])
        self.assertEqual([a["text"] == self.job.settings["text"] for a in asked], [False, True])
        made, way = self.finished[0][0], np.concatenate([self.frames, self.frames[1:]])
        self.assertTrue(np.array_equal(made, np.concatenate([way, way[-2::-1]])) and len(made) == 65)

    def test_a_turn_is_made_in_two_halves_and_its_way_back_not_at_all(self):
        Image.new("RGBA", (96, 96)).save(self.data / "in" / "c.png")
        self.job.item, asked, ask = "to_board_1", [], clips.HAND.ask
        self.job.inputs["middle"] = "c.png"
        self.job.settings |= {"half_way": True, "frames": 33}
        with mock.patch.object(clips.HAND, "ask", side_effect=lambda tool, how: asked.append(how) or ask(tool, how)):
            clips.make(self.job, self.data / "in", self.data / "out")
        self.assertEqual([(Path(a["first"]).name, Path(a["last"]).name, a["frames"]) for a in asked], [("a.png", "c.png", 17), ("c.png", "b.png", 17)])
        made = self.finished[0][0]
        self.assertTrue(np.array_equal(made, np.concatenate([self.frames, self.frames[1:]])))
        (self.data / "out" / clips.RAW).rename(self.data / "in" / "turn.mkv")
        self.job.item, self.job.inputs, self.asked = "to_class_1", {"first": "b.png", "last": "a.png", "turn": "turn.mkv"}, {}
        clips.make(self.job, self.data / "in", self.data / "out")
        self.assertEqual(self.asked, {})
        self.assertTrue(np.array_equal(self.finished[1][0], made[::-1]) and np.array_equal(clips.read_raw(self.data / "out" / clips.RAW), made[::-1]))

    def test_a_turn_in_one_piece(self):
        """The order of the trial (gpu/trials.py): from the first to the last picture, and no picture is made for its middle."""
        self.job.item, self.job.settings, asked, ask = "to_board_1", self.job.settings | {"half_way": False, "frames": 33}, [], clips.HAND.ask
        self.assertFalse(clips.middle_first(self.job, self.data / "in"))
        with mock.patch.object(clips.HAND, "ask", side_effect=lambda tool, how: asked.append(how) or ask(tool, how)):
            clips.make(self.job, self.data / "in", self.data / "out")
        self.assertEqual([(Path(a["first"]).name, Path(a["last"]).name, a["frames"]) for a in asked], [("a.png", "b.png", 33)])

    def test_a_sleeve_near_the_left_edge_gets_room_and_he_goes_back_to_his_place(self):
        given = self.data / "in"

        def him(name, left, right):
            p = Image.new("RGBA", (640, 640))
            p.paste((200, 150, 130, 255), (left, 100, right, 640))
            p.save(given / name)
            return given / name

        near, far = him("near.png", 20, 620), him("far.png", 90, 400)
        self.assertEqual([clips.tight(near, near), clips.tight(far, near), clips.tight(far, far)], [True, True, False])
        with Image.open(clips.with_room(near, given / "room.png")) as p:
            p = p.convert("RGB"), p.getchannel("A").point(lambda x: 255 * (x > 60)).getbbox()
        self.assertTrue(np.allclose(p[1], (39, 122, 615, 640), atol=1.5), p[1])
        self.assertTrue(np.allclose(p[0].getpixel((300, 400)), (200, 150, 130), atol=2))

        def way(out):  # in the middle his elbow goes `out` pixels further to the left than at both ends
            frames = np.full((17, 640, 640, 3), (0, 177, 64), np.uint8)
            for i, frame in enumerate(frames):
                frame[122:, max(0, 39 - round(out * np.sin(np.pi * i / 16))):615] = (200, 150, 130)
            return frames

        left = lambda frames: [int((f[300, :, 1] < 165).argmax()) for f in frames]
        places = left(clips.back_to_his_place(way(35)))
        self.assertTrue(np.allclose((places[0], places[-1]), 20, atol=1.5), places)
        self.assertGreaterEqual(min(places), 3)  # without the room it would lie at -15
        self.assertLessEqual(max(left(clips.back_to_his_place(way(4)))), 21)  # no need, no sway
        self.assertEqual(min(left(clips.back_to_his_place(way(60)))), 0)  # cut off by the video model: that stays to be seen at the edge

    def test_a_raw_clip_is_finished_again_without_the_video_model(self):
        clips.keep_raw(self.data / "in" / clips.RAW, self.frames, 16)
        self.assertEqual(clips.make(self.job, self.data / "in", self.data / "out"), ({"clip": "clip.mp4"}, []))
        self.assertEqual(self.asked, {})
        self.assertTrue(np.array_equal(self.finished[0][0], self.frames))
        self.assertTrue(np.array_equal(clips.read_raw(self.data / "out" / clips.RAW), self.frames))  # it stays, also for the next time

    def test_the_empty_wall_beside_him_is_not_made(self):
        def pose(name: str, *box: int) -> Path:
            picture = Image.new("RGBA", (960, 960))
            picture.paste((90, 120, 200, 255), box)
            picture.save(self.data / name)
            return self.data / name
        ready, write = pose("ready.png", 34, 144, 635, 960), pose("write.png", 110, 147, 922, 960)
        self.assertEqual(clips.window([ready, ready], 640, "listen_3"), [0, 48, 512, 640])
        self.assertEqual(clips.window([ready, ready], 640, "talk_open"), [0, 48, 576, 640])  # his hands go to the side
        for item in ("point_2", "ask_1"):  # and here one hand goes far out
            self.assertEqual(clips.window([ready, ready], 640, item), [0, 48, 640, 640])
        self.assertEqual(clips.window([ready, write], 640, "to_board_1"), [0, 48, 640, 640])  # both poses fit into it
        self.assertEqual(clips.window([write, write], 640, "write2_1"), [32, 64, 640, 640])
        self.assertEqual(clips.window([ready, ready], 640, "listen_3", "the teacher leaves the frame: he touches its edge"), [0, 0, 640, 640])

    def test_fingers_that_end_at_the_window_of_the_video_model_are_a_fault(self):
        def made(fingers: int) -> np.ndarray:  # painted is only as far as column 47, and from row 8 on
            frames = np.random.default_rng(2).integers(0, 9, (17, 64, 64, 3), np.uint8) + np.uint8((0, 170, 60))
            frames[6:9, 30:38, 30:fingers] = 200, 150, 130
            frames[:, :, 48:], frames[:, :8] = frames[:, :, 47:48], frames[:, 8:9]
            return frames

        self.assertEqual((clips.cut_off(made(47)), clips.cut_off(made(48)), clips.cut_off(self.frames)), (0, 8 / (3 * 64), 0))
        good = lambda *_: ({"clip": "clip.mp4"}, [result("clip", "hands", True, 2), result("clip", "inside the frame", True, 0)])
        for fingers, all_well in ((47, True), (48, False)):
            self.frames = made(fingers)
            with mock.patch.object(clips, "finish", good):
                hands, inside = clips.make(self.job, self.data / "in", self.data / "out")[1]
            self.assertEqual((hands.ok, inside.ok, "frame" in inside.say), (True, all_well, not all_well))  # with this word the next try gets the whole picture

    def test_a_fingertip_over_the_edge_gets_a_round_end_and_a_palm_stays_a_fault(self):
        wall, y = np.random.default_rng(3).integers(0, 9, (7, 640, 640, 3), np.uint8) + np.uint8((0, 170, 60)), np.arange(640)

        def made(shape) -> np.ndarray:  # from the third picture to the last but one it reaches over the right edge
            frames = wall.copy()
            frames[2:6][:, shape] = 200, 150, 130
            return frames

        def passes(frames: np.ndarray) -> bool:
            edges = [_border(255 * clips._him(f).astype(np.uint8)) for f in frames]
            return _inside(edges, edges[-1]).ok

        rows, columns = np.meshgrid(y, y, indexing="ij")
        finger = made((columns > 500) & (abs(rows - 406) <= 6))  # 13 rows
        palm = made((columns > 500) & (abs(rows - 406) <= 30))
        sleeve = made(np.hypot(rows - 406, columns - 490.5) < 150)  # its bend only just touches the edge
        self.assertEqual([passes(f) for f in (finger, palm)], [False, False])
        cured = clips.with_round_tips(finger)
        self.assertTrue(passes(cured))
        self.assertTrue(np.array_equal(cured[[0, 1, 6]], finger[[0, 1, 6]]) and np.array_equal(cured[:, :, :629], finger[:, :, :629]))  # nothing else
        high = clips._him(cured[3])[:, [625, 632, 636, 638, 639]].sum(0).tolist()
        self.assertEqual((high[0], high[-1], high), (13, 0, sorted(high, reverse=True)))
        self.assertTrue(np.array_equal(clips.with_round_tips(finger[:, :, ::-1]), cured[:, :, ::-1]))  # at the left edge too
        for other in (palm, sleeve):
            self.assertTrue(np.array_equal(clips.with_round_tips(other), other))
        self.assertFalse(passes(clips.with_round_tips(palm)))
        striped = finger.copy()
        striped[:, :, 600:] = striped[:, :, 599:600]
        self.assertTrue(np.array_equal(clips.with_round_tips(striped), striped))  # there the window ends before the edge: a fault
        clips.keep_raw(self.data / "in" / clips.RAW, finger, 16)
        clips.make(self.job, self.data / "in", self.data / "out")
        self.assertTrue(np.array_equal(self.finished[0][0], cured) and np.array_equal(clips.read_raw(self.data / "out" / clips.RAW), finger))

    def test_a_program_that_breaks_off_says_why(self):
        with mock.patch.object(clips.HAND, "ask", side_effect=Ended("The graphics memory is not enough")), self.assertRaisesRegex(Ended, "memory is not enough"):
            clips.make(self.job, self.data / "in", self.data / "out")
        self.assertEqual(self.finished, [])


class TheOrder(unittest.TestCase):
    def test_the_twelve_then_the_lesson_then_the_rest_then_the_face(self):
        a = avatar()
        finish_all(a, "checking")
        jobs = [job for job in plan(a, "training", "desktop") if job.kind == "clip.make"]
        ids, first = [job.item for job in jobs], load("movements")["first_test"]
        self.assertEqual((ids[:12], len(set(ids))), (first, 96))
        self.assertEqual({job.step for job in jobs[80:]}, {"face"})  # the 16 expressions come last
        needed = ["up_1", "down_1", "down_3", "up_3", "down_4", "talk_offer", "talk_beat", "write1_1", "ask_2", "talk_equal"]
        self.assertEqual(ids[12:22], needed)  # without these the sample lesson does not work, in the order in which it needs them
        self.assertEqual(sorted(m["id"] for m in movements_in_order()), sorted(m["id"] for m in load("movements")["movements"]))

    def test_looking_back_gets_a_picture_of_the_middle(self):
        """Both ends show him from behind: without his face the video model invented another man."""
        a = avatar()
        finish_all(a, "checking")
        jobs = {job.item: job for job in plan(a, "training", "desktop") if job.kind == "clip.make"}
        with_middle = {id for id, job in jobs.items() if job.settings.get("there_and_back")}
        back, points = ({m["id"] for m in load("movements")["movements"] if m["id"].startswith(name)} for name in ("back_", "point_"))
        self.assertEqual((with_middle, len(back), len(points)), (back | points, 4, 4))
        for id in points:  # the finger, from the photo in which the person points
            self.assertEqual((jobs[id].settings["point"], jobs[id].settings["frames"] % 8, "half" in jobs[id].inputs), (int(id[-1]), 1, False))
            self.assertIn("board_pointing", jobs[id].inputs["looking"])
        for id in back:
            job = jobs[id]
            self.assertEqual((job.inputs["first"], job.settings["frames"] % 8, "half" in job.inputs, "looking" in job.inputs), (job.inputs["last"], 1, True, True))  # 81 = 41 there and 40 back
        self.assertNotIn("half", jobs["wait_1"].inputs)

    def test_one_good_turn_gives_the_way_to_the_board_and_back(self):
        a = avatar()
        finish_all(a, "checking")
        jobs = {job.item: job for job in plan(a, "training", "desktop")}
        there, back = jobs["to_board_2"], jobs["to_class_2"]
        self.assertTrue(there.settings["half_way"] and "body_45_right" in there.inputs["half"] and "poses/write2" in there.needs)
        self.assertEqual(("movements/to_board_2" in back.needs, "turn" in back.inputs, "half_way" in back.settings), (True, True, False))
        next(m for m in a.movements if m.id == "to_board_2").file = "clips/to_board_2/try-03/clip.mp4"
        again = next(m for m in a.movements if m.id == "to_class_3")
        again.tries = 1  # refused: now it is made for itself
        jobs = {job.item: job for job in plan(a, "training", "desktop")}
        self.assertEqual(jobs["to_class_2"].inputs["turn"], "clips/to_board_2/try-03/raw.mkv")
        self.assertEqual(("turn" in jobs["to_class_3"].inputs, jobs["to_class_3"].settings["half_way"]), (False, True))

    def test_the_arm_reaches_the_tip_and_the_body_hardly_moves(self):
        """Nobody can turn only the head so far. The arm of the photo opens a little, and the body comes nearer for the rest."""
        a = figure.Arm(shoulder=(400, 563), elbow=(572, 546), hand=(684, 374), tip=(631, 318), edge=439, pit=644)  # as in the photo of Eitan
        for want in ((777, 339), (797, 469), (742, 617)):  # the tips of write2, write3 and write4
            upper, fore, (right, down) = look_back.reach(a, want)
            elbow = figure._turned(a.elbow, a.shoulder, upper)
            tip = figure._turned((a.tip[0] - a.elbow[0] + elbow[0], a.tip[1] - a.elbow[1] + elbow[1]), elbow, fore)
            self.assertLess(math.dist((tip[0] + right, tip[1] + down), want), 0.01)
            self.assertLessEqual(abs(right), look_back.NEARER)
        self.assertEqual(look_back.reach(a, a.tip), (0, 0, (0, 0)))
        with self.assertRaises(figure.Unclear):
            look_back.reach(a, (1400, 318))  # too far: then the picture model turns the pose itself

    def test_where_the_photo_cuts_the_sleeve_off_it_gets_a_round_shoulder(self):
        layer = np.zeros((960, 960, 4), np.uint8)
        layer[500:, 30:450] = 255  # a corner at the shoulder and a straight line down
        done = look_back._round_sleeve(layer)[..., 3] > 127
        first = [int(np.flatnonzero(done[y])[0]) for y in range(502, 960)]
        self.assertGreater(first[0], 30 + look_back.SHOULDER * 0.6)
        self.assertEqual((first, first[-1] <= 31), (sorted(first, reverse=True), True))  # wider and wider down to the elbow, without a step
        self.assertTrue(done[502:, 200:450].all())  # the other side stays as it is
        layer[500:, 30:60] = 0
        layer[800:, 40:60] = 255  # whole: nowhere a long straight line
        self.assertTrue((look_back._round_sleeve(layer) == layer).all())

    def test_when_only_the_elbow_opens_the_shirt_stays(self):
        layer = np.zeros((960, 960, 4), np.uint8)
        layer[500:, 100:421], layer[560:760, 400:560], layer[620:760, 540:900] = 255, 255, 255
        layer[..., :3] = np.mgrid[:960, :960][0][..., None] % 251
        a = figure.Arm(shoulder=(351, 538), elbow=(527, 684), hand=(752, 693), tip=(899, 640), edge=421, pit=760)
        self.assertLess(np.abs(figure.turned(layer, a, 0, -20)[..., :3].astype(int) - layer[..., :3])[520:, 110:415].max(), 2)

    def test_a_bare_arm_or_an_arm_in_another_place_is_refused(self):
        start = np.zeros((960, 960, 4), np.uint8)
        start[400:, 100:500], start[500:600, 500:900], start[150:400, 200:400] = (110, 140, 200, 255), (110, 140, 200, 255), (200, 150, 120, 255)
        bare, moved = start.copy(), start.copy()
        bare[500:600, 650:900] = (200, 150, 120, 255)
        moved[500:600, 500:900], moved[700:900, 500:900] = 0, (110, 140, 200, 255)
        with mock.patch.object(figure, "tone", return_value=np.float32((200, 150, 120))):
            self.assertEqual([look_back.as_begun(start, p) for p in (start, bare, moved)], [True, False, False])

    def tries_of_the_middle(self, arms: list[tuple[float, float]]) -> tuple[int, Path, str]:
        """look_back.make with a picture model that gives these arms (skin, place), everything else good: how often it was asked, its folder, and the error."""
        asked, error = [], ""

        def ask(what, how):
            asked.append(how)
            Image.new("RGB", (1024, 1024), (0, 177, 64)).save(how["to"])

        head = type("Head", (), {"open": 0.0})()
        figure_ = np.zeros((960, 960, 4), np.uint8)
        with tempfile.TemporaryDirectory() as folder:
            room = Path(folder)
            pose, front = room / "pose.png", room / "front.jpg"
            front.write_bytes(drawn())
            Image.new("RGBA", (960, 960), (90, 120, 170, 255)).save(pose)
            with mock.patch.object(look_back, "stylus", return_value=((777, 339), (924, 394))), mock.patch.object(look_back, "hand_stylus", return_value=((778, 339), (924, 394))), \
                    mock.patch.object(look_back, "_cut_out", return_value=figure_), mock.patch.object(look_back, "placed", return_value=figure_), \
                    mock.patch.object(look_back.HAND, "ask", side_effect=ask), mock.patch.object(look_back.photos, "face_print", return_value=np.ones(4)), \
                    mock.patch.object(look_back.seeing, "same", return_value=0.7), mock.patch.object(look_back, "begun", side_effect=arms), \
                    mock.patch.multiple(figure, face=mock.DEFAULT, pieces=mock.DEFAULT, cut=mock.DEFAULT, coloured_like=mock.DEFAULT, soft=mock.DEFAULT, clean=mock.DEFAULT,
                                        on_green=mock.DEFAULT, wider=mock.DEFAULT) as fake:
                fake["face"].return_value, fake["pieces"].return_value, fake["coloured_like"].return_value = head, (figure_, 0.0), figure_
                fake["on_green"].return_value = Image.new("RGB", (1024, 1024), (0, 177, 64))
                try:
                    look_back.make(pose, front, front, front, "man", 4, room)
                except ValueError as e:
                    error = str(e)
                why = json.loads((room / "why.json").read_text("utf-8"))
        return len(asked), why, error

    def test_when_no_middle_keeps_the_arm_four_more_are_made_and_each_refusal_is_written(self):
        bare = [(1.41, 0.76)] * 8
        count, why, error = self.tries_of_the_middle(bare)
        self.assertEqual((count, len(why)), (look_back.TRIES + look_back.MORE, 8))
        self.assertEqual((why[0]["refused"], why[0]["skin"], why[0]["most skin"], why[0]["least place"]), ("arm not as begun", 1.41, look_back.MORE_SKIN, look_back.SAME_PLACE))
        self.assertIn("8 of 8 arm not as begun (skin 1.41 to 1.41, at most 1.12", error)  # the limits stay those of the owner's look
        count, why, error = self.tries_of_the_middle([(1.41, 0.76), (1.02, 0.85), (1.5, 0.7), (1.3, 0.78)])
        self.assertEqual((count, len(why), error), (look_back.TRIES, 3, ""))  # one of the first four keeps the arm: no more
        count, why, error = self.tries_of_the_middle(bare[:4] + [(1.05, 0.83)] + bare[:3])
        self.assertEqual((count, error), (8, ""))  # the fifth is good: the clip goes on

    def test_one_unclear_try_of_the_half_turn_does_not_end_the_others(self):
        asked = []

        def ask(what, how):
            asked.append(how)
            Image.new("RGB", (1024, 1024), (0, 177, 64)).save(how["to"])

        figure_ = np.zeros((960, 960, 4), np.uint8)
        framed = [figure.Unclear("the head and the shoulders are not clear"), (figure_, 0.0), (figure_, 0.0), (figure_, 0.0)]
        with tempfile.TemporaryDirectory() as folder:
            room = Path(folder)
            front = room / "front.jpg"
            front.write_bytes(drawn())
            with mock.patch.object(look_back, "half_turned", return_value=(figure_, (500, 400))), mock.patch.object(look_back, "_cut_out", return_value=figure_), \
                    mock.patch.object(look_back, "_framed", side_effect=framed), mock.patch.object(look_back, "good_half", side_effect=[None, 0.71, None]), \
                    mock.patch.object(look_back.HAND, "ask", side_effect=ask), mock.patch.object(look_back.photos, "face_print", return_value=np.ones(4)), \
                    mock.patch.multiple(figure, outline=mock.DEFAULT, down=mock.DEFAULT, move=mock.DEFAULT, on_green=mock.DEFAULT, wider=mock.DEFAULT, clean=mock.DEFAULT) as fake:
                fake["on_green"].return_value = Image.new("RGB", (1024, 1024), (0, 177, 64))
                fake["down"].return_value = figure_
                made = look_back.make_half(front, front, front, front, "man", 2, room)
                why = json.loads((room / "why.json").read_text("utf-8"))
            self.assertEqual((made.name, len(asked)), ("middle.png", 4))
        self.assertEqual([w["refused"] for w in why], ["unclear: the head and the shoulders are not clear", "not good as a half turn (stylus, face or left edge)",
                                                       "not good as a half turn (stylus, face or left edge)"])

    def test_both_ways_makes_the_way_back_and_does_not_play_the_way_there_backwards(self):
        from ..steps import clips as clips_

        job = mock.Mock(item="back_2", settings={"there_and_back": True, "both_ways": True, "back_text": "He turns back.", "frames": 81, "seed": 11, "person": "man"},
                        inputs={"first": "first.png", "last": "last.png", "middle": "middle.png", "front": "front.png"})
        with mock.patch.object(clips_, "_through", return_value={"seconds": 1}) as through, mock.patch.object(clips_.HAND, "ask") as asked:
            clips_.film(job, Path("in"), Path("out/raw.npy"))
        asked.assert_not_called()
        self.assertEqual(through.call_args.args[:2], ([Path("in/first.png"), Path("in/middle.png"), Path("in/last.png")], 41))
        self.assertEqual(through.call_args.kwargs, {"end": "He turns back."})

    def test_the_text_keeps_the_sleeve(self):
        for text in (look_back.TEXT, look_back.TURN):
            self.assertIn("not rolled up", text)

    def test_the_finger_and_not_the_bent_ones_below_it(self):
        layer = np.zeros((960, 960, 4), np.uint8)
        layer[300:, 100:400], layer[470:560, 380:914] = 255, 255  # the body, the arm with the bent fingers
        layer[440:475, 880:905] = 255  # the finger that points
        self.assertEqual(look_back.finger(layer)[0], (904, 440))
        self.assertIsNone(look_back.finger(np.zeros((960, 960, 4), np.uint8)))

    def test_without_such_a_photo_the_pose_itself_turns(self):
        asked, stop = [], RuntimeError("enough")
        with mock.patch.object(look_back, "stylus", return_value=((777, 339), (924, 394))), mock.patch.object(look_back.HAND, "ask", side_effect=lambda what, how: asked.append(how) or (_ for _ in ()).throw(stop)), \
                tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(RuntimeError, "enough"):
            pose, front = Path(folder) / "pose.png", Path(folder) / "front.jpg"
            front.write_bytes(drawn())  # on GitHub there is no photo of the kit
            Image.new("RGBA", (960, 960), (90, 120, 170, 255)).save(pose)
            look_back.make(pose, None, front, front, "man", 1, Path(folder))
        self.assertEqual((asked[0]["text"], len(asked[0]["pictures"])), (look_back.TURN.format(person="man"), 2))

    def test_every_clip_fits_to_the_model(self):
        a = avatar()
        for job in plan(a, "training", "desktop"):
            if job.kind == "clip.make":
                self.assertEqual((job.settings["frames"] % 4, job.settings["size"] % 16, job.settings["seed"]), (1, 0, 1), job.item)


class SeveralPages(Folder):
    """The video model, its add-on, the reader of the text and the picture packer come from four pages and lie in one folder."""

    def setUp(self) -> None:
        super().setUp()

        class Two(Page):
            licence, files, broken, other = "apache-2.0", {"large.bin": bytes(range(256)) * 40, "readme.md": b"no"}, set(), "apache-2.0"

            def do_GET(self):
                if self.path.startswith("/api/models/an/add-on"):
                    return self.say(json.dumps({"cardData": {"license": self.other}, "siblings": [{"rfilename": "small.bin", "size": 5, "blobId": store.hashlib.sha1(b"blob 5\0small").hexdigest()}]}).encode())
                return self.say(b"small") if self.path.startswith("/an/add-on/resolve/v2/") else super().do_GET()

        self.page = Two
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Two)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        model = store.Model("Video", "some/model", "v1", ("large.bin",), "apache-2.0", also=(store.Model("", "an/add-on", "v2", ("small.bin",), "apache-2.0"),))
        for change in (mock.patch.object(store, "PAGE", f"http://127.0.0.1:{server.server_port}/"), mock.patch.dict(store.MODELS, {"clips-draft": model}, clear=True)):
            change.start()
            self.addCleanup(change.stop)

    def test_other_ends_of_lines_are_the_same_packages(self):
        text, mark = (store.REPO / "trainer/requirements-clips.txt").read_text("utf-8"), store.big("envs/clips") / "packages.txt"
        mark.parent.mkdir(parents=True)
        with mock.patch.object(store, "python", return_value=store.REPO / "trainer/requirements-clips.txt"):  # any file that is there
            for end, more, same in (("\n", "", True), ("\r\n", "", True), ("\n", "another==1.0\n", False)):
                mark.write_bytes((text + more).replace("\n", end).encode())
                self.assertEqual(store._packages_there("clips"), same)

    def test_they_lie_in_one_folder_with_one_list(self):
        self.assertEqual((store.main(["get", "clips-draft"]), store.main(["check"]), store.there("clips-draft")), (0, 0, True))
        folder = self.data / "models/Video"
        self.assertEqual({p.name for p in folder.iterdir()}, {"large.bin", "small.bin", "checksums.json"})
        self.assertEqual(json.loads((folder / "checksums.json").read_text("utf-8"))["also"], [{"model": "an/add-on", "version": "v2"}])

    def test_another_licence_on_one_page_loads_nothing(self):
        self.page.other = "non-commercial"
        with self.assertRaisesRegex(store.Refused, "another licence"):
            store.main(["get", "clips-draft"])
        self.assertFalse((self.data / "models").exists())

    def test_after_a_power_cut_the_end_of_a_piece_comes_again(self):
        to = self.data / "models/Video"
        to.mkdir(parents=True)
        whole = self.page.files["large.bin"]
        (to / "large.bin.part-0-0").write_bytes(whole[:4000] + bytes(2000))  # its length was there already, but not its end
        with mock.patch.object(store, "LOST", 3000):
            store.main(["get", "clips-draft"])
        self.assertEqual((to / "large.bin").read_bytes(), whole)


if __name__ == "__main__":
    unittest.main()
