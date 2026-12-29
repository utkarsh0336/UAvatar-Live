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


def jumps(a: str, b: str) -> bool:
    """From one line to another only his hand goes: between the four writing poses there is no jump."""
    return a != b and not (a.startswith("write") and b.startswith("write"))


def check(test: unittest.TestCase, lesson: Lesson, cues) -> None:
    """What every timeline has to keep."""
    pose, free = "ready", 0.0
    for c in (c for c in cues if c.what == "movement"):
        m = MOVES[c.id]
        test.assertFalse(jumps(m.start, pose), f"{c.step}: {c.id} begins in “{m.start}”, he stands in “{pose}”: a jump")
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
        # Nothing comes onto the board without his hand: he stands there already, and he does not go away before it is done.
        if c.what in ("write", "page"):
            test.assertTrue(c.id.isdigit() or c.what == "page", f"{c.step}: {c.id} comes by itself")
            before = [m for m in cues if m.what == "movement" and m.at < c.at + 0.002]
            test.assertTrue(before and MOVES[before[-1].id].end.startswith("write"), f"{c.step}: he writes without being at the board")
            test.assertGreaterEqual(c.at + 0.002, before[-1].at + (before[-1].seconds if jumps(MOVES[before[-1].id].start, MOVES[before[-1].id].end) else 0), f"{c.step}: he writes on his way")
            took = c.seconds or timeline.SWEEP
            test.assertFalse([m.id for m in cues if m.what == "movement" and jumps(MOVES[m.id].start, MOVES[m.id].end) and c.at + 0.002 < m.at < c.at + took - 0.002], f"{c.step}: he goes away while he writes")
    # One camera that never moves; and what he says to the class he says before the class, not on his way.
    test.assertEqual([(c.at, c.id) for c in cues if c.what == "view"], [(0, "board")])
    for s in (s for s in said if s.step in timeline.facing(lesson)):
        for m in (m for m in cues if m.what == "movement" and MOVES[m.id].start != MOVES[m.id].end):
            test.assertTrue(m.at + m.seconds <= s.at + 0.002 or m.at >= s.at + s.seconds - 0.002, f"{s.step}: he says it to the class while {m.id} runs")
    for m in (m for m in cues if m.what == "movement" and MOVES[m.id].end == "ready" and MOVES[m.id].start != "ready"):  # nor does the class see closed lips over his voice
        test.assertFalse([s.step for s in said if s.at < m.at + timeline.AWAY + 0.01 and m.at + timeline.AWAY + 0.01 < s.at + s.seconds], f"{m.id} at {m.at}: he still speaks to the board")
    strokes = sorted((c.at, c.at + c.seconds) for c in cues if c.what == "write")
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
        self.assertEqual({why for a, b, why in silences(cues) if b - a > MOST_SILENCE}, {"a question to the class", "a new page", "he turns round"})
        self.assertEqual(sum(why == "a question to the class" for *_, why in silences(cues)), 3)
        marks = [s.id for s in SAMPLE.steps if s.event in timeline.MARKS]
        self.assertEqual(sum(c.what == "write" for c in cues), sum(len(s.parts) for s in SAMPLE.steps) + len(marks))
        self.assertEqual([c.step for c in cues if c.what == "write" and c.why], marks)  # what he points at, he underlines

    def test_he_turns_and_then_he_speaks(self):
        """One camera sees his lips, or his back and his hand: he does not speak to the class over his shoulder."""
        cues = plan(SAMPLE)
        said = {c.step: c for c in cues if c.what == "say"}
        turns = [c for c in cues if c.what == "movement" and c.id.startswith("to_board")]
        self.assertGreaterEqual(turns[0].at + 0.002, said["s03"].at + said["s03"].seconds)
        self.assertEqual({s.id for s in SAMPLE.steps if s.audio and not s.event.startswith("board.")}, timeline.facing(SAMPLE))  # here every run is long enough to turn round for

    def test_a_short_word_between_two_lines_he_says_at_the_board(self):
        steps = {s.id: s for s in SAMPLE.steps}
        told = lambda seconds: SAMPLE.model_copy(update={"steps": [steps["s01"], steps["s04"], steps["s06"].model_copy(update={"seconds": seconds, "wait": 0}), steps["s09"], steps["s23"]]})  # noqa: E731
        self.assertEqual(timeline.facing(told(1.5)), {"s01", "s23"})
        self.assertEqual(timeline.facing(told(3.5)), {"s01", "s06", "s23"})
        turns = lambda lesson: sum(c.id.startswith("to_class") for c in plan(lesson))  # noqa: E731
        self.assertEqual((turns(told(1.5)), turns(told(3.5))), (1, 2))

    def test_after_a_long_line_he_has_time_to_step_back(self):
        cues = [c for c in plan(SAMPLE) if c.what == "write"]
        last = [c for c in cues if c.step == "s09"][-1]
        after = next(c for c in cues if c.at > last.at)
        self.assertGreaterEqual(after.at + 0.002, last.at + last.seconds + timeline.STEP_BACK)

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

    def test_from_one_line_to_the_next_only_his_hand_goes(self):
        cues = plan(SAMPLE)
        self.assertEqual([MOVES[c.id].group for c in cues if c.what == "movement" and MOVES[c.id].start.startswith("write") and MOVES[c.id].end.startswith("write")], [])
        poses = [pose for _, pose in timeline.heights(SAMPLE, cues)]
        self.assertEqual(poses, [timeline.pose_for(s) for s in SAMPLE.steps if s.event in timeline.BOARD])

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
        test.assertFalse(jumps(m.start, pose), f"{c.step}: {c.id} begins in “{m.start}”, he stands in “{pose}”: a jump")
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
        if c.what == "write":  # his arm has the height of the line
            now = [b for b in body if b.at < c.at + 0.002][-1]
            test.assertEqual(moves[now.id].end, timeline.pose_for(next(s for s in lesson.steps if s.id == c.step)), f"{c.step}: he writes in {now.id}")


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
