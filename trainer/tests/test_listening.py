"""His face answers while a student still speaks (trainer/live/listening.py, L01 to L03 of docs/STRICT_INTERACTION.md). The ear is a stand-in that knows each word when its sound is over, so the
times here are those of the rules, not of a real ear: that one is measured beside the tests."""
from __future__ import annotations

import json
import unittest
from collections import Counter

from ..live.reactions import Manner
from ..settings import REPO
from .test_interaction import Talk, into

MOODS = {"warm_smile", "focused", "soft_concern", "firm"}
SPEEDS = {"slow": 0.42, "usual": 0.28, "fast": 0.18}


def story(*script, seed: int = 2, each: float = 0.28, ear: float = 0.2, mood: str = "cheerful", **how) -> Talk:
    """In one breath: the words follow each other without a silence."""
    talk = Talk({"listen"}, seed=seed, ear=ear, manner=Manner("s1", mood, seed=seed), **how)

    async def say(text: str) -> None:
        talk.began = talk.loop.time()
        await talk.says(text, each=each)
        talk.over = talk.loop.time()
    return talk.run(0.3, *(lambda t, x=x: say(x) if isinstance(x, str) else t.feed(_quiet(x)) for x in script))


def _quiet(seconds: float):
    from .test_call import quiet
    return quiet(seconds)


def shown(talk: Talk, moods: bool = True) -> list[tuple[float, str]]:
    return [(at, m.reaction) for at, m in talk.sent("reaction") if m.phase == "listening" and (not moods or m.reaction in MOODS)]


class Copies(unittest.TestCase):
    def test_they_are_the_files_of_the_backend_byte_for_byte(self):
        """The trainer does not import the backend. Who changes one of them copies it: cp backend/uav_backend/<file> trainer/live/"""
        for name in ("clauses.py", "clause_rules.json", "prosody.py", "language.py", "language_words.json", "speakable.py", "manner.py", "manner.json"):
            self.assertEqual((REPO / "trainer/live" / name).read_bytes(), (REPO / "backend/uav_backend" / name).read_bytes(), name)


class WhileTheStudentSpeaks(unittest.TestCase):
    def test_the_page_hears_of_every_line(self):
        talk = story("What does three x mean", 0.5, "on the left side?", 3.0)
        self.assertEqual([m.state for _, m in talk.sent("hearing")], ["begins", "pause", "goes_on", "pause", "ends"])
        begins = talk.sent("hearing")[0]
        self.assertLessEqual(begins[0] - 0.3, 0.13)
        self.assertEqual({m.line for _, m in talk.sent("hearing")}, {1})

    def test_two_moods_in_one_breath(self):
        for name, each in SPEEDS.items():
            for seed in range(5):
                with self.subTest(name, seed=seed):
                    talk = story("We got the order but delivery is a problem today", 2.0, each=each, seed=seed)
                    got = shown(talk)
                    self.assertEqual([r for _, r in got][:2], ["warm_smile", "focused"], got)
                    self.assertLess(got[1][0], talk.over, "before the sentence is over")
                    clear = [talk.began + each * n for n in (4, 9)]  # "order" and "problem" are out of his mouth
                    self.assertLessEqual(got[0][0] - clear[0], 0.8)
                    self.assertLessEqual(got[1][0] - clear[1], 0.8)
                    m = talk.sent("reaction")[0][1]
                    self.assertEqual((m.line, m.turn_id, m.clock, m.session_id), (1, 1, "input", "s1"))
                    self.assertTrue(m.rev and m.stable and m.expression)

    def test_what_is_not_so_gets_no_smile_and_no_worry(self):
        for text in ("We did not get the order yet", "If we get the order we can start", "He said that we got the order", "Great it is broken again", "I am not sure we got the order"):
            for seed in range(4):
                with self.subTest(text, seed=seed):
                    self.assertNotIn("warm_smile", [r for _, r in shown(story(text, 2.0, seed=seed))])
        for text in ("If the scale breaks we take another one", "There is no problem with the left side"):
            self.assertFalse([r for _, r in shown(story(text, 2.0)) if r in ("focused", "soft_concern")], text)

    def test_a_guess_that_was_wrong_is_taken_back(self):
        """"We got the order" was "We saw the order". (With "and" behind it clauses.py waits for the rest, so there would be nothing to take back.)"""
        smiled = 0
        for seed in range(8):
            talk = story("We saw the order but tomorrow we go on with it", 2.0, seed=seed, guesses=lambda t: t if "tomorrow" in t else t.replace("saw the order", "got the order"))
            if "warm_smile" in [r for _, r in shown(talk)]:  # else he had nodded, and a nod is over by then
                smiled += 1
                self.assertTrue(talk.sent("reaction_off"), talk.call.record.events)
                off = talk.sent("reaction_off")[0][1]
                self.assertEqual((off.line, off.session_id), (1, "s1"))
        self.assertGreater(smiled, 2)

    def test_nothing_about_how_a_student_feels(self):
        for text in ("I am so sad today and I do not want to learn", "I am scared of this test", "I feel stupid when we do this", "I am angry with my brother"):
            for seed in range(4):
                self.assertNotIn("soft_concern", [r for _, r in shown(story(text, 2.0, seed=seed))], text)
        self.assertIn("soft_concern", [r for _, r in shown(story("My grandfather died last week", 2.0))], "a death is no feeling that he guesses")

    def test_half_a_minute_of_talk(self):
        """Small, different, often nothing: no loop and no nodding dog."""
        text = ("yesterday we looked at the scale and there were two sides and on the left side we had three boxes and some numbers and on the right side there was only one number and then the teacher "
                "wrote a line under it and took the same number away from the left and from the right and after that there were only boxes on the left and we counted them and wrote it down in the book")
        kinds: Counter = Counter()
        for seed in range(6):
            talk = story(text, 2.0, each=0.4, seed=seed)
            got = shown(talk, moods=False)
            moving = [r for _, r in got if r != "still"]
            kinds.update(r for _, r in got)
            minutes = (talk.over - talk.began) / 60
            self.assertLessEqual(len(moving) / minutes, 14, got)
            self.assertFalse([r for r in moving if r in MOODS], "nothing in it is good or bad news")
            self.assertFalse([1 for a, b in zip(moving, moving[1:]) if a == b and a != "slow_lids"], got)
            gaps = {round(b - a, 1) for (a, _), (b, _) in zip(got, got[1:])}
            self.assertGreater(len(gaps), len(got) // 2, "not as a clock")
        self.assertGreater(kinds["still"], 0, "to do nothing is a choice too")

    def test_an_answer_that_nobody_has_checked_gets_no_praise(self):
        async def asked(talk: Talk) -> None:
            talk.call.asked_student = True
        for seed in range(6):
            talk = Talk({"listen"}, seed=seed, manner=Manner("s1", seed=seed)).run(0.3, asked, "I think it is five because we got the order right", 2.0)
            self.assertFalse({"nod", "double_nod", "warm_smile"} & {r for _, r in shown(talk, moods=False)})

    def test_in_a_serious_lesson_nothing_cheerful_and_at_the_board_only_the_face(self):
        self.assertNotIn("warm_smile", [r for _, r in shown(story("We got the order today", 2.0, mood="serious"))])
        for seed in range(6):
            for _, m in story("We got the order but delivery is a problem today", 2.0, seed=seed, pose=lambda: "write_mid").sent("reaction"):
                if m.phase == "listening":
                    self.assertEqual(m.movement, "")
                    self.assertLessEqual(m.intensity, 0.3)

    def test_a_cough_is_taken_back(self):
        talk = story(0.1)
        talk = Talk({"listen"}, manner=Manner("s1"), hear=lambda t: "").run(0.3, lambda t: t.says("x", each=0.14), 3.0)
        states = [m.state for _, m in talk.sent("hearing")]
        self.assertEqual(states[-1], "dropped")


class AGuessMovesOnlyHisFace(unittest.TestCase):
    def test_its_words_go_nowhere(self):
        asked = []

        def think(question, said, before=()):
            from .test_interaction import mind
            asked.append((question, list(said)))
            return mind(question, said, before)
        talk = story("Why do we have to do it on both sides?", 6.0, think=think, guesses=lambda t: t and "zebra " + t)
        self.assertTrue(talk.guessed)
        out = json.dumps([m.model_dump(mode="json") for _, m in talk.out]) + json.dumps(talk.call.record.events, default=str) + json.dumps(asked) + str(talk.call.history) + str(talk.call.known)
        self.assertNotIn("zebra", out)
        self.assertTrue(asked and all("both sides" in q for q, _ in asked))

    def test_one_at_a_time_and_the_last_ear_goes_first(self):
        talk = story("Why do we have to do it on both sides and not only on one of them?", 1.0, ear=0.6)
        gaps = [b - a for a, b in zip(talk.guessed, talk.guessed[1:])]
        self.assertTrue(all(g >= 0.59 for g in gaps), gaps)  # `guessed`: when each one was ready
        for at, _ in talk.asked_ear:  # ready at `at`, asked 0.6 s before: no guess was begun in between
            self.assertFalse([g for g in talk.guessed if at - 0.6 < g - 0.6 < at], (talk.asked_ear, talk.guessed))

    def test_a_long_line_is_heard_in_parts(self):
        """Never more than ten seconds of sound in one question, and no word is lost."""
        sizes, text = [], " ".join(f"word{i}" for i in range(70))
        talk = Talk({"listen"}, manner=Manner("s1"))
        guess = talk._guess
        talk._guess = lambda sound: sizes.append(len(sound) / 32000) or guess(sound)
        lines = []
        talk.run(0.3, lambda t: setattr(t.call.listening.line, "heard", lambda text, *a: lines.append(text) or []), text, 2.0)
        self.assertLessEqual(max(sizes), 10.3)
        self.assertTrue(lines[-1].startswith("word0 word1 word2"))
        self.assertGreater(len(lines[-1].split()), 65)

    def test_without_such_an_ear_he_still_reacts_in_the_pauses(self):
        talk = story("Thank you very much", 2.0, guesses=lambda t: None)
        self.assertTrue({"warm_smile", "nod"} & {r for _, r in shown(talk, moods=False)})
        self.assertEqual(len(talk.guessed), 1, "asked once, then no more")

    def test_with_stop_a_sound_into_his_sentence_is_no_line_before_it_is_clear(self):
        talk = Talk({"listen", "stop"}, manner=Manner("s1"), hear=lambda t: t if len(t.split()) > 4 else "mm-hmm").run(0.3, "Why do we have to do it on both sides?", into("hm", after=1.0), 9.0)
        self.assertEqual([m.line for _, m in talk.sent("hearing") if m.state == "begins"], [1])


if __name__ == "__main__":
    unittest.main()
