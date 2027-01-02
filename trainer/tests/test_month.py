"""The book of the rented card over the end of a month: what was done stays done, the old book stays byte for byte, and only the money begins at zero. A made December, no cloud."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from datetime import datetime as real
from pathlib import Path
from unittest import mock

from ..gpu import cloud, prompt14

WALLS = {"month": 30.0, "steps": {"a": 2.0, "b": 8.0, "c": 6.0, "d": 7.0, "e": 3.0, "f": 2.0}, "practice": 2.0, "for": "2027-01"}  # made up
RATES = {"gpu": 3.39, "cpu": 0.0473, "memory": 0.008, "storage": 0.09}
QUIET = {"nothing_runs": True, "apps_running": [], "containers": 0}


class January(real):
    """The clock of this PC on 4 January 2027."""

    at = real(2027, 1, 4, 10, 30)

    @classmethod
    def now(cls, tz=None):
        return cls.at


def december() -> dict:
    done = lambda *ids: {"result": {id: "done in 200 s" for id in ids}}  # noqa: E731
    line = lambda step, word, run, dollars, **more: {"id": f"{step}-{word}-1", "step": step, "word": word, "run": run, "dollars": dollars, "open": False, "stored": 0.0} | more  # noqa: E731
    return {"month": "2026-12", "start": 0.2, "steps": [
        line("a", "jobs", "a-clip", 0.3, answer=done("01-back_2")), line("b", "jobs", "b-twelve", 2.3, answer=done("01-wait_1", "02-up_2")), line("c", "measure", "c-live", 1.8),
        line("d", "jobs", "d1-again", 3.7, clips=["up_2"], answer=done("01-up_2"))],
        "practice": [{"id": "practice-fill-1", "word": "fill", "what": "fill clips-full, pictures", "began": "2026-12-27 01:00:00", "dollars": 0.4, "open": False},
                     {"id": "practice-jobs-1", "word": "jobs", "began": "2026-12-27 02:00:00", "dollars": 0.1, "open": False}],
        "judged": {"b": "good", "c": "bad"}, "chosen": {"up_2": "d1-again as try-04"}, "chosen_from_b": True, "deleted": {"apt": "2026-12-29 10:00:00"}}


class SomebodyReads(unittest.TestCase):
    def test_the_book_of_the_money_is_written_also_while_a_page_reads_it(self) -> None:
        """Windows lets nobody replace a file that is open. Another copy of the service looks at the book all the time, and no cost may get lost by that."""
        with tempfile.TemporaryDirectory() as place, mock.patch.object(cloud, "folder", return_value=Path(place)):
            cloud._save({"start": 1.0})
            reader = open(Path(place) / "ledger.json", encoding="utf-8")
            threading.Timer(0.3, reader.close).start()
            cloud._save({"start": 2.0})
            self.assertEqual(json.loads((Path(place) / "ledger.json").read_text("utf-8")), {"start": 2.0})


    def test_two_copies_of_the_service_write_the_book_in_the_same_moment(self) -> None:
        with tempfile.TemporaryDirectory() as place, mock.patch.object(cloud, "folder", return_value=Path(place)):
            wrong: list[str] = []

            def many(n: int) -> None:
                try:
                    for _ in range(25):
                        cloud._save({"start": float(n)})
                except OSError as e:
                    wrong.append(str(e))

            both = [threading.Thread(target=many, args=(n,)) for n in (1, 2)]
            [t.start() for t in both], [t.join() for t in both]
            self.assertEqual(wrong, [])
            self.assertEqual([f.name for f in Path(place).iterdir()], ["ledger.json"])

    def test_what_another_copy_began_while_the_bill_was_asked_is_not_written_over(self) -> None:
        """The first day of a month: both open the new book, and one of them has a card running in it already."""
        with tempfile.TemporaryDirectory() as place, mock.patch.object(cloud, "folder", return_value=Path(place)):
            other = {"month": cloud.this_month(), "start": 0.0, "steps": [{"step": "x", "open": True}], "practice": []}
            with mock.patch.object(cloud, "bill", side_effect=lambda: cloud._save(other) or 0.0):
                self.assertEqual(cloud.ledger(), other)
            self.assertEqual(json.loads((Path(place) / "ledger.json").read_text("utf-8")), other)


class TheMonthChanges(unittest.TestCase):
    def setUp(self) -> None:
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)
        (self.folder / "walls.json").write_text(json.dumps(WALLS), "utf-8")
        for change in (mock.patch.object(cloud, "folder", return_value=self.folder), mock.patch.object(cloud, "log"), mock.patch.object(cloud, "datetime", January),
                       mock.patch.dict(os.environ, TRAINER_MODAL_WALLS=""), mock.patch.object(cloud, "bill", return_value=0.0), mock.patch.object(cloud, "rates", return_value=RATES),
                       mock.patch.object(cloud, "bill_parts", return_value={"all": 0.0, "volumes": 0.0, "volumes_given_back": 0.0}),
                       mock.patch.object(cloud, "proof", return_value=QUIET), mock.patch.object(cloud, "stop_all", return_value=[])):
            change.start()
            self.addCleanup(change.stop)
        self.old = json.dumps(december(), indent=3).encode() + b"\n"  # written in another way than ours: byte for byte means byte for byte
        (self.folder / "ledger.json").write_bytes(self.old)

    def test_the_old_book_stays_and_everything_but_the_money_goes_on(self) -> None:
        book = cloud.ledger()
        self.assertEqual((self.folder / "ledger-2026-12.json").read_bytes(), self.old)
        self.assertEqual((book["month"], cloud.counted(book), cloud.spent(book)), ("2027-01", 0.0, 0.0))
        self.assertEqual([(s["step"], s["run"], s["dollars"], s["paid"], s["month"]) for s in book["steps"]],
                         [("a", "a-clip", 0.0, 0.3, "2026-12"), ("b", "b-twelve", 0.0, 2.3, "2026-12"), ("c", "c-live", 0.0, 1.8, "2026-12"), ("d", "d1-again", 0.0, 3.7, "2026-12")])
        for kept in ("judged", "chosen", "chosen_from_b", "deleted"):
            self.assertEqual(book[kept], december()[kept])
        self.assertEqual([p["word"] for p in book["practice"]], ["fill"])  # what lies on the Volumes; the practice of December stays in December's book
        self.assertEqual(set(cloud.stored_since(book)), {"wan", "rest", "work"})
        self.assertEqual(json.loads((self.folder / "ledger.json").read_text("utf-8")), book)
        self.assertEqual(cloud.ledger(), book)  # asked again: the same book, and no second old one
        self.assertEqual(sorted(f.name for f in self.folder.glob("ledger*")), ["ledger-2026-12.json", "ledger.json"])

    def test_d_e_and_f_may_begin_and_a_to_c_are_not_paid_again(self) -> None:
        book = cloud.ledger()
        for step in ("a", "b", "c"):
            self.assertIn("does not run again", cloud.in_order(book, step))
        for step in ("d", "f"):
            self.assertEqual(cloud.in_order(book, step), "")
            self.assertGreater(cloud.wall(step, 0.0, book, word="jobs"), 0)
        self.assertEqual(cloud.wall("d", 0.0, book), 7.0)  # its own wall: what December's steps left over was December's
        self.assertEqual(cloud.wall("e", 0.0, book), 0.0)  # the judges said "bad": that stays too

    def test_a_run_through_the_end_of_the_month_keeps_its_wall(self) -> None:
        book = december()
        book["steps"].append({"id": "f-voices-1", "step": "f", "word": "voices", "run": "f-voice-20261231", "call": "1231-2350", "began": "2026-12-31 23:50:00", "deadline_s": 1800,
                              "hourly": 3.96, "dollars": 2.0, "reserved": 2.0, "open": True, "stored": 0.0})
        (self.folder / "ledger.json").write_text(json.dumps(book), "utf-8")
        new = cloud.ledger()
        self.assertEqual((new["steps"][-1]["dollars"], cloud.counted(new)), (2.0, 2.0))
        self.assertEqual(cloud.run_name("f-voice", "f", "voices"), "f-voice-20261231")  # it is the same run: it goes on and is not made twice
        with mock.patch.object(cloud, "run_app", return_value={"text": json.dumps({"seconds": 600})}):
            self.assertIsNone(cloud._before_a_start(new, "f", "voices"))  # nothing runs any more: settled from its watch
        line = cloud.ledger()["steps"][-1]
        self.assertEqual((line["open"], round(line["dollars"], 2)), (False, round(780 / 3600 * 3.96, 2)))

    def test_the_name_of_a_run_holds_its_day_and_an_unfinished_one_goes_on(self) -> None:
        self.assertEqual(cloud.run_name("d-again", "d", "jobs", ["up_2"]), "d-again-20270104")  # December's d1-again is finished and another one
        book = cloud.ledger()
        broken = {"step": "d", "word": "jobs", "run": "d-again-20270103", "clips": ["up_2", "point_2"], "dollars": 1.0, "open": False,
                  "answer": {"result": {"01-up_2": "done in 300 s", "02-point_2": "not begun: the wall of this step"}}}
        book["steps"].append(broken)
        cloud._save(book)
        self.assertEqual(cloud.run_name("d-again", "d", "jobs", ["point_2", "up_2"]), "d-again-20270103")
        self.assertEqual(cloud.run_name("d-again", "d", "jobs", ["talk_open"]), "d-again-20270104")  # other clips: another run
        self.assertEqual(len(cloud.rounds(book)), 2)
        self.assertEqual(cloud.wall("d", 0.0, book, word="jobs"), 0.0)  # both rounds were begun
        self.assertGreater(cloud.wall("d", 0.0, book, word="jobs", run="d-again-20270103"), 0)  # but the one that broke off may go on
        broken["answer"]["result"]["02-point_2"] = "done in 310 s"
        broken["run"] = "d-again-20270104"
        cloud._save(book)
        self.assertEqual(cloud.run_name("d-again", "d", "jobs", ["point_2", "up_2"]), "d-again-20270104-2")

    def test_nothing_is_lost_when_modal_does_not_answer_or_the_clock_is_wrong(self) -> None:
        with mock.patch.object(cloud, "bill", side_effect=cloud.Refused("no answer")), self.assertRaises(cloud.Refused):
            cloud.ledger()
        self.assertEqual((self.folder / "ledger.json").read_bytes(), self.old)
        cloud.ledger()
        new = (self.folder / "ledger.json").read_bytes()
        with mock.patch.object(January, "at", real(2026, 12, 4)), self.assertRaisesRegex(cloud.Refused, "clock"):
            cloud.ledger()
        self.assertEqual((self.folder / "ledger.json").read_bytes(), new)
        (self.folder / "ledger.json").write_text('{"month": "2027-01", "steps": [')
        with self.assertRaisesRegex(cloud.Refused, "cannot be read"):
            cloud.ledger()
        self.assertEqual((self.folder / "ledger.json").read_text(), '{"month": "2027-01", "steps": [')

    def test_another_old_book_of_the_same_month_is_never_written_over(self) -> None:
        (self.folder / "ledger-2026-12.json").write_text("the copy that the owner made by hand")
        cloud.ledger()
        self.assertEqual((self.folder / "ledger-2026-12.json").read_text(), "the copy that the owner made by hand")
        self.assertEqual((self.folder / "ledger-2026-12-2.json").read_bytes(), self.old)

    def test_limits_of_december_are_none_for_january(self) -> None:
        with mock.patch.object(cloud, "run_app") as started:
            for month in ("2026-12", "2027-02"):
                (self.folder / "walls.json").write_text(json.dumps(WALLS | {"for": month}), "utf-8")
                with self.assertRaisesRegex(cloud.Refused, "given again"):
                    cloud.gpu_step("f", "voices", {"run": "f-voice-20270104"}, lambda _: None)
                with self.assertRaisesRegex(cloud.Refused, "given again"):
                    cloud.cpu_step("practice", "jobs", {"run": "practice-clips"}, lambda _: None)
        started.assert_not_called()
        without = {k: v for k, v in WALLS.items() if k != "for"}
        (self.folder / "walls.json").write_text(json.dumps(without), "utf-8")
        os.utime(self.folder / "walls.json", (real(2026, 12, 20).timestamp(),) * 2)  # no month in it: the day on which it was written counts
        self.assertEqual(cloud.walls()["FOR"], "2026-12")

    def test_another_avatar_has_an_order_of_its_own_and_the_same_money(self) -> None:
        with mock.patch.dict(os.environ, TRAINER_WHO="noa"):
            self.assertEqual(cloud.in_order(cloud.ledger(), "a"), "")
            self.assertIn("waits for step a", cloud.in_order(cloud.ledger(), "b"))
            self.assertEqual(prompt14.named("b-twelve", "b"), "b-twelve-noa-20270104")
            cloud.judge("b", "good")
            self.assertRaisesRegex(cloud.Refused, "no avatar “noa”", prompt14.avatar)
        self.assertEqual(cloud.ledger()["judged"], {"b": "good", "c": "bad"})
        self.assertEqual(cloud.ledger()["people"], {"noa": {"judged": {"b": "good"}}})
