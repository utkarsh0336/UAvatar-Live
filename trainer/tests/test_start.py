"""What happens before anything else: settings, lists, and the setup of a new device."""
import copy
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from .. import lists, prepare
from ..settings import REPO, Limits, Settings, Wrong, settings
from .helper import private_folder


class Folder(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(prefix="trainer-test-", ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.data = Path(place.name) / "data"
        self.data.mkdir()
        change = mock.patch.dict(os.environ, UAVATAR_TRAINER_DATA=str(self.data))
        change.start()
        self.addCleanup(change.stop)


class TheSettings(Folder):
    def said(self, text: str) -> Settings:
        (self.data / "trainer.toml").write_text(text, "utf-8-sig")  # as the editor of Windows may write it
        return settings()

    def test_safe_values_without_a_file(self):
        self.assertEqual(settings(), Settings())
        self.assertEqual((Settings().port, Limits().rupees, Limits().idle_minutes), (8788, 0, 5))  # nothing can be rented until I allow it

    def test_my_values(self):
        mine = self.said("port = 9000\n[limits]\nrupees = 1500\nphoto_mb = 12.5")
        self.assertEqual((mine.port, mine.page, mine.limits), (9000, 5173, Limits(rupees=1500, photo_mb=12.5)))
        with mock.patch.dict(os.environ, TRAINER_PORT="9100"):
            self.assertEqual(settings().port, 9100)

    def test_never_a_key_and_never_a_limit_that_is_none(self):
        for text, words in (('runpod_api_key = "x"', "looks like a key"), ('[limits]\ntoken = "x"', "looks like a key"), ("prot = 1", "does not know “prot”"),
                            ('port = "8788"', "whole number"), ("port = 70000", "to 65535"), ("[limits]\nrupees = -1", "from 0 on"), ("[limits]\nrupees = inf", "from 0 on"),
                            ("[limits]\nrupees = nan", "from 0 on"), ("[limits]\ngpus = 9", "to 8"), ("[limits]\ngpus = true", "whole number"), ("limits = 5", r"\[limits\]"), ("port 1", "cannot be read")):
            with self.subTest(text), self.assertRaisesRegex(Wrong, words) as e:
                self.said(text)
            self.assertIn("trainer.toml", str(e.exception))


class TheLists(Folder):
    def test_the_lists_are_right(self):
        lists.check(practice=private_folder(self.data) / "practice")

    def test_every_mistake_has_its_sentence(self):
        practice = private_folder(self.data) / "practice"
        right = {name: lists.load(name) for name in lists.NAMES}
        move = lambda l, id: next(m for m in l["movements"]["movements"] if m["id"] == id)

        def one_way(l):  # both ways back from beside the board end there
            for m in l["movements"]["movements"]:
                if m["from"] == "aside" and m["to"] != "aside":
                    m["to"] = "aside"

        for words, spoil in {
            "needs 80 entries with different names, but has 79": lambda l: l["movements"]["movements"].pop(),
            "but has 79.": lambda l: move(l, "wait_2").update(id="wait_1"),
            "needs 6 movements, but has 5": lambda l: move(l, "wait_1").update(group="listen"),
            "the group “dance”, which does not exist": lambda l: move(l, "wait_1").update(group="dance"),
            "the pose “sitting”": lambda l: move(l, "wait_1").update(to="sitting"),
            "has 80 pictures, but its group has 81": lambda l: move(l, "wait_1").update(frames=80),
            "no movements lead from the pose “aside” to “ready”": one_way,
            "expressions.json needs 16": lambda l: l["expressions"]["expressions"].pop(),
            "do not name the same pictures": lambda l: l["picture_texts"]["pictures"][0].update(id="head_top"),
            "names “talk_open”, which does not exist": lambda l: (move(l, "talk_open").update(id="talk_wide"), l["movements"]["first_test"].remove("talk_open")),
            "for “board.show” in s02 there is no rule": lambda l: (l["sample_lesson"]["steps"][1].update(event="board.show"),
                                                                   l["choice_rules"].update(rules=[r for r in l["choice_rules"]["rules"] if r["event"] != "board.show"])),
            "a mistake at steps, 3, line: ": lambda l: l["sample_lesson"]["steps"][3].update(line=6),
            "the expression “grin”": lambda l: l["sample_lesson"]["steps"][0].update(expression="grin"),
            "The sound lesson-audio/s99.mp3 of the sample lesson is missing": lambda l: l["sample_lesson"]["steps"][0].update(audio="lesson-audio/s99.mp3"),
            "the limit of “photo, size” has a mistake at min: ": lambda l: l["checks"]["checks"][0]["limit"].update(min="big"),
            "do not name the same places: amd": lambda l: l["costs"].update(places=[p for p in l["costs"]["places"] if p["id"] != "amd"]),
            "something has no 'group'": lambda l: move(l, "wait_1").pop("group"),
        }.items():
            with self.subTest(words):
                spoil(wrong := copy.deepcopy(right))
                with self.assertRaises(lists.WrongList) as e:
                    lists.check(wrong, practice)
                self.assertIn(words, str(e.exception))
                self.assertNotIn("\n", str(e.exception))

    def test_the_service_does_not_start_without_the_sounds_or_with_a_key(self):
        def start() -> str:
            done = subprocess.run([sys.executable, "-m", "trainer.service"], cwd=REPO, env=os.environ | {"TRAINER_PORT": "0", "PYTHONIOENCODING": "utf-8"}, capture_output=True, encoding="utf-8", timeout=60)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertEqual(done.stderr.count("\n"), 1, done.stderr)  # one sentence, not a page of Python
            return done.stderr

        self.assertIn("The service does not start. The sound lesson-audio/s01.mp3 of the sample lesson is missing", start())
        (self.data / "trainer.toml").write_text('modal_token = "x"', "utf-8")
        self.assertIn("looks like a key", start())


class ANewDevice(Folder):
    def zip(self, name: str, files: dict[str, str]) -> Path:
        with zipfile.ZipFile(self.data.parent / name, "w") as z:
            for file, text in files.items():
                z.writestr(file, text)
        return self.data.parent

    def test_the_private_part_of_the_newest_kit(self):
        self.assertIn("IS MISSING", prepare.kit(self.data.parent))
        old = self.zip("avatar-trainer-kit.zip", {"private/practice/a.mp3": "old"}) / "avatar-trainer-kit.zip"
        os.utime(old, (1, 1))
        there = {"START.txt": "", "repo/trainer/data/poses.json": "", "private/avatars/eitan/avatar.json": "new", "private/practice/lesson-audio/s01.mp3": "new", "private/classroom/": ""}
        downloads = self.zip("avatar-trainer-kit (1).zip", there)
        (self.data / "practice").mkdir()
        (self.data / "practice/mine.txt").write_text("my work")
        self.assertEqual(prepare.kit(downloads), "avatars/eitan taken from avatar-trainer-kit (1).zip")
        found = {f.relative_to(self.data).as_posix(): f.read_text() for f in self.data.rglob("*") if f.is_file()}
        self.assertEqual(found, {"avatars/eitan/avatar.json": "new", "practice/mine.txt": "my work"})  # what is there is not touched, and nothing else is left behind
        self.assertEqual(prepare.kit(downloads), "is there")

    def test_a_kit_that_wants_to_write_somewhere_else(self):
        for name in ("private/practice/../../../out.txt", "private/practice/C:/out.txt"):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "strange name"):
                prepare.kit(self.zip("avatar-trainer-kit.zip", {name: "x"}))
        self.assertEqual(list(self.data.iterdir()), [])

    def test_the_switch_of_the_pages(self):
        file = self.data / ".env.local"
        self.assertEqual((prepare.switch(file), file.read_text()), ("written: VITE_TRAINER=1", "VITE_TRAINER=1\n"))
        for before, after in (("OTHER=2", "OTHER=2\nVITE_TRAINER=1\n"), ("VITE_TRAINER=0\nOTHER=2\n", "VITE_TRAINER=0\nOTHER=2\n")):  # what I set myself stays
            file.write_text(before)
            prepare.switch(file)
            self.assertEqual(file.read_text(), after)

    def test_git_leaves_out_no_code(self):
        try:
            out = subprocess.run(["git", "status", "--ignored", "--porcelain", "--untracked-files=all", "-z", "trainer", "frontend/src", "frontend/scripts", ".github"], cwd=REPO, capture_output=True, encoding="utf-8", check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("no git here")
        media = (".wav", ".mp3", ".ogg", ".mp4", ".webm", ".jpg", ".jpeg", ".png", ".webp", ".heic")  # recordings and pictures stay out on purpose (the laptop's Sofia takes, for one)
        left = [line[3:] for line in out.split("\0")
                if line.startswith("!!") and "__pycache__" not in line and not line.lower().endswith(media)]
        self.assertEqual(left, [])
