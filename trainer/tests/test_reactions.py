"""His small reactions (trainer/live/reactions.py): the shared cases of docs/reactions/cases.json as they fit a class, the rules of a class, and the line: with the switch off everything as
before. No GPU, no sound card, no internet. What this cannot show is how it looks: that needs a real card, a real avatar and people who watch."""
from __future__ import annotations

import asyncio
import functools
import json
import os
import unittest
from unittest import mock

from ..contract import Lesson
from ..contract.models import React, Reaction, Sound
from ..lists import load
from ..live import faces, knowledge, knowledge_server, reactions, rules, sentences, session, speech, talk, turns
from ..live.call import Call, CallNews, Hands
from ..live.reactions import Has, Manner
from ..live.speech import Speech, Spoken
from ..settings import REPO
from . import test_call
from .test_call import Mind, by_the_clock, hum, quiet

SHARED = json.loads((REPO / "docs/reactions/cases.json").read_text("utf-8"))
ON, OFF = mock.patch.dict(os.environ, {reactions.ON: "1"}), mock.patch.dict(os.environ, {reactions.ON: "0"})
# In a class the words of a student about his own life or feelings are not read as a mood. What is wrong there is wrong here too (`never`), but he does not have to show joy or pity.
PRIVATE = {"good_news"}
OWN_FEELING = {"bad-4"}  # "I feel very sad today."


def heard(say: str, before=(), mood="cheerful", answering=False, pose="ready", seed=0, has=None) -> tuple[Manner, Reaction | None]:
    m = Manner("s1", mood, seed, has)
    for i, line in enumerate(before):
        m.begins(i * 20)
        m.hears(line, i * 20 + 2, 32000, pose)
    at = len(before) * 20
    m.begins(at)
    return m, m.hears(say, at + 2, 32000, pose, answering)


class TheSharedCases(unittest.TestCase):
    def test_nothing_wrong_in_any_of_them(self):
        for c in SHARED["cases"]:
            for seed in range(5):
                for answering in (False, True):
                    with self.subTest(c["id"], seed=seed, answering=answering):
                        _, r = heard(c["say"], c.get("before", ()), seed=seed, answering=answering)
                        self.assertNotIn(r.reaction if r else "still", c["never"])

    def test_what_fits_a_class_is_shown_with_the_right_manner(self):
        for c in SHARED["cases"]:
            if c["kind"] in PRIVATE or c["id"] in OWN_FEELING:
                continue
            with self.subTest(c["id"]):
                _, r = heard(c["say"], c.get("before", ()))
                if c.get("must"):
                    self.assertIsNotNone(r)
                if r and r.reaction != "still":
                    self.assertIn(r.reaction, c["may"])
                    self.assertIn(r.emotion, c["emotion"])

    def test_private_words_change_nothing(self):
        for say in ("I got the job!", "I feel very sad today.", "I am so happy.", "I am angry and tired."):
            _, r = heard(say)
            self.assertEqual((r.reaction, r.emotion), ("nod", "neutral"), say)
            self.assertEqual(heard("Thank you.", [say])[1].reaction, "warm_smile", "a feeling is not kept")

    def test_while_he_speaks(self):
        for c in SHARED["spoken"]:
            for seed in range(5):
                with self.subTest(c["id"], seed=seed):
                    m, _ = heard(c["heard"], seed=seed)
                    words = [(w, i * 0.3, 0.25) for i, w in enumerate(c["answer"].split())]
                    r = m.says(c["answer"], "call1", 0.0, 4.0, "ready", words)
                    if r and r.reaction != "still":
                        self.assertIn(r.reaction, c["may"])


class TheRulesOfAClass(unittest.TestCase):
    def test_an_answer_that_is_not_checked_gets_no_nod_no_smile_no_praise(self):
        for say in ("It is five.", "Five.", "Because both sides stay the same.", "I think it is x plus three.", "Is it five?", "Yes.", "No."):
            for seed in range(20):
                m, r = heard(say, answering=True, seed=seed)
                self.assertNotIn(r.reaction if r else "", reactions.PRAISE, say)
                self.assertNotIn(r.movement if r else "", ("listen_3", "listen_4", "listen_8", "praise_1", "praise_2"))
                for i, line in enumerate(("Well done, that is wonderful!", "So x is five.")):
                    r = m.says(line, "call1", 0, 10.0 * (i + 1), "ready", unchecked=True)
                    self.assertNotIn(r.reaction if r else "", reactions.PRAISE, line)
        for seed in range(50):
            m = Manner("s1", seed=seed)
            m.begins(0)
            given = [m.dip(t, 0, "ready", True) for t in range(2, 60, 2)]
            self.assertFalse(reactions.PRAISE & {r.reaction for r in given if r}, "also not while the words are not known yet")

    def test_right_is_warm_wrong_is_calm_and_clear(self):
        m, _ = heard("It is five.", answering=True)
        right = m.says("Yes, it is five.", "call1", 0, 4.0, "ready", checked=True)
        self.assertEqual((right.reaction, right.emotion, right.expression), ("warm_smile", "glad", "big_smile"))
        self.assertIn(right.movement, ("praise_1", "praise_2"))
        m, _ = heard("It is six.", answering=True)
        wrong = m.says("Look at the left side once more.", "call1", 0, 14.0, "ready", checked=False)
        self.assertEqual((wrong.reaction, wrong.emotion, wrong.expression), ("head_tilt", "neutral", "check_that"))
        self.assertEqual([reactions.voice(checked=True), reactions.voice(checked=False), reactions.voice(checked=True, mood="serious"), reactions.voice("slower"), reactions.voice("question")],
                         ["warm", "clear", "", "clear", ""])

    def test_slower_and_again_are_understood(self):
        for say in ("Slower please.", "Can you say that again?", "I do not understand."):
            self.assertEqual(heard(say)[1].reaction, "nod", say)
            self.assertEqual(heard(say, answering=True)[1].reaction, "nod", "a wish, not an answer")

    def test_never_scolding_and_nothing_to_silence(self):
        for say in ("You are stupid.", "Shut up, you idiot."):
            self.assertEqual(heard(say)[1].reaction, "still", say)
        m = Manner("s1")
        m.begins(0)
        self.assertEqual(m.pause(9, 0, "ready").reaction, "slow_lids")

    def test_a_serious_lesson_stays_serious(self):
        lines = [c["say"] for c in SHARED["cases"]] + ["Okay, that makes sense.", "Thanks!"]
        said = [c["answer"] for c in SHARED["spoken"]] + ["Well done!", "That is surprising.", "So x is five.", "Remember: both sides."]
        off = set(rules.off_in("serious"))
        for seed in range(10):
            for i, say in enumerate(lines):
                m, r = heard(say, mood="serious", seed=seed)
                more = [m.says(s, "call1", 0, 10.0 * k + 10, "ready", checked=True if k == i else None) for k, s in enumerate(said)]
                for x in filter(None, (r, *more)):
                    self.assertNotIn(x.reaction, reactions.CHEERFUL)
                    self.assertNotIn(x.emotion, ("glad", "surprised"))
                    self.assertFalse({x.expression, x.movement} & off)

    def test_while_his_hand_is_at_the_board_only_his_face_moves_a_little(self):
        for pose in ("write1", "write2", "write3", "turned"):
            for seed in range(10):
                for c in SHARED["cases"]:
                    _, r = heard(c["say"], c.get("before", ()), pose=pose, seed=seed)
                    if r:
                        self.assertEqual(r.movement, "")
                        self.assertNotIn(r.reaction, reactions.LARGE)
                        self.assertLessEqual(r.intensity, reactions.SMALL_MOST)

    def test_a_movement_begins_and_ends_in_his_pose_and_has_its_rest(self):
        ways = rules.moves()
        for pose in ("ready", "aside"):
            m = Manner("s1", seed=3)
            moved = []
            for t in range(0, 300, 10):
                m.begins(t)
                if (r := m.hears("What is x?" if t % 20 else "Okay.", t + 8, 0, pose)) and r.movement:
                    self.assertEqual((ways[r.movement].start, ways[r.movement].end), (pose, pose))
                    moved.append(t)
            self.assertTrue(moved, pose)
        m, r = heard("What is x?")
        self.assertEqual(r.movement, "", "he has just turned to the student (rules.react)")

    def test_an_avatar_without_a_clip_gets_his_calm_look(self):
        none, some = Has(frozenset(), frozenset()), Has(frozenset({"yes", "waiting"}), frozenset({"listen_1"}))
        self.assertEqual(reactions.look("warm_smile", "cheerful", none), "neutral")
        self.assertEqual(reactions.look("warm_smile", "serious", none), "serious")
        self.assertEqual(reactions.look("head_tilt", "cheerful", none, "listening"), "listening")
        self.assertEqual(reactions.look("nod", "cheerful", some), "yes")
        self.assertEqual(reactions.look("brief_surprise", "cheerful", some), "waiting")
        self.assertEqual(reactions.look("soft_concern", "cheerful", some), "neutral", "never another feeling")
        known = {e["id"] for e in load("expressions")["expressions"]}
        self.assertTrue(all(i in known for ids in reactions.LOOKS.values() for i in ids))
        self.assertEqual(set(reactions.LOOKS), set(SHARED["reactions"]))
        for t in range(0, 200, 10):
            m = Manner("s1", seed=t, has=some)
            r = m.hears("What is x?", t + 10, 0, "ready")
            self.assertIn(r.movement, ("", "listen_1"))

    def test_rest_no_repeats_and_the_same_seed_gives_the_same(self):
        def talk_(seed: int) -> list[tuple]:
            m, out = Manner("s1", seed=seed), []
            for turn in range(12):
                m.begins(turn * 14)
                out += [m.dip(turn * 14 + t / 10, 0, "ready", False) for t in range(0, 50)]
                out.append(m.hears("And so we went on.", turn * 14 + 6, 0, "ready"))
                out += [m.says(f"Sentence number {k} of this answer.", f"call{turn}", k, turn * 14 + 7 + k, "ready") for k in range(6)]
            return [(r.turn_id, r.clause_id, r.phase, r.reaction, r.intensity, r.movement) for r in out if r]
        self.assertEqual(talk_(1), talk_(1))
        self.assertNotEqual(talk_(1), talk_(2))
        m, given = Manner("s1", seed=4), []
        m.begins(0)
        for t in range(0, 1200):
            if r := m.dip(t / 10, 0, "ready", False):
                given.append((t / 10, r.reaction))
        self.assertTrue(all(b[0] - a[0] >= reactions.REST_DIP[0] for a, b in zip(given, given[1:])), given)
        self.assertFalse([1 for a, b in zip(given, given[1:]) if a[1] == b[1] and b[0] - a[0] < reactions.SAME])
        keys = [(t, c, p) for t, c, p, *_ in talk_(3)]
        self.assertEqual(len(keys), len(set(keys)), "every one has its own number")

    def test_his_own_words(self):
        m = Manner("s1")
        m.begins(0)
        for i, (line, want, emotion) in enumerate((("Many people died in that war.", "soft_concern", "serious"), ("That is surprising.", "slow_lids", "serious"))):
            r = m.says(line, "call1", 0, 20.0 * i, "ready")
            self.assertEqual((r.reaction, r.emotion), (want, emotion), line)
        for line, want in (("What happens with both sides?", "brow_raise"), ("It is surprising.", "brief_surprise"), ("Remember: both sides.", "firm"), ("So x is five.", "nod"),
                           ("Nobody was hurt.", None), ("It is not surprising.", None)):
            self.assertEqual(next((r for r, _ in reactions.to_line(line, first=False).some), None), want, line)

    def test_a_question_is_looked_at_with_its_last_word(self):
        m = Manner("s1")
        m.begins(0)
        r = m.says("What is x?", "call1", 2.0, 5.0, "ready", [("What", 0.0, 0.2), ("is", 0.2, 0.2), ("x?", 0.5, 0.4)], 24000)
        self.assertEqual((r.reaction, r.clock, r.sample_rate, r.offset_samples), ("brow_raise", "output", 24000, 60000))

    def test_a_prepared_lesson(self):
        lesson = Lesson.model_validate(load("sample_lesson"))
        plain = rules.full(lesson)
        more = reactions.in_lesson(lesson, plain)
        self.assertEqual([reactions.of_words(t) for t in ("It is surprising.", "Well done!", "Many people died in that war.", "Nobody was hurt.", "We write it down.", "")],
                         ["surprise", "", "serious", "", "", ""])
        self.assertEqual([reactions.of_words("It is surprising.", "serious"), reactions.of_words("It is surprising.", sombre=True)], ["waiting", "waiting"], "only the eyebrows")
        allowed = {e["id"] for e in load("expressions")["expressions"] if e["serious_lesson"]} | {""}
        for text in ("It is surprising.", "Welcome, hello!", "Congratulations!", "Many people died in that war.", "What do we do now?", "Remember this.", "Did you know that?"):
            self.assertIn(reactions.of_words(text, "serious"), allowed, text)
        self.assertEqual(more, reactions.in_lesson(lesson, plain), "the same lesson, the same looks")
        body = [c for c in plain if c.what == "write"]
        for c in more:
            self.assertEqual(c.what, "expression")
            self.assertFalse([w for w in body if w.at < c.at + c.seconds and c.at < w.at + w.seconds], "not while he writes")
        with OFF:
            self.assertEqual(session.Session(lesson, "").cues, session.Session(lesson, "").cues)
            self.assertEqual([c for c in session.Session(lesson, "").cues if c.why.startswith("the words of the lesson")], [])
        with ON:
            self.assertEqual(len([c for c in session.Session(lesson, "").cues if c.why.startswith("the words of the lesson")]), len(more))
        grim = lesson.model_copy(update={"mood": "serious"})
        self.assertFalse({c.id for c in reactions.in_lesson(grim, rules.full(grim))} & set(rules.off_in("serious")))


class TheVoice(unittest.TestCase):
    def test_a_manner_is_a_part_of_the_key(self):
        with mock.patch.object(sentences, "data", lambda: REPO / "nowhere"):
            kept = sentences.Kept("")
            names = {kept.name("It is five.", tone) for tone in ("calm", "calm+clear", "calm+warm", "serious", "serious+clear")}
            self.assertEqual(len(names), 5)
            self.assertEqual(kept.name("It is five.", "calm+loud"), kept.name("It is five.", "calm"), "one that nobody knows adds nothing")
        calm = load("voice")["style_for_tone"]["calm"]
        self.assertEqual(sentences.style("calm"), calm, "what was prepared before stays")
        self.assertTrue(sentences.style("calm+clear").startswith(calm))

    def test_the_stand_in_is_slower_too(self):
        s, asked = Speech(), []
        with mock.patch.object(Speech, "kokoro", lambda _: True), mock.patch.object(Speech, "_ask", lambda _, kind, q: asked.append(q["speed"]) or {"wav": "", "seconds": 1, "words": []}):
            for tone in ("numbers", "numbers+clear", "numbers"):
                s._stand_in("Three.", tone)
        self.assertEqual(asked, [speech.SPEED["numbers"], speech.SPEED["numbers"] * 0.94])

    def test_the_line_keeps_the_tone_of_the_sentence(self):
        t = talk.Talk(session.Session(Lesson.model_validate(load("sample_lesson")), ""), mock.Mock(), Speech(), mock.Mock(), lambda *_: None)
        said = []
        with mock.patch.object(Speech, "speak", lambda _, text, tone, **more: said.append(tone)):
            hands = t._hands()
            for tone in ("calm", "calm+clear", "question+clear"):
                hands.speak("Three plus four equals seven.", tone)
        self.assertEqual(said, ["numbers", "numbers+clear", "question+clear"])


class OnTheLine(unittest.TestCase):
    """The call of test_call.py, with and without his reactions."""

    setUp, run_call, feed = test_call.Talking.setUp, test_call.Talking.run_call, test_call.Talking.feed

    def one(self, script, manner=None, seconds=0.08, asked=False, pose="ready", think=None):
        """As `run_call`, with a Manner."""
        make = functools.partial(Call, manner=manner, pose=lambda: pose)
        with mock.patch("trainer.tests.test_call.Call", make):
            self.sent, self.said_by_student = [], []
            call = self.run_call(script, seconds=seconds, greet=asked, think=think)
        return call, [m for m in self.sent if isinstance(m, Reaction)]

    @by_the_clock
    def test_a_question_and_its_answer(self):
        told = knowledge.Reply(kind="about the lesson", sure=True, sentences=["Think of a scale.", "That is surprising: it stays level.", "What do we take from both sides?"])
        call, given = self.one([0.3, "Why do we have to do it on both sides?", ("until_quiet",)], Manner("s1", seed=1), seconds=0.3, think=lambda *_: told)
        listening, speaking = [r for r in given if r.phase == "listening"], [r for r in given if r.phase == "speaking"]
        self.assertTrue(listening and speaking, given)
        for r in listening:
            self.assertEqual((r.clock, r.sample_rate, r.turn_id), ("input", turns.RATE, 1))
            self.assertLessEqual(r.offset_samples, call.samples)
        for r in speaking:
            self.assertEqual((r.clock, r.turn_id, r.answer), ("output", 1, "call1"))
            # its place in the answer, counted over the sounds that went to the page before it
            at = self.sent.index(r)
            before = sum(m.seconds for m in self.sent[:at] if isinstance(m, Sound) and m.question == "call1")
            sound = next(m for m in self.sent[at:] if isinstance(m, Sound))
            self.assertTrue(before - 0.01 <= r.offset_samples / r.sample_rate <= before + sound.seconds + 0.01, (before, r))
        self.assertTrue(any(isinstance(m, CallNews) and m.now == "heard" for m in self.sent), "the sign on the page stays")
        self.assertFalse([m for m in self.sent if isinstance(m, React) and m.why.startswith("heard:")], "no second system beside it")

    @by_the_clock
    def test_interrupted_the_next_ones_belong_to_a_new_turn(self):
        _, given = self.one([0.3, "Why do we have to do it on both sides?", ("into", 0.5), "Stop, I got it.", ("until_quiet",)], Manner("s1", seed=1), seconds=0.6)
        hush = next(i for i, m in enumerate(self.sent) if isinstance(m, CallNews) and m.hush)
        self.assertTrue(all(r.turn_id == 1 for r in self.sent[:hush] if isinstance(r, Reaction)))
        self.assertTrue(all(r.turn_id > 1 for r in self.sent[hush:] if isinstance(r, Reaction)), given)

    @by_the_clock
    def test_his_answer_to_an_unchecked_answer(self):
        call, given = self.one([("until_quiet",), 0.4, "My name is Dana.", ("until_quiet",), 0.4, "I think it must be seven point two then.", ("until_quiet",)], Manner("s1", seed=1), asked=True)
        self.assertTrue(any(w == "student ends" for _, w, _ in call.record.events))
        last = max(r.turn_id for r in given if r.phase == "listening")
        self.assertFalse(reactions.PRAISE & {r.reaction for r in given if r.turn_id >= last}, given)

    @by_the_clock
    def test_slower_is_also_said_in_another_manner(self):
        for manner in (None, Manner("s1")):
            tones = []
            make = functools.partial(Call, manner=manner)

            def recorded(hands: Hands, send, **more):
                speak = hands.speak
                hands.speak = lambda text, tone, take=0, pace=1.0: tones.append((text, tone)) or speak(text, tone, take, pace)
                return make(hands, send, **more)
            with mock.patch("trainer.tests.test_call.Call", recorded):
                self.sent, self.said_by_student = [], []
                self.run_call([0.3, "What does three x mean?", ("until_quiet",), 0.4, "Slower please.", ("until_quiet",)])
            clear = [text for text, tone in tones if tone.endswith("+clear")]
            self.assertEqual(bool(clear), manner is not None, tones)
            self.assertFalse(set(clear) & set(turns.SAY["slower"]), "what lies ready stays as it is")

    def test_two_talks_at_once_do_not_know_of_each_other(self):
        async def go() -> list[list[Reaction]]:
            sent: list[list] = [[], []]

            async def one(i: int, text: str) -> None:
                async def send(m, sound: bytes) -> None:
                    sent[i].append(m)
                speak = lambda text, tone, take=0, pace=1.0: Spoken(b"", 0.3, tuple((w, k * 0.05, 0.05) for k, w in enumerate(text.split())))  # noqa: E731
                call = Call(Hands(hear=lambda _: (text, 1.0), think=Mind(), speak=speak), send, seed=2, manner=Manner(f"s{i}", seed=i))
                await call.open(greet=False)
                for p in quiet(0.3) + hum(1.5) + quiet(2.5):
                    call.piece(p)
                    await asyncio.sleep(0.01)
                await call.close()
            await asyncio.gather(one(0, "My father died last week."), one(1, "Thank you very much."))
            return [[m for m in s if isinstance(m, Reaction)] for s in sent]
        one, two = asyncio.run(go())
        self.assertEqual(({r.session_id for r in one}, {r.session_id for r in two}), ({"s0"}, {"s1"}))
        self.assertNotIn("warm_smile", {r.reaction for r in one})
        self.assertIn("warm_smile", {r.reaction for r in two})


class TheSwitch(unittest.TestCase):
    """What goes over the line to an old page, to a new page, and with the switch off."""

    def line(self, opens: dict, on: bool) -> list[dict]:
        lesson = Lesson.model_validate(load("sample_lesson"))

        class Ear(Speech):
            def there(self) -> bool:
                return True

            def hear_sure(self, sound, hint="", language="en"):
                return "What does three x mean?", 1.0

            def _spoken(self, text, tone, own, take):
                return Spoken(b"", 0.3, tuple((w, k * 0.05, 0.05) for k, w in enumerate(text.split())))

        async def go() -> list[dict]:
            out, s, pieces = [], session.Session(lesson, "", seed=1), [*quiet(0.3), *hum(1.5), *quiet(2.0)]
            said = [json.dumps({"type": "hello", "lesson": lesson.id}), json.dumps({"type": "call", "what": "open", "lesson": True, "greet": False} | opens), *pieces, json.dumps({"type": "bye"})]

            async def receive():
                await asyncio.sleep(0.01)
                return said.pop(0)

            async def send(m) -> None:
                out.append(json.loads(m))
            with knowledge_server.running() as door:
                await session.run(receive, send, s, lambda send: talk.Talk(s, knowledge.Http(door), Ear(), send, functools.partial(lambda *_: None, "eitan", lesson.id)))
            return out
        with ON if on else OFF:
            return asyncio.run(go())

    @staticmethod
    def shape(line: list[dict]) -> set[str]:
        """Which messages with which fields: what an old page has to understand. Times and chance differ from run to run."""
        return {f"{m['type']} {' '.join(sorted(m))}" for m in line}

    def test_off_or_an_old_page_the_line_is_as_before(self):
        new = {"reactions": 1, "session": "s1"}
        off, old, on = self.line(new, False), self.line({}, True), self.line(new, True)
        for name, line in (("off", off), ("an old page", old)):
            self.assertNotIn("reaction", {m["type"] for m in line}, name)
            self.assertTrue([m for m in line if m["type"] == "react" and m["why"].startswith("heard:")], f"{name}: the small signs of before")
        self.assertEqual(self.shape(off), self.shape(old))
        mine = [m for m in on if m["type"] == "reaction"]
        self.assertTrue(mine)
        self.assertEqual({m["session_id"] for m in mine}, {"s1"})
        self.assertEqual(self.shape(on) - self.shape(off), {f"reaction {' '.join(sorted(mine[0]))}"}, "nothing else is new")

    def test_what_a_page_may_ask_for(self):
        lesson = session.Session(Lesson.model_validate(load("sample_lesson")), "")
        t = talk.Talk(lesson, mock.Mock(), Speech(), mock.Mock(), lambda *_: None)
        with ON:
            self.assertIsNotNone(t._manner({"reactions": 1, "session": "s1"}))
            for wrong in ({}, {"reactions": 2, "session": "s1"}, {"reactions": 1}, {"reactions": 1, "session": ""}, {"reactions": 1, "session": "x" * 65}, {"reactions": 1, "session": 5}):
                self.assertIsNone(t._manner(wrong), wrong)
        with OFF:
            self.assertIsNone(t._manner({"reactions": 1, "session": "s1"}))


class TheLiveFace(unittest.TestCase):
    def test_a_look_in_an_answer(self):
        looks = [faces.Look(1.0, 2.0, "waiting"), faces.Look(1.5, 3.0, "surprise")]
        s = faces.Sentence("a", b"x", None, 1.2, looks)
        self.assertEqual([s.look(t, "cheerful") for t in (0.0, 0.4, 1.9)], ["waiting", "surprise", "neutral"])
        self.assertEqual(s.look(0.4, "serious"), "serious", "nothing cheerful in a serious lesson")

    def test_it_takes_them_only_with_the_switch_and_forgets_them_with_a_hush(self):
        m = Manner("s1")
        m.begins(0)
        r = m.says("What is x?", "call1", 0.5, 1.0, "ready")
        sound = lambda i, seconds, silent=False: Sound(type="sound", id=f"call1-{i}", at=0, seconds=seconds, question="call1", silent=silent)  # noqa: E731
        for on in (True, False):
            async def go(f=None):
                f = faces.Faces(session.Session(Lesson.model_validate(load("sample_lesson")), ""), mock.Mock(), dict, REPO, mock.Mock())
                f.task = mock.Mock()
                f.sees(sound("p", 0.5, True), b"")
                f.sees(r, b"")
                f.sees(sound(0, 1.0), b"wav")
                f.sees(sound(1, 1.0), b"wav")
                return f
            with ON if on else OFF:
                f = asyncio.run(go())
                self.assertEqual([x.at for x in f.answers], [0.5, 1.5])
                self.assertEqual(f.answers[0].look(0.1, "cheerful"), "waiting" if on else "neutral")
                turn = f.turn
                f.sees(CallNews(now="listening", hush=True), b"")
                self.assertEqual((len(f.answers), f.turn - turn), (0, 1) if on else (2, 0))
