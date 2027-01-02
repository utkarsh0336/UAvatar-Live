"""The package of an avatar: what goes along, and that a half one, a damaged one or a cut-off change never ends in a class."""
from __future__ import annotations

import json
import os
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from .. import package
from ..contract import Avatar
from ..files import gone, write
from .helper import Folder

AT = datetime(2027, 1, 2, 10, tzinfo=timezone.utc)


def tree(folder: Path) -> dict[str, bytes]:
    return {f.relative_to(folder).as_posix(): f.read_bytes() for f in folder.rglob("*") if f.is_file()}


class Package(Folder):
    def setUp(self) -> None:
        super().setUp()
        self.shop = self.data / "avatars/eitan"
        self.workshop()
        self.kept = self.data / "packages/eitan"

    def workshop(self, **more) -> None:
        clip = lambda id, file: {"id": id, "name": id, "state": "done", "file": file, "group": "x", "seconds": [1, 2]}
        a = {"id": "eitan", "name": "Eitan", "state": "ready", "changed": AT, "created": AT, "percent": 100, "face": "photos/head_front.png", "practice": False, "voice": "calm",
             "photos": [{"id": "p1", "file": "photos/mine.jpg", "size": [1, 1]}, {"id": "p2", "file": "photos/head_front.png", "size": [1, 1]}],
             "pictures": [{"id": "head_front", "name": "x", "file": "photos/head_front.png"}],
             "voices": [{"id": v, "name": v, "about": "", "says": "", "file": f"voices/{v}/try-01/voice.wav"} for v in ("calm", "lively")],
             "movements": [clip("wait_1", "clips/wait_1/try-02/clip.mp4"), clip("wait_2", "")], "poses": [{"id": "ready", "name": "x", "file": "poses/ready/try-01/pose.png"}]} | more
        try:
            a = Avatar.model_validate(a)
        except ValueError:  # the seconds of a clip: the contract knows them as one number
            for m in a["movements"]:
                m["seconds"] = 1
            a = Avatar.model_validate(a)
        write(self.shop / "avatar.json", a.model_dump_json().encode())
        for name in ("photos/mine.jpg", "photos/head_front.png", "consent/form-1.pdf", "voices/calm/try-01/voice.wav", "voices/lively/try-01/voice.wav", "clips/wait_1/try-01/clip.mp4",
                     "clips/wait_1/try-02/clip.mp4", "clips/wait_1/try-02/tips.json", "poses/ready/try-01/pose.png", "cutouts/arm.png", "lesson/lesson.json", "kit.json", "events.jsonl", "school/l1/a.wav"):
            write(self.shop / name, f"{name} one".encode())

    def server(self) -> None:
        """The other computer: an empty data folder."""
        self.data = self.folder()
        self.use(self.data)
        self.shop, self.kept = self.data / "avatars/eitan", self.data / "packages/eitan"

    def three(self) -> None:
        """A server with the versions 1 to 3, each with its own clip, and version 1 in place."""
        zips = []
        for n in (1, 2, 3):
            write(self.shop / "clips/wait_1/try-02/clip.mp4", f"clip {n}".encode())
            package.make("eitan", f"number {n}")
            zips.append(self.folder() / f"{n}.zip")
            package.send("eitan", n, zips[-1])
        self.server()
        for z in zips:
            package.take(z)
        self.assertEqual(package.use("eitan", 1), "v1")
        write(self.shop / "school/l9/a.wav", b"a lesson of this school")

    def clip(self) -> bytes:
        return (self.shop / "clips/wait_1/try-02/clip.mp4").read_bytes()

    def refused(self, *words: str, says: str) -> None:
        before = tree(self.data)
        with mock.patch("builtins.print") as said:
            self.assertEqual(package.main(list(words)), 1)
        self.assertIn(says, str(said.call_args_list))
        after = tree(self.data)
        for name in (f"packages/{words[1]}/one.lock",):
            before.pop(name, None), after.pop(name, None)
        self.assertEqual(before, after, "nothing has changed")


class Making(Package):
    def test_only_what_a_class_needs_goes_along(self) -> None:
        said = package.make("eitan", "first")
        self.assertEqual(set(said["files"]), {"avatar.json", "photos/head_front.png", "voices/calm/try-01/voice.wav", "clips/wait_1/try-02/clip.mp4", "clips/wait_1/try-02/tips.json",
                                              "poses/ready/try-01/pose.png", "cutouts/arm.png", "lesson/lesson.json", "kit.json"})
        a = Avatar.model_validate_json((self.kept / "v1/avatar.json").read_bytes())
        self.assertEqual(([p.id for p in a.photos], [v.id for v in a.voices], a.consent, a.version), (["p2"], ["calm"], None, 1))
        self.assertEqual(package.make("eitan")["version"], 2)
        self.assertEqual(package.versions("eitan"), [1, 2])

    def test_what_is_missing_is_said(self) -> None:
        self.workshop(state="second_yes")
        self.refused("make", "eitan", says="not finished")
        self.assertTrue(package.make("eitan", unfinished=True)["unfinished"])
        self.workshop(voice="british")
        self.refused("make", "eitan", says="no voice")
        self.workshop()
        gone(self.shop / "clips/wait_1/try-02/clip.mp4")
        self.refused("make", "eitan", says="missing in his folder")
        self.refused("make", "nobody", says="not on this computer")
        self.refused("make", "../eitan", says="small letters")

    def test_a_real_person_only_with_the_form_and_the_form_stays_here(self) -> None:
        self.workshop(person="real")
        self.refused("make", "eitan", says="consent form is not there")
        self.workshop(person="real", consent={"file": "consent/form-1.pdf", "at": AT, "rented": True})
        said = package.make("eitan")
        self.assertTrue(said["consent_seen"])
        self.assertFalse([f for f in said["files"] if "consent" in f or "mine" in f])
        self.assertNotIn("form-1", (self.kept / "v1/avatar.json").read_text("utf-8"))

    def test_a_break_while_it_is_made_leaves_no_version(self) -> None:
        with mock.patch.object(package, "move", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            package.make("eitan")
        self.assertEqual(package.versions("eitan"), [])
        self.assertEqual([f.name for f in self.kept.iterdir()], ["one.lock"])


class Sending(Package):
    def sent(self) -> Path:
        package.make("eitan")
        to = self.folder() / "eitan.zip"
        package.send("eitan", 1, to)
        return to

    def test_it_arrives_whole(self) -> None:
        one = self.sent()
        before = tree(self.kept / "v1")
        self.server()
        package.take(one)
        self.assertEqual(tree(self.kept / "v1"), before)
        package.take(one)  # once more: nothing happens
        self.assertEqual(package.in_place("eitan"), "", "taken is not yet in place")

    def changed(self, one: Path, change) -> Path:
        other = self.folder() / "changed.zip"
        with zipfile.ZipFile(one) as z:
            files = {n: z.read(n) for n in z.namelist()}
        change(files)
        with zipfile.ZipFile(other, "w") as z:
            for n, c in files.items():
                z.writestr(n, c)
        return other

    def test_half_damaged_or_changed_is_refused(self) -> None:
        one = self.sent()

        def listed(**more):
            def change(files):
                files["package.json"] = json.dumps(json.loads(files["package.json"]) | more).encode()
            return change

        def stranger(files):  # a name that leads out, with a list that fits it
            said = json.loads(files["package.json"])
            said["files"]["../../evil.txt"] = {"size": 1, "sha256": "0"}
            said["mark"] = package._mark(said["files"])
            files["package.json"], files["../../evil.txt"] = json.dumps(said).encode(), b"x"

        def bomb(files):  # more behind a name than the list says
            files["clips/wait_1/try-02/clip.mp4"] = b"x" * 3_000_000
        cases = [(lambda f: f.pop("clips/wait_1/try-02/clip.mp4"), "not complete"), (lambda f: f.update({"clips/wait_1/try-02/clip.mp4": b"wrong"}), "is damaged"), (bomb, "is damaged"),
                 (lambda f: f.update({"more.txt": b"x"}), "not complete"), (lambda f: f.pop("package.json"), "not a package"), (listed(mark="0" * 16), "was changed"), (listed(form=2), "another version"),
                 (listed(avatar="../x"), "small letters"), (stranger, "strange names")]
        self.server()
        for change, says in cases:
            with self.subTest(says=says):
                self.refused("take", str(self.changed(one, change)), says=says)
                self.assertEqual(package.versions("eitan"), [])
        short = self.folder() / "short.zip"
        short.write_bytes(one.read_bytes()[:-200])
        self.refused("take", str(short), says="damaged")
        self.refused("take", str(short.with_name("nowhere.zip")), says="no such file")

    def refused(self, *words: str, says: str) -> None:
        with mock.patch("builtins.print") as said:
            self.assertEqual(package.main(list(words)), 1)
        self.assertIn(says, str(said.call_args_list))
        self.assertFalse([f for f in self.data.rglob("*") if f.is_file() and f.name != "one.lock"] if words[0] == "take" else [], "nothing is left behind")

    def test_another_one_with_the_same_number_is_refused(self) -> None:
        one = self.sent()
        self.server()
        self.workshop()
        package.make("eitan", "made here")
        gone(self.shop)
        with self.assertRaisesRegex(package.Wrong, "Another version 1") if package.told(self.kept / "v1", "eitan")["mark"] != self.mark(one) else self.subTest():
            package.take(one)

    def mark(self, one: Path) -> str:
        with zipfile.ZipFile(one) as z:
            return json.loads(z.read("package.json"))["mark"]


class InPlace(Package):
    def test_forward_and_back_with_one_command(self) -> None:
        self.three()
        for does, what, want in ((lambda: package.use("eitan"), "v3", b"clip 3"), (lambda: package.back("eitan"), "v1", b"clip 1"), (lambda: package.use("eitan", 2), "v2", b"clip 2"),
                                 (lambda: package.use("eitan", 3), "v3", b"clip 3"), (lambda: package.back("eitan"), "v2", b"clip 2"), (lambda: package.back("eitan"), "v1", b"clip 1")):
            self.assertEqual((does(), self.clip()), (what, want))
            self.assertEqual((self.shop / "school/l9/a.wav").read_bytes(), b"a lesson of this school", "the lessons of the school stay")
            package.check(self.shop, "eitan", more=True)
        self.refused("back", "eitan", says="no version from before")
        self.assertFalse([f for f in self.kept.iterdir() if f.name.startswith(("new-", "old-"))])

    def test_a_damaged_version_is_never_used(self) -> None:
        self.three()
        (self.kept / "v2/clips/wait_1/try-02/clip.mp4").write_bytes(b"clip X")
        self.refused("use", "eitan", "2", says="is damaged")
        gone(self.kept / "v3/poses")
        self.refused("use", "eitan", "3", says="missing")
        self.refused("use", "eitan", "7", says="no version 7")
        self.assertEqual((package.in_place("eitan"), self.clip()), ("v1", b"clip 1"))

    def test_what_was_damaged_in_place_is_put_right(self) -> None:
        self.three()
        (self.shop / "clips/wait_1/try-02/clip.mp4").write_bytes(b"broken")
        self.assertEqual((package.use("eitan", 1), self.clip()), ("v1", b"clip 1"))

    def test_killed_at_every_step(self) -> None:
        """Whatever was done already: the next command finds a whole version, the old one or the new one, and the lessons of the school."""
        self.three()
        real = package.move
        for dies in range(1, 9):
            for after in (False, True):
                with self.subTest(dies=dies, after=after):
                    package.use("eitan", 1)
                    done = []

                    def move(old, new):
                        done.append(new)
                        if len(done) == dies and not after:
                            raise KeyboardInterrupt
                        real(old, new)
                        if len(done) == dies:
                            raise KeyboardInterrupt
                    try:
                        with mock.patch.object(package, "move", move), mock.patch("trainer.files.move", move):
                            package.use("eitan", 2)
                    except KeyboardInterrupt:
                        pass
                    here = package.mend("eitan")
                    self.assertIn((here, self.clip()), (("v1", b"clip 1"), ("v2", b"clip 2")))
                    package.check(self.shop, "eitan", more=True)
                    self.assertTrue((self.shop / "school/l9/a.wav").is_file())
                    self.assertEqual(package.use("eitan", 3), "v3")
                    self.assertFalse([f for f in self.kept.iterdir() if f.name.startswith(("new-", "old-", "change"))])

    def test_a_file_in_use_changes_nothing(self) -> None:
        self.three()
        real = package.move

        def busy(old, new):
            if old == self.shop:
                raise PermissionError
            real(old, new)
        with mock.patch.object(package, "move", busy):
            self.refused("use", "eitan", "2", says="in use")
        self.assertEqual(self.clip(), b"clip 1")

    def test_the_second_name_fails_and_the_old_one_is_back(self) -> None:
        self.three()
        real = package.move

        def broken(old, new):
            if new == self.shop and old.name.startswith("new-"):
                raise OSError
            real(old, new)
        with mock.patch.object(package, "move", broken), self.assertRaisesRegex(package.Wrong, "from before is there again"):
            package.use("eitan", 2)
        self.assertEqual((package.in_place("eitan"), self.clip()), ("v1", b"clip 1"))

    def test_a_workshop_is_never_lost(self) -> None:
        before = tree(self.shop)
        package.make("eitan")
        write(self.shop / "clips/wait_1/try-02/clip.mp4", b"a new try")
        before |= {"clips/wait_1/try-02/clip.mp4": b"a new try"}
        self.refused("use", "eitan", says="--instead")
        self.assertEqual(package.use("eitan", instead=True), "v1")
        self.refused("make", "eitan", says="no workshop")
        self.assertEqual(package.back("eitan"), "workshop")
        self.assertEqual(tree(self.shop), before)

    def test_the_words_of_the_command(self) -> None:
        self.three()
        with mock.patch("builtins.print") as said:
            self.assertEqual([package.main(w.split()) for w in ("use eitan", "list eitan", "check eitan", "check eitan 2", "back eitan")], [0] * 5)
        text = " ".join(str(c.args[0]) for c in said.call_args_list)
        self.assertIn("* version 3", text)
        self.assertIn("In place again: v1", text)
        self.assertNotIn(str(self.data), text)


if __name__ == "__main__":
    unittest.main()
