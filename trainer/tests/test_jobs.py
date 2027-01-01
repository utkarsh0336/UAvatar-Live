"""The plan, the money, one job, the worker and its lease. Nothing here needs a service."""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..contract import Avatar, Job, JobResult, Photo
from ..files import alone, write
from ..gpu import PLACES
from ..gpu.base import Machine, Order
from ..gpu.practice import Practice
from ..jobs import ledger
from ..jobs.plan import home, is_there, plan, seconds, there
from ..jobs.worker import Worker, free, is_open
from ..lists import load
from ..run_job import run
from ..service.overview import complete, of_phase
from ..settings import REPO
from ..video import read_clip, write_clip
from .helper import PYTHON, Folder

NOW = datetime.now(timezone.utc)


def avatar() -> Avatar:
    return complete(Avatar(id="noor-1", name="Noor", state="draft", look="woman", voice="calm", created=NOW, changed=NOW,
                           photos=[Photo(id="p1", place="head_front", file="photos/p1.jpg", size=(1024, 1024))]))


def a_job(step: str, item: str, kind: str, **more) -> Job:
    return Job(**{"id": f"noor-1.{step}.{item}.1", "avatar": "noor-1", "place": "practice", "kind": kind, "step": step, "item": item, "name": item, "attempt": 1, "memory_gb": 8, "minutes": 1} | more)


def finish(a: Avatar, job: Job, practice: bool = True) -> None:
    name, folder = home(job)
    r = next(r for r in getattr(a, name) if r.id == job.item)
    r.state, r.tries, r.practice, r.file = "done", job.attempt, practice, f"{folder}/try-{job.attempt:02d}/file.png"


def finish_all(a: Avatar, phase, practice: bool = True) -> list[Job]:
    """Does everything as soon as it can be done."""
    done = []
    while open_ := plan(a, phase, "practice"):
        ready = [job for job in open_ if there(a, "practice").issuperset(job.needs)]
        assert ready, [job.id for job in open_]
        for job in ready:
            assert all(job.inputs.values()), job
            finish(a, job, practice)
        done += ready
    return done


class ThePlan(unittest.TestCase):
    def test_what_is_needed_minus_what_is_there(self):
        a = avatar()
        before, check = a.model_dump_json(), plan(a, "checking", "practice")
        self.assertEqual([job.kind for job in check], ["picture.make"] * 26 + ["voice.make"] * 4)
        self.assertNotIn("head_front", [job.item for job in check])  # I uploaded it
        self.assertEqual((plan(a, "checking", "practice"), a.model_dump_json()), (check, before))  # the same question has the same answer and changes nothing
        finish(a, check[0])
        self.assertEqual([job.id for job in plan(a, "checking", "practice")], [job.id for job in check[1:]])
        failed = next(p for p in a.pictures if p.id == check[1].item)
        failed.state = "failed"  # waits until I say "go on"
        self.assertEqual([job.id for job in plan(a, "checking", "practice")], [job.id for job in check[2:]])

    def test_the_order_of_a_training(self):
        a = avatar()
        finish_all(a, "checking")
        jobs = plan(a, "training", "practice")
        self.assertEqual([job.item for job in jobs[:10]], ["look", "ready", "turned", "write1", "write2", "write3", "write4", "aside", "face", "voice_text"])
        self.assertEqual([job.item for job in jobs[10:22]], load("movements")["first_test"])  # with these twelve a short lesson works
        self.assertEqual((len(jobs), len({job.id for job in jobs}), jobs[-1].item), (110, 110, "lesson"))
        done = finish_all(a, "training")
        self.assertEqual(sorted(job.id for job in done), sorted(job.id for job in jobs))
        self.assertEqual(done[-1].item, "lesson")
        self.assertEqual({r.state for r in of_phase(complete(a), "training")}, {"done"})
        place = {f"{home(job)[0]}/{job.item}": i for i, job in enumerate(done)}
        for job in done:
            for need in job.needs:
                self.assertLess(place[need], place[f"{home(job)[0]}/{job.item}"], job.id)

    def test_again_is_a_new_try_that_knows_what_was_wrong(self):
        a = avatar()
        finish_all(a, "checking"), finish_all(a, "training")
        clip = next(m for m in a.movements if m.id == "write2_1")
        clip.state, clip.again = "waiting", "the hand shakes"
        job, = plan(a, "training", "practice")
        self.assertEqual((job.id, job.attempt, job.settings["wrong"], job.settings["seed"]), ("noor-1.movements.write2_1.2", 2, "the hand shakes", 2))
        self.assertEqual(job.inputs, {"first": "poses/write2/try-01/file.png", "last": "poses/write2/try-01/file.png", "front": "photos/p1.jpg"})  # my own front photo

    def test_only_a_clip_in_which_he_turns_gets_the_photos_from_the_side(self):
        a = avatar()
        finish_all(a, "checking"), finish_all(a, "training")
        jobs = {job.item: job for job in plan(a, "training", "desktop") if job.kind == "clip.make"}
        with_them = {item for item, job in jobs.items() if "turned_head" in job.inputs and "turned_body" in job.inputs}
        self.assertLessEqual({"to_board_1", "to_class_1", "back_1", "back_2", "go_to_board"}, with_them)
        self.assertEqual([item for item, job in jobs.items() if not {"front", "front_body"} <= set(job.inputs)], [])  # both photos from the front go to every clip
        self.assertFalse(with_them & {"wait_1", "talk_open", "listen_3", "ask_1", "write2_1", "up_2", "down_2", "step_aside", "point_2"})

    def test_a_stand_in_counts_only_in_practice_mode(self):
        a = avatar()
        finish_all(a, "checking"), finish_all(a, "training")
        self.assertEqual((plan(a, "training", "practice"), len(plan(a, "training", "desktop")), len(plan(a, "checking", "runpod"))), ([], 109, 30))  # without the look add-on (names.OPTIONAL)
        clip = plan(a, "training", "runpod")[10]
        self.assertEqual((clip.attempt, clip.minutes, plan(avatar(), "training", "practice")[10].minutes), (2, round(115 / 60, 2), round(4 * 115 / 60, 2)))
        first = plan(a, "training", "desktop")[0]
        finish(a, first, practice=False)
        made = next(r for r in a.poses if r.id == first.item)
        self.assertTrue(is_there(made, "desktop") and is_there(made, "practice"))

    def test_every_job_says_what_it_needs_in_words_for_this_avatar(self):
        a = avatar()
        for job in (*finish_all(a, "checking"), *finish_all(a, "training")):
            text = job.settings.get("text", "")
            self.assertNotRegex(text, r"[{}]|\bNone\b", job.id)
            self.assertRegex(job.id, r"^noor-1\.[a-z]+\.[a-z0-9_]+\.1$")
            if job.kind in ("picture.make", "pose.make", "clip.make"):
                self.assertGreater(len(text), 40, job.id)


class TheMoney(unittest.TestCase):
    def test_every_second_costs(self):
        self.assertAlmostEqual(ledger.rupees(Practice, 3600), 1.39 * load("costs")["rupees_per_dollar"])
        self.assertEqual(ledger.rupees(PLACES["desktop"], 3600), 0)
        self.assertAlmostEqual(ledger.rupees(Practice, ledger.most_seconds(Practice, 6, 300) + 6 * ledger.LAST_SECONDS), 300)
        self.assertEqual({ledger.most_seconds(Practice, 6, None), ledger.most_seconds(PLACES["desktop"], 1, 5)}, {float("inf")})

    def test_a_practice_job_stands_for_all_the_tries_of_a_clip(self):
        self.assertEqual([seconds(kind, place) for kind in ("clip.make", "pose.make") for place in ("practice", "runpod")], [460, 115, 60, 60])

    def test_the_estimate(self):
        a = avatar()
        finish_all(a, "checking")
        jobs = plan(a, "training", "practice")
        some = [ledger.estimate(Practice, n, jobs) for n in range(1, 9)]
        self.assertEqual([e.seconds for e in some], sorted((e.seconds for e in some), reverse=True))  # more machines are faster
        self.assertEqual([e.inr for e in some], sorted(e.inr for e in some))  # and cost a little more, because each one has to start
        self.assertLess(some[-1].inr, 1.3 * some[0].inr)
        self.assertTrue(all(0.19 < e.reserve_inr / e.inr < 0.21 for e in some))
        self.assertEqual(ledger.estimate(PLACES["desktop"], 1, jobs).inr, 0)

    def test_the_purse_never_gives_more_than_it_has(self):
        dice = random.Random(3)
        for _ in range(300):
            start, spent = dice.uniform(0, 9000), 0.0
            purse = ledger.Purse(start)
            for _ in range(40):
                some = dice.uniform(0, 900)
                spent += some * ledger.RESERVE if purse.take(some, then=dice.choice((0, 300))) else 0
            self.assertLessEqual(spent, start)


class OneJob(Folder):
    def job(self, item: str = "calm", kind: str = "voice.make", **more) -> Path:
        """The folder of one job, as the service makes it."""
        job = a_job("check", item, kind, **more)
        folder = self.data / "work/jobs" / job.id
        write(folder / "job.json", job.model_dump_json().encode())
        (folder / "in").mkdir()
        return folder

    def by_hand(self, folder: Path) -> subprocess.CompletedProcess:
        return subprocess.run([PYTHON, "-X", "utf8", "-m", "trainer.run_job", folder], cwd=REPO, env=os.environ | {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}, capture_output=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_one_command_does_one_job(self):
        folder = self.job()
        said = self.by_hand(folder)
        self.assertEqual((said.returncode, said.stderr), (0, ""))
        self.assertRegex(said.stdout, r"^Done in \d+\.\d s: voice\.wav$")
        result = JobResult.model_validate_json((folder / "result.json").read_bytes())
        self.assertEqual((result.error, result.practice, result.files, [f.name for f in (folder / "out").iterdir()]), ("", True, {"voice": "voice.wav"}, ["voice.wav"]))

    def test_what_breaks_is_told_in_one_sentence(self):
        folder = self.job("head_back", "picture.make", inputs={"head_front": "head_front.jpg"})
        (folder / "in/head_front.jpg").write_bytes(b"not a picture")
        (folder / "out").mkdir()
        (folder / "out/half.jpg").write_bytes(b"from a try that was broken off")
        said = self.by_hand(folder)
        self.assertEqual((said.returncode, said.stdout.count("\n"), list((folder / "out").iterdir())), (1, 1, []))
        self.assertRegex(json.loads((folder / "result.json").read_bytes())["error"], r"^\S.+\.$")

    def test_real_work_comes_later_and_says_so(self):
        folder = self.job()
        job = Job.model_validate_json((folder / "job.json").read_bytes())
        write(folder / "job.json", job.model_copy(update={"place": "desktop", "kind": "look.train"}).model_dump_json().encode())
        with unittest.mock.patch("traceback.print_exc"):
            self.assertIn("comes with a later prompt", run(folder).error)

    def test_a_clip_keeps_its_pictures(self):
        pictures = [np.full((96, 48, 3), (3 * i, 177, 64), np.uint8) for i in range(33)]
        write_clip(self.data / "clip.mp4", iter(pictures), (48, 96), 16)
        came = list(read_clip(self.data / "clip.mp4"))
        self.assertEqual((len(came), came[0].shape), (33, (96, 48, 3)))
        self.assertLess(max(np.abs(old.astype(int) - new).max() for old, new in zip(pictures, came)), 6)
        with self.assertRaisesRegex(RuntimeError, "^The clip could not be written: "):
            write_clip(self.data / "no/clip.mp4", iter(pictures), (48, 96), 16)

    # --- the lease ---
    def test_only_one_gets_a_job(self):
        for item in ("a", "b", "c"):
            self.job(item)
        jobs, got = sorted(f.name for f in (self.data / "work/jobs").iterdir()), []
        workers = [Worker(None) for _ in range(6)]
        begin = threading.Barrier(6)

        def take(worker: Worker) -> None:
            begin.wait()
            while job := worker.take(jobs, Machine("GPU 1")):
                got.append(job)

        threads = [threading.Thread(target=take, args=(w,)) for w in workers]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual(sorted(got), jobs)

    def test_a_lease_that_is_given_back_leaves_a_mark(self):
        folder, m, other = self.job(), Machine("GPU 1"), Machine("GPU 2")
        worker, jobs = Worker(None), ["noor-1.check.calm.1"]
        for times in (1, 2):
            m.job = worker.take(jobs, m)
            self.assertFalse(is_open(folder))
            other.job = m.job
            worker.give_back(other, "lost")  # it had this job once, but now somebody else has it
            self.assertFalse(is_open(folder))
            worker.give_back(m, "lost")
            self.assertTrue(is_open(folder) and (folder / f"lost-{times}").exists())
        free(folder, "lost")  # nobody has it: nothing happens
        self.assertEqual(sorted(f.name for f in folder.iterdir()), ["in", "job.json", "lost-1", "lost-2"])
        write(folder / "result.json", b"{}")
        self.assertEqual(worker.take(jobs, m), "")

    def test_there_is_only_one_worker(self):
        lock = self.data / "work/worker.lock"
        code = "import sys, time\nfrom pathlib import Path\nfrom trainer.files import alone\nwith alone(Path(sys.argv[1])):\n    print('in', flush=True)\n    time.sleep(60)"
        env = os.environ | {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
        (self.data / "work").mkdir()
        with subprocess.Popen([PYTHON, "-c", code, lock], cwd=REPO, env=env, stdout=subprocess.PIPE) as first:
            self.assertEqual(first.stdout.readline().strip(), b"in")
            came = []

            def second() -> None:
                with alone(lock):
                    came.append(time.monotonic())

            waiting = threading.Thread(target=second)
            waiting.start()
            time.sleep(0.4)
            self.assertEqual(came, [])
            first.kill()  # however it ends, the system gives the lock free
            waiting.join(10)
            self.assertEqual(len(came), 1)


class TheMachines(Folder):
    """Practice mode without a service: machines, their clock and my limit."""

    def setUp(self) -> None:
        super().setUp()
        (self.data / "work/now").mkdir(parents=True)
        quick = unittest.mock.patch.dict(os.environ, TRAINER_PRACTICE_PACE="0.001")
        quick.start()
        self.addCleanup(quick.stop)

    def jobs(self, many: int, minutes: float) -> list[str]:
        for i in range(many):
            job = a_job("look", str(i), "look.train", minutes=minutes)
            write(self.data / "work/jobs" / job.id / "job.json", job.model_dump_json().encode())
            (self.data / "work/jobs" / job.id / "in").mkdir()
        return [f"noor-1.look.{i}.1" for i in range(many)]

    def order(self, jobs: list[str], **more) -> Order:
        return Order(**{"run": "noor-1/0", "place": "practice", "jobs": jobs, "machines": 3, "most": float("inf"), "idle": 300, "expected": 9000, "many": len(jobs)} | more)

    def work(self, order: Order, rounds: int = 3000) -> Practice:
        """The loop of the worker. What is finished is taken off the list, as the service does it."""
        worker, place = Worker(None), Practice(order)
        self.addCleanup(place.close)
        for _ in range(rounds):
            worker.look(place)
            order.jobs = [id for id in order.jobs if not (self.data / "work/jobs" / id / "result.json").exists()]
            if place.machines and all(m.state in ("ended", "lost") for m in place.machines):
                break
            time.sleep(0.001)
        return place

    def test_machines_start_work_wait_and_end(self):
        jobs = self.jobs(9, 10)
        place = self.work(self.order(jobs))
        self.assertEqual([m.state for m in place.machines], ["ended"] * 3)
        self.assertTrue(all((self.data / "work/jobs" / id / "result.json").exists() for id in jobs))
        for m in place.machines:
            self.assertGreaterEqual(m.paid, 600 + 3 * 600 * 0.85 + 300)  # the start, about three jobs, and the wait at the end: everything costs
        self.assertAlmostEqual(place.seconds, max(m.paid for m in place.machines), 3)

    def test_the_limit_is_a_wall_also_in_the_middle_of_a_job(self):
        jobs = self.jobs(9, 10)
        place = self.work(self.order(jobs, most=3500))
        self.assertAlmostEqual(sum(m.paid for m in place.machines), 3500, 1)
        self.assertLessEqual(sum(m.paid for m in place.machines), 3500 + 1e-6)
        begun = [id for id in jobs if (self.data / "work/jobs" / id / "lost-1").exists()]
        self.assertTrue(begun)
        self.assertTrue(all(is_open(self.data / "work/jobs" / id) for id in begun))  # free again

    def test_the_clock_waits_for_a_slow_drawing(self):
        """A slow PC takes longer but does not cost more rupees."""
        jobs, really = self.jobs(3, 10), run

        def slow(folder: Path):
            time.sleep(0.3)
            return really(folder)

        with unittest.mock.patch("trainer.run_job.run", slow):
            place = self.work(self.order(jobs, idle=0))
        self.assertLess(max(m.paid for m in place.machines), 600 + 600 * 1.15 + 1)
