"""The speaking films of a whole lesson: which sentences belong together, the order for the card, the cut-out, and what the lesson gets. No GPU, no internet, no person: a drawn figure."""
from __future__ import annotations

import functools
import json
import os
import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

from trainer.contract import Lesson
from trainer.gpu import cloud, prompt14, speaking as run
from trainer.lists import load
from trainer.live import timeline
from trainer.live.sentences import ALWAYS
from trainer.steps import clips, finish, speaking, speaking_cut, speaking_lesson as films, speaking_program as program
from trainer.video import read_clip

from .test_speaking import RATES, WALLS, tone

WALL = (0, 177, 64)


@functools.cache
def sample() -> Path:
    """The sample lesson with a tone for every sentence. Made once for all tests here."""
    folder = Path(tempfile.mkdtemp(prefix="speaking-lesson-"))
    unittest.addModuleCleanup(shutil.rmtree, folder, ignore_errors=True)
    told = Lesson.model_validate_json(json.dumps(load("sample_lesson")).replace(".mp3", ".wav"))  # as a lesson in his own voice
    for step in told.steps:
        if step.audio:
            tone(folder / step.audio, step.seconds)
    for q in told.questions:
        for sound in filter(None, (q.ready_sentence_audio, *q.answer_audio, q.then_audio)):
            tone(folder / sound, 1.0)
    tone(folder / told.when_not_sure.audio, 2.0)
    for n, text in enumerate((ALWAYS[0], ALWAYS[4], "Not one of them.")):
        tone(folder / f"spoken/{n}.wav", 0.5)
        (folder / f"spoken/{n}.json").write_text(json.dumps({"text": text, "seconds": 0.5}), "utf-8")
    (folder / "lesson.json").write_text(told.model_dump_json(), "utf-8")
    return folder


def figure(file: Path, side: int = 960) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    p, k = Image.new("RGBA", (side, side)), side / 960
    draw = ImageDraw.Draw(p)
    draw.ellipse([v * k for v in (220, 144, 420, 390)], fill=(196, 150, 120, 255))
    draw.rounded_rectangle([v * k for v in (40, 370, 630, 1000)], 60 * k, fill=(120, 150, 200, 255))
    p.save(file)
    return file


class InAFolder(unittest.TestCase):
    def setUp(self) -> None:
        room = tempfile.TemporaryDirectory()
        self.addCleanup(room.cleanup)
        self.folder = Path(room.name)
        self.lesson = Lesson.model_validate_json((sample() / "lesson.json").read_bytes())


class TheBlocks(InAFolder):
    def test_runs_of_sentences_to_the_class_without_work_at_the_board(self) -> None:
        made = {b.id: [s for s, _ in b.sentences] for b in films.blocks(self.lesson, sample())}
        self.assertEqual([*made], ["s01-s03", "s05-s07", "s12-s13", "s17", "s20-s23", "q1", "q2", "q3", "not-sure", "always"])
        self.assertEqual((made["s05-s07"], made["s17"], made["q3"]), (["s05", "s06", "s07"], ["s17"], ["q3-answer1", "q3-answer2"]))
        self.assertEqual(made["q1"], ["q1-ready", "q1-answer1", "q1-answer2", "q1-then"])
        self.assertEqual(made["always"], ["always-1", "always-5"])  # only what this lesson has a sound for

    def test_every_sentence_lies_in_the_film_as_in_the_plan_of_the_lesson(self) -> None:
        """Also over the long pause after a question to the class: film and lesson run side by side, nothing is cut and joined."""
        says = {c.step: c.at for c in timeline.plan(self.lesson) if c.what == "say"}
        for block in films.blocks(self.lesson, sample())[:5]:
            sound, places = speaking.one_sound(block.sentences, between=block.pauses)
            for p in places:
                self.assertAlmostEqual(p["at"] - places[0]["at"], says[p["id"]] - says[places[0]["id"]], delta=0.02, msg=p["id"])
            self.assertAlmostEqual(len(sound) / speaking.VOICE, places[-1]["at"] + places[-1]["seconds"] + speaking.AFTER, places=2)


class TheTwoCameras(InAFolder):
    def test_the_greeting_the_most_important_sentence_and_the_goodbye_are_seen_close(self) -> None:
        self.assertEqual(films.close_ones(self.lesson), {"s01", "s17", "s21", "s23"})  # a third of 13. The two questions need what stands on the board

    def test_a_question_is_seen_close_only_while_the_board_is_empty(self) -> None:
        steps = {s.id: s for s in self.lesson.steps}
        told = lambda *ids: self.lesson.model_copy(update={"steps": [steps[i] for i in ids]})  # noqa: E731
        self.assertIn("s05", films.close_ones(told("s02", "s03", "s05", "s06", "s07", "s04")))
        self.assertEqual(films.close_ones(told("s02", "s03", "s04", "s05", "s06", "s07")), set())

    def test_never_three_in_a_row_and_never_two_cuts_within_two_seconds(self) -> None:
        run = [s for s in self.lesson.steps if s.id in ("s20", "s21", "s22", "s23")]
        says = {"s20": 0.0, "s21": 5.0, "s22": 10.6, "s23": 16.4}
        self.assertTrue(films._calm(run, {"s21", "s23"}, says) and films._calm(run, {"s22", "s23"}, says))
        self.assertFalse(films._calm(run, {"s21", "s22", "s23"}, says))
        self.assertFalse(films._calm(run, {"s22"}, says | {"s23": 12.4}))

    def test_a_film_after_a_cut_begins_in_the_middle_of_the_lesson_and_every_film_ends_quietly(self) -> None:
        close, seen = films.close_ones(self.lesson), []
        for block in films.blocks(self.lesson, sample())[:5]:
            made = films.shots(block, close, last=block.id == "s20-s23")
            sound, places = speaking.one_sound(block.sentences, between=block.pauses)
            for shot in made:
                seen += [p["id"] for p in shot.sentences]
                for p in shot.sentences:  # the very same sound as in the whole block
                    whole = next(x for x in places if x["id"] == p["id"])
                    here, there = (s[round((x["at"] + 0.1) * speaking.VOICE):][:4800] for s, x in ((shot.sound, p), (sound, whole)))
                    self.assertGreater(np.corrcoef(here, there)[0, 1], 0.98, p["id"])
                end = shot.sentences[-1]["at"] + shot.sentences[-1]["seconds"]
                self.assertGreaterEqual(len(shot.sound) / speaking.VOICE - end, speaking.AFTER - 0.01)
                self.assertLess(np.abs(shot.sound[round((end + 0.05) * speaking.VOICE):]).max(), 0.02)
        self.assertEqual(seen, [s.id for s in self.lesson.steps if films.to_the_class(s)])  # each sentence once, in its order
        first, second = films.shots(films.blocks(self.lesson, sample())[0], close)
        self.assertEqual((first.id, first.view, second.id, second.view), ("s01", "close", "s02-s03", "board"))
        self.assertAlmostEqual(second.sentences[0]["at"], films.LEAD + 0.35, delta=0.02)
        self.assertGreater(np.abs(second.sound[:round(speaking.VOICE * 0.5)]).max(), 0.05)  # he says the end of "Hello, class", unseen


class ThePieces(InAFolder):
    def make(self, seeds=(11, 12)) -> list[dict]:
        return films.pieces(self.folder / "jobs", self.lesson, sample(), figure(self.folder / "pose.png"), seeds)

    def test_what_the_lesson_needs_most_comes_first_and_every_film_once_before_the_second_seed(self) -> None:
        made = self.make()
        both, one = ["s05-s07-board", "s12-s13-board"], ["s01-s03-board", "s17-board", "s20-s23-board"]  # `one`: only for a lesson that stays on camera 1
        own = ["s01-close", "s02-s03-board", "s05-s07-board", "s12-s13-board", "s17-close", "s20-board", "s21-close", "s22-board", "s23-close"]
        rest = ["not-sure-board", "always-board", "q1-board", "q2-board", "q3-board"]
        board, close = ([f for f in own if f.endswith(v)] for v in ("board", "close"))
        self.assertEqual([p["film"] for p in made if p["seed"] == 11], [*own, *one, "listens-1-board", "waits-1-board", *rest, "listens-2-board", "waits-2-board"])
        again = [p["film"] for p in made if p["seed"] == 12]
        self.assertEqual((set(again[:8]), again[8:]), ({*board, *one}, [*close, "q1-board", "q2-board", "q3-board", "not-sure-board", "always-board"]))
        self.assertEqual([p["id"] for p in made], [f"{p['film']}-{p['seed']}" for p in made])
        self.assertEqual({p["film"]: p["cameras"] for p in made if p["film"][0] == "s"}, dict.fromkeys(own, [2]) | dict.fromkeys(both, [1, 2]) | dict.fromkeys(one, [1]))
        for cameras in (1, 2):  # with one camera and with two every sentence is there once
            said = [s["id"] for p in made if p["seed"] == 11 and cameras in p["cameras"] and p["film"][0] == "s" for s in p["sentences"]]
            self.assertEqual(sorted(said), [s.id for s in self.lesson.steps if films.to_the_class(s)])
        self.assertEqual(json.loads((self.folder / "jobs/pieces.json").read_text("utf-8")), made)
        for p in made:
            sound = program.read(self.folder / "jobs" / p["sound"])
            self.assertEqual((len(sound), p["size"]), (p["samples"], [656, 752] if p["view"] == "board" else [704, 592]))
            self.assertEqual("level" in p, p["what"] != "speak")  # silent films are heard beside his voice
            self.assertEqual("lips stay closed" in p["sentence"], p["what"] != "speak")
        self.assertEqual(made[1]["sentences"][0], {"id": "s02", "at": 1.55, "seconds": 3.73, "text": "Today we look for a number that is hiding. Its name is x."})
        self.assertEqual({p["samples"] / program.RATE for p in made if p["what"] != "speak"}, {films.SILENT})

    def test_he_stands_in_both_films_where_the_lesson_lays_them(self) -> None:
        with Image.open(figure(self.folder / "pose.png")) as p:
            him = np.asarray(p)[..., 3] > 200
        for view in ("board", "close"):
            picture, _, where = films.start(view, self.folder / "pose.png")
            (left, top, wide, high), (x, y, seen) = where["place"], where["camera"]
            self.assertFalse(any(edge % 16 for edge in picture.size), view)
            self.assertTrue(0 <= x and x + seen <= 1536 and 0 <= y and y + films.CLOSE <= 864, view)
            rgb = np.asarray(picture).astype(int)
            k = picture.height / high
            self.assertAlmostEqual(picture.width / wide, k, places=2)
            person = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2]) < 40
            self.assertAlmostEqual(np.flatnonzero(person.any(1))[0] / k + top, np.flatnonzero(him.any(1))[0] - 40, delta=2.5)  # the pose begins 40 pixels above the stage
            middle = lambda row: np.flatnonzero(row).mean()  # noqa: E731
            self.assertAlmostEqual(middle(person[round((200 - top) * k)]) / k + left, middle(him[240]), delta=2.5)
            self.assertEqual(where["near"], view == "close")
        self.assertGreater(top + high, y + films.CLOSE)  # nobody sees where the near film ends

    def test_without_a_sentence_for_it_camera_1_films_the_whole_lesson(self) -> None:
        """The near camera only where somebody says so: near.json in the folder of the avatar."""
        make = lambda near: films.pieces(self.folder / "jobs", self.lesson, sample(), figure(self.folder / "pose.png"), [11], near)  # noqa: E731
        made = make(set())
        self.assertEqual({(p["view"], tuple(p["cameras"])) for p in made}, {("board", (1, 2))})
        self.assertEqual([p["film"] for p in made][:5], ["s01-s03-board", "s05-s07-board", "s12-s13-board", "s17-board", "s20-s23-board"])
        self.assertEqual([p["film"] for p in make({"s01"}) if p["view"] == "close"], ["s01-close"])


class CutOut(InAFolder):
    def film(self, many: int = 90, light=lambda n: 1.0) -> tuple[Path, np.ndarray]:
        layer = finish.pose(figure(self.folder / "pose.png"), 160)
        frames = np.stack([np.clip(finish.on_wall(np.roll(layer, n // 30, axis=1)[None])[0] * light(n), 0, 255).astype(np.uint8) for n in range(many)])
        clips.keep_raw(self.folder / "raw.mkv", frames, 25)
        return self.folder / "raw.mkv", layer

    def test_all_pictures_come_out_in_order_and_he_is_whole(self) -> None:
        raw, layer = self.film()
        out = np.stack(list(films.cut(films.frames_of(raw), finish.on_wall(layer[None])[0])))
        self.assertEqual(out.shape, (90, 160, 160, 4))  # over two groups of pictures: none is lost or double
        for n in (0, 29, 39, 40, 41, 79, 80, 89):
            wanted = np.roll(layer, n // 30, axis=1)
            self.assertLess(np.abs(out[n, ..., 3].astype(int) - wanted[..., 3]).mean(), 2, n)
            solid = wanted[..., 3] > 250
            self.assertLess(np.abs(out[n][solid][:, :3].astype(int) - wanted[solid][:, :3]).mean(), 4, n)

    def test_when_the_model_lets_the_light_wander_he_keeps_his_colours(self) -> None:
        raw, layer = self.film(120, lambda n: 1 - 0.1 * min(1, n / 60))
        out = list(films.cut(films.frames_of(raw), finish.on_wall(layer[None])[0]))
        solid = np.roll(layer, 3, axis=1)[..., 3] > 250
        self.assertLess(abs(float(out[-1][solid][:, :3].mean()) - float(np.roll(layer, 3, axis=1)[solid][:, :3].mean())), 4)

    def test_only_the_window_is_cut_out(self) -> None:
        raw, layer = self.film(3)
        self.assertEqual(next(films.cut(films.frames_of(raw, [0, 20, 120, 160]), finish.on_wall(layer[None])[0][20:160, 0:120])).shape, (140, 120, 4))

    def test_the_quick_way_gives_the_numbers_of_finish(self) -> None:
        layer = finish.pose(figure(self.folder / "pose.png"), 320)
        his = finish.on_wall(layer[None])[0]
        pictures = [np.roll(his, n, axis=1).copy() for n in range(3)]
        masks = [films.person(p) for p in pictures]
        old = np.stack([finish._cut(p.astype(np.float32), m.astype(np.float32) / 255)[0] for p, m in zip(pictures, masks)])
        new = [speaking_cut.layer(p, m) for p, m in zip(pictures, masks)]

        def apart(a, b) -> tuple[float, float]:
            mask = np.abs(a[..., 3].astype(int) - b[..., 3])
            colour = np.abs(a[..., :3].astype(int) - b[..., :3]).max(-1) * (np.minimum(a[..., 3], b[..., 3]) / 255)
            return float(max(mask.mean(), colour.mean())), float(np.percentile(np.maximum(mask, colour), 99.8))
        for a, b in zip(old, new):
            mean, most = apart(a, b)
            self.assertLess(mean, 0.1)
            self.assertLess(most, 6)
        mean, most = apart(finish.calm(old, np.stack(pictures))[1], speaking_cut.calm(new, pictures)[1])
        self.assertLess(mean, 0.1)
        self.assertLessEqual(np.abs(finish.both(old[0]).astype(int) - speaking_cut.both(old[0])).max(), 1)

    def test_blinks_are_counted_and_eyes_that_stay_closed_are_found(self) -> None:
        eyes = [0.3] * 250
        eyes[40:44] = eyes[150:153] = [0.05] * 4
        eyes = eyes[:250]
        self.assertEqual(films.blinks(eyes), {"many": 2, "longest": 0.16, "at": 1.6})
        eyes[95:108] = [0.1] * 13
        self.assertEqual(films.blinks(eyes), {"many": 3, "longest": 0.52, "at": 3.8})
        self.assertIsNone(films.blinks([None] * 100 + [0.3] * 100))  # his face was not seen well enough to say it


class IntoTheLesson(InAFolder):
    def setUp(self) -> None:
        super().setUp()
        self.at, self.jobs, self.done = (self.folder / n for n in ("lesson", "jobs", "done"))
        self.at.mkdir(), self.jobs.mkdir()
        figure(self.jobs / "begin.png", 160)
        with Image.open(self.jobs / "begin.png") as p:
            wall = Image.new("RGBA", p.size, (*WALL, 255))
            wall.alpha_composite(p.convert("RGBA"))
            wall.convert("RGB").save(self.jobs / "begin.png")
        where = {"view": "close", "place": [0, 0, 160, 160], "camera": [0, 0, 990], "near": True}
        (self.jobs / "pieces.json").write_text(json.dumps([{"id": f"{f}-close-{s}", "film": f"{f}-close", "cameras": [2], "seed": s, "size": [160, 160], "picture": "begin.png", "what": "speak",
                                                            "sentences": [{"id": f, "at": 0.8, "seconds": 0.2, "text": "A."}], **where} for s in (11, 12) for f in ("s17", "q1")]), "utf-8")
        self.come("s17-close-11"), self.come("s17-close-12"), self.come("q1-close-11", pictures=4)
        self.come("q1-close-12", problem="It broke")

    def come(self, id: str, pictures: int = 10, **more) -> None:
        to = self.done / id
        to.mkdir(parents=True, exist_ok=True)
        with Image.open(self.jobs / "begin.png") as p:
            clips.keep_raw(to / "raw.mkv", np.repeat(np.asarray(p)[None], pictures, axis=0), 25)
        if "problem" in more:
            (to / "raw.mkv").unlink()
        (to / "result.json").write_text(json.dumps({"id": id, "pictures": pictures, "of": 10} | more), "utf-8")

    def take(self, chosen=None, words=None, cameras=None) -> dict[str, dict]:
        self.said: list[str] = []
        films.take_in(self.at, self.jobs, self.done, chosen or {}, words or {}, self.said.append, cameras)
        self.made = json.loads((self.at / "speaking.json").read_text("utf-8"))
        return {e["id"].removesuffix("-close"): e for e in self.made["films"]}

    def test_the_lesson_gets_the_films_as_every_clip_is(self) -> None:
        got = self.take()
        self.assertEqual(got["s17"], {"id": "s17-close", "cameras": [2], "what": "speak", "sentences": [{"id": "s17", "at": 0.8, "seconds": 0.2, "text": "A."}], "file": "speaking/s17-close-11/clip.mp4", "seconds": 0.44,
                                      "seed": 11, "practice": False, "word": "", "blinks": None, "place": [0, 0, 160, 160], "camera": [0, 0, 990], "near": True})
        pictures = list(read_clip(self.at / got["s17"]["file"]))
        self.assertEqual((len(pictures), pictures[0].shape), (11, (320, 160, 3)))  # colour above, mask below; the first picture stands one longer, so that lips and sound fit
        self.assertTrue(pictures[5][160 + 100, 50].min() > 240 and pictures[5][160 + 5, 150].max() < 15)
        self.assertEqual(len(json.loads((self.at / "speaking/s17-close-11/clip.json").read_text("utf-8"))["head"]), 11)
        self.assertEqual(got["q1"]["seed"], 11)  # cut short, but the other one broke

    def test_another_seed_and_a_word_stay_until_they_are_changed_and_nothing_is_cut_out_twice(self) -> None:
        self.take()
        self.assertEqual(self.take(words={"s17-close": "again"})["s17"]["word"], "again")
        self.assertEqual(self.take()["s17"]["word"], "again")
        self.assertEqual(self.said, [])
        other = self.take(chosen={"s17-close": 12})["s17"]
        self.assertEqual((other["seed"], other["word"]), (12, ""))  # another film: the word was not about this one
        self.assertEqual(self.take()["s17"]["seed"], 12)
        self.assertRaisesRegex(ValueError, "q1-close has not come with the seed 12", self.take, {"q1-close": 12})
        self.assertRaisesRegex(ValueError, "There is no film s99", self.take, None, {"s99": "again"})

    def test_the_number_of_cameras_stands_in_the_data_and_stays(self) -> None:
        self.take()
        self.assertEqual(self.made["cameras"], 2)
        self.take(cameras=1), self.take()
        self.assertEqual(self.made["cameras"], 1)

    def test_the_seed_with_natural_blinks_wins(self) -> None:
        self.come("s17-close-11", finish={"blinks": {"many": 1, "longest": 0.52, "at": 3.8}})
        self.assertEqual({k: v["seed"] for k, v in self.take().items()}, {"s17": 12, "q1": 11})

    def test_a_repaired_film_goes_before_the_one_of_the_card_and_a_change_of_the_film_is_seen(self) -> None:
        fixed = self.folder / "repaired"
        self.done, came = fixed, self.done
        self.come("s17-close-11", finish={"blinks": {"many": 0, "longest": 0, "at": 0}}, pictures=9, of=9)
        self.done = [fixed, came]
        self.assertEqual({k: (v["seed"], v["seconds"]) for k, v in self.take().items()}, {"s17": (11, 0.4), "q1": (11, 0.2)})
        self.done = came
        self.assertEqual(self.take()["s17"]["seconds"], 0.44)  # the older film again: it is cut out again too
        self.assertEqual(len(self.said), 1)


class TheStep(InAFolder):
    """python -m trainer gpu step speaking --form ...: with everything at Modal replaced."""

    def setUp(self) -> None:
        super().setUp()
        self.at = self.folder / "avatar"
        shutil.copytree(sample(), self.at / "lesson/try-01", ignore=shutil.ignore_patterns("spoken"))
        figure(self.at / "poses/ready/try-01/pose.png")
        a = types.SimpleNamespace(poses=[types.SimpleNamespace(id="ready", file="poses/ready/try-01/pose.png")])
        for patch in (mock.patch.object(cloud, "folder", return_value=self.folder / "modal"), mock.patch.object(prompt14, "avatar", return_value=(a, self.at)),
                      mock.patch.object(cloud, "rates", return_value=RATES), mock.patch.object(cloud, "walls", return_value=WALLS),
                      mock.patch.object(cloud, "ledger", return_value={"steps": [{"step": "c", "word": "measure", "dollars": 1.0}], "practice": [], "judged": {}})):
            patch.start()
            self.addCleanup(patch.stop)
        self.blocks = films.blocks(self.lesson, sample())
        only = self.blocks[3:4]  # one block: the way of the step is the same, and fast
        self.card = mock.patch.object(cloud, "gpu_step", return_value={}).start()
        self.sent = mock.patch.object(prompt14, "upload_jobs").start()
        mock.patch.object(films, "blocks", return_value=only).start(), mock.patch.object(films, "SILENT", 1.0).start()
        self.addCleanup(mock.patch.stopall)

    def near(self, *sentences: str) -> None:
        (self.at / run.NEAR).parent.mkdir(exist_ok=True)
        (self.at / run.NEAR).write_text(json.dumps(sentences), "utf-8")

    def test_one_camera_unless_the_avatar_names_sentences_for_the_near_one(self) -> None:
        self.assertEqual(run.step(print, seeds=[11], only_cost=True)[0]["pieces"], 5)  # s17 as the one camera sees him, and four silent ones
        self.near("s17")
        self.assertEqual(run.step(print, seeds=[11], only_cost=True)[0]["pieces"], 6)
        self.near("s99")
        self.assertRaisesRegex(cloud.Refused, "names s99", run.step, print, only_cost=True)

    def test_it_says_what_it_is_likely_to_cost_and_then_runs_in_its_own_wall(self) -> None:
        said: list[str] = []
        run.step(said.append)
        self.assertEqual((self.card.call_args.args[:3], self.card.call_args.kwargs), (("d", "speaking", {"run": "speaking-lesson-01"}), {"dollars": 3.0}))
        self.assertEqual(json.loads(said[0])["expected"]["pieces"], 6)  # s17 with two seeds, and four silent ones
        self.assertGreater(json.loads(said[0])["expected"]["dollars"], 0.1)

    def test_only_the_cost_starts_and_changes_nothing(self) -> None:
        self.assertEqual(run.step(print, seeds=[11], only_cost=True)[0]["pieces"], 5)
        self.card.assert_not_called()
        self.sent.assert_not_called()
        self.assertFalse((self.folder / "modal").exists())

    def test_what_has_come_is_not_paid_again_and_stays_in_the_list(self) -> None:
        self.near("s17")
        run.step(lambda _: None, seeds=[11])
        came = self.folder / "modal/runs/speaking-lesson-01/came/done/s17-close-11"
        came.mkdir(parents=True)
        (came / "result.json").write_text(json.dumps({"id": "s17-close-11", "pictures": 10, "of": 10}), "utf-8")
        said: list[str] = []
        run.step(said.append, seeds=[11])
        self.assertEqual(json.loads(said[0])["expected"]["pieces"], 5)
        run.step(said.append, seeds=[12])
        kept = [p["id"] for p in json.loads((self.folder / "modal/runs/speaking-lesson-01/jobs/pieces.json").read_text("utf-8"))]
        self.assertEqual((len(kept), kept[0], kept[-1]), (7, "s17-close-12", "s17-close-11"))

    def test_the_practice_takes_the_shortest_film_of_each_camera(self) -> None:
        self.near("s01")
        with mock.patch.object(films, "blocks", return_value=[*self.blocks[:1], *self.blocks[3:4]]), mock.patch.object(cloud, "cpu_step", return_value={}) as step:
            run.practise(lambda _: None)
        self.assertEqual([p["id"] for p in json.loads((self.folder / "modal/runs/practice-speaking/jobs/pieces.json").read_text("utf-8"))], ["s17-board-11", "s01-close-11"])
        self.assertEqual(step.call_args.args[1:3], ("speaking_try", {"run": "practice-speaking", "deadline": 480}))
        self.card.assert_not_called()

    def test_a_word_for_a_film_is_understood_or_refused(self) -> None:
        self.assertRaisesRegex(cloud.Refused, "have not been made yet", run.films, [])
        run.step(lambda _: None)
        self.assertRaisesRegex(cloud.Refused, "is not understood", run.films, ["s17=nice"])
        self.assertRaisesRegex(cloud.Refused, "--cameras 1 or", run.films, ["--cameras", "3"])
        with mock.patch.object(films, "take_in", return_value={"cameras": 1, "films": []}) as take:
            self.assertEqual(run.films(["s02-s03-board=12", "--cameras", "1", "s17-close=again"]), {"lesson": "try-01", "cameras": 1, "films": {}})
        self.assertEqual((take.call_args.args[3:5], take.call_args.args[6]), (({"s02-s03-board": 12}, {"s17-close": "again"}), 1))


if __name__ == "__main__":
    unittest.main()
