"""Prompt 9 without a graphics card and without a model: the store, the tool that stays loaded, the place "desktop", the geometry of the poses, my word on one picture."""
from __future__ import annotations

import hashlib
import http.server
import json
import math
import os
import re
import sys
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .. import run_job, settings, store, tools
from ..contract import Avatar, Check, Job
from ..files import write
from ..gpu import desktop
from ..gpu.base import Order
from ..gpu.desktop import Desktop, is_night
from ..jobs.plan import SECONDS, plan, until_good
from ..lists import load
from ..live import knowledge
from ..names import NOT_YET
from ..steps import figure as f
from ..steps import pictures, poses
from ..tools import Ended, Hand, Tool
from .helper import Folder, drawn
from .test_jobs import avatar, finish_all
from .test_runs import Quick


# --- the store ---
class Page(http.server.BaseHTTPRequestHandler):
    """Stands for the page of a model: its licence, its list of files, and the files. The first download of each large file breaks off in the middle."""

    licence, files, broken = "apache-2.0", {}, set()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/models/some/model":
            return self.say(json.dumps({"cardData": {"license": self.licence}}).encode())
        if path == "/api/models/some/model/revision/v1":
            return self.say(json.dumps({"siblings": [{"rfilename": n, "size": len(b), "blobId": hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()} | (
                {"lfs": {"sha256": hashlib.sha256(b).hexdigest()}} if len(b) > 1000 else {}) for n, b in self.files.items()]}).encode())
        begin, *end = (int(n) for n in re.findall(r"\d+", self.headers.get("Range", "0")))
        whole = self.files[path.removeprefix("/some/model/resolve/v1/")][:end[0] + 1 if end else None]
        self.send_response(206 if begin else 200)
        self.send_header("Content-Length", str(len(whole) - begin))
        self.end_headers()
        if len(whole) > 1000 and path not in self.broken:
            self.broken.add(path)
            self.wfile.write(whole[begin:len(whole) // 2])
            self.close_connection = True
        else:
            self.wfile.write(whole[begin:])

    def say(self, what: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(what)))
        self.end_headers()
        self.wfile.write(what)

    def log_message(self, *_):
        pass


class TheStore(Folder):
    def setUp(self) -> None:
        super().setUp()
        Page.licence, Page.files, Page.broken = "apache-2.0", {"model/large.bin": bytes(range(256)) * 40, "model.json": b"{}", "readme.md": b"not wanted"}, set()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close), self.addCleanup(server.shutdown)
        model = store.Model("Some-Model", "some/model", "v1", ("model/*", "model.json"), "apache-2.0")
        for change in (mock.patch.object(store, "PAGE", f"http://127.0.0.1:{server.server_port}/"), mock.patch.dict(store.MODELS, {"pictures": model}, clear=True)):
            change.start()
            self.addCleanup(change.stop)

    def test_it_loads_goes_on_after_a_break_and_knows_every_checksum(self):
        self.assertFalse(store.there("pictures"))
        self.assertEqual(store.main(["get", "pictures"]), 0)
        folder = self.data / "models/Some-Model"
        self.assertEqual({p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}, {"model/large.bin", "model.json", "checksums.json"})
        self.assertEqual((folder / "model/large.bin").read_bytes(), Page.files["model/large.bin"])
        self.assertEqual((store.there("pictures"), store.main(["check"]), store.main(["list"])), (True, 0, 0))
        (folder / "model/large.bin").write_bytes(b"x" + Page.files["model/large.bin"][1:])  # the same size
        self.assertEqual((store.check("pictures"), store.main(["check", "pictures"])), (["model/large.bin"], 1))
        store.main(["get", "pictures"])
        self.assertEqual(store.check("pictures"), [])

    def test_the_packages_are_the_same_after_git_changed_the_ends_of_the_lines(self):
        words = (settings.REPO / "trainer/requirements-pictures.txt").read_text("utf-8")
        place, mark = store.python("pictures"), settings.big("envs/pictures") / "packages.txt"
        place.parent.mkdir(parents=True), place.touch()
        for text, right in ((words.replace("\n", "\r\n"), True), (words, True), (words + "one-more==1.0\n", False)):
            mark.write_bytes(text.encode())
            self.assertIs(store._packages_there("pictures"), right)

    def test_a_large_file_comes_in_pieces_and_goes_on_after_a_break(self):
        whole, folder = Page.files["model/large.bin"], self.data / "models/Some-Model/model"
        folder.mkdir(parents=True)
        (folder / "large.bin.part").write_bytes(whole[:1000])  # from an earlier version of this command
        step = -(-(len(whole) - 1000) // store.PIECES)
        (folder / "large.bin.part-1000-2").write_bytes(whole[1000 + 2 * step:1000 + 2 * step + 77])
        with mock.patch.object(store, "LARGE", 5000):
            self.assertEqual(store.main(["get", "pictures"]), 0)
        self.assertEqual(((folder / "large.bin").read_bytes() == whole, [p.name for p in folder.iterdir()]), (True, ["large.bin"]))

    def test_another_licence_than_before_loads_nothing(self):
        Page.licence = "non-commercial"
        with self.assertRaisesRegex(store.Refused, "another licence"):
            store.main(["get", "pictures"])
        self.assertFalse((self.data / "models").exists())

    def test_a_full_disk_and_a_wrong_word(self):
        with mock.patch.object(store.shutil, "disk_usage", return_value=mock.Mock(free=2**30)), self.assertRaisesRegex(store.Refused, "The disk is too full"):
            store.main(["get", "pictures"])
        self.assertEqual((store.main([]), store.main(["get", "nothing"])), (2, 2))


class TheModels(unittest.TestCase):
    def test_every_model_of_the_store_is_in_my_list_with_a_free_licence(self):
        for id, m in store.MODELS.items():
            # The page of the live face names no licence, only "other": there my list has to say exactly that. No other model may come in this way.
            # The page of AptAvatar names none at all: it stays "not confirmed", and it is not loaded, until its makers have answered (test_two_tests.TheLicence).
            listed = {"live-face": 'apache-2.0-in-the-code;-the-page-of-the-weights-says-"other"', "speaking-films": "apache-2.0-for-the-code;-of-the-weights-not-confirmed"}.get(id, m.licence)
            self.assertEqual((store.about(id)["licence"].lower().replace(" ", "-"), m.licence == "other"), (listed, id == "live-face"))
            self.assertRegex(m.version, "^[0-9a-f]{40}$")  # one version, not "the newest"
            self.assertTrue(not m.python or (settings.REPO / f"trainer/requirements-{m.python}.txt").is_file())


# --- the tool ---
PROGRAM = '''
import json, sys
print(json.dumps({"ready": True, "gpu": "a drawn card"}), flush=True)
for n, line in enumerate(sys.stdin):
    m = json.loads(line)
    if m.get("die"): sys.exit(1)
    print(json.dumps({"problem": m["problem"]} if m.get("problem") else {"n": n, "memory_gb": 1.5 + n}), flush=True)
'''


class TheTool(Folder):
    def setUp(self) -> None:
        super().setUp()
        (self.data / "program.py").write_text(PROGRAM, "utf-8")
        some = {name: Tool(("pictures",), str(self.data / "program.py"), 5, (name,)) for name in ("one", "two")}
        some["helper"] = Tool(("pictures",), str(self.data / "program.py"), 3, small=True)
        for change in (mock.patch.object(tools, "TOOLS", some), mock.patch.object(store, "there", return_value=True), mock.patch.object(store, "python", return_value=sys.executable)):
            change.start()
            self.addCleanup(change.stop)
        self.hand = Hand()
        self.addCleanup(self.hand.put_down)

    def test_it_stays_loaded_until_another_one_is_needed(self):
        ask = self.hand.ask
        self.assertFalse(self.hand.loaded)
        self.assertEqual([ask("one", {})["n"], ask("one", {})["n"]], [0, 1])
        first = self.hand.process
        self.assertEqual((self.hand.gpu, self.hand.most_gb), ("a drawn card", 2.5))
        self.assertEqual(ask("two", {})["n"], 0)
        self.assertIsNotNone(first.poll())  # its memory is free again
        self.hand.put_down()
        self.assertFalse(self.hand.loaded)

    def test_a_small_one_stands_beside_it_only_when_there_is_room(self):
        ask = self.hand.ask
        for free, stays in ((4.0, True), (2.0, False)):
            with self.subTest(free), mock.patch.object(tools, "free_gb", return_value=(free, 8.0)):
                ask("one", {})
                self.assertEqual((ask("helper", {})["n"], ask("helper", {})["n"], self.hand.loaded), (0, 1, stays))
                self.assertEqual(ask("one", {})["n"], 1 if stays else 0)
                self.assertEqual(self.hand.small.loaded, stays)  # a large one that is loaded gets the whole card
                self.hand.put_down()
                self.assertFalse(self.hand.small.loaded)

    def test_a_problem_is_one_sentence_and_the_next_question_works(self):
        with self.assertRaisesRegex(Ended, "a bad picture"):
            self.hand.ask("one", {"problem": "a bad picture"})
        self.assertTrue(self.hand.loaded)
        with self.assertRaisesRegex(Ended, "memory is not enough"):
            self.hand.ask("one", {"problem": "The graphics memory is not enough"})
        self.assertFalse(self.hand.loaded)  # it gives its memory back
        with self.assertRaisesRegex(Ended, "ended"):
            self.hand.ask("one", {"die": True})
        self.assertEqual(self.hand.ask("one", {})["n"], 0)

    def test_without_the_model_it_says_how_to_get_it(self):
        with mock.patch.object(store, "there", return_value=False), self.assertRaisesRegex(Ended, "trainer.store get pictures"):
            self.hand.ask("one", {})


class TheCard(unittest.TestCase):
    def test_it_looks_at_the_free_memory_first(self):
        for said, words in ((["6000, 8192"], ""), (["1536, 8192"], "Another program takes the graphics card: only 1.5 of 8 GB are free, 5 are needed."), ([], "There is no NVIDIA graphics card")):
            with mock.patch.object(tools, "_smi", return_value=said):
                self.assertEqual(tools.taken(5)[:len(words) or None], words)


# --- the place ---
class Day(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2027, 1, 5, 14, 30, tzinfo=tz)


class TheDesktop(Folder):
    def setUp(self) -> None:
        super().setUp()
        Desktop.has = None
        (self.data / "work/now").mkdir(parents=True)
        self.hand, self.taken = mock.Mock(loaded=False, most_gb=0, gpu=""), ""
        for change in (mock.patch.object(desktop, "HAND", self.hand), mock.patch.object(desktop, "taken", lambda need: self.taken), mock.patch.object(desktop, "LOOK_AGAIN", 0)):
            change.start()
            self.addCleanup(change.stop)

    def place(self) -> Desktop:
        place = Desktop(Order(run="noor-1/0", place="desktop", jobs=[], machines=1, most=1e9, idle=1e9, expected=60, many=1))
        self.addCleanup(place.close)
        place.start()
        return place

    def test_the_hours_of_the_night(self):
        at = lambda clock: datetime.fromisoformat(f"2027-01-05T{clock}")
        self.assertEqual([is_night("22:00-07:00", at(c)) for c in ("21:59", "22:00", "03:00", "06:59", "07:00", "14:30")], [False, True, True, True, False, False])
        self.assertEqual([is_night("09:00-12:30", at(c)) for c in ("08:59", "09:00", "12:30")], [False, True, False])
        self.assertTrue(is_night("", at("14:30")))
        for night, good in (("22:00-07:00", True), ("", True), ("22-7", False), ("22:00-22:00", False), ("25:00-07:00", False)):
            write(self.data / "trainer.toml", f'[desktop]\nnight = "{night}"\n'.encode())
            with self.subTest(night=night):
                if good:
                    self.assertEqual(settings.settings().night, night)
                else:
                    self.assertRaisesRegex(settings.Wrong, "the hours of the night", settings.settings)

    def test_it_waits_and_says_why(self):
        write(self.data / "trainer.toml", b'[desktop]\nnight = "22:00-07:00"\n')
        place = self.place()
        with mock.patch.object(desktop, "datetime", Day):
            machine, = place.look()
            self.assertEqual((machine.state, machine.waits), ("starting", "This PC works only from 22:00 to 07:00, as trainer.toml says. It goes on then."))
        write(self.data / "trainer.toml", b"")
        self.taken = "Another program takes the graphics card."
        self.assertEqual((place.look()[0].state, machine.waits), ("starting", self.taken))
        self.taken = ""
        self.assertEqual((place.look()[0].state, machine.waits), ("free", ""))
        other = self.place()
        self.assertIn("works for another avatar", other.look()[0].waits)
        place.stop(machine)
        self.hand.put_down.assert_called()  # its memory is free
        self.assertEqual((machine.state, other.look()[0].state), ("ended", "free"))

    def test_the_answer_model_of_a_lesson_makes_room(self):
        asked = []

        def post(address, body, seconds):
            asked.append((address.rsplit("/", 1)[-1], body.get("keep_alive"), body.get("options", {}).get("num_gpu")))
            return {"message": {"content": '{"kind": "personal", "sure": false, "sentences": [], "side_note": ""}'}}
        question = knowledge.Asked(question="What is x?", place=knowledge.Place(lesson="", title="", step=""))
        with mock.patch.object(knowledge, "_post", post), mock.patch.dict(os.environ, {"TRAINER_CARD": ""}):
            place, self.taken = self.place(), "Another program takes the graphics card."
            machine, = place.look()
            end = time.monotonic() + 20
            while not asked and time.monotonic() < end:
                time.sleep(0.02)
            self.assertEqual((machine.state, asked), ("starting", [("generate", 0, None)]))  # it goes, before half an hour is over
            knowledge.Local().ask(question)
            self.taken = ""
            place.look()
            knowledge.Local().ask(question)
            sign = place.room / tools.SIGN
            os.utime(sign, (time.time() - 60,) * 2)  # whoever renewed it is dead
            knowledge.Local().ask(question)
            place.signed = 0
            place.look()
            knowledge.Local().ask(question)
            place.stop(machine)
            knowledge.Local().ask(question)
        self.assertEqual([gpu for _, _, gpu in asked[-5:]], [None, 0, None, 0, None])  # on the processor as long as a job has the card

    def test_one_job_from_its_folder_and_back(self):
        folder, place = self.data / "work/jobs/noor-1.look.ready.1", self.place()
        job = Job(id=folder.name, avatar="noor-1", place="desktop", kind="pose.make", step="look", item="ready", name="Facing the class", attempt=1, inputs={"front": "front.png"},
                  settings={}, memory_gb=8, minutes=2)
        write(folder / "job.json", job.model_dump_json().encode()), write(folder / "in/front.png", b"a picture"), write(folder / "lease", b"")
        machine, = place.look()

        def work(job, given, out):
            self.hand.loaded, run_job.HAND.most_gb, run_job.HAND.gpu = True, 5.3, "a drawn card"
            self.assertEqual((given / "front.png").read_bytes(), b"a picture")
            (out / "pose.png").write_bytes(b"a pose")
            return {"pose": "pose.png"}, []
        with mock.patch.object(run_job, "work", return_value=work), mock.patch.object(run_job, "closer", return_value=[]):
            place.give(machine, folder)
            self.assertEqual((machine.state, machine.job), ("busy", folder.name))
            end = time.monotonic() + 20
            while place.look()[0].state == "busy" and time.monotonic() < end:
                time.sleep(0.02)
        self.assertEqual(machine.state, "finished")
        result = place.fetch(machine, folder)
        self.assertEqual((result.files, result.practice, result.memory_gb, result.gpu, (folder / "out/pose.png").read_bytes()), ({"pose": "pose.png"}, False, 5.3, "a drawn card", b"a pose"))
        self.assertEqual((machine.state, place.look()[0].state), ("free", "free"))

    def test_what_it_can_do(self):
        self.assertEqual([kind for kind in SECONDS if not Desktop.can(kind)], ["look.train", "face.film"])


# --- the plan at a real place ---
class ThePlanAtARealPlace(unittest.TestCase):
    def test_every_picture_of_the_body_begins_with_the_first_one(self):
        a = avatar()
        jobs = {job.item: job for job in plan(a, "checking", "desktop") if job.kind == "picture.make"}
        self.assertEqual((jobs["body_front"].needs, list(jobs["body_front"].inputs)), ([], ["head_front"]))
        self.assertEqual((jobs["body_back"].needs, list(jobs["body_back"].inputs)[0]), (["pictures/body_front"], "body_front"))
        self.assertEqual({job.minutes for job in jobs.values()}, {round(130 / 60, 2)})
        self.assertEqual({job.needs == [] for job in plan(a, "checking", "practice")}, {True})

    def test_one_pose_is_made_from_the_other(self):
        a = avatar()
        finish_all(a, "checking")
        jobs = {job.item: job for job in plan(a, "training", "desktop") if job.kind == "pose.make"}
        self.assertEqual({id: job.needs for id, job in jobs.items()}, {
            "ready": [], "write2": ["poses/ready"], "face": ["poses/ready"], "aside": ["poses/ready"], **dict.fromkeys(("turned", "write1", "write3", "write4"), ["poses/ready", "poses/write2"])})
        self.assertEqual({id: list(job.inputs) for id, job in jobs.items() if id in ("ready", "aside", "write4")}, {
            "ready": ["board_explaining", "front"], "aside": ["body_front", "front", "light"], "write4": ["base", "front", "low_arm", "light"]})
        self.assertTrue(all(job.settings["person"] == "woman" for job in jobs.values()))
        self.assertEqual({(Desktop.can(job.kind), job.minutes > 0) for job in plan(a, "training", "desktop")}, {(True, True), (False, False)})


# --- the geometry ---
def person(left: int = 0, below: int = 960) -> np.ndarray:
    """A plain figure from behind that writes: head, shoulders, back, an arm, a hand and a stylus that points to the left."""
    k, picture = 2, Image.new("RGBA", (1920, 1920))
    pen, at = ImageDraw.Draw(picture), lambda *points: [(k * (x + left), k * y) for x, y in points]
    shirt, skin = (150, 170, 210, 255), (200, 150, 120, 255)
    pen.rectangle(at((255, 360), (345, 500)), fill=skin)
    pen.polygon(at((250, 480), (120, 545), (105, below), (520, below), (520, 540), (350, 480)), fill=shirt)
    pen.line(at((480, 600), (770, 605)), fill=shirt, width=k * 118)
    pen.ellipse(at((711, 546), (829, 664)), fill=shirt)
    pen.line(at((775, 600), (800, 420)), fill=shirt, width=k * 78)
    pen.ellipse(at((765, 345), (841, 421)), fill=skin)
    pen.line(at((705, 330), (860, 385)), fill=(250, 250, 250, 255), width=k * 9)
    pen.ellipse(at((170, 147), (430, 410)), fill=(40, 30, 25, 255))
    return np.array(picture.resize((960, 960), Image.LANCZOS))


class TheGeometry(unittest.TestCase):
    def test_it_finds_the_head_and_the_arm(self):
        o, a = f.outline(person()), f.arm(person())
        self.assertTrue(abs(o.top - 147) < 2 and abs(o.middle - 300) < 2 and abs(o.wide - 260) < 3, o)
        self.assertTrue(math.dist(a.tip, (704, 330)) < 8 and math.dist(a.elbow, (770, 605)) < 30 and abs(a.edge - 520) < 4, a)

    def test_the_arm_bends_to_every_height_and_the_rest_stays(self):
        figure = person()
        a = f.arm(figure)
        for id, height in poses.HEIGHT.items():
            bent, tip = f.bend(figure, a, height, poses.FOLD.get(id, 0.6))
            with self.subTest(pose=id):
                found = f.tip_near(bent[..., 3] > 127, tip)
                self.assertIsNotNone(found)
                self.assertLess(abs(found[1] - height), 8)
                self.assertLess(np.abs(bent[:, :430].astype(int) - figure[:, :430].astype(int))[figure[:, :430, 3] > 250].max(), 3)  # the head and the back
                self.assertGreater(tip[0], a.edge + 40)  # the hand never lies on the shoulder
                _, around = f.pieces(bent)
                self.assertLess(around, 0.001)  # nothing is torn off, and there is no hole in the armpit
                self.assertGreater((bent[600:660, 440:520, 3] > 127).mean(), 0.98)

    def test_a_sleeve_that_hangs_down_does_not_lie_on_the_back(self):
        figure = person()
        cloth = Image.fromarray(figure)
        ImageDraw.Draw(cloth).polygon([(500, 600), (500, 735), (520, 735), (690, 664), (690, 600)], fill=(200, 60, 60, 255))  # a raised arm pulls the sleeve wide at the armpit
        figure = np.array(cloth)
        for id in ("write4", "turned"):
            bent, _ = f.bend(figure, a := f.arm(figure), poses.HEIGHT[id], poses.FOLD.get(id, 0.6))
            red = (bent[..., 0].astype(int) - bent[..., 2] > 40) & (bent[..., 3] > 127)
            with self.subTest(pose=id):
                self.assertLess(red[480:, :int(a.shoulder[0]) - 30].sum(), 200)  # it stood out over the back like a flap: about 1000

    def test_the_shoulder_of_a_low_arm_falls_evenly_from_the_collar(self):
        figure = person()
        a = f.arm(figure)
        for id in ("turned", "write3", "write4"):
            bent, tip = f.bend(figure, a, poses.HEIGHT[id], poses.FOLD.get(id, 0.6))
            low = f.low_shoulder(bent, a, poses.HEIGHT[id], poses.FOLD.get(id, 0.6))
            with self.subTest(pose=id):
                self.assertLess((low[..., 3] > 127).sum(), (bent[..., 3] > 127).sum())
                np.testing.assert_array_equal(low[:, :400], bent[:, :400])  # the head and the back stay
                hand = np.s_[int(tip[1]) - 10:int(tip[1]) + 90, int(tip[0]) - 5:int(tip[0]) + 90]
                np.testing.assert_array_equal(low[hand][..., 3], bent[hand][..., 3])
                seen = bent[hand][..., 3] > 0
                np.testing.assert_allclose(low[hand][seen].astype(int), bent[hand][seen], atol=10)  # the soft end of the wiping
                self.assertLess(f.pieces(low)[1], 0.001)  # nothing is torn off

    def test_the_shoulder_sinks_with_the_arm_and_the_head_and_the_hand_stay(self):
        figure = person()
        a, before = f.arm(figure), None
        self.assertIsNone(f.shoulder_line(figure, a, poses.HEIGHT["write1"]))  # a raised arm
        for id in ("write3", "write4", "turned"):
            height, fold = poses.HEIGHT[id], poses.FOLD.get(id, 0.6)
            bent, tip = f.bend(figure, a, height, fold)
            line = x, y, slope = f.shoulder_line(figure, a, height, fold)
            low = f.lowered(bent, line)
            with self.subTest(pose=id):
                self.assertLessEqual(slope, 0.41)
                for column in range(x + 5, x + 60, 10):
                    rows = [int((p[:, column, 3] > 127).argmax()) for p in (bent, low)]
                    self.assertGreaterEqual(rows[1], rows[0])
                    self.assertGreaterEqual(rows[1], y + slope * (column - x) - 4)
                np.testing.assert_array_equal(low[:, :x - 100], bent[:, :x - 100])  # the head and the back
                np.testing.assert_array_equal(low[:, x + 241:], bent[:, x + 241:])  # the hand and the stylus
                again = f.lowered(low, line)
                self.assertLess(np.abs(again[..., 3].astype(int) - low[..., 3]).mean(), 0.1)  # it is there already
            if before is not None:
                self.assertGreaterEqual(slope, before)  # the lower the arm, the steeper
            before = slope if id == "write3" else before

    def test_an_arm_that_is_too_short_or_not_there(self):
        for height in (-300, 1200):
            with self.assertRaisesRegex(f.Unclear, "does not reach"):
                f.bend(person(), f.arm(person()), height)
        cut = person()
        cut[:, 525:] = 0
        with self.assertRaisesRegex(f.Unclear, "arm"):
            f.arm(cut)
        with self.assertRaises(f.Unclear):
            f.outline(np.zeros((960, 960, 4), np.uint8))

    def test_from_a_green_wall_and_from_one_with_a_shadow(self):
        figure = person()
        flat = f.on_green(figure)
        got, around = f.pieces(f.cut(flat))
        inside = figure[..., 3] == 255
        self.assertLess(np.abs(got[inside].astype(int) - figure[inside].astype(int)).mean(), 2)
        self.assertEqual((int(got[5, 5, 3]), around), (0, 0))
        shade = np.asarray(flat, np.float32) * np.linspace(0.6, 1, 960)[None, :, None]
        walls = np.where(inside[..., None], np.asarray(flat), shade).astype(np.uint8)
        self.assertGreater((np.array(f.pieces(f.cut(Image.fromarray(walls), flat=False))[0])[..., 3] > 127)[inside].mean(), 0.99)
        self.assertEqual(int(f.cut(Image.fromarray(walls), flat=False)[5, 5, 3]), 0)
        dirty = flat.copy()
        ImageDraw.Draw(dirty).rectangle((880, 30, 950, 90), fill=(255, 255, 255))
        self.assertGreater(f.pieces(f.cut(dirty))[1], 0.01)  # something lies around

    def test_dark_hair_keeps_no_holes_but_every_real_gap(self):
        picture = np.array(f.on_green(person()))
        picture[200:206, 300:316] = (0, 177, 64)  # the wall shines through the hair
        picture[640:646, 300:316] = (0, 177, 64)  # a gap in front of the light shirt
        picture[230:330, 200:240] = (6, 22, 7)  # hair in the green light
        got = {flat: f.pieces(f.cut(Image.fromarray(picture), flat=flat))[0] for flat in (True, False)}
        for flat, figure in got.items():
            with self.subTest(flat=flat):
                self.assertTrue((figure[190:330, 240:360, 3] > 250).all() and (figure[230:330, 200:240, 3] > 250).all())
                self.assertLess(figure[196:210, 296:320, :3].max(), 60)
                self.assertFalse(figure[641:645, 302:314, 3].any())

    def test_into_the_frame(self):
        figure = person()
        o = f.outline(f.move(figure, 0.8, 40, 60))
        self.assertTrue(abs(o.wide - 208) < 3 and abs(o.middle - 280) < 2 and abs(o.top - (0.8 * 147 + 60)) < 2, o)
        short = person(below=940)
        self.assertFalse((short[-1, :, 3] > 127).any())
        self.assertTrue((f.down(short, 0.05)[-1, :, 3] > 127).any())
        self.assertFalse((f.down(person(below=800), 0.05)[-1, :, 3] > 127).any())  # so much is not filled in
        close = np.zeros((960, 960, 4), np.uint8)
        close[600:, 20:930] = (150, 170, 210, 255)
        self.assertEqual(f.wider(figure).shape, (1024, 1024, 4))
        self.assertTrue((f.wider(figure)[:960, 32:992] == figure).all() and (f.wider(figure)[1023, 32:992, 3] == figure[959, :, 3]).all())  # and it goes on below
        wide = f.aside(close)[-1, :, 3] > 127
        self.assertTrue(wide.all())
        self.assertGreater(f.cut_off(person(left=-120)), 0.005)
        self.assertEqual(f.cut_off(figure), 0)

    def test_the_light_line_at_the_edge_goes_and_the_stylus_stays(self):
        figure = person()
        solid = figure[..., 3] > 127
        line = solid & ~(f.cv2.erode(solid.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0)
        lit = figure.copy()
        lit[line, :3] = (222, 238, 232)
        got = f.clean(lit)
        body = np.zeros_like(line)
        body[600:900, :300] = True
        self.assertGreater(lit[line & body][:, :3].mean(), 225)
        self.assertLess(np.abs(got[line & body][:, :3].astype(int) - (150, 170, 210)).mean(), 25)  # the shirt goes on to its edge
        for y, x in ((slice(330, 345), slice(706, 750)), (slice(370, 390), slice(842, 860))):  # on both sides of the hand
            stylus = f.clean(figure)[y, x]
            self.assertGreater(stylus[stylus[..., 3] > 250][:, :3].min(), 220)
        self.assertTrue((got[solid & (f.cv2.erode(solid.astype(np.uint8), np.ones((21, 21), np.uint8)) > 0)] == figure[
            solid & (f.cv2.erode(solid.astype(np.uint8), np.ones((21, 21), np.uint8)) > 0)]).all())  # inside nothing changes

    def test_the_edge_is_as_soft_as_in_the_picture(self):
        figure = person()
        blurred = Image.fromarray(np.array(f.on_green(figure))).filter(ImageFilter.GaussianBlur(1.5))
        hard = figure.copy()
        hard[..., 3] = np.where(figure[..., 3] > 127, 255, 0)  # stairs
        hard[60:62, 300:302] = (0, 0, 0, 255)  # a single dot
        hard[180:184, 300:304, 3] = 0  # a hole in the hair
        got = f.soft(hard, blurred)
        edge = got[300, 160:182, 3].astype(int)  # from the wall into the dark hair
        self.assertGreaterEqual(((edge > 20) & (edge < 235)).sum(), 2)
        self.assertTrue((np.diff(edge) >= -8).all(), edge)
        self.assertFalse(got[60:62, 300:302, 3].any())
        self.assertTrue((got[180:184, 300:304, 3] == 255).all())
        self.assertTrue((got[338, 715:745, 3] == hard[338, 715:745, 3]).all())  # the stylus
        rim, first = np.array(blurred), [int(np.argmax(hard[y, :, 3] > 0)) for y in range(300, 340)]
        for y, x in zip(range(300, 340, 2), first[::2]):
            rim[y, x + 2:x + 4] = rim[y, x - 12]  # the rim of an ear can look like the wall here and there
        dots = f.soft(hard, Image.fromarray(rim))[300:340, :, 3]
        self.assertGreater(min(int(row[x + 3]) for row, x in zip(dots, first)), 150)
        self.assertFalse(got[got[..., 3] > 0][:, :3].max(axis=1).min() == 0)  # no black that was not there

    def test_the_white_dots_in_the_hair_go(self):
        figure = person()
        spotted = figure.copy()
        spotted[240:242, 300:302, :3] = spotted[200, 330, :3] = 250
        self.assertGreater(np.abs(spotted[..., :3].astype(int) - figure[..., :3]).max(), 150)
        self.assertLess(np.abs(f.calm(spotted)[..., :3].astype(int) - figure[..., :3])[180:260, 280:350].max(), 20)
        self.assertTrue((f.calm(figure) == figure).all())  # and nothing else: the stylus and its tip stay white

    def test_the_colours_come_from_the_picture_before(self):
        figure = person()
        before, away = f.on_green(figure), lambda picture, y, x: np.abs(picture[y, x, :3].astype(int) - figure[y, x, :3].astype(int)).max()
        shine = figure.copy()
        share = np.linspace(1, 0, 960)[None, :, None] * (-0.06, 0.1, -0.04) + 1  # the wall shines on the left half more than on the right one
        shine[..., :3] = np.clip(figure[..., :3] * share, 0, 255).astype(np.uint8)
        shine[700:760, 300:360, :3] = (200, 150, 120)  # a hand that was not there before
        got = f.coloured_like(shine, before)
        self.assertGreater(away(shine, 700, 150), 10)
        for y, x in ((700, 150), (700, 480), (600, 600), (250, 300)):
            self.assertLess(away(got, y, x), 5, (y, x))
        self.assertLess(np.abs(got[730, 330, :3].astype(int) - (200, 150, 120)).max(), 25)  # it stays skin
        self.assertTrue((got[..., 3] == shine[..., 3]).all())
        self.assertTrue((f.coloured_like(shine, Image.new("RGB", (960, 960), (255, 0, 255))) == shine).all())  # nothing is the same: nothing changes

    def test_a_wall_of_nearly_the_same_colour_does_not_count(self):
        figure = person()
        y, x = np.mgrid[:960, :960]
        figure[..., :3] = np.clip(figure[..., :3] + 14 * (np.sin(x / 7) * np.sin(y / 9))[..., None], 0, 255).astype(np.uint8)  # a shirt with folds
        before = np.array(f.on_green(figure))
        before[600:940, :240] = np.array((150, 170, 210)) + (32, 12, -18)  # here the wall was, before the sleeve moved in front of it
        shine = figure.copy()
        shine[640:680, 250:256, :3] = (37, 95, 96)  # and the green wall shines through a narrow gap
        got = f.coloured_like(shine, Image.fromarray(before))
        self.assertLess(np.abs(got[700:860, 130:220, :3].mean(axis=(0, 1)) - figure[700:860, 130:220, :3].mean(axis=(0, 1))).max(), 8)  # by the colour of the wall it would be 30
        gap = got[660, 253, :3].astype(int)
        self.assertLess(gap[1] - (gap[0] + gap[2]) / 2, 12)
        high = slice(100, 900), slice(0, 700)  # a photo that is not square
        self.assertLess(np.abs(f.coloured_like(shine[high], Image.fromarray(before[high]))[700, 180, :3].astype(int) - got[800, 180, :3]).max(), 6)

    def test_the_tip_of_a_stylus_that_is_held_low(self):
        picture = Image.new("L", (960, 960))
        ImageDraw.Draw(picture).line((680, 590, 790, 700), fill=255, width=9)
        ImageDraw.Draw(picture).ellipse((664, 612, 784, 732), fill=255)  # the hand lies further to the left than the tip
        x, y = f.tip_near(np.array(picture) > 0, (690, 585))
        self.assertLess(np.hypot(x - 680, y - 590), 6)

    def test_it_counts_the_styluses_in_the_hands(self):
        hand = np.float32([(480 + 6 * i, 700 + 3 * i) for i in range(21)])
        for lines, count in (((), 0), (((500, 700), (560, 590)), 1), (((500, 700), (560, 590), (540, 700), (470, 600)), 2), (((100, 200), (170, 300)), 0)):  # the last one: a light fold far from the hand
            picture = Image.new("RGB", (960, 960), (130, 150, 200))
            for a, b in zip(lines[::2], lines[1::2]):
                ImageDraw.Draw(picture).line((*a, *b), fill=(248, 248, 246), width=8)
            with self.subTest(lines=lines):
                self.assertEqual(f.styluses(picture, [hand], 205), count)
        self.assertEqual(f.styluses(picture, [], 205), 0)
        picture = Image.new("RGB", (960, 960), (130, 150, 200))
        ImageDraw.Draw(picture).line((500, 700, 580, 740), fill=(248, 248, 246), width=8)
        self.assertEqual([f.styluses(picture, [f.about(tip, 0.3 * 205)], 205) for tip in ((500, 700), (700, 300))], [1, 0])  # from behind only the tip is known

    def test_the_same_light(self):
        figure = person()
        darker = figure.copy()
        darker[..., :3] = (figure[..., :3] * 0.95).astype(np.uint8)
        like = f.tone(figure, skin=False)
        self.assertLess(np.abs(f.tone(f.lit_like(darker, clothes=like), skin=False) - like).max(), 3)
        darker[..., :3] = (figure[..., :3] * 0.5).astype(np.uint8)  # so much is another shirt, not another light
        self.assertGreater(np.abs(f.tone(f.lit_like(darker, clothes=like), skin=False) - like).max(), 30)

    def test_skin_and_clothes_get_their_light_each_for_itself(self):
        figure = person()
        figure[250:420, 300:420, :3] = (200, 140, 118)
        other = figure.copy()
        other[250:420, 300:420, :3] = (184, 126, 104)
        other[500:, :, :3] = np.clip(other[500:, :, :3] * np.array([1.12, 1.05, 1.0]), 0, 255)
        with mock.patch.object(f, "face", return_value=f.Head(360, 335, 200)):
            skin, clothes = f.tone(figure, skin=True), f.tone(figure, skin=False)
            got = f.lit_like(other, skin, clothes)
            self.assertGreater(min(np.abs(f.tone(other, skin=k) - t).max() for k, t in ((True, skin), (False, clothes))), 13)
            self.assertLess(max(np.abs(f.tone(got, skin=k) - t).max() for k, t in ((True, skin), (False, clothes))), 5)

    def test_the_hand_of_somebody_seen_from_behind_does_not_turn_green(self):
        figure, skin = person(), np.float32([187, 124, 96])
        figure[300:380, 700:780] = (181, 137, 98, 255)  # yellowish light on the hand, and the shirt has to become much bluer
        clothes = f.tone(figure, skin=False) * np.float32([0.8, 0.88, 0.92])
        middle = lambda got: got[340, 740, :3].astype(np.float32)
        self.assertGreater(np.abs(middle(alone := f.lit_like(figure, clothes=clothes)) - f.as_light_as(skin, middle(alone))).max(), 15)  # green
        hand = middle(f.lit_like(figure, skin, clothes, hand=(700, 340)))
        self.assertLess(np.abs(hand - f.as_light_as(skin, hand)).max(), 4)
        self.assertLess(abs(hand.mean() - middle(alone).mean()), 12)  # and not lighter than the light there
        with self.assertRaisesRegex(f.Unclear, "the hand that writes cannot be seen"):
            f.lit_like(figure, skin, clothes, hand=(200, 800))

    def test_the_whole_face_gets_the_same_light(self):
        figure = person()
        figure[230:450, 280:440, :3] = (170, 115, 92)
        figure[250:300, 300:330, :3] = (190, 170, 160)  # where the skin shines
        with mock.patch.object(f, "face", return_value=f.Head(360, 335, 200)):
            got = f.lit_like(figure, np.float32([190, 130, 105])).astype(np.float32)
        skin, shine = (np.median((got[part] / figure[part])[..., :3], axis=(0, 1)) for part in ((slice(320, 340), slice(340, 380)), (slice(265, 285), slice(308, 322))))
        self.assertLess(np.abs(skin - shine).max(), 0.03)

    def test_a_beard_that_is_gone(self):
        points = np.zeros((468, 2), np.float32)
        for some, x, y, wide, high in ((f.JAW, 480, 480, 170, 230), (f.LIPS, 480, 610, 60, 24)):  # from one ear below the chin to the other, and the lips
            turn = np.linspace(0, np.pi if some is f.JAW else 2 * np.pi, len(some), endpoint=some is f.JAW)
            points[list(some)] = np.stack([x + wide * np.cos(turn), y + high * np.sin(turn)], axis=1)
        points[[10, 152, 13, 14, 2]] = (480, 250), (480, 710), (480, 610), (480, 610), (480, 560)
        smooth = np.full((960, 960, 4), (200, 150, 120, 255), np.uint8)
        full = smooth.copy()
        full[560:720] = (70, 55, 45, 255)
        with mock.patch.object(f, "_mesh", return_value=points):
            self.assertAlmostEqual(f.beard(smooth), 1, delta=0.02)
            self.assertLess(f.beard(full), 0.45)
        with mock.patch.object(f, "_mesh", return_value=None):
            self.assertIsNone(f.beard(full))


class AModel:
    """Stands for the picture model: it gives the first picture back, or what `change` makes of it."""

    def __init__(self, change=lambda picture, n: picture) -> None:
        self.asked, self.change, self.loaded, self.most_gb = [], change, True, 0

    def ask(self, name: str, m: dict) -> dict:
        self.asked.append(m)
        with Image.open(m["pictures"][0]) as p:
            self.change(p.convert("RGB"), len(self.asked)).resize((m["width"], m["height"])).save(m["to"])
        return {}


class ThePoses(Folder):
    """The five poses at the board need only the edge of the person, so they can be tested everywhere. The drawn pose that gives them its light has no face: its skin is told."""

    def make(self, id: str, model: AModel, **given: np.ndarray):
        folder = self.folder()
        for name, picture in given.items():
            Image.fromarray(picture).save(folder / f"{name}.png")
        (folder / "out").mkdir()
        pose = next(p for p in load("poses")["poses"] if p["id"] == id)
        job = Job(id=f"noor-1.look.{id}.1", avatar="noor-1", place="desktop", kind="pose.make", step="look", item=id, name=pose["name"], attempt=1, inputs={name: f"{name}.png" for name in given},
                  settings={"text": pose["text"].format(person="woman"), "background": load("poses")["background"], "person": "woman"}, memory_gb=8, minutes=2)
        tone = f.tone
        with mock.patch.object(poses, "HAND", model), mock.patch.object(f, "tone", lambda figure, skin: np.float32([200, 150, 120]) if skin else tone(figure, skin)):
            files, checks = poses.make(job, folder, folder / "out")
        self.assertEqual(files, {"pose": "pose.png"})
        with Image.open(folder / "out/pose.png") as p:
            return np.array(p), {c.name: c for c in checks}

    def test_from_one_pose_to_the_others(self):
        base = person()
        for id in ("write1", "write3", "write4", "turned"):
            model = AModel()
            made, checks = self.make(id, model, base=base, light=base)
            with self.subTest(pose=id):
                self.assertEqual({name for name, c in checks.items() if c.ok is False}, set(), {n: c.say for n, c in checks.items() if c.say})
                self.assertLess(checks["tip of the stylus"].value, 8)
                self.assertLess(checks["light"].value, 6)
                self.assertEqual((len(model.asked), len({m["seed"] for m in model.asked}), len({m["text"] for m in model.asked})), (4, 4, 1))
                self.assertNotRegex(model.asked[0]["text"], "[{}]")
                self.assertTrue(made[..., 3].any() and made.shape == (960, 960, 4))

    def test_the_best_of_four_stays_and_says_what_is_wrong(self):
        def change(picture, n):
            if n == 3:
                return picture  # only the third one is good
            moved = Image.new("RGB", picture.size, (0, 177, 64))
            ImageDraw.Draw(moved).rectangle((820, 40, 900, 120), fill=(240, 240, 240))
            moved.paste(picture.crop((0, 0, 700, 960)), (0, 0))
            return moved
        _, checks = self.make("write3", AModel(change), base=person(), light=person())
        self.assertNotIn(False, [c.ok for c in checks.values()])
        _, checks = self.make("write3", AModel(lambda picture, n: change(picture, 1)), base=person(), light=person())
        self.assertIs(checks["tip of the stylus"].ok if "tip of the stylus" in checks else checks["clear"].ok, False)

    def test_it_works_with_a_photo_alone(self):
        photo = Image.new("RGB", (1200, 1000), (200, 198, 194))
        ImageDraw.Draw(photo).rectangle((620, 60, 1190, 620), fill=(20, 22, 30))  # the board
        him = Image.fromarray(person()).resize((900, 900))
        photo.paste(him, (60, 100), him)

        def change(picture, n):
            if n > 1:
                return picture
            wall = Image.new("RGB", (1200, 1000), (0, 177, 64))
            wall.paste(him, (60, 100), him)
            return wall
        model = AModel(change)
        made, checks = self.make("write2", model, board_writing=np.array(photo))
        self.assertEqual({name for name, c in checks.items() if c.ok is False}, set(), {n: c.say for n, c in checks.items() if c.say})
        self.assertEqual((len(model.asked), model.asked[0]["width"] % 16, model.asked[1]["width"]), (5, 0, 1024))  # once the wall of the photo, then four tries
        self.assertRegex(model.asked[0]["text"], "Change only the wall.*green")
        head = f.outline(made)
        self.assertTrue(abs(head.top - poses.BOARD.top) < 4 and abs(head.middle - poses.BOARD.middle) < 4, head)

    def test_a_doubt_counts_against_a_try_but_less_than_a_mistake(self):
        same = lambda score: Check(name="same face", ok=True, value=score)
        one, two, bad = (Check(name="one stylus", ok=ok, value=n) for ok, n in ((True, 1), (None, 2), (False, 3)))
        score = lambda *checks: poses.Try(self.data / "x.png", list(checks)).score
        self.assertGreater(score(same(0.6), one), score(same(0.8), two))
        self.assertGreater(score(same(0.6), two), score(same(0.9), bad))

    def test_nobody_in_any_picture_is_a_normal_result(self):
        folder = self.folder()
        Image.fromarray(np.zeros((960, 960, 4), np.uint8)).save(folder / "base.png")
        (folder / "out").mkdir()
        job = Job(id="noor-1.look.write1.1", avatar="noor-1", place="desktop", kind="pose.make", step="look", item="write1", name="Writing", attempt=1, inputs={"base": "base.png"},
                  settings={"text": "", "background": "", "person": "woman"}, memory_gb=8, minutes=2)
        with mock.patch.object(poses, "HAND", AModel()):
            _, checks = poses.make(job, folder, folder / "out")
        self.assertEqual([(c.name, c.ok) for c in checks], [("clear", False)])
        self.assertRegex(checks[0].say, r"^The picture is not clear: ")


class ThePictures(Folder):
    def test_four_tries_with_seeds_that_never_come_back(self):
        job = lambda attempt: Job(id=f"noor-1.check.hand_with_stylus.{attempt}", avatar="noor-1", place="desktop", kind="picture.make", step="check", item="hand_with_stylus", name="A hand",
                                  attempt=attempt, inputs={"head_front": "front.jpg"}, settings={"text": "A hand."}, memory_gb=8, minutes=2)
        self.assertEqual(len({s for n in (1, 2, 3) for s in pictures.seeds(job(n))}), 12)
        write(self.data / "front.jpg", drawn())
        (self.data / "out").mkdir()
        model = AModel()
        with mock.patch.object(pictures, "HAND", model):
            files, checks = pictures.make(job(1), self.data, self.data / "out")
        self.assertEqual((files, len(model.asked), model.asked[0]["width"]), ({"picture": "picture.png"}, 4, 1024))
        self.assertTrue((self.data / "out/picture.png").is_file() and checks)
        self.assertEqual(len(list((self.data / "out").glob("try-*.png"))), 3)  # the others stay beside it


# --- my word on one picture ---
class MyWordOnOnePicture(Quick):
    def test_with_a_reason_of_its_own_for_each(self):
        ask = self.ask
        id = ask.new()
        ask.send(id, "head_front")
        ask("check", id, json={}), ask.until(id)
        look = lambda item, word, wrong="": Avatar(**ask("look", id, json={"item": item, "word": word, "wrong": wrong}))
        of = lambda a, item: next(p for p in a.pictures if p.id == item)
        self.assertEqual(of(look("pictures/head_back", "good"), "head_back").word, "good")
        look("pictures/head_neutral", "again", "This looks like another person")
        a = look("pictures/body_back", "again")
        self.assertEqual([(p.id, p.state, p.word, p.wrong) for p in a.pictures if p.state != "done"],
                         [("head_neutral", "waiting", "again", "This looks like another person"), ("body_back", "waiting", "again", "you asked for it")])
        self.assertEqual((a.parts[0].word, sorted(a.parts[0].items), a.parts[0].again), ("again", ["body_back", "head_neutral"], 0))
        a = look("pictures/body_back", "")
        self.assertEqual((of(a, "body_back").state, of(a, "body_back").wrong, a.parts[0].items), ("done", "", ["head_neutral"]))
        for item, status, words in (("pictures/head_front", 409, "This is your own photo"), ("pictures/nothing", 404, "There is nothing with the name"), ("poses/ready", 409, "is judged at the second yes")):
            with self.subTest(item=item), self.refused(status, words):
                look(item, "again")
        ask("check", id, json={})
        a = ask.until(id)
        self.assertEqual({p.id: (p.tries, p.again, p.word, p.wrong) for p in a.pictures if p.tries == 2}, {"head_neutral": (2, "This looks like another person", "", "")})
        self.assertEqual((a.parts[0].word, a.parts[0].new, a.parts[0].again, of(a, "head_back").word), ("", True, 1, "good"))

    def test_also_after_a_stop_and_only_new_marks_are_counted(self):
        ask = self.ask
        id = ask.checked()
        self.almost(id, "smile")
        with ask.store.edit(id) as (a, _):
            a.state, a.before = "stopped", "training"
        look = lambda item, word, wrong="": Avatar(**ask("look", id, json={"item": item, "word": word, "wrong": wrong}))
        a = look("poses/write4", "again", "A hand is not right")
        self.assertEqual((a.state, a.before, a.parts[2].word), ("stopped", "training", "again"))
        with self.refused(409, "is not there yet"):
            look("expressions/smile", "again")
        with self.refused(409, "is judged at the first yes"):
            look("pictures/head_back", "again")
        ask("go_on", id, json={})
        a = ask.until(id)
        self.assertEqual((a.state, [(p.id, p.tries, p.again) for p in a.poses if p.tries > 1], a.parts[2].again, a.parts[2].word), ("second_yes", [("write4", 2, "A hand is not right")], 1, ""))


class AtTheDesktop(Quick):
    """Through the calls, on any device: the night has not come yet, so the card is not needed."""

    def test_what_it_cannot_do_yet_is_said_once_and_waits(self):
        now = datetime.now()
        write(self.data / "trainer.toml", f'[desktop]\nnight = "{now + timedelta(hours=2):%H:%M}-{now + timedelta(hours=3):%H:%M}"\n'.encode())
        ask = self.ask
        id = ask.checked()
        with ask.store.edit(id) as (a, _):  # as if its pictures and voices were real ones
            for made in (*a.pictures, *a.voices):
                made.practice = False
        with self.refused(409, "The models are not on this PC yet"):
            ask("train", id, json={"place": "desktop", "gpus": 1})
        with mock.patch.object(Desktop, "why_not", return_value=""):
            place = next(p for p in ask("places", params={"avatar": id}) if p["id"] == "desktop")
            self.assertEqual((place["ready"], place["training"][0]["inr"], place["needs_limit"]), (True, 0, False))
            jobs = plan(ask.avatar(id), "training", "desktop")
            self.assertAlmostEqual(place["training"][0]["seconds"], sum(until_good(job.kind, "desktop") for job in jobs if Desktop.can(job.kind)), delta=60)  # not the hours of all the rest
            ask("train", id, json={"place": "desktop", "gpus": 1})
            told = lambda: [e.say for e in ask.store.events(id, 0) if e.kind == "info"]
            ask.until(id, lambda a: any("works only from" in say for say in told()))
        a = ask.avatar(id)
        never = {job.item for job in jobs if not Desktop.can(job.kind)}
        self.assertEqual({r.id for r in (*a.poses, *a.movements, *a.expressions, *a.others) if (r.state, r.problem) == ("failed", NOT_YET)}, never)
        self.assertEqual(({p.state for p in a.poses}, {m.state for m in a.movements}, "look" in never), ({"waiting"}, {"waiting"}, False))  # the look add-on is not asked for at a real place (names.OPTIONAL)
        self.assertEqual([say for say in told() if "cannot be made there yet" in say], [f"{len(never)} part{'s' * (len(never) > 1)} cannot be made there yet. The others are made now."])
        self.assertEqual({s.state for s in a.steps if s.id in ("movements", "voice", "face", "teach")}, {"waiting"})  # that is no problem
        self.assertEqual(ask("stop", id)["state"], "stopped")
        with ask.store.edit(id) as (a, _):  # as if everything were made that it can make
            for r in (*a.poses, *a.movements, *a.expressions, *a.others):
                if r.id not in never:
                    r.state, r.practice, r.file = "done", False, "photos/none.png"
        with mock.patch.object(Desktop, "why_not", return_value=""), self.refused(409, "cannot make what is still open"):
            ask("go_on", id, json={"place": "desktop"})


if __name__ == "__main__":
    unittest.main()
