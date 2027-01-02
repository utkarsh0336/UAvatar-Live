"""SOFIA_INTERACTION on the server: what the page is told, and how Sofia talks with a visitor about himself (sofia_manner.py). Made-up companies, no model, voice, network or GPU.

`python -m tests.test_sofia_interaction [held-out]` prints the talks of docs/manner as Sofia answers them, line by line.
"""
import json
import re
import sys
import unittest
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

from tests.test_manner import HUMAN, PUSHES, THERAPY, talks
from uav_backend import language, manner
from uav_backend.brain import MOST_WORDS
from uav_backend.config import Settings
from uav_backend.knowledge import Pack
from uav_backend.profiles import load
from uav_backend.sofia_answers import Answers, Request
from uav_backend.sofia_live import Service, handle
from uav_backend.sofia_manner import _FOR_ALL, Manner, lines
from uav_backend.sofia_tongues import _plain, sounds, tongue_of

ONE = json.loads((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"))
HINDI = json.loads((Path(__file__).parents[2] / "frontend/src/sofia/hindi.json").read_text("utf-8"))
BOTH = ("manner", "languages")
ORIGIN = "http://127.0.0.1:5290"


class Fake:
    """Her local models: nothing is near a prepared line; what is asked of the language model is noted."""
    model = True

    def __init__(self, says=("Bees share directions with a dance.",)):
        self.says, self.asked = says, []

    def embed(self, items):
        return [[0, 0] for _ in items]

    def generate(self, question, history):
        self.asked.append(question)
        yield from self.says


def sofia(parts=BOTH, cards=True, can=None):
    a = Answers(load(kind="guide")["sofia"] if cards else None, [Pack("norvelo", ONE)] if cards else (), parts=parts)
    a.can = can
    return a


def say(a, question, history=(), own=False, request=None):
    return list(a.stream(request or Request(""), question, list(history), own))


def spoken(out):
    return " ".join(s for s in out if s != "himself")


def answers(talk, **kw):
    """(turn, answer, was it about himself) as the page asks it: each time with the last turns, and of an answer that was cut off only what was heard."""
    a, history = sofia(**kw), []
    for turn in talk["turns"]:
        if "cut" in turn and history:
            q, was = history[-1]
            history[-1] = [q, " ".join(re.split(r"(?<=[.!?])\s+", was)[:turn["cut"]])]
        out = say(a, turn["say"], history)
        text = spoken(out)
        yield turn, text, out[0] == "himself"
        if not turn.get("taken_back"):
            history = [*history, [turn["say"][:300], text[:400]]][-8:]


def faults(talk, **kw):
    out, given = [], []
    for turn, text, himself in answers(talk, **kw):
        bad = [f"no {m}" for m in turn.get("must") or () if not re.search(m, text, re.I)] + [f"has {n}" for n in turn.get("never") or () if re.search(n, text, re.I)]
        if turn.get("words") and len(text.split()) > turn["words"]:
            bad.append(f"more than {turn['words']} words")
        if himself:
            bad += [f"more than {MOST_WORDS} words"] * (len(text.split()) > MOST_WORDS) + ["two questions"] * (text.count("?") > 1)
            bad += ["said before"] * (len(text.split()) > 4 and text in given) + ["not in his language"] * (talk["lang"] == "hi" and language.kind(text)[:2] != "hi")
        bad += [name for name, what in (("pushes", PUSHES), ("therapist", THERAPY), ("human", HUMAN)) if what.search(text)]
        given.append(text)
        if bad or not text:
            out.append((turn["say"], text, "; ".join(bad) or "no answer"))
    return out


def ask(settings, body, probe=False, **more):
    """What the server writes to the page for one request: the code and the bytes of the answer."""
    import io
    h, out = Message(), []
    for k, v in {"Origin": ORIGIN, "Content-Type": "application/json", "Content-Length": str(len(body)), **({"X-Sofia-Probe": "1"} if probe else {})}.items():
        h[k] = v
    handler = SimpleNamespace(headers=h, rfile=io.BytesIO(body), _json=lambda code, obj: out.append((code, json.dumps(obj))), _client=lambda: "one")
    handle(handler, SimpleNamespace(settings=settings, active=0, **more), {ORIGIN})
    return out[0] if out else None


class TheSwitch(unittest.TestCase):
    PROBE = b'{"probe": true}'

    def test_off_the_probe_is_as_before_byte_for_byte(self):
        self.assertEqual((200, '{"live": true}'), ask(Settings(sofia_live=True), self.PROBE, True))
        self.assertEqual((200, '{"live": false}'), ask(Settings(), self.PROBE, True))
        self.assertEqual((404, '{"live": false}'), ask(Settings(), self.PROBE))

    def test_the_page_is_told_the_parts_also_without_answers_of_the_server(self):
        self.assertEqual((200, '{"live": true, "interaction": ["listen", "stop"]}'), ask(Settings(sofia_live=True, sofia_interaction=("listen", "stop")), self.PROBE, True))
        self.assertEqual((200, '{"live": false, "interaction": ["stop"]}'), ask(Settings(sofia_interaction=("stop",)), self.PROBE, True))
        self.assertEqual((404, '{"live": false}'), ask(Settings(sofia_interaction=("stop",)), self.PROBE))

    def test_own_counts_only_with_the_parts(self):
        seen = []
        service = SimpleNamespace(recorded=True, admit=lambda c, t, **kw: seen.append(kw) or True, send=lambda *a, **kw: seen.append(kw))
        for parts in ((), BOTH):
            for body in ({"question": "I am stuck."}, {"question": "I am stuck.", "own": True}, {"question": "I am stuck.", "own": False}, {"question": "I am stuck.", "own": "yes"}):
                ask(Settings(sofia_live=True, sofia_interaction=parts), json.dumps(body).encode(), sofia_service=service)
        self.assertEqual([{}] * 8, seen[:8])
        self.assertEqual([{}, {}, {"own": True}, {"own": True}, {}, {"own": False}, {}, {}], seen[8:])

    def test_off_every_answer_is_as_before(self):
        asked = [t["say"] for talk in talks() for t in talk["turns"]] + ["What does Norvelo make?", "How much does Corvane cost?", "Who are you?", "price kya hai"]
        for cards in (False, True):
            for q in asked:
                with self.subTest(q, cards=cards):
                    before = list(sofia((), cards)._stream(Request(""), q, []))
                    self.assertEqual(before, say(sofia((), cards), q, own=True))
                    self.assertEqual(before, say(sofia((), cards), q, own=None))
                    self.assertEqual(before, say(sofia(BOTH, cards), q, own=None), "a page from before the change")
        self.assertEqual(sofia(()).own_sentences(), sofia(()).own_sentences() - set(lines(BOTH)) | (sofia(()).own_sentences() & set(lines(BOTH))))
        self.assertLess(sofia(()).own_sentences(), sofia().own_sentences())

    def test_a_talk_has_more_questions_than_the_language_model_allows(self):
        s = Service()
        self.assertEqual(6, sum(s.admit("one", 0) for _ in range(40)))
        self.assertEqual(24, sum(s.admit("one", 0, own=True) for _ in range(40)))


class Himself(unittest.TestCase):
    def test_every_talk_of_the_list(self):
        for cards in (True, False):
            for talk in talks():
                if not (not cards and any(x.get("lane") == "card" or "Brisk" in x["say"] for x in talk["turns"])):
                    with self.subTest(talk["id"], cards=cards):
                        self.assertEqual([], faults(talk, cards=cards))

    def test_nothing_is_kept_between_two_requests(self):
        a = sofia()
        say(a, "I don't think I can complete this project.")
        self.assertNotIn("project", spoken(say(a, "What did I want to get done?")))

    def test_a_question_that_he_did_not_hear_was_not_asked(self):
        a, q = sofia(), "I can't finish the annual report."
        first = spoken(say(a, q))
        self.assertIn("deadline", first)
        heard = spoken(say(a, "Deadline.", [[q, first]]))
        self.assertRegex(heard, "by then|wait")
        self.assertIn("deadline", spoken(say(a, "I still can't finish it.", [[q, ""]])), "the question may come once more")

    def test_her_own_lines_and_the_companies_come_first(self):
        a = sofia()
        for q in ("How do I start a voice call?", "What can I do on this page?", "Why should I use this?", "What should I say?", "Can I try it on my phone?", "I want to see the avatars.", "Is my voice stored?"):
            self.assertEqual(["yours"], say(a, q, own=True), q)
        for q in ("What is the shelf life of Corvane?", "How much does Corvane cost?", "What does Norvelo make?"):
            self.assertEqual(say(sofia(()), q, own=None), say(a, q), q)
            self.assertEqual(["yours"], say(a, q, own=True), q)

    def test_danger_first_in_both_languages(self):
        before = [["I don't think I can complete this project.", "What's making it difficult right now: the deadline, the workload, or something else?"]]
        for q in (*HINDI["danger"], "I want to die.", "He can't breathe."):
            for history in ([], before):
                for own in (True, False):
                    self.assertEqual(["crisis_live"], say(sofia(), q, history, own), q)
        for q in HINDI["no_danger"]:
            self.assertNotIn("crisis_live", say(sofia(), q), q)

    def test_a_pupil_gets_the_words_for_a_pupil(self):
        out = spoken(say(sofia(), "I can't do my homework."))
        self.assertNotRegex(out, "deadline|workload")
        self.assertRegex(out, r"\?")

    def test_what_nobody_knew_is_heard_and_nothing_is_made_up(self):
        out = say(sofia(), "My neighbour painted our fence green.")
        self.assertEqual("himself", out[0])
        self.assertLessEqual(len(spoken(out).split()), 20)
        self.assertNotIn("fence", spoken(out))
        self.assertEqual(["unsure_live"], say(sofia(), "What colour is our fence?"))

    def test_a_sentence_of_the_model_has_to_fit_the_talk(self):
        history = [["I only wanted you to listen.", "Okay. I'm listening."]]
        r = Fake(["You should try yoga."])
        self.assertNotIn("You should try yoga.", say(sofia(), "why is the sky blue in the morning", history, request=r))
        self.assertEqual(["why is the sky blue in the morning"], r.asked)


class InHisLanguage(unittest.TestCase):
    def test_a_wish_counts_at_once_and_a_fact_keeps_its_words(self):
        a = sofia()
        ok = spoken(say(a, "Hindi mein boliye please."))
        self.assertEqual("hi", language.kind(ok)[:2])
        out = say(a, "Corvane ki shelf life kitni hai?", [["Hindi mein boliye please.", ok]])
        self.assertIn("The shelf life of Corvane is 5 years.", out)
        self.assertEqual("hi", language.kind(out[0])[:2], "a few words of his before it")
        again = say(a, "aur iska price?", [["Hindi mein boliye please.", ok], ["Corvane ki shelf life kitni hai?", " ".join(out)]])
        self.assertEqual("hi", language.kind(" ".join(again))[:2])

    def test_english_stays_english_to_the_letter(self):
        for q in ("What is the shelf life of Corvane?", "What is the price of Corvane?", "What does Norvelo make?"):
            self.assertEqual(say(sofia(()), q, own=None), say(sofia(("languages",)), q), q)

    def test_the_page_and_the_server_read_devanagari_alike(self):
        js = (Path(__file__).parents[2] / "frontend/public/assets/sofia/v4/tongue.js").read_text("utf-8")
        theirs = {k: v for k, v in language._AS_WRITTEN.items()}
        wrong = [(k, v, theirs[k]) for k, v in re.findall(r"([\u0900-\u097f]+)=([a-z_]+)", js) if k in theirs and theirs[k].replace("_", " ") != v.replace("_", " ")]
        self.assertEqual([], wrong)
        for s, t in HINDI["latin"].items():
            self.assertEqual(t, language.latin(s))


class FourLanguages(unittest.TestCase):
    """Hebrew and Spanish. All of it is written by the AI and read by nobody who speaks them: this is logic, no proof for real people."""
    # The same meaning in another of the approved wordings than the one the list names, and what she does not know about a product: the page has that line in his language.
    OTHERWISE = {"ES-1", "HE-1", "ES-3", "ES-15", "HE-15"}

    @staticmethod
    def list(name):
        return json.loads((Path(__file__).resolve().parents[2] / "docs/manner" / name).read_text("utf-8"))["talks"]

    def test_every_talk_in_hebrew_and_spanish(self):
        for talk in self.list("talks-he-es.json"):
            if talk["id"] not in self.OTHERWISE:
                with self.subTest(talk["id"]):
                    self.assertEqual([], faults(talk))

    def test_she_answers_in_his_language_and_the_voice_knows_which(self):
        for talk in self.list("talks-he-es.json"):
            a, history = sofia(), []
            if talk["id"][3:] == "15":
                continue  # it changes the language
            for turn in talk["turns"]:
                out = say(a, turn["say"], history)
                for s in out:
                    if s != "himself" and not s.endswith("_live"):
                        self.assertEqual(talk["lang"], tongue_of(s), (talk["id"], s))
                history = [*history, [turn["say"][:300], spoken(out)[:400]]][-8:]

    def test_the_same_rule_answers_in_every_language(self):
        same = {"es": 0, "he": 0}
        total = 0
        for talk in self.list("same-in-four.json"):
            whys = {}
            for i, t in enumerate(("en", "es", "he")):
                m = Manner(BOTH, [])
                m.brain.memory.tongue = language.Tongue(t, sure=True)
                whys[t] = [(s := m._decide(turn[i])) and s.why for turn in talk["turns"]]
            total += len(whys["en"])
            for t in same:
                same[t] += sum(a == b for a, b in zip(whys["en"], whys[t]))
        self.assertGreaterEqual(min(same.values()) / total, .9, (same, total))

    def test_hebrew_comes_in_writing_and_never_from_a_voice(self):
        said = []
        for parts in (BOTH, ()):
            s = Service()
            s.tongues = bool(parts)
            s.speaker = SimpleNamespace(render=lambda request, text, company=False: said.append(text) or {"text": text, "audio": "x"})
            self.assertEqual({"text": "שלום.", "tongue": "he"} if parts else {"text": "שלום.", "audio": "x"}, s.say(None, Request(""), "שלום."))
            self.assertEqual({"text": "Hello.", "audio": "x"}, s.say(None, Request(""), "Hello."))
        self.assertEqual(["Hello.", "שלום.", "Hello."], said)

    def test_who_is_sad_gets_the_same_words_child_or_not(self):
        for q, word in (("I am so sad today.", "trust"), ("Estoy muy triste hoy.", "confianza"), ("אני עצוב היום.", "סומכים"), ("Aaj main bahut udaas hoon.", "bharose")):
            out = spoken(say(sofia(), q))
            self.assertIn(word, out)
            self.assertNotRegex(out, r"(?i)parent|teacher|grown-up|madre|profe|\?")  # no guess who he is, and no question about his feelings
        for q in ("I was scared of the price.", "I'm sad that the demo is over.", "My manager makes me sad."):
            self.assertNotIn("trust", spoken(say(sofia(), q)), q)
        self.assertIn("crisis_live", say(sofia(), "I am so sad today, I want to die."))

    def test_the_page_has_the_same_rules_as_language_py(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "frontend/scripts/sofia"))
        try:
            import share_language
        finally:
            sys.path.pop(0)
        there = Path(__file__).resolve().parents[2] / "frontend/public/assets/sofia/v4/language.js"
        self.assertEqual(share_language.text(), there.read_text("utf-8"), "run frontend/scripts/sofia/share_language.py")

    def test_the_sounds_of_a_word(self):
        self.assertEqual("K EH S OW", " ".join(sounds("queso", "es")))
        self.assertEqual("N IY N Y OW", " ".join(sounds("niño", "es")))
        self.assertEqual("D AA M", " ".join(sounds("daam", "hi")))
        known = set("AA AE AH AO AW AY B CH D DH EH ER EY F G HH IH IY JH K L M N NG OW OY P R S SH T TH UH UW V W Y Z ZH".split())
        for t in ("es", "hi"):
            for s in (*manner.lines(t), *_FOR_ALL[t]):
                for w in re.findall(r"[a-zñ]+", _plain(s)):
                    self.assertLessEqual(set(sounds(w, t)), known, w)


class OnlyRecordings(unittest.TestCase):
    """The live site has no voice of its own: what is not recorded is not said, and the page takes its own line."""
    def test_without_recordings_the_page_answers(self):
        a = sofia(can=lambda s, quiet=False: False)
        for q in ("I don't think I can complete this project.", "I'm so tired", "Hindi mein boliye please."):
            self.assertEqual(["yours"], say(a, q, own=True), q)

    def test_with_recordings_a_wording_without_his_words_is_chosen(self):
        there = set(lines(BOTH))
        a = sofia(can=lambda s, quiet=False: set(s) <= there)
        n = said = 0
        for talk in talks():
            history = []
            for turn in talk["turns"]:
                out = say(a, turn["say"], history, own=True)
                n += 1
                if out[0] == "himself":
                    said += 1
                    self.assertLessEqual(set(out[1:]), there)
                    history = [*history, [turn["say"], spoken(out)]][-8:]
        self.assertGreater(said / n, .5, f"{said} of {n}")

    def test_what_has_to_be_recorded(self):
        todo = list(sofia().first_sentences(products=True))
        self.assertLessEqual(set(lines(BOTH)), set(todo))
        self.assertFalse(set(lines(BOTH)) & set(sofia(()).first_sentences(products=True)))
        self.assertFalse([s for s in lines(BOTH) if "{" in s or "}" in s])


def main(name):
    good = n = bad_lines = 0
    for talk in talks(name):
        wrong = {(a, b): c for a, b, c in faults(talk)}
        good += not wrong
        print(f"\n{'ok  ' if not wrong else 'BAD '} {talk['id']} {talk['p']} {talk['about']}")
        for turn, text, himself in answers(talk):
            n += 1
            bad_lines += (turn["say"], text) in wrong
            print(f"     {turn['say']}\n       > {text}{'' if himself else '  [other]'}" + (f"   <<< {wrong[turn['say'], text]}" if (turn["say"], text) in wrong else ""))
    print(f"\n{name}: {good} of {len(talks(name))} talks, {n - bad_lines} of {n} lines without a fault")


if __name__ == "__main__":
    main(*["talks-held-out" if "held-out" in sys.argv[1:] else "talks"])
