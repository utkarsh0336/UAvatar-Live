"""An avatar with only what a class with the one fixed camera needs: ready with 18 movements and the calm face, and the others can follow later."""
from __future__ import annotations

from dataclasses import replace
from unittest import mock

from ..contract import Avatar
from ..gpu import PLACES
from ..jobs.plan import plan, short, wanted
from ..lists import load
from ..settings import settings
from .helper import WithService


class Short(WithService):
    def clips(self, a: Avatar, place: str = "modal") -> set[str]:
        return {job.item for job in plan(a, "training", place, failed=True) if job.kind == "clip.make"}

    def test_the_plan_holds_only_these_and_the_price_is_told_for_both(self) -> None:
        id = self.ask.checked()
        self.assertEqual(len(self.clips(self.ask.avatar(id))), 96)
        place = next(p for p in self.ask("places", params={"avatar": id}) if p["id"] == "practice")
        self.assertLess(place["training_short"]["seconds"], place["training"][0]["seconds"] / 2)
        a = Avatar(**self.ask("change", id, data={"short": "true"}))
        self.assertEqual(self.clips(a), short())
        self.assertEqual(len(short()), 19)
        lesson = next(job for job in plan(a, "training", "modal", failed=True) if job.kind == "lesson.make")
        self.assertEqual({n.split("/")[1] for n in lesson.needs if n.startswith(("movements/", "expressions/"))}, short(), "the lesson does not wait for what nobody makes")
        self.assertEqual(next(p for p in a.parts if p.id == "expressions").made, ["expressions/neutral"])

    def test_he_is_ready_with_these_and_the_others_follow_later(self) -> None:
        id = self.ask.checked()
        self.ask("change", id, data={"short": "true"})
        self.ask.train(id)
        a = self.ask.until(id)
        self.assertEqual((a.state, a.percent), ("second_yes", 100), a.problem)
        self.assertEqual({r.id for r in (*a.movements, *a.expressions) if r.state == "done"}, short())
        self.assertEqual(self.ask.judge(id)["state"], "ready")
        with self.refused(409, "Everything is made already"):
            self.ask.train(id)
        a = Avatar(**self.ask("change", id, data={"short": "false"}))
        self.assertEqual(a.state, "ready", "he teaches on while nobody makes more")
        self.assertEqual(len(self.clips(a, "practice")), 77)
        was = {r.id: r.file for r in a.movements if r.state == "done"}
        self.almost(id, "point_1", *was)
        self.ask.train(id)
        self.assertEqual(self.ask.until(id).state, "second_yes")
        self.assertEqual({k: v for k, v in ((r.id, r.file) for r in self.ask.avatar(id).movements) if k in was}, was, "what was made stays")

    def test_what_did_not_succeed_is_left_out_and_he_is_ready_without_it(self) -> None:
        id = self.ask.checked()
        self.ask("change", id, data={"short": "true"})
        self.almost(id, "to_board_1", "lesson", *({m["id"] for m in load("movements")["movements"]} | {e["id"] for e in load("expressions")["expressions"]}) - short())
        with self.refused(409, "It was not stopped"):
            self.ask("go_on", id, json={"leave_out": True})
        with self.ask.store.edit(id) as (a, _):
            a.state, a.before = "failed", "training"
            next(m for m in a.movements if m.id == "to_board_1").state = "failed"
        b = self.ask.avatar(id)
        back = next(m for m in b.movements if m.id == "to_class_1")
        b.without, back.state, back.tries, back.file = ["to_board_1"], "missing", 0, ""
        turn = next(j for j in plan(b, "training", "modal") if j.item == "to_class_1")
        self.assertTrue(turn.settings.get("half_way") and "turn" not in turn.inputs, "the way back does not wait for a turn that nobody makes")
        self.ask("go_on", id, json={"leave_out": True})
        a = self.ask.until(id)
        self.assertEqual((a.state, a.without, a.percent), ("second_yes", ["to_board_1"], 100), a.problem)
        self.assertNotIn("movements/to_board_1", next(p for p in a.parts if p.id == "movements").made)
        self.assertEqual(self.ask.judge(id)["state"], "ready")
        self.assertEqual(Avatar(**self.ask("change", id, data={"short": "false"})).without, [], "a later run tries it again")

    def test_it_does_not_change_while_something_is_made(self) -> None:
        id = self.ask.checked()
        with self.ask.store.edit(id) as (a, _):
            a.state = "training"
        with self.refused(409, "being made now"):
            self.ask("change", id, data={"short": "true"})
        with self.ask.store.edit(id) as (a, _):
            a.state = "first_yes"

    def test_stand_ins_that_nobody_replaces_do_not_stay_in_a_real_one(self) -> None:
        id = self.ask.checked()
        self.almost(id)  # the whole way was tried in practice mode first, as the school does it
        self.ask("change", id, data={"short": "true"})
        a = self.ask.avatar(id)
        self.assertEqual(self.clips(a), short(), "they do not count, and they are not made")
        self.assertTrue(wanted(a, a.movements[-1]) and not wanted(a, a.movements[-1], "modal"))
        service = self.ask.running.service
        with self.ask.store.edit(id) as (a, tell), mock.patch.object(service.runs, "start") as start, mock.patch.object(PLACES["modal"], "closed", return_value=""), \
                mock.patch("trainer.service.avatars.settings", return_value=replace(settings(), limits=replace(service.limits, rupees=1000))):
            for r in (*a.pictures, *a.voices):
                r.practice = False
            service._run(a, tell, "training", "modal", 1, 500)
            start.assert_called_once()
            self.assertEqual({r.id for r in (*a.movements, *a.expressions) if r.practice}, short())
            self.assertEqual({r.state for r in a.movements if r.id not in short()}, {"waiting"})
        self.assertEqual({r.id for r in self.ask.avatar(id).movements if wanted(self.ask.avatar(id), r)}, short() - {"neutral"})
