"""python -m trainer gpu all: the order of the stages, the gates in front of the dear ones, and everything that can go wrong between them. With the Modal of tests/fake_modal and stand-ins:
the way is proven here, never a picture, a voice or a speed."""
from __future__ import annotations

import json
import os
import time
import unittest
from unittest import mock

from .. import store
from ..lists import load
from ..gpu import all_runs, call_try, class_try, cloud, ready, trials
from ..gpu.__main__ import main
from ..settings import settings
from .whole_way import Way

THIS = time.strftime("%Y-%m")


class Alone(unittest.TestCase):
    """One folder, one service and one made-up Modal for each test, all limits given."""

    limits = True

    def setUp(self) -> None:
        for change in (mock.patch("os.fsync"), mock.patch("builtins.print")):
            change.start()
            self.addCleanup(change.stop)
        self.way = Way(lambda line: self.said.append(line))
        self.said: list[str] = []
        self.way.__enter__()
        self.addCleanup(self.way.__exit__)
        self.modal = self.way.modal
        if self.limits:
            self.way.person("limits")

    def done(self, *stages: str) -> None:
        """As if these had been done: the words of a person, in the small file."""
        for stage in stages:
            all_runs._keep(stage, word="good")  # noqa: SLF001

    def next(self, *answers: str) -> dict:
        left = list(answers) or None
        return all_runs.forward(self.said.append, (lambda q: left.pop(0)) if left else self.way.answers)

    def due(self) -> str:
        return all_runs.due()["id"]


class TheOrder(Alone):
    limits = False

    def test_the_table_asks_nobody_and_the_first_gate_is_the_limit(self) -> None:
        text = all_runs.main([])
        self.assertIn("Your turn", text)
        self.assertIn("the judges refused all nine speaking films", text)
        self.assertEqual([r["id"] for r in all_runs.table()], [s.id for s in all_runs.STAGES])
        self.assertEqual(self.due(), "limits")
        with self.assertRaisesRegex(cloud.Refused, "Your turn"):
            self.next()
        ready.limits(["--month", "30", "--practice", "1"])
        self.assertEqual(self.due(), "limits", "without rupees the button has no wall")
        self.way.person("limits")
        self.assertEqual(self.due(), "call")
        walls = json.loads((self.modal.private / "walls.json").read_text("utf-8"))
        (self.modal.private / "walls.json").write_text(json.dumps(walls | {"for": "2026-12"}), "utf-8")
        self.assertEqual(self.due(), "limits", "a limit of another month is none")
        self.assertIn("2026-12", all_runs.due()["say"])
        with self.assertRaisesRegex(cloud.Refused, "were given for 2026-12"):  # one number for this month would have brought the old ones back
            ready.limits(["--step", "t_clip=3"])
        self.assertEqual((self.modal.calls(), (self.modal.home / "words.txt").exists()), ([], False))

    def test_the_dear_stages_come_after_the_proofs(self) -> None:
        ids = [s.id for s in all_runs.STAGES]
        self.assertTrue(all(ids.index(p) < ids.index("pictures") < ids.index("train") < ids.index("lesson") for p in all_runs.BEFORE_TRAINING))
        self.assertEqual({s.id for s in all_runs.STAGES if s.kind == "card"}, {w for w in cloud.TESTS if w not in ("apt_try", "fast")})
        self.assertLessEqual({s.id for s in all_runs.STAGES if s.kind == "card"}, set(ready.TRIALS))


class TheGates(Alone):
    def test_no_yes_no_number_and_a_limit_that_is_used_up(self) -> None:
        self.done("call", "models")
        self.assertEqual(self.due(), "clip")
        for answers, why in ((("much",), "is not a limit"), (("0",), "is not a limit"), (("3", "no"), "There was no yes"), (("3", ""), "There was no yes")):
            with self.assertRaisesRegex(cloud.Refused, why):
                self.next(*answers)
        self.assertEqual(self.modal.calls(), [])
        self.assertNotIn("t_clip", json.loads((self.modal.private / "walls.json").read_text("utf-8"))["steps"], "a limit without a yes is not kept")
        with self.assertRaisesRegex(cloud.Refused, "does not begin: its wall"):
            self.next("0.05", "yes")
        self.assertEqual(self.modal.calls(), [])

    def test_what_is_left_of_a_limit_is_no_yes_for_the_next_run(self) -> None:
        ready.limits(["--step", "t_clip=3"])
        for typed in (["no"], [""], EOFError()):  # the last: a program without a person at the keyboard
            with mock.patch("builtins.input", side_effect=typed) as asked:
                self.assertEqual((main(["clip"]), asked.call_count), (1, 1))
        self.assertEqual((self.modal.calls(), cloud.ledger()["steps"]), ([], []))
        with mock.patch("builtins.input", side_effect=AssertionError("nobody is asked for what costs nothing")):
            self.assertEqual(main(["clip", "--cost"]), 0)
        with mock.patch("builtins.input", return_value="yes"):
            self.assertEqual(main(["clip"]), 0)
        self.assertEqual(len(self.modal.calls()), 1)

    def test_a_run_that_was_lost_and_has_ended_is_no_yes_either(self) -> None:
        """Its line in the book is still open, and nothing runs: what begins now is new."""
        ready.limits(["--step", "t_clip=3"])
        book = cloud.ledger()
        cloud._save(book | {"steps": [{"id": "t-clip-lost", "step": "t", "word": "clip", "open": True, "reserved": 0.4, "dollars": 0.4, "hourly": 2.0, "began": time.strftime("%Y-%m-%d %H:%M:%S")}]})  # noqa: SLF001
        with mock.patch("builtins.input", return_value="no") as asked:
            self.assertEqual((main(["clip"]), asked.call_count), (1, 1))
        self.assertEqual([e["id"] for e in cloud.ledger()["steps"]], ["t-clip-lost"])
        self.done("call", "models")
        cloud._change("steps", "t-clip-lost", open=True)  # noqa: SLF001 - the same in front of `all --next`
        with self.assertRaisesRegex(cloud.Refused, "There was no yes"):
            self.next("3", "no")
        self.assertEqual([e["id"] for e in cloud.ledger()["steps"]], ["t-clip-lost"])

    def test_every_other_word_that_starts_something_asks_too(self) -> None:
        ready.limits(["--step", "a=2"])
        for words in (["step", "a", "--clip-only"], ["prove-stop"], ["fill", "voice"], ["practise", "clips"]):
            with self.subTest(words), mock.patch("builtins.input", return_value="no") as asked:
                self.assertEqual((main(words), asked.call_count), (1, 1))
        self.assertEqual((self.modal.calls(), cloud.ledger()["steps"], cloud.ledger()["practice"]), ([], [], []))

    def test_an_answer_that_comes_too_late_starts_nothing(self) -> None:
        """What was looked at before the question (nothing runs, what the month still allows) is old by then."""
        ready.limits(["--step", "t_clip=3"])
        clock = iter([100.0, 100.0 + cloud.OLD + 1])
        with mock.patch("builtins.input", return_value="yes"), mock.patch.object(cloud, "_now", lambda: next(clock)):
            self.assertEqual(main(["clip"]), 1)
        self.assertEqual(cloud.ledger()["steps"], [])

    def test_one_movement_is_made_brought_home_and_judged(self) -> None:
        self.done("call", "models")
        said = self.next()
        self.assertEqual((said["stage"], said["end"]), ("clip", "you"), (said, self.modal.logs()))
        self.assertEqual((len(self.modal.calls()), self.modal.working()), (1, []))
        first = self.order_of_the_clip()
        self.assertEqual(first["item"], "to_board_1", "the turn, not December's refused back_2")
        self.assertEqual((first["settings"]["half_way"], first["settings"]["frames"]), (False, 33), "in one piece")
        self.assertFalse({"half", "writing", "middle", "turn", "looking"} & set(first["inputs"]), "no made picture stands in its middle")
        refused = next(m["text"] for m in load("movements")["movements"] if m["id"] == "to_board_1").format(Who="The man")
        self.assertFalse(first["settings"]["text"].startswith((refused, "The man turns steadily to the right to the board")), "one of the two orders of December that were refused")
        self.assertIn(load("movements")["add_to_every_text"], first["settings"]["text"])
        with self.assertRaisesRegex(cloud.Refused, "Your turn"):  # the next one waits for the eye
            self.next()
        self.assertIn("clip", all_runs.main(["--bad", "clip", "the hand melts"]))
        self.assertEqual(all_runs.due()["state"], "bad")
        with self.assertRaisesRegex(cloud.Refused, "the hand melts. Nothing dearer|the hand melts Nothing dearer"):
            self.next()
        self.assertEqual(len(self.modal.calls()), 1)
        self.assertIn("STOP", all_runs.main([]))
        all_runs.main(["--again", "clip"])
        self.assertEqual(all_runs.due()["state"], "due")
        self.assertEqual(self.next()["end"], "you")
        self.assertEqual(len(self.modal.calls()), 2)
        self.assertEqual(self.order_of_the_clip()["settings"]["seed"], first["settings"]["seed"] + 1, "the same order again would be the same film")
        all_runs.main(["--good", "clip"])
        self.assertEqual(self.due(), "class")

    def order_of_the_clip(self) -> dict:
        job, = (self.modal.private / "runs" / self.modal.book()[-1]["run"] / "jobs").glob("*/job.json")
        return json.loads(job.read_text("utf-8"))

    def test_an_estimate_does_not_read_like_a_limit(self) -> None:
        table = all_runs.main([])
        self.assertRegex(table, r"estimate: 10 \(.*\) min; at most: 20 min, then it ends by itself; the card")
        self.assertRegex(table, r"estimate: 23 \(.*\) min; at most: 45 min, then it ends by itself; the card")
        self.assertRegex(table, r"estimate: 46 \(.*\) min; at most: 60 min, then it ends by itself; the card")
        asked = []
        for stage, limit, most in (("clip", "9", r"1\.[0-9]+ dollars and 20 minutes"), ("class", "1", r"1\.00 dollars and 1[0-5] minutes")):
            self.done(*("call", "models", "clip")[:2 if stage == "clip" else 3])
            self.said.clear()
            left = [limit, "no"]
            with self.assertRaisesRegex(cloud.Refused, "There was no yes"):
                all_runs.forward(self.said.append, lambda q: asked.append(q) or left.pop(0))
            self.assertEqual([sum(line.startswith(word) for line in self.said) for word in ("Estimate: about", "At most: ")], [1, 1], self.said)
            self.assertRegex(asked[-1], f"^At most {most}, then it ends by itself\\. Only an estimate: [0-9.]+ dollars and [0-9]+ minutes\\.")
        self.assertEqual(self.modal.calls(), [])

    def test_a_check_that_says_no_closes_the_way_also_against_a_good_word(self) -> None:
        self.done("call", "models")
        with mock.patch.object(trials, "checked", lambda run, say: (False, "to_board_1: a seam between the pictures")):
            self.assertEqual(self.next()["end"], "bad")
        with self.assertRaisesRegex(cloud.Refused, "Its own check said no"):
            all_runs.main(["--good", "clip"])
        with self.assertRaisesRegex(cloud.Refused, "a seam between the pictures"):
            self.next()

    def test_a_bad_live_class_and_the_training_never_begins(self) -> None:
        self.done("call", "models", "clip")
        with mock.patch.object(class_try, "verdict", lambda cards: {"good": False, "why": "21.0 pictures a second, not 25"}):
            self.assertEqual(self.next()["end"], "bad")
        self.assertEqual(all_runs.due()["id"], "class")
        with self.assertRaisesRegex(cloud.Refused, "21.0 pictures a second"):
            self.next()
        with self.assertRaisesRegex(cloud.Refused, "is measured"):
            all_runs.main(["--good", "class"])
        with self.assertRaisesRegex(cloud.Refused, "cannot be left out"):
            all_runs.main(["--skip", "class"])
        with mock.patch.object(all_runs, "due", lambda: {"id": "train", "state": "due", "say": ""}), self.assertRaisesRegex(cloud.Refused, "The training waits for"):
            self.next()
        self.assertEqual(len(self.modal.calls()), 1)

    def test_a_missing_model_is_named_and_loading_asks_first(self) -> None:
        sizes = json.loads((self.modal.home / "sizes.json").read_text("utf-8"))
        del sizes["uavatar-models"][f"{store.MODELS['clips-full'].folder}/model.safetensors"]
        (self.modal.home / "sizes.json").write_text(json.dumps(sizes), "utf-8")
        self.done("call")
        with self.assertRaisesRegex(cloud.Refused, "There was no yes"):
            self.next("no")
        self.assertTrue(any("clips-full" in line for line in self.said), self.said)
        self.done("models")
        with self.assertRaisesRegex(cloud.Refused, "It does not begin yet(.|\n)*clips-full"):  # the trial looks again itself
            self.next()
        self.assertEqual(self.modal.calls(), [])

    def test_the_ears_for_hebrew_and_arabic_are_named_before_anything_is_paid(self) -> None:
        self.done("call", "models", "clip", "class", "pictures", "train", "lesson", "beside", "load")
        self.assertEqual(self.due(), "tongues")
        with self.assertRaisesRegex(cloud.Refused, "ear for Hebrew is missing: .*GB(.|\n)*Arabic"):
            self.next()
        self.assertEqual(self.modal.calls(), [])
        all_runs.main(["--skip", "tongues"])
        self.assertIsNone(all_runs.due())
        self.assertEqual(self.next()["end"], "done")


class TheFaults(Alone):
    def test_no_card_is_free(self) -> None:
        self.done("call", "models")
        self.modal.faults(full=True)
        line = {"deadline": 20}
        real = cloud.seconds_for
        with mock.patch.object(cloud, "seconds_for", lambda most, hourly: min(real(most, hourly), 125)), mock.patch.object(cloud, "TESTS", cloud.TESTS | {"clip": 10}), \
                mock.patch.object(cloud, "LONGEST", 13), self.assertRaisesRegex(cloud.Refused, "It broke off"):
            self.stopped_after(line["deadline"])
            self.next()
        self.assertEqual((self.modal.working(), [e.get("open") for e in self.modal.book()]), ([], [False]))
        self.assertLess(sum(e["dollars"] for e in self.modal.book()), 0.05, "the book counts the seconds of waiting as if the card had been there: never less than Modal's bill")
        self.modal.faults()
        self.assertEqual(self.next()["end"], "you")
        self.assertEqual(len({e["run"] for e in self.modal.book()}), 1, "it goes on under the same name")

    def stopped_after(self, seconds: float) -> None:
        import threading

        timer = threading.Timer(seconds, lambda: cloud.stop_all())
        timer.start()
        self.addCleanup(timer.cancel)

    def test_this_pc_dies_in_the_middle_and_the_run_is_followed_not_paid_twice(self) -> None:
        import subprocess
        import sys

        self.done("call", "models")
        self.modal.faults(start=3)
        code = "from trainer.gpu import all_runs; a = iter(['4', 'yes']); all_runs.forward(print, lambda q: next(a))"
        pc = subprocess.Popen([sys.executable, "-X", "utf8", "-c", code], cwd=cloud.REPO, env=dict(os.environ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.modal.wait(lambda: self.modal.calls() and any(e.get("call_id") for e in self.modal.book()), 60, say="it never began")
        pc.kill()
        pc.wait()
        self.assertEqual(self.due(), "clip")
        said = self.next("never asked")  # it has its limit already: nobody is asked again
        self.assertEqual(said["end"], "you", (said, self.modal.logs()))
        self.assertEqual((len(self.modal.calls()), self.modal.made().count(self.modal.made()[0])), (1, 1))

    def test_finished_at_modal_and_only_brought_home(self) -> None:
        self.done("call", "models")
        with mock.patch.object(all_runs, "_home", side_effect=cloud.Refused("the line broke")), self.assertRaises(cloud.Refused):
            self.next()
        self.assertIn("that is free", all_runs.due()["say"])
        self.assertEqual(self.next("never asked")["end"], "you")
        self.assertEqual(len(self.modal.calls()), 1)

    def test_two_starts_at_once(self) -> None:
        self.done("call", "models")
        with cloud.one_at_a_time(), self.assertRaisesRegex(cloud.Refused, "Another step runs"):
            self.next()
        self.assertEqual(self.modal.calls(), [])

    def test_the_service_is_not_open(self) -> None:
        self.done("call", "models", "clip", "class")
        self.way.new_teacher()
        with mock.patch.dict(os.environ, TRAINER_PORT="1"), self.assertRaisesRegex(cloud.Refused, "The trainer is not open"):
            self.next()
        self.assertEqual(self.modal.calls(), [])
        self.assertGreater(settings().limits.rupees, 0)

    def test_a_limit_that_is_typed_in_while_the_trainer_is_open_counts_at_once(self) -> None:
        self.done("call", "models", "clip", "class")
        self.way.new_teacher()
        ready.limits(["--month", "30", "--practice", "1", "--rupees", "900"])
        with self.assertRaisesRegex(cloud.Refused, "too little"):  # not "a run may cost 0": the new limit was read
            self.next("1", "yes")
        self.assertEqual(self.modal.calls(), [])

    def test_the_button_stops_at_its_limit_and_goes_on_without_paying_twice(self) -> None:
        self.done("call", "models", "clip", "class")
        self.way.new_teacher()
        self.assertEqual(self.due(), "pictures")
        with self.assertRaisesRegex(cloud.Refused, "too little"):
            self.next("1", "yes")  # not enough for the first picture: it does not even begin
        self.assertEqual(self.modal.calls(), [])
        with self.assertRaisesRegex(cloud.Refused, "It stopped|limit"):
            self.next("32", "yes")
        before = self.modal.made()
        self.assertTrue(before, "32 rupees are enough for the first one, and not for all")
        self.assertEqual(self.next()["end"], "you", self.modal.logs())
        made = self.modal.made()
        self.assertEqual(sorted(set(made)), sorted(made), (before, made))


class TheWholeWay(Alone):
    limits = False

    def test_every_stage_one_after_the_other(self) -> None:
        said = self.way.go()
        self.assertEqual((said["left"], said["twice"]), ([], []), self.said[-30:])
        self.assertEqual([s["stage"] for s in said["stages"]], ["limits", "call", "models", "clip", "clip", "class", "pictures", "pictures", "train", "train", "lesson", "beside", "load", "tongues"])
        self.assertEqual(self.modal.working(), [])
        self.assertIn("your word", next(r["say"] for r in all_runs.table() if r["id"] == "lesson"))
        self.assertIn("Everything is done.", all_runs.main([]))
        questions = " ".join(self.way.asked)
        self.assertEqual((questions.count("limit for this stage in dollars"), questions.count("limit for this run in rupees")), (5, 2), "every stage that costs asks for a limit of its own")


class Words(unittest.TestCase):
    def test_only_what_it_knows(self) -> None:
        with mock.patch("sys.stderr"), mock.patch("builtins.print"):
            for words in (["all", "--nxt"], ["all", "--good"], ["all", "--good", "nothing"], ["clip", "--all"], ["tongues", "fr"]):
                self.assertEqual(main(words), 1, words)

    def test_the_practice_can_never_reach_the_real_modal(self) -> None:
        self.assertTrue(Way(print))  # nothing is changed before it begins
        self.assertNotEqual(os.environ.get("TRAINER_KEYS"), "made-up")
        with Way(lambda _: None):
            self.assertTrue(all_runs.keys.made_up())
            self.assertIn("fake_modal", os.environ["PYTHONPATH"].split(os.pathsep)[0])
            self.assertIn("made-up", cloud.environment()["MODAL_TOKEN_ID"])
        self.assertNotEqual(os.environ.get("TRAINER_KEYS"), "made-up")
        self.assertNotEqual(call_try.TRIES, 1)


if __name__ == "__main__":
    unittest.main()
