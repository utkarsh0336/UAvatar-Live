"""The live lesson: its timeline. Nothing here needs a sound file, a GPU or the internet."""
from __future__ import annotations

import contextlib
import io
import random
import unittest

from ..contract import Lesson
from ..lists import load
from ..live import rehearse, rules, timeline
from ..live.chooser import AtRandom
from ..live.session import AHEAD, READ, Session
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

    def test_the_arm_rises_with_the_word(self):
        """His hands come together first: so the clip of pointing begins long enough before the word, and he is at the side by then."""
        cues = plan(SAMPLE)
        point = next(c for c in cues if c.what == "movement" and c.id.startswith("point_"))
        said = next(c for c in cues if c.what == "say" and c.step == point.step)
        self.assertAlmostEqual(said.at - point.at, timeline.EARLY + timeline.RISES, delta=0.01)

    def test_he_points_twice_in_a_row(self):
        """The second time is cut short, and the first time still holds him up: then that one is cut short too."""
        lesson = random_lesson(144)
        self.assertIn(["board.point", "board.point", "board.write"], [[s.event for s in lesson.steps[i:i + 3]] for i in range(len(lesson.steps))])
        self.assertEqual([(a, b) for a, b, why in silences(plan(lesson)) if b - a > MOST_SILENCE and not why], [])

    def test_the_pages_test_the_timeline_of_today(self):
        self.assertEqual(timeline.FIXTURE.read_text("utf-8"), timeline.fixture(), "sample-timeline.json is old: python -m trainer.live.timeline --fixture")


def check_rules(test: unittest.TestCase, lesson: Lesson, cues) -> None:
    """What every whole plan has to keep (choice_rules.json): every second of the body planned, no jump, the limits of repeating, the mood."""
    end, moves = timeline.length(cues), rules.moves()
    body = sorted((c for c in cues if c.what == "movement"), key=lambda c: c.at)
    test.assertLessEqual(body[0].at, rules.GAP, "nothing is planned at the beginning")
    pose, free, done = "ready", 0.0, []
    for c in body:
        m = moves[c.id]
        test.assertEqual(m.start, pose, f"{c.step}: {c.id} begins in “{m.start}”, he stands in “{pose}”: a jump")
        test.assertGreaterEqual(c.at + 0.002, free, f"{c.step}: {c.id} begins before the last movement ends")
        test.assertLessEqual(c.at - free, rules.GAP, f"nothing is planned from {free:.2f} to {c.at:.2f}")
        test.assertLessEqual(c.seconds, MOVES[c.id].seconds / c.speed + 0.01, f"{c.id} lasts longer than its clip")
        test.assertTrue(c.why, f"{c.step}: {c.id} without a reason")
        if done and done[-1] == c.id:
            test.assertLessEqual(len(rules.neutral(pose, m.group)), 1, f"{c.id} twice in a row")
        if pose == m.end and not m.meaning and len(rules.neutral(pose, m.group)) > rules.LAST and m.group in ("talk", "wait"):
            test.assertNotIn(c.id, done[-rules.LAST:], f"{c.id} again within the last three")
        if m.meaning and m.group in ("talk", "ask", "feel"):
            earlier = [b for b in body if b.id == c.id and c.at - rules.MEANING_AGAIN < b.at < c.at]
            test.assertFalse(earlier, f"{c.id} again within {rules.MEANING_AGAIN:.0f} s")
        pose, free = m.end, c.at + c.seconds
        done.append(c.id)
    test.assertGreaterEqual(free, end - rules.GAP, f"nothing is planned from {free:.2f} to the end at {end:.2f}")
    asked = {s.id: s.expression for s in lesson.steps}
    for c in cues:
        test.assertFalse(c.what == "movement" and moves[c.id].group == "feel", f"{c.id} in a lesson without a student: praise or thinking before an answer")
        if c.what == "expression" and c.id in rules.NOD:
            test.assertEqual(asked[c.step], c.id, f"{c.step}: {c.id}, but no answer was checked and the lesson does not ask for it")
        if lesson.mood == "serious":
            test.assertNotIn(c.id, rules.CHEERFUL, f"{c.step}: {c.id} in a serious lesson")
        if c.what in ("movement", "expression", "view"):
            test.assertTrue(c.why, f"{c.step}: {c.what} {c.id} without a reason")


class Rules(unittest.TestCase):
    def test_the_sample_lesson(self):
        cues = rules.full(SAMPLE)
        check_rules(self, SAMPLE, cues)
        self.assertEqual(cues, rules.full(SAMPLE), "the same lesson gives the same plan: after a lost connection it goes on as before")
        said = {c.step: c.at for c in cues if c.what == "say"}
        self.assertIn(("talk_equal", said["s06"]), [(c.id, c.at) for c in cues], "a rule is timed to its word")
        self.assertEqual([(c.step, c.id) for c in cues if c.what == "expression"],
                         [("s01", "smile"), ("s05", "waiting"), ("s12", "waiting"), ("s20", "big_smile"), ("s22", "waiting"), ("s23", "smile")])

    def test_two_hundred_random_lessons(self):
        for seed in range(200):
            with self.subTest(seed=seed):
                lesson = random_lesson(seed).model_copy(update={"mood": random.Random(seed).choice(["cheerful", "serious"])})
                cues = rules.full(lesson, AtRandom(seed))
                check(self, lesson, [c for c in timeline.plan(lesson)])
                check_rules(self, lesson, cues)

    def test_a_serious_lesson(self):
        serious = SAMPLE.model_copy(update={"mood": "serious"})
        cues = rules.full(serious)
        check_rules(self, serious, cues)
        self.assertEqual({c.id for c in cues if c.what == "expression"}, {"serious", "waiting"})

    def test_no_nod_smile_or_praise_before_an_answer_is_checked(self):
        luck = random.Random(7)
        for _ in range(200):
            event, mood, checked = luck.choice(["answer.right", "answer.wrong", "answer.yes", "answer.no"]), luck.choice(["cheerful", "serious"]), luck.random() < 0.5
            done = rules.react(event, "ready", mood, checked)
            ids = {id for _, id, _ in done}
            if not checked:
                self.assertFalse(ids & set(rules.NOD), f"{event} not checked: {ids}")
            if mood == "serious":
                self.assertFalse(ids & set(rules.CHEERFUL), f"{event} in a serious lesson: {ids}")
            moves = rules.moves()
            for what, id, why in done:
                self.assertTrue(why)
                if what == "movement":
                    self.assertEqual((moves[id].start, moves[id].end), ("ready", "ready"), "from the present pose")
        self.assertEqual([id for _, id, _ in rules.react("answer.right", "ready", "cheerful", checked=True)], ["praise_1", "big_smile"])
        self.assertEqual(rules.react("answer.preparing", "ready", "cheerful", waited=0.5), [], "thinking only after one second")
        listen = rules.react("student.speaks", "aside", "cheerful")
        self.assertEqual(rules.moves()[listen[0][1]].start, "aside")

    def test_rehearse_writes_the_whole_plan(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rehearse.main([])
        text = out.getvalue()
        self.assertIn("talk_equal", text)
        self.assertIn("the end", text)
        self.assertNotIn("WITHOUT A REASON", text)


class Browser:
    """What the browser keeps of the plans: each plan replaces everything from its start on."""

    def __init__(self) -> None:
        self.cues: list = []
        self.until = 0.0
        self.lines, self.sounds, self.captions = {}, {}, {}

    def take(self, messages) -> None:
        for m in messages:
            if m.type == "plan":
                self.cues = [c for c in self.cues if c.at < m.start or c.at >= m.until] + list(m.cues)
                self.until = max(self.until, m.until)
            elif m.type == "line":
                self.lines[m.step] = m
            elif m.type == "sound":
                self.sounds[m.id] = m
            elif m.type == "caption":
                self.captions[m.at] = m

    def reaches(self) -> float:
        return self.until


def say(session: Session, **message):
    return session.answer(READ.validate_python(message))


class LiveSession(unittest.TestCase):
    def test_the_whole_lesson_through_the_session(self):
        session, browser = Session(SAMPLE, "lesson/try-01/"), Browser()
        browser.take(say(session, type="hello", lesson=SAMPLE.id))
        t = 0.0
        while t < session.length:
            browser.take(say(session, type="ready", until=t))
            self.assertGreaterEqual(browser.reaches(), min(t + AHEAD, session.length), f"at {t:.1f} s the plan does not reach two seconds ahead")
            t += 0.5
        self.assertEqual(sorted(browser.cues, key=str), sorted(session.cues, key=str), "the plans together are the whole lesson")
        self.assertEqual(set(browser.lines), {s.id for s in SAMPLE.steps if s.event == "board.write"})
        self.assertEqual([browser.lines[s].page for s in ("s04", "s15", "s19")], [0, 0, 1])
        self.assertEqual(browser.sounds["s04"].file, "lesson/try-01/lesson-audio/s04.mp3")
        self.assertEqual(len(browser.captions), sum(1 for s in SAMPLE.steps if s.audio))

    def test_after_a_lost_connection_it_goes_on_at_the_same_stroke(self):
        luck, whole = random.Random(3), Session(SAMPLE, "").cues
        writing = [c for c in whole if c.what == "write" and c.id.isdigit()]
        for _ in range(10):
            cue = luck.choice(writing)
            session, browser = Session(SAMPLE, ""), Browser()
            got = say(session, type="hello", lesson=SAMPLE.id, at={"step": cue.step, "part": int(cue.id), "stroke": 2})
            browser.take(got)
            plan = next(m for m in got if m.type == "plan")
            self.assertLessEqual(plan.start, cue.at)
            self.assertIn(cue, plan.cues, "the part of that stroke is planned again")
            self.assertEqual([c for c in whole if plan.start <= c.at < browser.reaches()], browser.cues, "the same plan as before")

    def test_a_step_back_gets_its_seconds_again(self):
        session, browser = Session(SAMPLE, ""), Browser()
        browser.take(say(session, type="hello", lesson=SAMPLE.id))
        for t in range(0, 40, 2):
            browser.take(say(session, type="ready", until=t))
        say(session, type="back")
        got = say(session, type="ready", until=10)
        self.assertTrue(got and got[0].type == "plan" and got[0].start <= 10)

    def test_what_the_session_refuses(self):
        session = Session(SAMPLE, "")
        self.assertEqual(say(session, type="ready", until=1)[0].problem.say, "Say hello first.")
        self.assertEqual(say(session, type="hello", lesson="another")[0].type, "problem")
        say(session, type="hello", lesson=SAMPLE.id)
        self.assertEqual(say(session, type="pause", at={"step": "s04"})[0].now, "paused")
        self.assertEqual(say(session, type="go_on")[0].now, "teaching")
        self.assertEqual(say(session, type="bye")[0].now, "ended")
        with self.assertRaises(ValueError):
            say(Session(SAMPLE, ""), type="hello", lesson=SAMPLE.id, at={"step": "s99"})
