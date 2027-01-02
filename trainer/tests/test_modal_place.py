"""The rented card behind the button, with the Modal of tests/fake_modal: start, look, give, fetch, stop, the limit, and every way in which it can break off.
It proves the way, not the work of a card: every job is done by its stand-in."""
from __future__ import annotations

import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from ..contract import Job, JobResult
from ..files import write
from ..gpu import card, cloud, modal_place
from ..gpu.base import Order
from ..gpu.modal_place import Modal
from .helper import Folder, Programs, WithService
from .modal_here import KILL, ModalHere


class AtModal(ModalHere, WithService):
    """Service, worker and card, as the button uses them."""

    def use(self, folder) -> None:
        super().use(folder)
        change = mock.patch.dict(os.environ, self.modal_env(folder))
        change.start()
        self.addCleanup(change.stop)

    def train(self, id: str, limit: float = 300) -> None:
        self.ask("train", id, json={"place": "modal", "gpus": 1, "limit_inr": limit})

    def test_clips_a_pose_and_the_voice_on_two_cards_one_after_the_other(self) -> None:
        id = self.ask.checked()
        self.almost(id, "write3", "wait_1", "write2_1", "lesson")
        place = next(p for p in self.ask("places") if p["id"] == "modal")
        self.assertEqual((place["ready"], place["most_gpus"], place["needs_limit"]), (True, 1, True), place)
        self.train(id)
        a = self.ask.until(id)
        self.assertEqual((a.state, a.costs[-1].end), ("second_yes", "done"), f"{a.problem} {self.logs()}")
        self.assertEqual([c["function"] for c in self.calls()], ["card", "voice_card"])
        self.quiet()
        self.assertEqual((len(self.made()), len(set(self.made()))), (4, 4), self.made())
        self.assertTrue(all(r.practice for r in (*a.poses, *a.movements, *a.others)), "what a stand-in made says so, also from a real place")
        self.assertGreater(a.costs[-1].inr, 0)
        lines = self.book()
        self.assertEqual([(e["step"], e["word"], e["who"]) for e in lines], [("button", "card", id), ("button", "voice_card", id)])
        self.assertTrue(all(0 < e["dollars"] < e["reserved"] for e in lines), lines)
        self.wait(lambda: not [f for f in self.volume() if "/done/" in f or "/jobs/" in f], say="what was fetched lies still at Modal")
        # and when the avatar goes, nothing of it stays there
        self.ask("delete", id, json={"name": "Noor"})
        self.wait(lambda: not [f for f in self.volume() if f.startswith(f"runs/button-{id}/")], say="something of a deleted avatar lies at Modal")

    def test_from_the_first_yes_to_ready_at_a_rented_place(self) -> None:
        """Every kind of job that a training has, the turn that is another one backwards, and my second yes. With stand-ins: it proves the way to "ready", not his look."""
        id = self.ask.checked()
        self.almost(id, "ready", "to_board_1", "to_class_1", "up_2", "down_2", "smile", "voice_text", "voice_addon", "voice_test", "lips", "lesson")
        self.train(id, 400)
        a = self.ask.until(id, seconds=180)
        self.assertEqual((a.state, a.costs[-1].end), ("second_yes", "done"), f"{a.problem} {self.logs()}")
        self.assertEqual([r.id for name in ("poses", "movements", "expressions", "others") for r in getattr(a, name) if r.state != "done"], [])
        self.assertEqual(self.ask.judge(id)["state"], "ready")
        self.quiet()
        made = [job.split(".", 1)[1].rsplit("-", 1)[0] for job in self.made()]
        self.assertEqual(sorted(made), sorted(set(made)))
        self.assertLessEqual(len(self.calls()), 4, [c["function"] for c in self.calls()])  # each change of the card is paid: two kinds of card, and they change as seldom as the jobs allow
        self.assertEqual({job.split(".")[1] for job in made}, {"ready", "to_board_1", "to_class_1", "up_2", "down_2", "smile", "voice_text", "voice_addon", "voice_test", "lips", "lesson"})

    def test_without_a_limit_a_key_or_a_wall_nothing_starts(self) -> None:
        id = self.ask.checked()
        self.almost(id, "write3")
        with self.refused(409, "never starts without your limit"):
            self.ask("train", id, json={"place": "modal", "gpus": 1})
        with self.refused(409, "may cost ₹500"):
            self.train(id, 501)
        (self.data / "trainer.toml").write_text("", "utf-8")
        self.assertIn("limit in rupees", Modal.why_not())
        with mock.patch.dict(os.environ, TRAINER_KEYS="memory"):
            self.assertIn("key of Modal", Modal.why_not())
        (self.private / "walls.json").write_text((self.private / "walls.json").read_text("utf-8").replace(time.strftime("%Y-%m"), "2026-12"), "utf-8")
        self.assertIn("were given for 2026-12", Modal.why_not())
        self.assertEqual(self.calls(), [])


class Direct(ModalHere, Folder):
    """The place alone, as the worker uses it."""

    def setUp(self) -> None:
        super().setUp()
        change = mock.patch.dict(os.environ, self.modal_env(self.data))
        change.start()
        self.addCleanup(change.stop)
        for at in (mock.patch.object(modal_place, "LOOK", 0.05), mock.patch.object(modal_place, "STALE", 1.0)):
            at.start()
            self.addCleanup(at.stop)
        (self.data / "work/now").mkdir(parents=True)
        self.jobs = self.data / "work/jobs"

    def job(self, item: str, kind: str = "pose.make", n: int = 1) -> Path:
        folder = self.jobs / f"noa.look.{item}.{n}"
        (folder / "in").mkdir(parents=True)
        out = io.BytesIO()
        Image.new("RGB", (300, 400), (100 + len(item), 90, 80)).save(out, "PNG")
        (folder / "in/base.png").write_bytes(out.getvalue())
        voice = kind.startswith("voice")
        write(folder / "job.json", Job(id=folder.name, avatar="noa", place="modal", kind=kind, step="voice" if voice else "look", item=item, name=item, attempt=n, needs=[], inputs={} if voice else {"base": "base.png"},
                                       settings={}, memory_gb=8, minutes=1).model_dump_json().encode())
        return folder

    def place(self, *jobs: Path, most: float = 4000) -> Modal:
        place = Modal(Order("noa/0", "modal", [j.name for j in jobs], 1, most, 300, 600, len(jobs)))
        self.addCleanup(place.close)
        place.start()
        return place

    def until(self, place: Modal, *states: str, seconds: float = 40):
        end = time.monotonic() + seconds
        while (m := place.look()[-1]).state not in states and not m.end:
            assert time.monotonic() < end, f"{m} {self.calls()} {self.logs()}"
            time.sleep(0.01)
        return m

    def all_of_them(self, place: Modal, *jobs: Path, seconds: float = 60) -> None:
        """As the worker does it: a machine that is lost is followed by another one, and its job is free again."""
        end, has = time.monotonic() + seconds, place.look()[-1].job
        while not all((j / "result.json").is_file() for j in jobs):
            assert time.monotonic() < end, f"{place.look()[-1]} {self.calls()} {self.logs()}"
            m = place.look()[-1]
            if m.state == "finished":
                self.fetched(place, m, self.jobs / has)
            elif m.state == "lost":
                place.start()
            elif m.state == "free" and (open_ := [j for j in jobs if not (j / "result.json").is_file()]):
                has = open_[0].name
                place.give(m, open_[0])
            time.sleep(0.01)

    def one(self, place: Modal, job: Path) -> JobResult:
        m = self.until(place, "free")
        place.give(m, job)
        self.until(place, "finished")
        return self.fetched(place, m, job)

    def fetched(self, place: Modal, m, job: Path) -> JobResult:
        """As the worker does it: the result is written last, and then the books have it."""
        result = place.fetch(m, job)
        write(job / "result.json", result.model_dump_json().encode())
        return result

    def test_it_dies_in_the_middle_and_what_was_finished_is_not_paid_again(self) -> None:
        one, two = self.job("write2"), self.job("write3")
        place = self.place(one, two)
        m = self.until(place, "free")
        self.assertEqual((self.calls(), m.paid), ([], 0), "without a job no card starts")
        place.give(m, one)
        self.wait(lambda: any("/done/" in f and f.endswith("ready.json") for f in self.volume()))
        self.kill(self.working()[0])  # it is finished there, and the card dies before this PC has it
        self.all_of_them(place, one, two)
        self.assertTrue((one / "out/pose.png").is_file())
        self.assertEqual(sorted(set(self.made())), sorted(self.made()), f"one job was made twice: {self.twice()}")
        self.assertEqual(len(self.made()), 2)
        place.stop(place.look()[-1])
        self.quiet()

    def test_a_card_that_dies_with_a_job_is_lost_and_the_next_one_takes_the_job(self) -> None:
        job = self.job("write2")
        self.faults(start=0.3)
        place = self.place(job)
        place.give(self.until(place, "free"), job)
        self.wait(lambda: any(c["state"] == "running" for c in self.calls()))
        self.kill(self.working()[0])
        self.assertEqual(self.until(place, "lost", "finished").state, "lost", self.made())
        self.faults()
        place.start()
        self.all_of_them(place, job)
        self.assertEqual(len(self.calls()), 2)
        self.assertTrue(all(not e["open"] for e in self.book()[:1]), "the line of the card that died is settled before the next one starts")

    def test_half_a_file_late_answers_and_no_line(self) -> None:
        job = self.job("write2")
        place = self.place(job)
        m = self.until(place, "free")
        self.faults(half=2, late=0.1)
        place.give(m, job)
        self.until(place, "finished")
        self.faults(offline=True)  # the line goes while this PC has it already
        self.assertEqual(self.fetched(place, m, job).error, "")
        with Image.open(job / "out/pose.png") as p:
            p.load()
        later = self.job("write3")
        place.order.jobs = [later.name]
        place.give(self.until(place, "free"), later)
        self.wait(lambda: "does not answer" in place.look()[-1].waits)
        self.faults()
        self.until(place, "finished")
        self.assertEqual((place.look()[-1].waits, len(self.calls())), ("", 1))

    def test_what_is_said_to_be_done_but_lies_there_a_moment_later_is_still_fetched(self) -> None:
        """1 January 2027: the card had said "done", its files came with the next writing of the Volume, and the PC never looked again until the card had stood idle for its whole time."""
        place, folder = self.place(), self.job("write1")
        late, real = [True] * 4, Modal._done

        def done(self_, key):
            if self_.state.get("done") and late:
                late.pop()
                return False
            return real(self_, key)

        with mock.patch.object(Modal, "_done", done):
            place.give(self.until(place, "free"), folder)
            m = self.until(place, "finished", seconds=30)
        self.assertEqual((late, place.fetch(m, folder).error), ([], ""))
        self.assertEqual(len(self.calls()), 1)

    def test_the_card_is_changed_as_seldom_as_possible(self) -> None:
        place = self.place()
        look, voice, film = (self.job("write1"), self.job("text", "voice.make"), self.job("write2"))
        ids = [voice.name, look.name, film.name]
        self.assertEqual(place.next(ids, self.jobs), ids, "without a card the order of the service counts")
        place.give(self.until(place, "free"), look)
        place.fetch(self.until(place, "finished"), look)
        self.assertEqual(place.next(ids, self.jobs), [look.name, film.name, voice.name])
        write(film / "result.json", b"{}")  # done: it still stands in the order of the service
        ids.remove(look.name)
        m = self.until(place, "free")
        m.idle = 0
        self.assertEqual(place.next(ids, self.jobs), [], "the next picture may come in a moment")
        m.idle = 1000
        self.assertEqual(place.next(ids, self.jobs), [voice.name])

    def test_no_card_is_free(self) -> None:
        job = self.job("write2")
        self.faults(full=True)
        place = self.place(job)
        m = self.until(place, "free")
        place.give(m, job)
        self.wait(lambda: "No card is free" in place.look()[-1].waits)
        self.assertEqual(place.look()[-1].paid, 0, "waiting costs nothing")
        self.faults()
        self.until(place, "finished")
        self.assertEqual(place.look()[-1].waits, "")

    def test_the_limit_ends_the_card_by_itself(self) -> None:
        job = self.job("write2")
        place = self.place(job, most=200)
        place.give(self.until(place, "free"), job)
        m = self.until(place, "finished")
        self.assertEqual((m.end, m.problem, self.calls()), ("limit", "", []), "less than two minutes of work are left: it does not start")
        rich = self.place(job, most=10**9)
        rich.give(self.until(rich, "free"), job)
        self.until(rich, "finished")
        room = cloud.seconds_for(30.0, cloud.per_hour(cloud.rates(), gpu=False))
        self.assertLessEqual(self.calls()[0]["options"]["timeout"], room + 60, "never more than the month allows, whatever the button says")
        self.assertEqual(self.calls()[0]["args"][1], self.calls()[0]["options"]["timeout"] - 60)

    def test_the_month_is_used_up(self) -> None:
        self.faults(bill=29.999)
        job = self.job("write2")
        place = self.place(job)
        place.give(self.until(place, "free"), job)
        m = self.until(place, "finished")
        self.assertEqual((m.end, self.calls()), ("limit", []))
        self.assertIn("limit of this month", m.problem)

    def test_a_job_that_changed_is_another_one_and_one_that_broke_is_made_again(self) -> None:
        job = self.job("write2")
        place = self.place(job)
        self.one(place, job)
        first = card.key_of(job)
        again = self.job("write2", n=2)  # the same order, the second try: it is made, not taken from the first
        self.assertNotEqual(card.key_of(again), first)
        (again / "in/base.png").write_bytes(b"no picture")
        broke = self.one(place, again)
        self.assertTrue(broke.error)
        (again / "result.json").rename(again / "error-1")
        place.sent.clear()  # another worker, which does not know that it was sent before
        self.assertTrue(self.one(place, again).error)  # not the old answer: it really ran once more
        self.assertEqual(len([line for f in (self.home / "volumes/uavatar-work/runs").glob("*/log.txt") for line in f.read_text("utf-8").splitlines() if line.split(" ", 1)[1].startswith("noa.look.write2.2")]), 2)
        self.assertEqual(len(self.calls()), 1, "all on one card")

    def test_stop_ends_it_at_once_also_when_this_program_ends(self) -> None:
        job = self.job("write2")
        self.faults(start=0.2)
        place = self.place(job)
        place.give(m := self.until(place, "free"), job)
        self.wait(lambda: any(c["state"] == "running" for c in self.calls()))
        place.stop(m)
        self.quiet()
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("app stop", (self.home / "words.txt").read_text("utf-8"))

    def test_somebody_elses_app_does_not_stop_a_start_and_is_never_stopped(self) -> None:
        write(self.home / "apps/ap-class.json", {"app_id": "ap-class", "description": "uavatar-live", "state": "deployed", "other": True})
        said = cloud.proof(tries=1, volumes=False)
        self.assertEqual((said["nothing_runs"], said["ours_run"]), (False, False))
        job = self.job("write2")
        place = self.place(job)
        self.one(place, job)
        place.stop(place.look()[-1])
        self.quiet()
        self.assertEqual(json.loads((self.home / "apps/ap-class.json").read_text("utf-8"))["state"], "deployed")

    def test_two_avatars_one_card(self) -> None:
        one, two = self.job("write2"), self.job("write3")
        first = self.place(one)
        first.give(self.until(first, "free"), one)
        second = Modal(Order("eitan/0", "modal", [two.name], 1, 4000, 300, 60, 1))
        self.addCleanup(second.close)
        second.start()
        self.wait(lambda: "comes after it" in second.look()[-1].waits)
        self.until(first, "finished")
        self.fetched(first, first.look()[-1], one)
        first.stop(first.look()[-1])
        self.one(second, two)
        self.assertEqual(len(self.working()), 1)


class WhatTheCardDoes(unittest.TestCase):
    def test_every_kind_has_one_machine(self) -> None:
        from ..steps import REAL

        self.assertEqual({kind for kind in REAL if not card.machine_for(kind)}, set())
        self.assertEqual(sum(len(kinds) for kinds in card.TAKES.values()), len({k for kinds in card.TAKES.values() for k in kinds}))


class TheStateOfTheCard(unittest.TestCase):
    def test_two_who_write_it_at_once_never_leave_a_file_of_both(self) -> None:
        """The card tells its state from its work and from a thread beside it. Both wrote into one side file: now and then the PC read "Extra data" and ended a run that was well."""
        with tempfile.TemporaryDirectory() as room:
            file, ends, faults = Path(room) / "state-1.json", threading.Event(), []

            def writes(said: dict) -> None:
                while not ends.is_set():
                    try:
                        card.put(file, said)
                    except FileNotFoundError as e:  # the other one took the side file away
                        faults.append(e)
                    except PermissionError:  # Windows, while it is read: the next time takes it along
                        pass

            both = [threading.Thread(target=writes, args=({"state": "x" * n},)) for n in (20, 4000)]
            for t in both:
                t.start()
            until = time.monotonic() + 1.5
            while time.monotonic() < until:
                try:
                    json.loads(file.read_text("utf-8"))
                except ValueError as e:
                    faults.append(e)
                except OSError:
                    pass
            ends.set()
            for t in both:
                t.join(10)
            self.assertEqual(faults, [])


class Killed(ModalHere, Programs):
    """The power goes at home while the card works."""

    def setUp(self) -> None:
        super().setUp()
        self.env |= self.modal_env(self.data)

    def worker(self) -> int:
        end = time.monotonic() + 90  # as long as the waiting beside it (helper.until): a slow PC needs more than 20 s from the start of the service to the first job
        while time.monotonic() < end:
            for lease in (self.data / "work/jobs").glob("*/lease"):
                try:
                    return json.loads(lease.read_text())["worker"]
                except (OSError, ValueError):
                    continue
            time.sleep(0.005)
        raise AssertionError("no job is at work")

    def test_service_worker_and_card_die_at_three_moments(self) -> None:
        service, ask = self.started()
        id = ask.new()
        ask.send(id, "head_front")
        ask("check", id, json={"place": "modal", "limit_inr": 400})

        def die(service, ask, with_card: bool):
            worker = self.worker()
            os.kill(worker, KILL)
            service.kill()
            service.wait()
            if with_card:
                for c in self.working():
                    self.kill(c)
            before = json.loads((self.data / "avatars" / id / "avatar.json").read_text("utf-8"))
            time.sleep(1.0)
            service, ask = self.started()
            self.assertEqual(ask.avatar(id).state, before["state"])
            return service, ask

        def until(ask, *what, seconds: float = 120):
            try:
                return ask.until(id, *what, seconds=seconds)
            except AssertionError as e:
                raise AssertionError(f"{e} {(self.private / 'card.json').read_text('utf-8') if (self.private / 'card.json').is_file() else 'no card.json'} {self.calls()} {self.logs()}") from None

        ready = lambda n: lambda a: a.state != "checking" or sum(r.state == "done" for r in a.pictures) >= n  # noqa: E731
        self.wait(lambda: self.working(), say="no card")
        service, ask = die(service, ask, False)  # the card has just been asked for
        until(ask, ready(5))
        service, ask = die(service, ask, False)  # it works on while nobody is there
        until(ask, ready(12))
        service, ask = die(service, ask, True)  # everything at once
        a = until(ask)
        self.assertEqual((a.state, a.costs[-1].end, len(a.costs)), ("first_yes", "done", 1), f"{a.problem} {self.logs()}")
        made = self.made()
        self.assertEqual(sorted(made), sorted(set(made)), f"a job was paid twice: {self.twice()}")
        self.quiet()
        seconds = sum(c["ended"] - c["began"] for c in self.calls() if c.get("began"))
        self.assertLess(seconds - 5, a.costs[-1].gpu_seconds, "less was counted than the cards have worked")

    def test_a_card_that_nobody_needs_any_more_is_stopped_at_the_next_start(self) -> None:
        service, ask = self.started()
        id = ask.new()
        ask.send(id, "head_front")
        ask("check", id, json={"place": "modal", "limit_inr": 400})
        self.wait(lambda: any(c["state"] == "running" for c in self.calls()))
        os.kill(self.worker(), KILL)
        service.kill()
        service.wait()
        self.assertTrue(self.working())
        file = self.data / "avatars" / id / "avatar.json"
        said = json.loads(file.read_text("utf-8"))
        said["state"] = "stopped"
        file.write_text(json.dumps(said), "utf-8")
        for f in self.data.glob("index.sqlite*"):
            f.unlink()
        self.started()
        self.quiet()
