"""What can be chosen for an avatar besides the photos: other clothes, before the training, and another one of its four voices, also later."""
from __future__ import annotations

import unittest

from ..jobs.plan import dressed, plan
from ..lists import load
from .helper import WithService


class Clothes(unittest.TestCase):
    def test_every_piece_in_every_colour_has_its_words(self) -> None:
        texts = load("picture_texts")
        for piece in texts["clothes"]:
            for colour, word in texts["colours"].items():
                said = dressed(f"{piece} {colour}")
                self.assertIn(word, said)
                self.assertNotRegex(said, r"green|white|\{", "the wall is green, and the stylus is white")
        self.assertEqual([dressed(x) for x in ("", "shirt", "shirt green", "hat navy", "navy shirt")], [""] * 5)


class AtTheService(WithService):
    def test_other_clothes_are_made_from_my_photos_and_every_picture_follows_the_first(self) -> None:
        with self.refused(422, "no clothes with the name"):
            self.ask.new("Noor", clothes="crown gold")
        id = self.ask.new("Noor", clothes="shirt navy")
        self.ask.send(id, "head_front")
        a = self.ask.avatar(id)
        self.assertEqual((a.clothes, a.pictures[0].by_me, a.pictures[0].state), ("shirt navy", False, "missing"))
        jobs = {j.item: j for j in plan(a, "checking", "modal") if j.kind == "picture.make"}
        self.assertEqual(len(jobs), 27, "also the one from the front: on my photo he wears something else")
        front, side, body = jobs["head_front"], jobs["body_90_left"], jobs["body_front"]
        self.assertEqual((front.needs, set(front.inputs)), ([], {"head_front"}))
        self.assertIn("Only the clothes are others: the man wears a plain long-sleeved dark blue shirt", front.settings["text"])
        self.assertEqual((body.needs, side.needs), (["pictures/head_front"], ["pictures/head_front", "pictures/body_front"]))
        for job in (side, body):
            self.assertIn("same clothes: a plain long-sleeved dark blue shirt", job.settings["text"])
        self.ask("check", id, json={})
        a = self.ask.until(id)
        self.assertEqual((a.state, [p.id for p in a.pictures if p.state != "done" or not p.practice]), ("first_yes", []), a.problem)
        made = a.pictures[0].tries
        self.ask("change", id, data={"clothes": "jacket grey"})  # he changes his mind: all of them once more
        a = self.ask.avatar(id)
        self.assertEqual((a.state, a.clothes, {p.state for p in a.pictures}), ("draft", "jacket grey", {"waiting"}))
        self.ask("check", id, json={})
        self.assertEqual(self.ask.until(id).pictures[0].tries, made + 1)
        self.ask("change", id, data={"clothes": "own"})  # and what he wears on my photo is no picture to make
        a = self.ask.avatar(id)
        self.assertEqual((a.pictures[0].by_me, a.pictures[1].state), (True, "waiting"))

    def test_after_the_training_he_keeps_his_clothes(self) -> None:
        id = self.ask.checked()
        self.almost(id)
        with self.ask.store.edit(id) as (a, _):
            a.state = "second_yes"
        with self.refused(409, "Create a new avatar for other photos"):
            self.ask("change", id, data={"clothes": "shirt navy"})

    def test_another_voice_when_he_is_ready(self) -> None:
        id = self.ask.checked()
        self.almost(id, "lesson")
        self.ask.train(id)
        self.ask.until(id)
        self.ask.judge(id)
        before = self.ask.avatar(id)
        self.assertEqual((before.state, before.voice), ("ready", "calm"))
        with self.refused(409, "listen to the four voices"):
            self.ask("change", id, data={"voice": "nobody"})
        self.ask("change", id, data={"voice": "calm"})
        self.assertEqual(self.ask.avatar(id).state, "ready", "the same voice changes nothing")
        self.ask("change", id, data={"voice": "lively"})
        a = self.ask.avatar(id)
        waits = {r.id for r in a.others if r.state == "waiting"}
        self.assertEqual((a.state, a.voice, waits), ("second_yes", "lively", {"voice_text", "voice_addon", "voice_test", "lips", "lesson"}))
        self.assertTrue(all(r.state == "done" for r in (*a.poses, *a.movements, *a.expressions)), "no movement is made again for a voice")
        for part in ("voice", "questions"):
            self.ask("verdict", id, json={"part": part, "word": "good"})
        with self.refused(409, "waits to be made again"):
            self.ask("approve", id, json={"which": "second"})
        self.ask.train(id)
        a = self.ask.until(id)
        self.assertEqual((a.state, {r.state for r in a.others if r.id in waits}), ("second_yes", {"done"}), a.problem)
        self.assertEqual(self.ask.judge(id)["state"], "ready")
