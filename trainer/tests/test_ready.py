"""python -m trainer gpu ready: one fault each, and each one is named. And the owner's limits for a month. With the Modal of tests/fake_modal; no key, no network, no card."""
from __future__ import annotations

import json
import os
import shutil
import time
import unittest
from unittest import mock

from .. import run_job, small_models, store, voice_models
from ..contract import Avatar
from ..gpu import __main__ as words
from ..gpu import card, cloud, prompt14, ready
from ..settings import settings
from ..steps import REAL
from .helper import WithService
from .modal_here import ModalHere

THIS = time.strftime("%Y-%m")


class TheRightImage(unittest.TestCase):
    def test_every_job_has_its_python_on_the_machine_that_takes_it(self) -> None:
        self.assertEqual(set(ready.NEEDS), set(ready.KINDS["button"]))
        self.assertEqual({k for k in REAL if not card.machine_for(k)}, set(), "a kind of work that no machine takes")
        have = ready.images()
        for function in ("jobs", "voices", "card", "voice_card", "measure", "speaking", "Live"):
            self.assertTrue(have.get(function), f"{function}: its image was not read")
        self.assertEqual(ready.right_image(ready.KINDS["button"]), "")
        with mock.patch.dict(card.TAKES, {"card": (*card.TAKES["card"], "voice.train"), "voice_card": ()}):
            self.assertIn("image has no", ready.right_image(("voice.train",)))

    def test_the_steps_send_each_job_to_a_function_that_can_do_it(self) -> None:
        have = ready.images()
        for kind in card.TAKES["card"]:
            self.assertLessEqual(ready.pythons_for(kind), have["jobs"], kind)
        for kind in card.TAKES["voice_card"]:
            self.assertLessEqual(ready.pythons_for(kind), have["voices"], kind)


class Ready(ModalHere, WithService):
    def use(self, folder) -> None:
        super().use(folder)
        change = mock.patch.dict(os.environ, self.modal_env(folder, steps=dict.fromkeys("abcdef", 3.0)))
        change.start()
        self.addCleanup(change.stop)

    def setUp(self) -> None:
        super().setUp()
        self.id = self.ask.checked("Ready")
        change = mock.patch.dict(os.environ, TRAINER_WHO=self.id)
        change.start()
        self.addCleanup(change.stop)
        self.filled()

    def filled(self, **other) -> None:
        """The Volume of the weights, as `fill` leaves it: the sizes are made up."""
        sizes, root = {name: 1000 for name in (*small_models.FILES, *voice_models.FILES)}, self.home / "volumes/uavatar-models"
        sizes["ollama/manifests/registry.ollama.ai/library/qwen3.5/4b"] = 400
        for id, m in store.MODELS.items():
            files = {"model.safetensors": {"size": 5 * 10**9, "sum": "x"}, "config.json": {"size": 700, "sum": "x"}}
            (root / m.folder).mkdir(parents=True, exist_ok=True)
            (root / m.folder / store.LIST).write_text(json.dumps({"model": m.repo, "version": m.version, "licence": m.licence, "files": files} | other.get(id.replace("-", "_"), {})), "utf-8")
            sizes |= {f"{m.folder}/{name}": f["size"] for name, f in files.items()} | ({f"{m.folder}/code/README.md": 10} if m.code else {})
        self.sizes = sizes
        self.put_sizes()

    def put_sizes(self) -> None:
        (self.home / "sizes.json").write_text(json.dumps({"uavatar-models": self.sizes}), "utf-8")

    def no(self, job: str = "button") -> str:
        said = ready.check(job)
        self.assertFalse(said["may"], said)
        return said["why"]

    def test_it_says_yes_when_nothing_is_missing_and_starts_nothing(self) -> None:
        began = time.monotonic()
        for job in ("button", "pictures", "clips", "voice"):
            said = ready.check(job)
            self.assertTrue(said["may"], (job, [x for x in said["lines"] if x["ok"] is False]))
        self.assertLess((time.monotonic() - began) / 4, 60)
        self.assertEqual((self.calls(), self.book()), ([], []), "looking starts nothing and writes nothing into the ledger")
        self.assertFalse((self.private / "card.json").exists())
        shown = ready.shown(said)
        self.assertIn("It may begin", shown)
        self.assertIn("modal.com/settings/usage", shown)
        with mock.patch("builtins.print") as out:
            self.assertEqual(words.main(["ready", "voice"]), 0)
        self.assertIn("It may begin", str(out.call_args_list))
        self.assertEqual(json.loads((self.private / "ready.json").read_text("utf-8"))["job"], "voice", "the last look is kept, for a page")

    def test_every_missing_weight_has_its_name(self) -> None:
        whole = dict(self.sizes)
        for lost, name in (("FLUX.2-klein-4B/model.safetensors", "pictures"), ("Wan2.2-I2V-A14B-full/config.json", "clips-full"), ("BiRefNet/model.safetensors", "cutout"),
                           ("VoxCPM2/model.safetensors", "voice"), (next(iter(voice_models.FILES)), "speech"), (next(iter(small_models.FILES)), "small"),
                           ("SoulX-FlashHead-1_3B/code/README.md", "live-face")):
            self.sizes = {k: v for k, v in whole.items() if k != lost}
            self.put_sizes()
            self.assertIn(f"On the Volume: {name}:", self.no())
            self.assertIn(f"fill {name}", self.no())
        self.sizes = whole | {"FLUX.2-klein-4B/model.safetensors": 4 * 10**9}  # half a file
        self.put_sizes()
        self.assertIn("another size", self.no("pictures"))
        self.assertTrue(ready.check("voice")["may"], "what this job does not need does not hold it back")
        self.sizes = whole
        self.filled(pictures={"version": "an old one"})
        self.assertIn("another version", self.no("pictures"))
        self.filled(pictures={"licence": "other"})
        self.assertIn("look at its page first", self.no("pictures"))

    def test_key_program_limits_line_and_what_still_runs(self) -> None:
        with mock.patch.dict(os.environ, TRAINER_KEYS="memory"):
            self.assertIn("gpu key modal", self.no())
        with mock.patch.dict(os.environ, TRAINER_MODAL_PYTHON=str(self.home / "no.exe")):
            self.assertIn("Modal's own program", self.no())
        self.faults(offline=True)
        self.assertIn("Modal", self.no())
        self.faults()
        (self.home / "apps").mkdir(exist_ok=True)
        (self.home / "apps/ap-x.json").write_text(json.dumps({"app_id": "ap-x", "description": cloud.NAME, "state": "deployed", "other": True}), "utf-8")
        self.assertIn("stop-all", self.no())
        (self.home / "apps/ap-x.json").write_text(json.dumps({"app_id": "ap-x", "description": "somebody", "state": "deployed", "other": True}), "utf-8")
        said = ready.check()
        self.assertTrue(said["may"], ("an app that is not ours holds nothing back", said["why"]))
        self.faults(bill=29.99)
        self.assertIn("used up", self.no())
        self.faults()
        walls = json.loads((self.private / "walls.json").read_text("utf-8"))
        (self.private / "walls.json").write_text(json.dumps(walls | {"for": "2026-12", "month": 99}), "utf-8")
        self.assertIn("2026-12", self.no())
        (self.private / "walls.json").unlink()
        self.assertIn("limits in dollars", self.no())

    def test_a_step_has_its_limit_and_its_turn(self) -> None:
        self.assertEqual(self.no("b").split(":")[0], "The order of the steps")
        (self.private / "walls.json").write_text(json.dumps({"for": THIS, "month": 30, "practice": 1, "steps": dict.fromkeys("abcdef", 0.0), "storage_free": True}), "utf-8")
        self.assertIn("The limit of step f", self.no("f"))
        with self.assertRaises(cloud.Refused):
            ready.check("everything")

    def test_a_real_person_whose_form_says_no_and_an_avatar_that_is_not_there(self) -> None:
        file = self.data / "avatars" / self.id / "avatar.json"
        said = json.loads(file.read_text("utf-8"))
        file.write_text(json.dumps(said | {"person": "real", "consent": None}), "utf-8")
        self.assertIn("nothing of them leaves this PC", self.no())
        with mock.patch.dict(os.environ, TRAINER_WHO="nobody"):
            self.assertIn("no avatar", self.no())

    def test_with_here_nothing_is_asked(self) -> None:
        said = ready.check("button", ask=False)
        self.assertTrue(said["may"], said)
        self.assertFalse((self.home / "words.txt").exists(), "not one word went to Modal")


class Limits(ModalHere, WithService):
    def use(self, folder) -> None:
        super().use(folder)
        change = mock.patch.dict(os.environ, self.modal_env(folder))
        change.start()
        self.addCleanup(change.stop)

    def test_the_owner_types_them_and_the_old_ones_stay_beside_them(self) -> None:
        file = self.private / "walls.json"
        file.write_text(json.dumps({"for": "2026-12", "month": 40, "practice": 2, "steps": {"a": 2, "b": 8, "t": 3}, "storage_free": True}), "utf-8")
        with self.assertRaises(cloud.Refused):
            cloud.of_this_month()
        answers = iter(["12", "", "350"])
        said = ready.limits([], ask=lambda question: next(answers))
        self.assertIn(THIS, said)
        new = json.loads(file.read_text("utf-8"))
        self.assertEqual((new["for"], new["month"], new["practice"], new["steps"]["b"], new["steps"]["t"], new["storage_free"]), (THIS, 12, 2, 8, 3, True))
        cloud.of_this_month()
        self.assertEqual(settings().limits.rupees, 350)
        self.assertEqual(settings().limits.idle_minutes, 5, "nothing else in trainer.toml is touched")
        old = [json.loads(f.read_text("utf-8")) for f in self.private.glob("walls-2026-12-*.json")]
        self.assertEqual([o["month"] for o in old], [40])

    def test_in_one_line_and_never_by_halves(self) -> None:
        before = (self.private / "walls.json").read_bytes()
        for wrong in (["--month"], ["--money", "3"], ["--month", "much"], ["--month", "-3"], ["--month", "9", "--step", "b"]):
            with self.assertRaises(cloud.Refused):
                ready.limits(wrong)
        self.assertEqual((self.private / "walls.json").read_bytes(), before)
        (self.data / "trainer.toml").unlink()
        ready.limits(["--month", "9", "--step", "f=2,d=4", "--rupees", "0"])
        new = json.loads((self.private / "walls.json").read_text("utf-8"))
        self.assertEqual((new["month"], new["steps"]["f"], new["steps"]["d"], new["steps"]["a"], settings().limits.rupees), (9, 2, 4, 0, 0))


class Home(ModalHere, WithService):
    """What a run with the command line made becomes the avatar's: the voice add-on of step f above all."""

    def use(self, folder) -> None:
        super().use(folder)
        change = mock.patch.dict(os.environ, self.modal_env(folder))
        change.start()
        self.addCleanup(change.stop)

    def test_the_voice_comes_home_once_and_clips_wait_for_eyes(self) -> None:
        id = self.ask.checked("Home")
        self.almost(id, "voice_text", "voice_addon", "voice_test", "wait_1")
        folder = self.data / "avatars" / id
        with mock.patch.dict(os.environ, TRAINER_WHO=id):
            a, _ = prompt14.avatar()
            volume = self.home / "volumes/uavatar-work/runs"
            for run, went in (("f-voice", prompt14.voice_jobs(a, folder, "f-voice")), ("b-clip", prompt14.clip_jobs(a, folder, ["wait_1"], "b-clip"))):
                for job in sorted(went.glob("*")):
                    for name, other in json.loads((job / "needs.json").read_text("utf-8") if (job / "needs.json").is_file() else "{}").items():
                        shutil.copyfile(went / other, job / "in" / name)
                    result = run_job.run(job)
                    self.assertEqual(result.error, "")
                    (job / "result.json").write_text(result.model_dump_json(), "utf-8")
                    shutil.copytree(job, volume / run / "done" / job.name, ignore=shutil.ignore_patterns("in"))
            addon = next(f for f in (volume / "f-voice/done").glob("*") if json.loads((f / "job.json").read_text("utf-8"))["kind"] == "voice.train")
            said = prompt14.home("f-voice", lambda line: None)["avatar"]
            now = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
            self.assertIn("choose wait_1=b-clip", prompt14.home("b-clip", lambda line: None)["avatar"]["movements/wait_1"])
            row = next(r for r in now.others if r.id == "voice_addon")
            self.assertEqual((row.state, row.tries, said["others/voice_addon"]), ("done", 1, "taken as try-01"), said)
            self.assertTrue((folder / row.file).is_file())
            again = prompt14.home("f-voice", lambda line: None)["avatar"]
            self.assertIn("there already", again["others/voice_addon"])
            # one that broke off is named, and what was there stays
            (addon / "result.json").write_text(json.dumps({"job": "x", "error": "The card had too little memory.", "place": "modal", "seconds": 1}), "utf-8")
            self.assertIn("too little memory", prompt14.home("f-voice", lambda line: None)["avatar"]["others/voice_addon"])
            self.assertEqual(Avatar.model_validate_json((folder / "avatar.json").read_bytes()).others, now.others)
