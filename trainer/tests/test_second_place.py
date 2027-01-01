"""The same training at another provider than Modal: a machine over SSH, here a stand-in in a folder (trainer/gpu/second.py). No account, no network, nothing rented."""
from __future__ import annotations

import os
from unittest import mock

from ..gpu import PLACES
from ..gpu.second import Second
from .helper import QUICK, WithService


class AnotherProvider(WithService):
    def use(self, folder) -> None:
        super().use(folder)
        (folder / "trainer.toml").write_text("[limits]\nrupees = 500\n", "utf-8")
        change = mock.patch.dict(os.environ, QUICK | {"TRAINER_SECOND_PLACE": str(folder / "another"), "TRAINER_STAND_IN": "1", "TRAINER_PRACTICE_MISHAPS": "0"})
        change.start()
        self.addCleanup(change.stop)
        there = mock.patch.dict(PLACES, {Second.id: Second})
        there.start()
        self.addCleanup(there.stop)

    def test_the_same_button_the_same_jobs_the_same_books(self) -> None:
        id = self.ask.checked()  # his look and his face are not made there: the face runs on NVIDIA only
        self.almost(id, "write3", "wait_1", "voice_text", "voice_addon", "voice_test", "lesson")
        place = next(p for p in self.ask("places") if p["id"] == Second.id)
        self.assertEqual((place["ready"], place["needs_limit"]), (True, True))
        with self.refused(409, "never starts without your limit"):
            self.ask("train", id, json={"place": Second.id, "gpus": 1})
        self.ask("train", id, json={"place": Second.id, "gpus": 1, "limit_inr": 300})
        a = self.ask.until(id)
        self.assertEqual((a.state, a.costs[-1].place, a.costs[-1].end), ("second_yes", Second.id, "done"), a.problem)
        self.assertTrue(all(r.practice for r in (*a.poses, *a.movements)), "a stand-in says so at every place")
        self.assertEqual(self.ask.judge(id)["state"], "ready")
