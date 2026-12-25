"""The live lesson: its timeline. Nothing here needs a sound file, a GPU or the internet."""
from __future__ import annotations

import random
import unittest

from ..contract import Lesson
from ..lists import load
from ..live import timeline
from ..live.timeline import MOST_SILENCE, plan, silences, way

SAMPLE = Lesson(**load("sample_lesson"))
MOVES = {w.id: w for w in timeline.movements()}


def check(test: unittest.TestCase, lesson: Lesson, cues) -> None:
    """What every timeline has to keep."""
    pose, free = "ready", 0.0
    for c in (c for c in cues if c.what == "movement"):
        m = MOVES[c.id]
        test.assertEqual(m.start, pose, f"{c.step}: {c.id} begins in “{m.start}”, he stands in “{pose}”: a jump")
        test.assertGreaterEqual(c.at + 0.002, free, f"{c.step}: {c.id} begins before the last movement ends")
        test.assertAlmostEqual(c.seconds, m.seconds / c.speed, delta=0.01)
        test.assertTrue(c.speed == 1 or (m.group in timeline.MAY_HURRY and c.speed <= timeline.FASTER), f"{c.id} plays {c.speed} times as fast")
        pose, free = m.end, c.at + c.seconds
    said = [c for c in cues if c.what == "say"]
    for a, b in zip(said, said[1:]):
        test.assertGreaterEqual(b.at + 0.002, a.at + a.seconds, f"{b.step} speaks over {a.step}")
    for a, b, why in silences(cues):
        test.assertTrue(b - a <= MOST_SILENCE + 0.002 or why, f"silent from {a} to {b} without a reason")
    steps = {s.id: s for s in lesson.steps}
    for c in cues:
        if c.what == "write" and c.id.isdigit() and steps[c.step].event == "board.write":
            part, words = steps[c.step].parts[int(c.id)], next(s for s in said if s.step == c.step)
            test.assertGreaterEqual(c.at + 0.002, words.at + part.at, f"{c.step}: “{part.write}” appears before its word")
            test.assertLessEqual(c.at, words.at + part.at + part.speech_seconds + timeline.WORD_LATE + 0.002,
                                 f"{c.step}: “{part.write}” appears after its word")
            at_board = [m for m in cues if m.what == "movement" and m.at <= c.at]
            test.assertTrue(at_board and MOVES[at_board[-1].id].end == f"write{steps[c.step].height}", f"{c.step}: he writes without being at the board")
    strokes = sorted((c.at, c.at + c.seconds) for c in cues if c.what == "write" and c.id.isdigit())
    for (_, end), (start, _) in zip(strokes, strokes[1:]):
        test.assertGreaterEqual(start + 0.002, end, "two groups of strokes at once")


def random_lesson(seed: int) -> Lesson:
    """Steps of the sample lesson in another order, with other lengths: every kind of step after every other."""
    luck = random.Random(seed)
    steps, line = [], 0
    for i in range(luck.randint(6, 30)):
        s = luck.choice(SAMPLE.steps[1:-1]).model_copy(deep=True)
        if s.event == "board.new_page":
            line = 0
        if s.event == "board.write":
            line = min(line + 1, 5)
            s.line, s.height = line, timeline.height_of(line)
        stretch = luck.uniform(0.8, 1.6)  # a voice speaks a little faster or slower, not twice as fast
        s.seconds = round(s.seconds * stretch, 2)
        for p in s.parts:
            p.at, p.speech_seconds, p.write_seconds = (round(v * stretch, 2) for v in (p.at, p.speech_seconds, p.write_seconds))
        s.id = f"r{i:02}"
        steps.append(s)
    return SAMPLE.model_copy(update={"steps": [SAMPLE.steps[0], *steps, SAMPLE.steps[-1]], "questions": []})


class Timeline(unittest.TestCase):
    def test_the_sample_lesson(self):
        cues = plan(SAMPLE)
        check(self, SAMPLE, cues)
        self.assertTrue(90 <= timeline.length(cues) <= 130, timeline.length(cues))
        self.assertEqual({c.step for c in cues if c.what == "say"}, {s.id for s in SAMPLE.steps if s.audio})
        self.assertEqual([c.id for c in cues if c.what == "page"], ["new"])
        self.assertEqual([c.id for c in cues if c.what == "view"], ["close", "board", "close"])
        self.assertEqual(sorted(why for a, b, why in silences(cues) if b - a > MOST_SILENCE), ["a question to the class"] * 3)
        self.assertEqual(sum(c.what == "write" and c.id.isdigit() for c in cues), sum(len(s.parts) for s in SAMPLE.steps) + 1)  # and one underline

    def test_he_turns_while_the_last_sentence_runs(self):
        cues = plan(SAMPLE)
        s03 = next(c for c in cues if c.what == "say" and c.step == "s03")
        turn = next(c for c in cues if c.what == "movement" and c.id.startswith("to_board"))
        self.assertLess(turn.at, s03.at + s03.seconds)

    def test_the_ways_between_poses(self):
        self.assertEqual([w.id for w in way("ready", "write3")], ["to_board_1", "up_3"])
        self.assertEqual([w.id for w in way("write2", "aside")], ["down_2", "leave_board"])
        self.assertEqual(way("aside", "aside"), [])
        self.assertEqual([timeline.height_of(n) for n in range(1, 6)], [1, 2, 3, 3, 4])

    def test_two_hundred_random_lessons(self):
        for seed in range(200):
            with self.subTest(seed=seed):
                lesson = random_lesson(seed)
                check(self, lesson, plan(lesson))

    def test_the_pages_test_the_timeline_of_today(self):
        self.assertEqual(timeline.FIXTURE.read_text("utf-8"), timeline.fixture(), "sample-timeline.json is old: python -m trainer.live.timeline --fixture")
