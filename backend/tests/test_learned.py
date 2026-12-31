"""What is learned from the ways of asking (learned.py), with the two made-up houses of test_talks. No network, no download, no graphics card."""
import json
import os
import shutil
import tempfile
import unittest
import unittest.mock
from dataclasses import replace
from pathlib import Path

import numpy as np

from tests.test_talks import HOUSE_TALKS, MEDICAL, MEDICAL_TALKS, SOFTWARE
from uav_backend.brain import _MADE_NEW, Brain
from uav_backend.knowledge import Pack, plain
from uav_backend.learned import NOTHING, Learned, examples, learn, main
from uav_backend.profiles import FOLDER, load
from uav_backend.talks import Talk, sentences

SPOKEN = {"orbiplan-forms-what": {"first": ["where do the workers write their check lists", "i need a paper with boxes for the shift people", "who keeps the sheets that we fill every day"], "later": ["and the sheets", "can my people fill it"]},
          "orbiplan-ai": {"first": ["does a robot decide in there", "is some machine brain doing the job for me"], "later": ["who decides the robot or me"]},
          "orbiplan-what": {"first": ["everybody in my factory uses another list i want one place"], "later": ["so it is one place for all"]}}
NOT_OURS = ["how tall is the tower of lisbon", "play a song", "what is seven times eight", "hmm let me think", "who won the match yesterday", "which database does it use", "tell me a joke", "is it raining outside"]


class LearnedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.dir.name)
        for name, cards, talks in (("brightline", MEDICAL, MEDICAL_TALKS), ("velmora", SOFTWARE, HOUSE_TALKS)):
            (cls.folder / name).mkdir()
            (cls.folder / name / "cards.json").write_text(json.dumps(cards), "utf-8")
            (cls.folder / name / "talks.json").write_text(json.dumps(talks), "utf-8")
        (cls.folder / "velmora/spoken.json").write_text(json.dumps(SPOKEN), "utf-8")
        (cls.folder / "nothing.json").write_text(json.dumps(NOT_OURS), "utf-8")
        cls.packs = [Pack.load(n, cls.folder) for n in ("brightline", "velmora")]
        cls.learned = learn(cls.packs, examples(cls.packs, cls.folder), rounds=30, batch=16)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def brain(self, learned=True, **kw):
        profile = replace(load(FOLDER)["nancy"], company="Brightline", knowledge=("brightline", "velmora"))
        return Brain(profile, self.packs, pick=lambda x: x[0], learned=self.learned if learned else None, **kw)

    def test_another_way_of_asking_finds_the_answer(self):
        for line, id in (("My people fill sheets every day, where do they go?", "orbiplan-forms-what"), ("Is a robot deciding for me?", "orbiplan-ai")):
            self.assertEqual(self.learned.ask(line)[0][0], f"velmora/{id}", line)
            self.assertEqual(self.brain().decide(line).talk.id, id, line)
            self.assertIsNone(self.brain(learned=False).decide(line).talk, line)

    def test_sofia_looks_here_before_she_says_that_she_does_not_know(self):
        """Nobody named a company, and no rule turns to one. An answer she is not sure of is not given."""
        from uav_backend import sofia_company
        from uav_backend.sofia_answers import Answers, Request
        sofia = Answers(replace(load(kind="guide")["sofia"], company="Brightline", knowledge=("brightline", "velmora")), self.packs, self.learned)
        ask = lambda line: list(sofia.stream(Request(""), line, []))  # noqa: E731
        line = "My people fill sheets every day, where do they go?"
        id = "orbiplan-forms-what"
        with unittest.mock.patch.object(sofia_company, "REST", 0.3):
            self.assertIn(" ".join(ask(line)), [" ".join(sentences(w)) for w in self.packs[1].talks.ids[id].ways("sofia")])
            for other in ("how tall is the tower in paris", "play me a song please"):
                self.assertEqual(ask(other), ["unsure_live"], other)
        with unittest.mock.patch.object(sofia_company, "REST", 1.1):
            self.assertEqual(ask(line), ["unsure_live"])

    def test_what_the_talk_is_about_counts(self):
        self.assertEqual(self.learned.ask("what is it", "velmora:orbiplan")[0][0], "velmora/orbiplan-what")
        self.assertEqual(self.learned.ask("what is it", "velmora:orbiplan-forms")[0][0], "velmora/orbiplan-forms-what")

    def test_what_no_answer_fits(self):
        for line in ("how tall is the tower in paris", "play me a song please"):
            self.assertEqual(self.learned.ask(line)[0][0], NOTHING, line)
            self.assertIsNone(self.brain().decide(line).talk, line)

    def test_the_language_model_chooses_from_a_short_list_by_number(self):
        b, line = self.brain(topics=True), "And that machine brain thing, hm, who has it?"
        few = [talk.id for _, talk in b._shortlist(line)]
        self.assertIn("orbiplan-ai", few)
        self.assertLessEqual(len(few), 6)
        system = b.messages(line)[0]["content"]
        n = few.index("orbiplan-ai") + 1
        self.assertIn(f"\n{n}. {next(t for t in self.packs[1].talks.all if t.id == 'orbiplan-ai').asks[0]}\n", system)
        self.assertNotIn("orbiplan-ai", system)  # only the question goes to the model, and its number comes back
        said = " ".join(b.free(line, iter([f"ANSWER {n}\n"])))
        self.assertIn(said, [" ".join(sentences(x)) for x in next(t for t in self.packs[1].talks.all if t.id == "orbiplan-ai").say])
        self.assertNotIn("ANSWER", " ".join(self.brain(topics=True).free(line, iter(["ANSWER 9\n"]))))  # a number that is not there

    def test_an_answer_that_speaks_of_another_size_or_not_of_the_allergy(self):
        other = lambda line, id, say: self.brain()._other_size(line, Talk(id, ("needle",), ("which needle",), (), (say,)))  # noqa: E731
        self.assertTrue(other("the flow of the 19g needle", "fact-1", "The 18G needle lets 90 ml through."))
        self.assertFalse(other("the flow of the 18 gauge needle", "fact-1", "The 18G needle lets 90 ml through."))
        self.assertFalse(other("the flow of the 19g needle", "needle-flow", "The flow depends on the gauge, 90 ml in 18G."))  # a whole answer, no single fact
        self.assertTrue(other("which gloves for a nurse with a rubber allergy", "gloves", "The gloves are powder-free."))
        self.assertFalse(other("which gloves for a nurse with a rubber allergy", "gloves", "The gloves are free of latex."))

    def test_used_again_after_cleaning_is_a_question_about_a_second_use(self):
        for line in ("Can the safety needle be sterilised again?", "Can we autoclave it and use it again?", "Is it possible to re-sterilize them?"):
            self.assertTrue(_MADE_NEW.search(plain(line)), line)
        for line in ("How is the safety needle sterilised?", "Is it sterile?"):
            self.assertFalse(_MADE_NEW.search(plain(line)), line)

    def test_why_he_asks_again_is_no_question(self):
        b = self.brain()
        self.assertEqual(b.bare("Wait, I was on the other phone, what is OrbiPlan?"), "what is OrbiPlan?")
        self.assertEqual(b.bare("How many ml go through in one minute?"), "How many ml go through in one minute?")

    def test_medical_refusals_and_prices_stay_with_the_rules(self):
        self.assertEqual(self.brain().decide("My father is bleeding, does the safety needle protect him?").why, "patient")
        self.assertEqual(self.brain().decide("What is the price of the safety needle?").why, "price")

    def test_kept_in_a_file_and_only_for_the_answers_it_was_made_for(self):
        main(str(self.folder), "brightline", "velmora")
        again = Learned.load(self.folder, self.packs[::-1])  # the order of the companies does not matter
        self.assertEqual(again.ask("is there ai in orbiplan")[0][0], "velmora/orbiplan-ai")
        self.assertIsNone(Learned.load(self.folder, self.packs[:1]))
        self.assertIsNone(Learned.load(self.folder / "velmora", self.packs))

    def test_the_call_server_starts_with_it(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from uav_backend.config import Settings
        from uav_backend.llm import FixtureLLM
        from uav_backend.server import App
        mouth = SimpleNamespace(sample_rate=24000, synthesize=lambda text: np.zeros(240, np.float32))
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"SPEECH_KEEP_WARM_S": "0"}):
            for name, mine in (("spm", "brightline"), ("uboss", "velmora")):
                shutil.copytree(self.folder / mine, Path(d) / name)
            main(d, "spm", "uboss")
            app = App(Settings(knowledge="spm,uboss", knowledge_dir=d, static_dir="", media_dir=""), SimpleNamespace(), mouth, FixtureLLM(0, 0, "Yes."))
        self.assertEqual(app.learned.ask("is there ai in orbiplan")[0][0], "uboss/orbiplan-ai")
        self.assertIsNotNone(app.profiles["eitan"])


if __name__ == "__main__":
    unittest.main()
