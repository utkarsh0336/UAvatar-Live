"""UAV_INTERACTION, part `listen`: what each part of a sentence means while it is still being said (clauses.py, docs/STRICT_INTERACTION.md L02, L03).
Only the rules, with guesses as an ear sends them: no ear, no face, no model runs here. A green test is logic, never the live picture, and no human has judged how it looks."""
import ast
import hashlib
import importlib.util
import json
import random
import shutil
import subprocess
import time
import unittest
from pathlib import Path

import numpy as np

from uav_backend import clauses as c
from uav_backend import language
from uav_backend import reactions as r
from uav_backend.clauses import BAD, LARGE, MOODS, RULES, Line, parse
from uav_backend.prosody import Tone
from uav_backend.reactions import Reactions

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("reactions_live", ROOT / "docs/reactions/live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)
DATA = json.loads(live.FILE.read_text("utf-8")) if live.FILE.is_file() else {"cases": [], "later": [], "heard": [], "heard_later": [], "talk": []}
SEEDS = range(40)


def names(found):
    return [x.get("reaction", "off") for x in found]


def says(line, *guesses, at=16000, every=4800, stable=None, tone=None):
    """Each guess a third of a second after the one before."""
    out = []
    for i, text in enumerate(guesses):
        out += line.heard(text, stable, at + i * every, tone)
    return out


class Cases(unittest.TestCase):
    def test_there_are_enough_of_them(self):
        self.assertGreaterEqual(len(DATA["cases"]), 120)
        self.assertGreaterEqual(len(DATA["later"]), 60)
        every = [x["id"] for part in ("cases", "later", "heard", "heard_later") for x in DATA[part]]
        self.assertEqual(len(every), len(set(every)))

    def test_every_case_with_ten_seeds(self):
        for case in DATA["cases"]:
            for seed in live.SEEDS:
                found = live.play(case, seed)
                judged = live.judge(case, found)
                with self.subTest(case["id"], seed=seed):
                    self.assertEqual((judged["wrong"], judged["smiles"]), ([], 0), [(t, x.get("reaction", "off")) for t, x in found])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_answers_every_case_in_the_same_way(self):
        there = json.loads(subprocess.run(["node", str(ROOT / "docs/reactions/live.mjs"), "3"], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        self.assertEqual([" ".join(sorted(c.talk(text, lang))) for lang, text, _ in DATA["talk"]], there["talk"])
        for case in [x for part in ("cases", "later", "heard", "heard_later") for x in DATA[part]]:
            for seed in range(3):
                here = [{k: v for k, v in x.items() if k != "offset_s"} for _, x in live.play(case, seed)]
                self.assertEqual(here, there[case["id"]][seed], (case["id"], seed))

    def test_the_rules_in_the_page_are_these_rules(self):
        page = (ROOT / "frontend/src/session/clauses.js").read_text("utf-8")
        rules = page.split("export const RULES = ", 1)[1].split(";\n// </rules>", 1)[0]
        self.assertEqual(json.loads(rules), RULES, "run: python docs/reactions/share_rules.py")


class FourLanguages(unittest.TestCase):
    """Hebrew and Spanish were written by the AI and read by nobody."""

    def test_the_list_is_the_one_of_language_py(self):
        self.assertEqual(c.LANGUAGES, language.LANGUAGES)
        page = (ROOT / "frontend/src/session/clauses.js").read_text("utf-8")
        self.assertIn("export const LANGUAGES = " + json.dumps(list(language.LANGUAGES)) + ";", page)
        for name in language.LANGUAGES:
            self.assertGreaterEqual(sum(x["lang"] == name for x in DATA["cases"]), 25, name)

    def test_hebrew_and_spanish_change_nothing_for_english_and_hindi(self):
        for case in DATA["cases"] + DATA["later"]:
            if case["lang"] in ("en", "hi"):
                both = [[(x[0].kind, x[0].lead, x[0].hit) if x else () for x in [parse(g[1], ways, case.get("person", "caller"))[0]]] for g in case["ear"] for ways in (("en", "hi"), c.LANGUAGES)]
                self.assertEqual(both[::2], both[1::2], case["id"])

    def test_order_and_problem(self):
        for text in ("We got the order, but delivery is a problem.", "order mil gaya lekin delivery mein problem hai", "Recibimos el pedido, pero hay un problema con la entrega.", "קיבלנו את ההזמנה, אבל יש בעיה עם המשלוח."):
            self.assertEqual([x.kind for x in parse(text)[0]], ["good", "trouble"], text)

    def test_stop_listening_goodbye_and_a_line_in_the_air(self):
        for lang, text, want in DATA["talk"]:
            self.assertEqual(c.talk(text, lang), frozenset(want.split()), (lang, text))

    def test_what_an_ear_made_of_hindi_and_spanish_never_brings_a_smile_to_bad_news(self):
        """Made voices and a real ear. It writes some words wrong, so not every sentence is understood; then nothing may come, never the wrong thing."""
        for part, least in (("heard", .85), ("heard_later", .7)):
            found = live.measure(DATA[part])
            self.assertEqual(found["wrong_smiles"], 0)
            self.assertGreaterEqual(found["right"] / found["cases"], least, part)


class Praise(unittest.TestCase):
    """What he thinks of something often goes on with "but": a smile for it waits until the thought is over."""
    ALONE = ("I like the board", "mujhe board pasand hai", "me gusta la pizarra", "אני אוהב את הלוח")
    BUT = (" but it is too expensive", " lekin bahut mehnga hai", " pero es demasiado cara", " אבל הוא יקר מדי")

    def test_no_smile_before_a_but(self):
        for first, then in zip(self.ALONE, self.BUT):
            for seed in SEEDS:
                line = Line(seed)
                line.begins(1, 1, 0)
                whole = first + then
                cuts = [i for i, x in enumerate(whole + " ") if x == " "]
                found = says(line, *[whole[:i] for i in cuts]) + line.ends(16000 + 4800 * len(cuts) + 9600, whole)
                self.assertNotIn("warm_smile", names(found), whole)
                self.assertIn("focused", names(found), whole)

    def test_alone_it_gets_its_smile_a_little_later(self):
        for first in self.ALONE:
            for seed in SEEDS:
                line = Line(seed)
                line.begins(1, 1, 0)
                self.assertNotIn("warm_smile", names(says(line, first, first)), first)  # a third of a second: "but" may be on its way
                self.assertIn("warm_smile", names(line.heard(first, None, 16000 + 12000)), first)  # three quarters of a second and nothing more

    def test_news_does_not_wait(self):
        for first, then in (("we got the order", " but"), ("order mil gaya", " lekin"), ("recibimos el pedido", " pero"), ("קיבלנו את ההזמנה", " אבל")):
            for seed in SEEDS:
                line = Line(seed)
                line.begins(1, 1, 0)
                self.assertIn("warm_smile", names(says(line, first, first + then)), first)


class Turns(unittest.TestCase):
    ORDER = ("we got", "we got the order", "we got the order but", "we got the order but delivery", "we got the order but delivery is a", "we got the order but delivery is a problem")

    def test_a_smile_and_then_an_attentive_look_before_the_end(self):
        for every in (2400, 4800, 8000):  # fast, usual, slow
            for seed in SEEDS:
                one = Line(seed)
                moods = [x for x in says(one, *self.ORDER, every=every) if x.get("reaction") in MOODS]
                self.assertEqual(names(moods), ["warm_smile", "focused"])
                self.assertLess(moods[1]["offset_samples"], 16000 + 5 * every + 2400)
                self.assertGreaterEqual(moods[1]["offset_samples"] - moods[0]["offset_samples"], 8000)  # the smile is seen
                self.assertNotIn("warm_smile", names(one.ends(16000 + 7 * every, "We got the order, but delivery is a problem.")))

    def test_a_good_part_before_a_trouble_is_not_answered_afterwards(self):
        """The ear jumps: both parts come in one guess. Then it is too late for the smile, also at the end of the line."""
        whole = "actually we got the order but delivery is a problem"
        for seed in SEEDS:
            one = Line(seed)
            one.begins(1, 1)
            self.assertEqual(one.heard("actually we got the order", 0, 20000), [])
            self.assertEqual(names(one.heard(whole, 0, 27000)), ["focused"])
            self.assertFalse({"warm_smile", "off"} & set(names(one.ends(45000, whole))), seed)

    def test_what_a_correction_made_wrong_is_taken_back(self):
        one = Line(1)
        smile = says(one, *["we got the order"] * 3)
        self.assertEqual(names(smile), ["warm_smile"])
        back = one.heard("we got the wrong order", None, 30000)
        self.assertEqual(names(back), ["off", "focused"])
        self.assertEqual((back[0]["line"], back[0]["from_clause"]), (smile[0]["line"], smile[0]["clause_id"]))
        self.assertGreater(back[1]["clause_id"], back[0]["from_clause"])

    def test_a_line_may_change_its_letters_in_the_middle(self):
        """The English ear begins, the one for Hindi goes on: the same words in other letters take nothing back and are not answered twice."""
        for seed in SEEDS:
            one = Line(seed)
            found = says(one, "Order Milgaya", "Order Milgaya, Lakin", "अर्दर मिलगाया लेकिन", "अर्दर मिलगाया लेकिन डलिवरी में", "अर्दर मिलगाया लेकिन डलिवरी में प्रोब्लम है")
            found += one.ends(48000, "ऑर्डर मिल गया लेकिन डिलीवरी में प्रॉब्लम है")
            self.assertEqual([x for x in names(found) if x in (*MOODS, "off")], ["warm_smile", "focused"], seed)

    def test_an_ear_that_only_loses_the_end_takes_nothing_back(self):
        one = Line(1)
        self.assertEqual(names(says(one, *["we got the order"] * 3)), ["warm_smile"])
        self.assertEqual(one.heard("we got", None, 30000), [])

    def test_a_dropped_line_is_forgotten(self):
        one = Line(1)
        says(one, "the delivery is a problem", "the delivery is a problem")
        self.assertEqual(names(one.dropped()), ["off"])
        one.begins(2, 2, 90000)
        self.assertEqual(names(says(one, *["we got the order"] * 3, at=95000)), ["warm_smile"])
        self.assertEqual(one.bad, 0)
        self.assertEqual(Line(1).dropped(), [])

    def test_bad_news_makes_the_next_lines_calmer(self):
        for seed in SEEDS:
            one = Line(seed)
            one.begins(1, 1)
            says(one, "my father died last week", "my father died last week")
            one.ends(40000)
            for no, text in ((2, "thank you very much"), (3, "we got the order")):
                one.begins(no, no, no * 60000)
                self.assertNotIn("warm_smile", names(says(one, text, text, at=no * 60000 + 9000) + one.ends(no * 60000 + 30000, text)), text)

    def test_tone_makes_it_stronger_or_weaker_and_never_makes_it(self):
        def smile(tone):
            return says(Line(3), *["we got the order"] * 3, tone=tone)
        self.assertGreater(smile(Tone(.8, .9, 0))[0]["intensity"], smile(None)[0]["intensity"])
        self.assertLess(smile(Tone(-.1, -.9, 0))[0]["intensity"], smile(None)[0]["intensity"])
        self.assertNotIn("warm_smile", names(smile(Tone(-.6, -.9, 0))))  # said without any joy
        self.assertEqual(smile(Tone(0, 0, 0, .9)), [])  # the voice goes up: perhaps it is a question
        for tone in (Tone(1, 1, 1, 1), Tone(-1, -1, -1, -1)):
            for seed in SEEDS:
                self.assertFalse(set(MOODS) & set(names(says(Line(seed), "we use it in the", "we use it in the second room", "we use it in the second room and then", tone=tone))))

    def test_nothing_is_said_of_the_feelings_of_a_student(self):
        for text in ("i am so sad today", "i feel stupid and i am scared", "main bahut udaas hoon", "i am very nervous about the exam"):
            for seed in SEEDS:
                one = Line(seed, person="student")
                self.assertFalse(set(MOODS) & set(names(says(one, text, text) + one.ends(60000, text))), text)


class Limits(unittest.TestCase):
    def talk(self, seed, minutes=10):
        """Ten minutes of somebody who hardly takes a breath, from the sentences of the cases."""
        luck, one, t, out = random.Random(seed), Line(seed), 1.0, []
        every = [x["final"] for x in DATA["cases"] if not x.get("before")]
        no = 0
        while t < minutes * 60:
            no += 1
            one.begins(no, no, round(t * 16000))
            said = ""
            for text in luck.sample(every, luck.randint(1, 3)):
                words = text.split()
                for i in range(1, len(words) + 1):
                    t += .33
                    out += one.heard(f"{said} {' '.join(words[:i])}".strip(), None, round(t * 16000))
                said = f"{said} {text}".strip()
            t += .6
            out += one.pause(round((t - .3) * 16000)) + one.ends(round(t * 16000), said)
            t += luck.uniform(.3, 2)
        return out, t

    def test_rest_variety_and_stillness_in_long_talk(self):
        for seed in range(6):
            found, seconds = self.talk(seed)
            shown = [x for x in found if x["type"] == "reaction"]
            moved = [(x["offset_samples"] / 16000, x["reaction"], (x["attack_ms"] + x["hold_ms"] + x["release_ms"]) / 1000, x["intensity"]) for x in shown if x["reaction"] != "still"]
            for a, b in zip(moved, moved[1:]):
                light = a[1] == "focused" and a[3] < .4 < b[3]  # after "but" he only listens more closely; the trouble itself may then come as its own look, when that one has gone
                self.assertFalse(a[1] == b[1] and (a[1] not in MOODS or b[0] - a[0] < (a[2] if light else RULES["limits"]["same_mood_s"])), (seed, a, b))
                if a[1] in LARGE and b[1] in LARGE:
                    self.assertGreaterEqual(b[0] + .1, a[0] + a[2], (seed, a, b))
                if a[1] in MOODS and b[1] in MOODS:
                    self.assertGreaterEqual(b[0] - a[0], RULES["limits"]["mood_gap_s"] - .01)
            for t, name, *_ in moved:
                minute = [n for u, n, *_ in moved if t - 59 < u <= t]
                if name not in MOODS:
                    self.assertLessEqual(sum(n not in MOODS for n in minute), RULES["limits"]["signs_a_minute"])
                if name != "soft_concern":  # an illness or a death is never one too many
                    self.assertLessEqual(len(minute), RULES["limits"]["all_a_minute"])
            self.assertGreater(len(shown) - len(moved), .05 * len(shown), "he is never still")

    def test_the_same_seed_gives_the_same_call(self):
        self.assertEqual(self.talk(3, 2), self.talk(3, 2))
        self.assertNotEqual(self.talk(3, 2), self.talk(4, 2))

    def test_nonsense_raises_nothing(self):
        luck, one, t = random.Random(2), Line(2), 0
        letters = "ab न है ?.,!'’ \n\u200d9" + "ש" + "é"
        for _ in range(3000):
            t += luck.randint(-4000, 9000)
            text = "".join(luck.choices(letters, k=luck.randint(0, 40))) + luck.choice(["", " we got the order", " but", " problem hai", " problem"])
            luck.choice([lambda: one.heard(text, luck.choice([None, 0, 5, 10**6]), t, luck.choice([None, Tone(1, -1, .2, None)])), lambda: one.pause(t), lambda: one.goes_on(t), lambda: one.ends(t, luck.choice([None, text])),
                         one.dropped, lambda: one.begins(luck.randint(1, 9), 3, t), lambda: one.settles(text, t)])()

    def test_a_guess_costs_little(self):
        one, text, took = Line(1), " ".join((DATA["cases"] or [{"final": "we got the order"}])[i % max(1, len(DATA["cases"]))]["final"] for i in range(14)), []
        parse("warm up")
        for i in range(60):
            t = time.perf_counter()
            one.heard(text[:len(text) - i], None, i * 4800)
            took.append((time.perf_counter() - t) * 1000)
        print(f"\nclauses: {sorted(took)[30]:.2f} ms (p50), {sorted(took)[57]:.2f} ms (p95) for a guess of {len(text.split())} words")
        self.assertLess(sorted(took)[30], 8)


class Messages(unittest.TestCase):
    def test_the_message_is_that_of_the_contract_and_holds_no_word(self):
        for case in DATA["cases"]:
            for _, x in live.play(case, 1):
                if x["type"] == "reaction_off":
                    self.assertEqual(set(x), {"type", "session_id", "line", "from_clause"})
                    continue
                x.pop("offset_s")
                self.assertEqual({k: v for k, v in x.items() if k not in ("type", "line", "rev", "stable")}, r.clean(x))
                self.assertTrue(x["line"] >= 1 and x["rev"] >= 1 and x["stable"] >= 0)
                self.assertLessEqual({v for v in x.values() if isinstance(v, str)}, {"reaction", "", "listening", "input", "words", "pause", *r.REACTIONS, *r.EMOTIONS, x["session_id"]})

    def test_it_stands_alone(self):
        """The teacher takes clauses.py, clause_rules.json and prosody.py as they are, and must not import uav_backend."""
        for name, may in (("clauses.py", {"json", "math", "re", "unicodedata", "dataclasses", "functools", "pathlib", "__future__"}), ("prosody.py", {"math", "collections", "dataclasses", "numpy", "__future__"})):
            tree = ast.parse((ROOT / "backend/uav_backend" / name).read_text("utf-8"))
            used = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {"." * n.level + (n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertLessEqual(used, may, name)

    def test_every_word_of_the_rules_exists(self):
        self.assertLessEqual({x for p in RULES["plans"].values() for x in p}, set(r.REACTIONS))
        self.assertLessEqual({x for p in RULES["plans"].values() for x in p}, set(RULES["times"]))
        self.assertLessEqual(set(RULES["manner"].values()), set(r.EMOTIONS))
        for kind in ("grave", "trouble", "feels", "denied", "supposed", "quoted", "doubt", "question", "calm", "irony"):
            self.assertNotIn("warm_smile", RULES["plans"][kind])


class OneChooser(unittest.TestCase):
    """Reactions.listen(): what was shown while he spoke is not shown again when the last ear has read the line."""

    def test_switched_off_it_is_byte_for_byte_as_before(self):
        """The digest was made with reactions.py of commit 62d3e7b5, before there was anything of this."""
        shared, h = json.loads((ROOT / "docs/reactions/cases.json").read_text("utf-8"))["cases"], hashlib.sha256()
        for seed in range(8):
            one, t = Reactions("off", seed), 1.0
            for i, x in enumerate(shared):
                for line in [*x.get("before", []), x["say"]]:
                    h.update(json.dumps(one.hears(line, i, round(t * 16000), goes_on=i % 7 == 3)).encode())
                    t += 2.3
                h.update(json.dumps([one.says(x["say"], i, 0, 0, np.ones(48000, np.float32)), one.style(x["say"]).__dict__ if hasattr(one.style(x["say"]), "__dict__") else str(one.style(x["say"])),
                                     one.sees(lambda y: y == "smile", i, round(t * 16000))], default=str).encode())
        self.assertEqual(h.hexdigest(), "e668c190f4f028a9134eb67aadacac38c8e07b3940b32ae5218b0129359c7972")

    def test_nothing_is_shown_twice(self):
        for seed in SEEDS:
            for end_first in (False, True):
                both = Reactions("s", seed)
                line = both.listen()
                line.begins(1, 7)
                shown = says(line, *Turns.ORDER)
                if end_first:
                    shown += line.ends(50000)
                shown += both.hears("We got the order, but delivery is a problem.", 7, 48000)
                self.assertEqual([x for x in names(shown) if x in MOODS], ["warm_smile", "focused"])
                self.assertEqual({x["turn_id"] for x in shown}, {7})
                self.assertEqual(len({(x["clause_id"], x["reaction"]) for x in shown}), len(shown))

    def test_an_old_ear_without_guesses_still_works(self):
        for text, want in (("We got the order!", "warm_smile"), ("The machine is broken.", "focused"), ("My father died last week.", "soft_concern")):
            both = Reactions("s", 1)
            both.listen()
            self.assertEqual(names(both.hears(text, 1, 48000)), [want])
            self.assertEqual(both.hears(text, 1, 52000, goes_on=True), [])
            self.assertEqual(both.hears("And I have to go now.", 2, 200000)[0]["line"], 2)

    def test_a_line_that_goes_on_is_one_line(self):
        both = Reactions("s", 1)
        line = both.listen()
        line.begins(1, 1)
        says(line, "we got the order", "we got the order")
        both.hears("We got the order.", 1, 26000)
        found = says(line, "we got the order but delivery", "we got the order but delivery is a problem", at=40000)
        self.assertEqual([x for x in names(found) if x in MOODS], ["focused"])
        self.assertNotIn("warm_smile", names(both.hears("We got the order, but delivery is a problem.", 2, 60000, goes_on=True)))

    def test_the_voice_and_the_face_of_his_answer_know_it_too(self):
        both = Reactions("s", 1)
        both.listen()
        both.hears("order mil gaya lekin delivery mein problem hai", 1, 48000)
        self.assertEqual(both.now.mood, "serious")
        self.assertLess(both.style("Let us see what we can do.").pace, 1)
        self.assertEqual(both.sees(lambda x: x == "smile", 1, 9 * 16000), [])
        off = Reactions("s", 1)
        off.hears("order mil gaya lekin delivery mein problem hai", 1, 48000)
        self.assertEqual(off.now.mood, "neutral")  # without listen() nothing has changed

    def test_hindi_as_an_ear_spells_it(self):
        """Hindi letters, Latin letters, two words written as one, and the letters an ear takes for each other."""
        for text in ("Order मिल गया, लेकिन delivery में problem है", "Order Milgaya, Lakin Delivery, may problem have.", "Order Milgeya, Lekin delivery main problem high.", "ऑर्डर मिलगया लेकिन दिलिवरी में प्रोब्लम है", "अर्दर मिलगाया लेकिन डलिवरी में प्रोब्लम है", "order mil gaya lekin सर्वर डान है"):
            self.assertEqual([x.kind for x in parse(text)[0] if x.kind != "tell"], ["good", "trouble"], text)
        for text in ("Ha boliak koi jaldinahi ha.", "हाँ, बोलिए. कोई जल्दी नहीं है.", "अच्छा थीक है पहले ये बताओ", "koi problem nahin hai", "कोई प्रॉब्लम नहीं है"):
            self.assertFalse(set(c.NEWS) & {x.kind for x in parse(text)[0]}, text)
        for text, kind in (("we have a problem lekin", "trouble"), ("prices are high lekin", "tell")):  # English words next to Hindi ones stay English
            self.assertEqual(parse(text)[0][0].kind, kind, text)

    def test_english_only_if_that_is_asked(self):
        self.assertEqual(parse("delivery mein problem hai", ("en",))[0][0].kind, "tell")
        self.assertIn(parse("delivery mein problem hai")[0][0].kind, BAD)
        self.assertEqual(c._rules(("en",)).near, {})


if __name__ == "__main__":
    unittest.main()
