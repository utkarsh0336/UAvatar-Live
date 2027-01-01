"""A large movement that a real adult has shown: the film, the form, the points of the joints, the sticks of a clip, and the way to the program of the video model (VACE).

The model itself was never loaded and never tried: here a drawn stand-in answers in its place. The people in these films are Eitan's poses, made by AI, moved over the picture."""
from __future__ import annotations

import io
import json
import math
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from .. import store
from ..checks import seeing
from ..contract import Job
from ..gpu import cloud, ready
from ..lists import load
from ..service import leads
from ..service.runs import Runs
from ..steps import clips, lead
from ..steps.clips_names import renamed
from ..tools import HAND, TOOLS, Tool
from ..video import write_clip
from .helper import KIT, Folder, WithService, with_small_models

sys.path.insert(0, str(Path(clips.__file__).parent))  # the program stands beside its neighbours, as on the card
import clips_led_program as led  # noqa: E402

READY = KIT / "cutouts/ready.png"
HERE = READY.is_file() and seeing.ready(seeing.PERSON, seeing.POSE)


def stands(x: float, arm: float, size: float = 1.0) -> np.ndarray:
    """33 points of somebody with the hips at `x`, and the right hand so high above the hip."""
    p = np.tile([x, 0.7, 0.99], (33, 1))
    for i, (dx, dy) in {0: (0, -0.5), 11: (0.08, -0.35), 12: (-0.08, -0.35), 13: (0.1, -0.2), 14: (-0.1, -0.2), 15: (0.1, -0.05), 16: (-0.12, -arm), 23: (0.05, 0), 24: (-0.05, 0)}.items():
        p[i, :2] = x + dx * size, 0.7 + dy * size
    return p


class Points(unittest.TestCase):
    def test_at_both_ends_every_joint_lies_on_him_and_between_them_he_follows(self) -> None:
        shown = {"points": [stands(0.2 + 0.01 * n, 0.3 * math.sin(math.pi * n / 20), 0.5).tolist() for n in range(21)], "hands": [[] for _ in range(21)]}
        first, last = stands(0.4, 0.0), stands(0.4, 0.05)
        points, _ = lead.fitted(shown, first, last, 33)
        self.assertEqual(points.shape, (33, 33, 3))
        np.testing.assert_allclose(points[0, :, :2], first[:, :2], atol=1e-6)
        np.testing.assert_allclose(points[-1, :, :2], last[:, :2], atol=1e-6)
        self.assertAlmostEqual(0.7 - points[16, 16, 1], 0.3, places=2, msg="the leader is half as large as he is: the raised hand goes twice as high")
        self.assertAlmostEqual(float(points[16, [23, 24], 0].mean()), 0.4, places=2)
        self.assertLess(np.abs(np.diff(points[:, :, :2], axis=0)).max(), 0.1, "and no joint jumps")

    def test_a_hand_hangs_on_its_wrist(self) -> None:
        one = stands(0.3, 0.1)
        hand = np.tile(one[16, :2], (21, 1)) + np.linspace(0, 0.05, 21)[:, None]
        points, hands = lead.fitted({"points": [one.tolist()] * 9, "hands": [[hand.tolist()]] * 9}, stands(0.6, 0.3), stands(0.6, 0.3), 9)
        for n in (0, 4, 8):
            np.testing.assert_allclose(hands[n][0][0], points[n, 16, :2], atol=1e-6)

    def test_the_sticks(self) -> None:
        picture = lead.drawn(stands(0.5, 0.2), [], 320)
        self.assertEqual(picture.shape, (320, 320, 3))
        self.assertTrue(picture.any() and not picture[:20].any())
        left, top, right, bottom = lead.reaches(picture[None])
        self.assertTrue(100 < left < 130 and 150 < right < 200 and top < bottom)
        unseen = stands(0.5, 0.2)
        unseen[:, 2] = 0
        self.assertFalse(lead.drawn(unseen, [], 320).any(), "what is not seen is not drawn")


class Program(unittest.TestCase):
    def test_the_two_pictures_stay_and_between_them_are_the_sticks(self) -> None:
        first, last, pose = (Image.new("RGB", (32, 32), c) for c in ("red", "blue", "white"))
        video, mask = led.given(first, last, [pose] * 9)
        self.assertEqual((len(video), len(mask), video[0], video[-1]), (9, 9, first, last))
        self.assertEqual([m.getpixel((0, 0)) for m in mask], [0, *[255] * 7, 0], "black: this picture stays. White: here the model makes one")
        self.assertTrue(all(v is pose for v in video[1:-1]))

    def test_it_asks_for_the_part_of_the_sticks_that_belongs_to_its_window(self) -> None:
        with mock.patch.object(led.np, "load", return_value=np.zeros((33, 640, 640, 3), np.uint8)):
            first = Image.new("RGB", (480, 800))
            asked = led.Led.asked(mock.Mock(), {"poses": "x"}, first, first, (160, 160, 640, 960), 960, 33)
        self.assertEqual({v.size for v in (*asked["video"], *asked["mask"])}, {(480, 800)})
        self.assertEqual(len(asked["video"]), 33)

    def test_the_names_in_the_files_become_those_of_the_library(self) -> None:
        for old, new in {"vace_blocks.0.before_proj.weight": "vace_blocks.0.proj_in.weight", "vace_blocks.3.after_proj.bias": "vace_blocks.3.proj_out.bias", "vace_patch_embedding.weight": "vace_patch_embedding.weight",
                         "vace_blocks.1.self_attn.q.weight": "vace_blocks.1.attn1.to_q.weight", "vace_blocks.1.cross_attn.o.bias": "vace_blocks.1.attn2.to_out.0.bias",
                         "blocks.7.norm3.weight": "blocks.7.norm2.weight", "blocks.7.ffn.2.weight": "blocks.7.ffn.net.2.weight", "blocks.7.modulation": "blocks.7.scale_shift_table",
                         "head.head.weight": "proj_out.weight", "head.modulation": "scale_shift_table", "patch_embedding.bias": "patch_embedding.bias",
                         "time_projection.1.weight": "condition_embedder.time_proj.weight"}.items():
            self.assertEqual(renamed(old, led.NAMES), new)

    def test_it_is_written_down_and_not_loaded_with_the_others(self) -> None:
        from ..gpu import prompt14
        m = store.MODELS["clips-led"]
        self.assertEqual((m.licence, m.with_it, len(m.version)), ("apache-2.0", ("clips-full",), 40))
        self.assertNotIn("clips-led", prompt14.FILL, "69 GB that nobody has tried go up only when somebody asks for them by name")


@unittest.skipUnless(HERE, "the example avatar or the small models are missing on this device")
class Films(Folder):
    def film(self, name: str = "film.mp4", pictures: int = 24, people: int = 1) -> Path:
        with Image.open(READY) as p:
            him = p.convert("RGBA").resize((600, 600))
        def one(n: int) -> np.ndarray:
            wall = Image.new("RGB", (800 if people == 1 else 1200, 640), (190, 190, 185))
            for k in range(people):
                wall.paste(him, (20 + 4 * n + 560 * k, 30), him)
            return np.asarray(wall)
        write_clip(self.data / name, map(one, range(pictures)), (800 if people == 1 else 1200, 640), 16)
        return self.data / name

    def setUp(self) -> None:
        super().setUp()
        with_small_models(self.data)

    def test_only_the_points_of_one_person_come_out_of_a_film(self) -> None:
        said = lead.read(self.film())
        points = np.asarray(said["points"])
        self.assertEqual(points.shape, (24, 33, 3))
        went = points[-1, [11, 12, 23, 24], 0].mean() - points[0, [11, 12, 23, 24], 0].mean()
        self.assertAlmostEqual(went, 4 * 23 / 800, delta=0.03)
        for bad, why in ((self.film("short.mp4", 8), "1 to 8 seconds"), (self.film("two.mp4", 24, 2), "more than one person")):
            with self.assertRaisesRegex(lead.Unfit, why):
                lead.read(bad)
        write_clip(self.data / "empty.mp4", [np.full((640, 640, 3), 180, np.uint8)] * 24, (640, 640), 16)
        with self.assertRaisesRegex(lead.Unfit, "not seen in 24 of 24"):
            lead.read(self.data / "empty.mp4")
        (self.data / "no.mp4").write_bytes(b"no film")
        with self.assertRaisesRegex(lead.Unfit, "not a film"):
            lead.read(self.data / "no.mp4")

    def test_a_led_clip_goes_to_the_other_model_and_through_the_same_finishing(self) -> None:
        asked, ask = [], HAND.ask
        tools = {"finish": Tool((), "trainer/steps/finish_stand_in.py", 0.0, small=True), "clips-led": Tool((), "trainer/tests/drawn_model.py", 0.0)}
        job = Job(id="noor-1.movements.back_1.1", avatar="noor-1", place="modal", kind="clip.make", step="movements", item="back_1", name="Looking back", attempt=1, inputs={"first": "first.png", "last": "first.png"},
                  settings={"text": "x", "frames": 17, "frames_per_second": 16, "size": 320, "seed": 1, "there_and_back": True, "half_way": False, "lead": lead.read(self.film())}, memory_gb=8, minutes=2)
        with Image.open(READY) as p:
            p.convert("RGBA").resize((960, 960)).save(self.data / "first.png")
        (self.data / "out").mkdir()
        def spy(name, question):
            if name == "clips-led":
                asked.append(question | {"shape": np.load(question["poses"]).shape})
            return ask(name, question)
        with mock.patch.dict(TOOLS, tools), mock.patch.object(HAND, "ask", spy):
            try:
                files, _ = clips.make(job, self.data, self.data / "out")
            finally:
                HAND.put_down()
                HAND.small.put_down()
        self.assertIn("clip", files)
        self.assertEqual((len(asked), asked[0]["shape"], asked[0]["first"] == asked[0]["last"]), (1, (17, 320, 320, 3), True), "there and back in one piece: no picture of the middle is invented")
        self.assertTrue(all(edge % 16 == 0 and 0 <= edge <= 320 for edge in asked[0]["window"]))
        self.assertFalse((self.data / "out/poses.npy").exists())

    def test_without_his_joints_the_clip_is_made_as_without_a_film(self) -> None:
        job = Job(id="noor-1.movements.up_1.1", avatar="noor-1", place="modal", kind="clip.make", step="movements", item="up_1", name="Up", attempt=1, inputs={"first": "a.png", "last": "a.png"},
                  settings={"text": "x", "frames": 17, "frames_per_second": 16, "size": 320, "seed": 1, "lead": {"points": [stands(0.5, 0.1).tolist()] * 17, "hands": [[]] * 17}}, memory_gb=8, minutes=2)
        Image.new("RGBA", (320, 320)).save(self.data / "a.png")
        with mock.patch.object(HAND, "ask", return_value={}) as ask, mock.patch.object(HAND.small, "put_down"):
            clips.film(job, self.data, self.data / "raw.npy")
        self.assertEqual([call.args[0] for call in ask.call_args_list], ["clips"])


@unittest.skipUnless(HERE, "the example avatar or the small models are missing on this device")
class AtTheService(WithService):
    film = Films.film

    def add(self, movement: str = "to_board", adult: str = "true", film: Path | None = None, form: bytes = b"%PDF-1.4 signed"):
        return self.ask("add_lead", data={"movement": movement, "adult": adult}, files={"film": ("me.mp4", (film or self.film()).read_bytes()), "consent": ("form.pdf", io.BytesIO(form))})

    def test_a_film_with_a_form_leads_only_when_it_is_switched_on(self) -> None:
        with_small_models(self.data)
        self.assertEqual({(x["there"], x["on"]) for x in self.ask("leads")["leads"]}, {(False, False)})
        with self.refused(422, "an adult"):
            self.add(adult="false")
        with self.refused(422, "PDF or a picture"):
            self.add(form=b"just words")
        with self.refused(404, "no large movement"):
            self.add("../../etc")
        with self.refused(404, "no large movement"):
            self.add("wait")
        self.assertFalse((self.data / "leads").exists(), "what was refused leaves nothing")
        made = self.add()
        self.assertEqual((made["there"], made["on"], made["seconds"], made["clips"]), (True, False, 1.5, 3))
        folder = self.data / "leads/to_board"
        self.assertEqual({f.name for f in folder.iterdir()}, {"form.pdf", "points.json", "about.json"}, "the film itself is not kept")
        self.assertIsNone(leads.for_clip("to_board_1"))
        self.assertNotIn("clips-led", ready.needed("button"))
        with self.refused(409, "gpu fill clips-led"):
            self.ask("use_lead", "to_board", json={"on": True})
        with mock.patch.object(cloud, "filled", return_value=True):
            self.assertTrue(self.ask("use_lead", "to_board", json={"on": True})["on"])
        self.assertIn("clips-led", ready.needed("button"), "before a run the PC asks whether the model is there")
        self.assertEqual(len(leads.for_clip("to_board_2")["points"]), 24)
        self.assertIsNone(leads.for_clip("up_1"))
        self.ask("delete_lead", "to_board")
        self.assertFalse(folder.exists())
        self.assertIsNone(leads.for_clip("to_board_1"))
        with self.refused(404, "no film"):
            self.ask("use_lead", "to_board", json={"on": True})

    def test_the_job_of_a_led_movement_carries_the_points_and_nothing_of_the_person(self) -> None:
        with mock.patch.object(lead, "read", return_value={"points": [stands(0.5, 0.1).round(4).tolist()] * 30, "hands": [[]] * 30}):
            self.add()
        with mock.patch.dict(os.environ, {"TRAINER_STAND_IN": "1"}):
            self.ask("use_lead", "to_board", json={"on": True})
        id, seen = self.ask.checked(), {}
        self.almost(id, "to_board_1", "to_class_1", "up_1")
        release = Runs._release
        def spy(self_, a, tell, job):
            done = release(self_, a, tell, job)
            seen[job.item] = job.settings.get("lead")
            return done
        with mock.patch.object(Runs, "_release", spy):
            self.ask.train(id)
            self.ask.until(id)
        self.assertEqual({k: bool(v) for k, v in seen.items()}, {"to_board_1": True, "to_class_1": False, "up_1": False}, "the way back is the same pictures backwards")
        self.assertEqual(set(seen["to_board_1"]), {"points", "hands"})
        self.assertLess(len(json.dumps(seen["to_board_1"])), 200_000)


class Lists(unittest.TestCase):
    def test_the_book_says_whether_the_model_is_there(self) -> None:
        def book(said: str, **more) -> dict:
            return {"practice": [{"word": "fill", "what": "fill clips-led", "began": "2027-01-02 10:00:00", "answer": {"said": [said]}}]} | more
        for there, kept in ((True, book("clips-led: there")), (False, book("clips-led: MISSING")), (False, book("clips-led: there", deleted={"led": "2027-01-03 10:00:00"})), (False, {})):
            with mock.patch.object(cloud, "_read", return_value=kept), mock.patch.object(cloud, "cli", side_effect=AssertionError("nobody is asked")):
                self.assertIs(cloud.filled("clips-led"), there, kept)
        with mock.patch.object(cloud, "ledger", return_value=book("clips-led: there", month="2027-01")):
            self.assertIn("led", cloud.stored_since(cloud.ledger()), "from then on it costs")

    def test_every_large_movement_leads_something(self) -> None:
        items = [m["id"] for m in load("movements")["movements"]]
        self.assertEqual({leads.move_of(i) for i in items} - {""}, set(leads.MOVES))
        self.assertEqual([leads.move_of(i) for i in ("talk_open", "wait_1", "to_class_1", "write2_1")], [""] * 4)
