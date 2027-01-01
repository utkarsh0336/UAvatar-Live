"""The runs of prompt 3 through the calls: from the photo to "ready", my limit, two avatars at once, "again", and what happens when something breaks."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from ..checks import result
from ..contract import Avatar, JobResult
from ..gpu import PLACES
from ..gpu.base import Machine
from ..jobs.plan import LISTS
from ..names import PARTS
from ..run_job import run
from ..service.overview import of_phase
from ..service.runs import Run
from ..service.watch import Watched
from ..video import read_clip
from .helper import PYTHON, QUICK, WithService, job_list


class FromThePhotoToReady(WithService):
    """At the pace that I see myself: a whole run in about a minute."""

    def test_through_the_calls_alone(self):
        ask, began = self.ask, time.monotonic()
        id = ask.checked()
        price = next(p for p in ask("places", params={"avatar": id}) if p["id"] == "practice")["training"][5]
        ask.train(id)
        a = ask.until(id, lambda a: a.percent >= 30)
        self.assertTrue(a.progress.now and a.progress.seconds_left > 0 and any(m.state == "running" for m in (*a.poses, *a.movements)))
        self.assertEqual(ask("places")[0]["running"], 6)
        self.assertEqual(ask.until(id).state, "second_yes")
        ready = ask.judge(id)
        took = time.monotonic() - began
        self.assertEqual((ready["state"], ready["version"], ready["percent"], ready["practice"]), ("ready", 1, 100, True))
        self.assertLess(took, 180)  # was 90 until 1 January 2027: on a busy laptop it took 102 seconds

        a = ask.avatar(id)
        self.assertEqual({r.state for phase in LISTS for r in of_phase(a, phase)}, {"done"})
        for r in (r for phase in LISTS for r in of_phase(a, phase)):
            self.assertTrue(r.practice or r.id == "head_front", r.id)  # everything that was made is labelled
            for name in (r.file, r.preview):
                self.assertTrue(not name or name.endswith((".json", ".zip")) or ask("file", id, name).content, name)
        self.assertEqual({s.state for s in a.steps}, {"done"})
        training = a.costs[-1]
        self.assertEqual((training.end, training.gpus, training.example), ("done", 6, True))
        self.assertTrue(0.6 * price["inr"] < training.inr < 1.05 * price["inr"], (training.inr, price))
        self.assertTrue(0.6 * price["seconds"] < training.seconds < 1.25 * price["seconds"], (training.seconds, price))

        # One clip failed its check and was made again, one machine dropped out: both can be seen in the events.
        told = [(e.kind, e.item, e.say) for e in ask.store.events(id, 0)]
        self.assertEqual([(item, say) for kind, item, say in told if kind == "again"], [("movements/to_board_1", "“Turning to the board and back 1” is made again: the background was not clean.")])
        lost, = [say for kind, _, say in told if kind == "lost"]
        self.assertRegex(lost, r"^GPU \d dropped out\. “Writing 4” goes to another one\.$")
        self.assertEqual(sum(kind == "result" and not item.startswith("photos") for kind, item, _ in told), 30 + 110)
        board = next(m for m in a.movements if m.id == "to_board_1")
        self.assertEqual((board.tries, board.file, board.refused), (2, "clips/to_board_1/try-02/clip.mp4", 0))
        first_try = json.loads((self.data / "avatars" / id / "clips/to_board_1/try-01/result.json").read_bytes())["checks"]
        self.assertEqual([c["name"] for c in first_try if c["ok"] is False][0], "background")  # it stays on the disk. The spot comes all at once: a jump too

        jobs = job_list(self.data)
        self.assertEqual((len(jobs), sum(words.count("finished") for words in jobs.values())), (141, 141))
        self.assertEqual([job.split(".", 1)[1] for job, words in jobs.items() if words != ["began", "finished"]], ["movements.write2_1.1"])
        self.assertEqual([p.name for p in (self.data / "work").rglob("*") if p.is_file()], ["worker.lock"])
        print(f"\nfrom the photo to ready: {took:.0f} s, ₹{training.inr:,.0f} as an example, estimated ₹{price['inr']:,.0f}", file=sys.__stdout__)


class Quick(WithService):
    def setUp(self) -> None:
        quick = mock.patch.dict(os.environ, QUICK)
        quick.start()
        self.addCleanup(quick.stop)
        super().setUp()

    def all_done(self, id: str) -> None:
        """Every part is there, and the list of the jobs proves that nothing was made twice."""
        a = self.ask.avatar(id)
        self.assertEqual({r.state for phase in LISTS for r in of_phase(a, phase)}, {"done"})
        finished = sum(words.count("finished") for words in job_list(self.data).values())
        self.assertEqual(finished, sum(r.tries for b in self.ask("avatars") for a in [self.ask.avatar(b["id"])] for phase in LISTS for r in of_phase(a, phase)))


class MyLimit(Quick):
    def test_300_rupees_and_then_more(self):
        ask = self.ask
        id = ask.checked()
        with self.refused(409, "₹20 is too little"):
            ask.train(id, limit_inr=20)
        self.assertEqual(ask.avatar(id).state, "first_yes")
        ask.train(id, limit_inr=300)
        a = ask.until(id)
        cost = a.costs[-1]
        self.assertEqual((a.state, a.before, cost.end, cost.limit_inr), ("stopped", "training", "limit", 300))
        self.assertTrue(200 < cost.inr <= 300, cost.inr)  # most of it was used, and not one rupee more
        done = [r for r in of_phase(a, "training") if r.state == "done"]
        self.assertGreater(len(done), 8)
        self.assertEqual((a.problem.say, a.problem.do), (f"The limit of ₹300 is reached. {len(done)} of 110 parts are finished and kept.", "go_on"))
        self.assertEqual((a.progress, ask("places")[0]["running"], list((self.data / "work/jobs").iterdir())), (None, 0, []))
        with self.refused(409, "Your limit of ₹300 is used up"):
            ask("go_on", id, json={})
        before = {r.id: (r.file, r.tries) for r in done}
        ask("go_on", id, json={"limit_inr": 4000})
        a = ask.until(id)
        self.assertEqual((a.state, a.costs[-1].end, len(a.costs)), ("second_yes", "done", 3))
        self.assertTrue(0 < a.costs[-1].inr < 4000)
        self.assertEqual({r.id: (r.file, r.tries) for r in of_phase(a, "training") if r.id in before}, before)  # what was there stayed
        self.all_done(id)
        self.assertEqual(ask.judge(id)["state"], "ready")


    def test_the_last_result_counts_more_than_the_limit(self):
        """The money is used up in the moment in which everything is there: then it is done, not stopped."""
        id, runs = self.ask.checked(), self.ask.running.service.runs
        for missing, end in ((("smile",), "limit"), ((), "done")):
            self.almost(id, *missing)
            with self.ask.store.edit(id) as (a, tell):
                run = Run(id, 0, "training", PLACES["practice"], 1, 5000, (0, 0), 0, 0, machines=1)
                self.assertEqual(runs._give_out(a, tell, run, [Machine("GPU 1", "free", paid=5000)]), (end, ""))


class TwoAtTheSameTime(Quick):
    def test_they_do_not_mix(self):
        ask, colours = self.ask, {"Noor": (200, 60, 60), "Leo": (60, 60, 200)}
        ids = {name: ask.checked(name, light) for name, light in colours.items()}
        for id in ids.values():
            ask.train(id, 3)
        ask.until(ids["Noor"], lambda a: a.percent > 5), ask.until(ids["Leo"], lambda a: a.percent > 5)
        self.assertEqual([a["state"] for a in ask("avatars")], ["training"] * 2)
        self.assertEqual(ask("places")[0]["running"], 6)
        looked = 0
        for name, id in ids.items():
            a = ask.until(id)
            self.assertEqual((a.state, a.costs[-1].gpus), ("second_yes", 3))
            for file, text in self.files(self.data / "avatars" / id).items():
                if file.endswith("job.json"):
                    self.assertEqual(json.loads(text)["avatar"], id, file)
            for r in (*a.pictures, *a.poses, *a.movements, *a.expressions):
                path = self.data / "avatars" / id / r.file
                picture = next(read_clip(path)) if path.suffix == ".mp4" else np.asarray(Image.open(path).convert("RGB"))
                spot = picture[int(picture.shape[0] * (0.35 if path.suffix == ".mp4" else 0.7)), int(picture.shape[1] * 0.3)].astype(int)
                self.assertLess(np.abs(spot - colours[name]).max(), 16, (name, r.file, spot))
                looked += 1
        self.assertEqual(looked, 2 * (27 + 8 + 80 + 16))
        self.all_done(ids["Noor"]), self.all_done(ids["Leo"])


class MyWord(Quick):
    """My two approvals and "again"."""

    def test_the_first_yes_needs_a_voice_and_one_machine_was_enough(self):
        ask = self.ask
        id = ask.new()
        with self.refused(409, "A photo from the front is needed."):
            ask("check", id, json={})
        ask.send(id, "head_front")
        ask("check", id, json={})
        with self.refused(409, "are being made"):
            ask.train(id)
        a = ask.until(id)
        self.assertEqual((a.state, a.costs[-1].gpus, a.costs[-1].phase), ("first_yes", 1, "checking"))
        for body in ({"which": "first"}, {"which": "first", "voice": "loud"}):
            with self.refused(409, "listen to the four voices and choose one"):
                ask("approve", id, json=body)
        with self.refused(409, "choose a voice and say yes"):
            ask.train(id)
        a = ask("approve", id, json={"which": "first", "voice": "deep"} if "deep" in {v.id for v in a.voices} else {"which": "first", "voice": a.voices[1].id})
        self.assertEqual([p["word"] for p in a["parts"]], ["good"] * 2 + [""] * 6)
        for place, words in (("desktop", "The models are not on this PC yet"), ("runpod", "Not built yet"), ("modal", "The key of Modal"), ("amd", "No limit ends its cost")):
            with self.subTest(place=place), self.refused(409, words):
                ask("train", id, json={"place": place, "gpus": 1, "limit_inr": 100})

    def test_the_second_yes_needs_my_word_on_all_six_parts(self):
        ask = self.ask
        id = ask.checked()
        self.almost(id, "write2_1")
        ask.train(id, 2)
        self.assertEqual(ask.until(id).state, "second_yes")
        with self.refused(409, "Still open: Look, Movements,"):
            ask("approve", id, json={"which": "second"})
        for part in ("look", "movements", "expressions", "voice", "writing"):
            ask("verdict", id, json={"part": part, "word": "good"})
        with self.refused(409, f"Still open: {PARTS['questions']}."):
            ask("approve", id, json={"which": "second"})
        ask("verdict", id, json={"part": "questions", "word": "good"})
        self.assertEqual(ask("approve", id, json={"which": "second"})["state"], "ready")


class Again(Quick):
    def test_again_makes_only_this_part_new_three_times_at_most(self):
        ask = self.ask
        id = ask.checked()
        self.almost(id, "write2_1")
        ask.train(id, 2, limit_inr=5000)
        ask.until(id)
        for part in PARTS:
            if part not in ("pictures", "voices"):
                ask("verdict", id, json={"part": part, "word": "good"})
        first = {(name, r.id): r.file for name in LISTS["training"] for r in getattr(ask.avatar(id), name)}
        with self.refused(422, "has nothing with the name “smile”"):
            ask("verdict", id, json={"part": "writing", "word": "again", "items": ["smile"]})
        with self.refused(409, "is judged at the first yes"):
            ask("verdict", id, json={"part": "pictures", "word": "again"})
        for times in (1, 2, 3):
            a = ask("verdict", id, json={"part": "writing", "word": "again", "wrong": "the hand shakes", "items": ["write2_1", "write2_2"]})
            self.assertEqual((a["state"], a["costs"][-1]["gpus"]), ("training", 2))
            self.assertLess(a["costs"][-1]["limit_inr"], 5000 if times == 1 else a["costs"][-2]["limit_inr"])  # only what is left of my limit
            a = ask.until(id)
            now = {(name, r.id): r.file for name in LISTS["training"] for r in getattr(a, name)}
            self.assertEqual({key for key in now if now[key] != first[key]}, {("movements", "write2_1"), ("movements", "write2_2")})
            words = {p.id: (p.word, p.new, p.again) for p in a.parts if p.at == "second"}
            self.assertEqual(words, {"look": ("good", False, 0), "movements": ("", True, 0), "expressions": ("good", False, 0), "voice": ("good", False, 0),
                                     "writing": ("", True, times), "questions": ("good", False, 0)})  # writing is also a part of the movements
            folder = self.data / "avatars" / id / "clips/write2_1"
            self.assertEqual(sorted(f.name for f in folder.iterdir()), [f"try-{n:02d}" for n in range(1, times + 2)])  # the old versions stay
            self.assertEqual(json.loads((folder / f"try-{times + 1:02d}/job.json").read_bytes())["settings"]["wrong"], "the hand shakes")
        with self.refused(409, "was made again 3 times already"):
            ask("verdict", id, json={"part": "writing", "word": "again"})

    def test_again_before_the_first_yes(self):
        ask = self.ask
        id = ask.new()
        ask.send(id, "head_front")
        ask("check", id, json={}), ask.until(id)
        ask("verdict", id, json={"part": "voices", "word": "again", "wrong": "too deep"})
        a = ask.until(id)
        self.assertEqual((a.state, [v.tries for v in a.voices], {p.tries for p in a.pictures if not p.by_me}), ("first_yes", [2] * 4, {1}))
        with self.refused(409, "These are your own photos"):
            ask("verdict", id, json={"part": "pictures", "word": "again", "items": ["head_front"]})
        ask("approve", id, json={"which": "first", "voice": "calm"})
        ask("change", id, data={"voice_words": "warm, about 50"})  # the first of the four voices speaks as I say
        a = ask.avatar(id)
        self.assertEqual((a.state, [v.state for v in a.voices], {p.state for p in a.pictures}), ("draft", ["waiting", "done", "done", "done"], {"done"}))
        ask("check", id, json={})
        self.assertEqual([v.tries for v in ask.until(id).voices], [3, 2, 2, 2])


class Marks(Quick):
    """Several parts at once: first I only mark them, then one run makes them all."""

    def test_two_parts_in_one_run_and_a_mark_that_i_take_back(self):
        ask = self.ask
        id = ask.checked()
        self.almost(id, "write2_1")
        ask.train(id, 2)
        a = ask.until(id)
        self.assertEqual({p.id: len(p.made) for p in a.parts}, {"pictures": 27, "voices": 4, "look": 9, "movements": 80, "expressions": 16, "voice": 4, "writing": 24, "questions": 1})
        self.assertEqual(next(p.made[0] for p in a.parts if p.id == "writing"), "movements/write1_1")
        for part in ("look", "movements", "expressions", "voice", "writing", "questions"):
            ask("verdict", id, json={"part": part, "word": "good"})
        mark = lambda part, *items, **more: Avatar(**ask("verdict", id, json={"part": part, "word": "again", "items": items, "start": False, **more}))
        waiting = lambda a: {r.id for r in (*a.poses, *a.movements, *a.expressions, *a.others) if r.state != "done"}
        for part, items in (("writing", ["write2_1", "write2_2"]), ("expressions", ["smile"]), ("writing", ["write2_2"]), ("movements", ["point_2"]), ("questions", [])):
            a = mark(part, *items, wrong="too fast")
        self.assertEqual((a.state, waiting(a), len(a.costs)), ("second_yes", {"write2_2", "smile", "point_2", "lesson"}, 2))  # nothing runs
        with self.refused(409, "Still open: Movements, Facial expressions, Writing on the smart board, Answering questions"):
            ask("approve", id, json={"which": "second"})
        a = Avatar(**ask("verdict", id, json={"part": "movements", "word": "good"}))  # writing shares its clips and stays marked
        self.assertEqual(waiting(a), {"write2_2", "smile", "lesson"})
        a = Avatar(**ask("verdict", id, json={"part": "questions", "word": ""}))
        self.assertEqual((waiting(a), [p.again for p in a.parts if p.at == "second"], a.parts[-1].word), ({"write2_2", "smile"}, [0] * 6, ""))
        ask("verdict", id, json={"part": "questions", "word": "good"})
        practice = ask("places", params={"avatar": id})[0]
        self.assertLess(practice["training"][0]["seconds"], 3000)  # the price of two clips, not of everything
        ask.train(id, 2)
        a = ask.until(id)
        self.assertEqual({p.id: (p.word, p.new, p.again) for p in a.parts if p.at == "second"}, {
            "look": ("good", False, 0), "movements": ("", True, 0), "expressions": ("", True, 1), "voice": ("good", False, 0), "writing": ("", True, 1), "questions": ("good", False, 0)})
        self.assertEqual({r.id: (r.tries, r.again) for r in (*a.movements, *a.expressions) if r.tries > 1}, {"write2_2": (2, "too fast"), "smile": (2, "too fast")})

    def test_a_mark_takes_my_yes_away(self):
        ask = self.ask
        id = ask.checked()
        self.assertTrue(ask.avatar(id).yes.first)
        a = Avatar(**ask("verdict", id, json={"part": "pictures", "word": "again", "items": ["head_neutral"], "start": False}))
        self.assertEqual((a.state, a.yes.first, [p.id for p in a.pictures if p.state != "done"]), ("first_yes", None, ["head_neutral"]))
        with self.refused(409, "You marked something to be made again"):
            ask("approve", id, json={"which": "first", "voice": "calm"})
        ask("check", id, json={})
        a = ask.until(id)
        self.assertEqual(({p.id for p in a.pictures if p.tries == 2}, [p.again for p in a.parts][:2]), ({"head_neutral"}, [1, 0]))
        ask("approve", id, json={"which": "first", "voice": "calm"})
        self.almost(id, "write2_1")
        ask.train(id, 1)
        ask.until(id)
        for part in PARTS:
            if part not in ("pictures", "voices"):
                ask("verdict", id, json={"part": part, "word": "good"})
        self.assertEqual(ask("approve", id, json={"which": "second"})["state"], "ready")
        a = Avatar(**ask("verdict", id, json={"part": "look", "word": "again", "items": ["ready"], "start": False}))
        self.assertEqual((a.state, a.yes.second, a.version), ("second_yes", None, 1))
        self.assertEqual(ask("verdict", id, json={"part": "look", "word": "good"})["state"], "second_yes")  # taken back; publishing needs my yes again
        self.assertEqual(ask("approve", id, json={"which": "second"})["version"], 2)


class StopAndGoOn(Quick):
    def test_stop_keeps_everything_that_is_finished(self):
        ask = self.ask
        id = ask.checked()
        ask.train(id)
        ask.until(id, lambda a: a.percent >= 12)
        a = ask("stop", id)
        done = sum(r["state"] == "done" for name in LISTS["training"] for r in a[name])
        self.assertEqual((a["state"], a["problem"]["say"], a["costs"][-1]["end"]), ("stopped", f"You stopped it. {done} of {len(of_phase(ask.avatar(id), 'training'))} parts are finished and kept.", "me"))
        self.assertEqual({r["state"] for name in LISTS["training"] for r in a[name]} - {"done", "waiting", "missing"}, set())
        cost = ask.avatar(id).costs[-1]
        time.sleep(0.5)
        self.assertEqual((ask.avatar(id).costs[-1], ask("places")[0]["running"]), (cost, 0))  # nothing costs any more
        with self.refused(409, "Nothing is running."):
            ask("stop", id)
        ask("go_on", id, json={"gpus": 8})
        a = ask.until(id)
        self.assertEqual((a.state, a.costs[-1].gpus), ("second_yes", 8))
        self.all_done(id)

    def test_a_deleted_avatar_leaves_no_work_behind(self):
        ask = self.ask
        id, other = ask.checked(), ask.checked("Leo")
        ask.train(id), ask.train(other)
        ask.until(id, lambda a: a.percent >= 5)
        self.assertEqual(ask("delete", id, json={"name": "Noor"}).status_code, 204)
        self.assertEqual([f.name for f in (self.data / "work/jobs").iterdir() if f.name.startswith(id)], [])
        self.assertFalse((self.data / "avatars" / id).exists())
        ask.store.leaving[other] += 1  # an export that began before the training is still on its way out
        with self.refused(409, "being exported right now"):
            ask("delete", other, json={"name": "Leo"})
        self.assertEqual((ask.avatar(other).state, ask("places")[0]["running"]), ("stopped", 0))

    def test_everything_stops_with_one_call(self):
        ask = self.ask
        ids = [ask.checked(), ask.checked("Leo")]
        for id in ids:
            ask.train(id, 4)
        ask.until(ids[1], lambda a: ask("places")[0]["running"] == 8)
        self.assertEqual(ask("stop_all"), [{"place": "practice", "stopped": 8, "left": 0, "say": "Practice mode: no machine is at work any more."}])
        self.assertEqual([a["state"] for a in ask("avatars")], ["stopped"] * 2)


class WhenSomethingBreaks(Quick):
    def test_the_same_error_three_times_stops_only_this_job(self):
        ask = self.ask
        id = ask.checked()
        self.almost(id, "turned", "write2_1", "to_board_1")  # “turned” needs a picture from behind
        broken = self.data / "avatars" / id / next(p.file for p in ask.avatar(id).pictures if p.id == "body_back")
        good = broken.read_bytes()
        for p in ask.avatar(id).pictures:
            if not p.by_me:
                (self.data / "avatars" / id / p.file).write_bytes(b"not a picture")
        ask.train(id, 2)
        a = ask.until(id)
        turned, write = next(p for p in a.poses if p.id == "turned"), next(m for m in a.movements if m.id == "write2_1")
        self.assertEqual((a.state, a.before, turned.state, write.state), ("failed", "training", "failed", "done"))
        self.assertRegex(turned.problem, r"^It broke off 3 times: .+\.$")
        self.assertRegex(a.problem.say, r"^“Turned to the board” did not succeed\. \d+ of 110 parts are finished and kept\.$")
        said = [e.say for e in ask.store.events(id, 0) if e.kind == "info"]
        self.assertEqual(len(said), 1, said)
        self.assertRegex(said[0], r"^“Turned to the board” broke off 3 times: .+ Everything else goes on\.$")
        self.assertEqual(next(words for job, words in job_list(self.data).items() if ".look.turned." in job), ["began", "broke off"] * 3)
        for p in ask.avatar(id).pictures:
            if not p.by_me:
                (self.data / "avatars" / id / p.file).write_bytes(good)
        ask("go_on", id, json={})
        self.assertEqual(ask.until(id).state, "second_yes")

    def test_a_job_that_ends_the_worker_every_time(self):
        """Only this one is given up, not those that were at work beside it."""
        ask = self.ask
        id = ask.checked()
        self.almost(id, "turned", "write2_1", "back_2", "point_2", "to_board_1")
        code = ("import os\nfrom trainer.steps import practice\nreally = practice.make\n"
                "practice.make = lambda job, given, out: os._exit(1) if job.item == 'turned' else really(job, given, out)\nfrom trainer.jobs.worker import main\nmain()")
        ask.running.service.runs.worker.end()
        with mock.patch("trainer.service.watch.this_python", return_value=([PYTHON, "-X", "utf8", "-c", code], os.environ | {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p)})):
            ask.train(id, 4)
            a = ask.until(id)
        states = {r.id: (r.state, r.problem) for r in of_phase(a, "training") if r.state != "done"}
        self.assertEqual(states, {"turned": ("failed", "It broke off 3 times: The program that does the jobs ended in the middle of it."), "to_board_1": ("waiting", "")})
        self.assertEqual(a.state, "failed")
        ask.running.service.runs.worker.end()
        ask("go_on", id, json={})
        self.assertEqual(ask.until(id).state, "second_yes")

    def test_a_worker_that_does_not_start(self):
        ask = self.ask
        id = ask.new()
        ask.send(id, "head_front")
        with mock.patch("trainer.service.watch.this_python", return_value=([sys.executable, "-c", "raise SystemExit(1)"], dict(os.environ))):
            ask("check", id, json={})
            a = ask.until(id)
        self.assertEqual((a.state, a.problem.say), ("failed", "The program that does the jobs does not start. The window in which the service runs shows why."))
        with mock.patch("trainer.service.watch.subprocess.Popen", side_effect=OSError("no memory")), mock.patch("traceback.print_exc"):
            ask("go_on", id, json={})
            a = ask.until(id)
        self.assertEqual((a.state, a.problem.say), ("failed", "The service made a mistake. The window in which it runs shows more."))
        ask("go_on", id, json={})
        self.assertEqual(ask.until(id).state, "first_yes")

    def test_a_mistake_in_the_books_ends_the_run_with_a_sentence(self):
        ask = self.ask
        id = ask.new()
        ask.send(id, "head_front")
        with mock.patch.object(type(ask.running.service.runs), "_give_out", side_effect=RuntimeError("a mistake")), mock.patch("traceback.print_exc"):
            ask("check", id, json={})
            a = ask.until(id)
        self.assertEqual((a.state, a.problem.say), ("failed", "The service made a mistake. The window in which it runs shows more."))
        ask("go_on", id, json={})
        self.assertEqual(ask.until(id).state, "first_yes")

    def test_without_the_two_mishaps(self):
        with mock.patch.dict(os.environ, TRAINER_PRACTICE_MISHAPS="0"):
            id = self.ask.checked()
            self.almost(id, "to_board_1", "write2_1")
            self.ask.train(id)
            a = self.ask.until(id)
        self.assertEqual((a.state, {e.kind for e in self.ask.store.events(id, 0)}), ("second_yes", {"state", "result"}))
        self.assertEqual({m.tries for m in a.movements}, {1})


class AfterAPowerCut(Quick):
    def test_every_moment_between_a_result_and_the_books(self):
        """Six jobs, each at another moment when the power goes. Then the service starts again."""
        id = self.ask.checked()
        folder, jobs = self.data / "avatars" / id, self.data / "work/jobs"
        with mock.patch.object(Watched, "want"):  # no worker
            self.ask.train(id, 3)
            while len(list(jobs.iterdir())) < 6:
                time.sleep(0.02)
            self.ended(self.ask)
            look, ready, turned, write1, write2, write3 = (jobs / f"{id}.look.{item}.1" for item in ("look", "ready", "turned", "write1", "write2", "write3"))
            for job in (look, ready, turned, write3):
                self.assertEqual(run(job).error, "")
            for job, name in ((ready, "ready"), (turned, "turned")):  # their files have moved already
                (folder / f"poses/{name}").mkdir(parents=True)
                (job / "out").rename(folder / f"poses/{name}/try-01")
            a = Avatar.model_validate_json((folder / "avatar.json").read_bytes())
            pose = next(p for p in a.poses if p.id == "turned")  # this one stands in the books too
            pose.state, pose.tries, pose.practice, pose.file = "done", 1, True, "poses/turned/try-01/pose.png"
            (folder / "avatar.json").write_bytes(a.model_dump_json().encode())
            (write1 / "lease").write_text("{}")  # half done
            (write1 / "out").mkdir()
            (write1 / "out/half.png").write_bytes(b"half")
            (write2 / "lease").write_text("{}")  # it broke off, and that is not counted yet
            (write2 / "result.json").write_bytes(JobResult(job=write2.name, place="practice", seconds=1, error="No memory left.").model_dump_json().encode())
            no = JobResult.model_validate_json((write3 / "result.json").read_bytes())  # a check refused it
            no.checks = [result("clip", "background", False, 0.5, "the background was not clean")]
            (write3 / "result.json").write_bytes(no.model_dump_json().encode())

            self.ask = self.started()
            while len(list(jobs.iterdir())) < 6:  # what is finished goes, new jobs come
                time.sleep(0.02)
            a = self.ask.avatar(id)
            now = {r.id: (r.state, r.tries, r.file) for r in of_phase(a, "training")}
            self.assertEqual(now["look"], ("done", 1, "look/try-01/practice.json"))
            self.assertEqual({now["ready"], now["turned"]}, {("done", 1, "poses/ready/try-01/pose.png"), ("done", 1, "poses/turned/try-01/pose.png")})
            self.assertEqual((now["write3"], next(p.refused for p in a.poses if p.id == "write3")), (("waiting", 1, ""), 1))
            self.assertTrue((folder / "poses/write3/try-01/pose.png").exists())
            there = {f.name.split(".", 2)[2]: sorted(p.name for p in f.iterdir()) for f in jobs.iterdir()}
            self.assertEqual({job: there.get(job) for job in ("look.1", "ready.1", "turned.1", "write3.1", "write1.1", "write2.1", "write3.2")},
                             {"look.1": None, "ready.1": None, "turned.1": None, "write3.1": None, "write1.1": ["in", "job.json", "lease", "out"], "write2.1": ["error-1", "in", "job.json"],
                              "write3.2": ["in", "job.json"]})
            self.assertEqual([e.item for e in self.ask.store.events(id, 0) if e.kind == "again"], ["poses/write3"])
        a = self.ask.until(id)  # now with a worker
        self.assertEqual((a.state, {r.state for r in of_phase(a, "training")}), ("second_yes", {"done"}))
        begun = {job.split(".", 2)[2] for job in job_list(self.data)}
        self.assertEqual({"look.1", "ready.1", "turned.1", "write3.1"} & begun, set())  # nothing that was finished began again
        self.assertLessEqual({"write1.1", "write2.1", "write3.2"}, begun)
