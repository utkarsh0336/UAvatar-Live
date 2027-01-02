"""A student talks with the AI teacher in Hebrew or Spanish: understood, answered in kind, and the fact stays the checked one. Only logic: words that are typed in, no ear and no voice. The
sentences were written by an AI; nobody who speaks these languages as a first language has read them."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unittest
from concurrent.futures import Future
from unittest import mock

from .. import languages
from ..live import danger, frame, language, mixed, spoken, stopping, turns, two_ears
from ..live.call import Call, Hands
from ..live.sound import times
from ..live.two_ears import TwoEars, among, fits, written
from ..settings import REPO
from .test_his_manner import PARTS, answers, faults
from .test_interaction import Talk, into
from .test_listening import shown, story

FACT = "Three x means three times x."
LINES = {
    "es": (("¿Qué significa tres x?", "what does three x mean?", "question"), ("¿Por qué lo hacemos en los dos lados?", "why do we do on both sides?", "question"),
           ("¿Por qué restamos cinco de los dos lados?", "why do we take away five from both sides?", "question"), ("¿Cómo comprobamos la respuesta?", "how do we check answer?", "question"),
           ("Dame otro ejemplo.", "can you give me another example?", "question"), ("No entiendo.", "i do not understand", "not_clear"), ("Otra vez, por favor.", "say that again", "again"),
           ("Más despacio, por favor.", "slower please", "slower"), ("Sigue.", "go on", "yes"), ("Ya lo entiendo.", "i understand", "yes"), ("Sí.", "yes.", "yes"), ("No.", "no.", "no"), ("Gracias.", "thank you.", "thanks"),
           ("Adiós.", "goodbye.", "bye")),
    "he": (("מה זה שלוש איקס?", "what does three x mean?", "question"), ("למה עושים את זה בשני הצדדים?", "why do we do it on both sides?", "question"),
           ("למה מחסרים חמש משני הצדדים?", "why do we take away five from both sides?", "question"), ("איך בודקים את התשובה?", "how do we check answer?", "question"),
           ("אפשר עוד דוגמה?", "can you give me another example?", "question"), ("לא הבנתי.", "i do not understand", "not_clear"), ("עוד פעם, בבקשה.", "say that again", "again"),
           ("יותר לאט, בבקשה.", "slower please", "slower"), ("אפשר להמשיך.", "go on", "yes"), ("הבנתי.", "i understand", "yes"), ("כן.", "yes.", "yes"), ("לא.", "no.", "no"), ("תודה.", "thank you.", "thanks"),
           ("להתראות.", "bye", "bye"))}


def kinds(said: list[str]) -> list[str]:
    return [frame.tongue_of(s.split(": ")[0] if FACT in s else s) for s in said]


class WhatTheStudentSays(unittest.TestCase):
    def test_lines_of_a_class(self):
        for code, lines in LINES.items():
            for text, english, kind in lines:
                with self.subTest(text):
                    self.assertEqual(mixed.read(text, code), english)
                    self.assertEqual(turns.kind(mixed.read(text, code)), kind)

    def test_every_other_language_stays_letter_for_letter(self):
        for text in ("What does three x mean?", "Okay.", "Dono sides pe kyun karte hain?", "لماذا نفعل ذلك؟", "3x = 15", ""):
            self.assertEqual(mixed.read(text), text)

    def test_wait_and_yes(self):
        for text in ("Espera.", "Para.", "Un momento.", "Espera un momento, por favor.", "רגע.", "חכה.", "די.", "עצור בבקשה."):
            self.assertTrue(stopping.waits(text), text)
            self.assertFalse(stopping.only_follows(text), text)
        for text in ("Sí.", "Ajá.", "Vale, vale.", "Claro.", "כן.", "אהה.", "בסדר.", "כן, כן."):
            self.assertTrue(stopping.only_follows(text), text)
        for text in ("¿Por qué?", "No.", "למה?", "לא.", "No entiendo.", "לא הבנתי."):
            self.assertFalse(stopping.only_follows(text) or stopping.waits(text), text)

    def test_a_pause_for_thinking_is_no_end(self):
        """The time after which a turn is over, as the call counts it."""
        for open_, whole in (("Quiero saber sobre", "¿Qué significa tres x?"), ("Recibimos el pedido, pero", "Gracias."), ("¿Por qué restamos cinco de", "No entiendo."),
                             ("אני רוצה לדעת על", "מה זה שלוש איקס?"), ("קיבלנו את ההזמנה, אבל", "תודה."), ("למה מחסרים חמש של", "לא הבנתי.")):
            call = Talk(PARTS).run(0.1).call
            self.assertGreaterEqual(call._needed(open_, 1.0), turns.LONG, open_)
            self.assertLessEqual(call._needed(whole, 1.0), turns.NORMAL, whole)
        self.assertFalse(mixed.unfinished("Sí."))
        self.assertFalse(mixed.unfinished("¿Para qué?"))


class TheTalk(unittest.TestCase):
    def test_answered_in_kind_and_the_fact_stays(self):
        for code, lines in {"es": ("¿Qué significa tres x?", "¿Cuál es la capital de Francia?", "Más despacio, por favor.", "Gracias."), "he": ("מה זה שלוש איקס?", "מה הבירה של צרפת?", "יותר לאט, בבקשה.", "תודה.")}.items():
            passed = []
            said, talk = answers(list(lines), pass_on=lambda q, why: passed.append(q))
            self.assertEqual(said[0].split(" " + FACT)[0], frame.BEFORE_A_FACT["en"][code][0], "first honestly in which language it is written")
            self.assertIn(FACT, said[0], "word for word")
            self.assertEqual(kinds(said), [code] * 4, said)
            self.assertEqual(passed, [lines[1]], "the human teacher gets the student's own words")
            self.assertEqual([m.heard for _, m in talk.sent("call") if m.heard], list(lines), "and so does the page")

    def test_one_word_is_no_change(self):
        for word in ("Gracias.", "תודה.", "Ok."):
            said, talk = answers(["What does three x mean?", word, "What does three x mean?"])
            self.assertEqual(talk.call.tongue.now, "en", word)
            self.assertNotIn(frame.BEFORE_A_FACT["en"]["es"][0], said[2])

    def test_a_wish(self):
        for text, code, answer in (("Habla en español, por favor.", "es", frame.SPEAKS["es"]), ("אפשר בעברית בבקשה?", "he", frame.SPEAKS["he"])):
            said, talk = answers([text])
            self.assertEqual((said, talk.call.tongue.now), (answer, code), text)
        said, _ = answers(["Habla en español, por favor.", "Please speak English."[:13] + " in English."])
        self.assertEqual(said[1], "Sure, in English.")

    def test_not_sure_twice_is_asked_once(self):
        said, talk = answers(["Je ne comprends pas cette question.", "Pourquoi faut-il faire ça des deux côtés?", "Je ne sais pas encore."])
        self.assertEqual([frame.WHICH["en"][0] in s for s in said], [False, True, False], said)
        said, _ = answers(["I don't speak English."])
        self.assertEqual(said[0], frame.WHICH["en"][0])

    def test_his_talks_of_docs_manner(self):
        """The ten principles in both languages: the twelve talks for him, each with its own yes or no (docs/manner/talks-he-es.json)."""
        talks = [t for t in json.loads((REPO / "docs/manner/talks-he-es.json").read_text("utf-8"))["talks"] if t["who"] == "eitan"]
        self.assertEqual({t["lang"] for t in talks}, {"he", "es"})
        for talk in talks:
            with self.subTest(talk["id"]):
                self.assertFalse(faults(talk))

    def test_who_does_not_want_to_talk_about_it_is_left_alone(self):
        for lines in (["Mi hermano no me ayudó.", "No quiero hablar de eso."], ["אח שלי לא עזר לי.", "אני לא רוצה לדבר על זה."]):
            said, _ = answers(lines)
            self.assertNotRegex(said[1], r"\?|Siga|Sigue|[Cc]uént|להמשיך|אפשר לספר", "no question, and no \"go on\"")

    def test_in_spanish_he_says_tu_in_the_whole_talk(self):
        """His small sentences say it, so the answers about a student's own things do too."""
        said, _ = answers(["No creo que pueda terminar este proyecto.", "El plazo.", "En realidad no es el plazo. No sé cómo empezar.", "No tengo tiempo.", "Mi hermano no me ayudó.", "He terminado los deberes de ayer."])
        self.assertNotRegex(" ".join(said), r"(?i)\b(usted|cuénteme|haga|siga|dígame|pondría|puede usted|su (?:informe|proyecto|profe))\b", said)
        self.assertNotRegex(said[-1], r"\bde\s*:", "the day went, and the \"of\" with it")

    def test_a_name_in_its_own_letters(self):
        for lines in (["קוראים לי דנה."], ["דנה.", "כן."]):  # one word alone: "Dana, did I hear that right?"
            talk = Talk(PARTS, greet=True)
            talk.run(4.0, *(x for text in lines for x in (lambda t, text=text: t.call.typed(text), 4.0)))
            self.assertEqual(talk.call.name, "דנה", [d for _, w, d in talk.call.record.events if w == "says"])
        talk = Talk(PARTS, greet=True).run(4.0, lambda t: t.call.typed("Me llamo Ana."), 4.0)
        self.assertEqual(talk.call.name, "Ana")

    def test_in_danger(self):
        for text, code in (("Quiero morir.", "es"), ("Mi padre me pega.", "es"), ("אני רוצה למות", "he"), ("אני לא רוצה לחיות", "he")):
            said, _ = answers([text], in_lesson=True)
            self.assertEqual(said[0], " ".join(danger.SAYS[code]), text)

    def test_a_class_in_hebrew(self):
        """There the facts are Hebrew, and he speaks Hebrew before the student has said a word."""
        from ..live.knowledge import Reply
        fact = "שלוש איקס זה שלוש פעמים איקס."
        mind = lambda q, said, before=(): Reply(kind="about the lesson", sure="שלוש" in q, sentences=[fact] if "שלוש" in q else [])  # noqa: E731
        said, talk = answers(["מה זה שלוש איקס?", "What does three x mean?"], think=mind, home="he")
        self.assertEqual(said[0], fact, "no word before it")
        self.assertEqual(said[1], frame.ASK_HOME["he"]["en"][0], "the lessons are searched in their own language only, and he says so")
        talk = Talk(PARTS, greet=True, home="he").run(3.0)
        self.assertRegex(" ".join(d["text"] for _, w, d in talk.call.record.events if w == "says"), "[א-ת]")

    def test_off(self):
        for text in ("¿Qué significa tres x?", "מה זה שלוש איקס?"):
            said, talk = answers([text], parts=frozenset())
            self.assertEqual(talk.call._read(text), text)
            self.assertNotRegex(" ".join(said), "[א-ת]|inglés")


class WhileHeListensAndSpeaks(unittest.TestCase):
    def test_each_part_of_a_sentence_has_its_own_look(self):
        for text, order, problem in (("Recibimos el pedido pero la entrega es un problema hoy", 3, 8), ("קיבלנו את ההזמנה אבל המשלוח הוא בעיה היום", 3, 7)):
            for seed in range(4):
                with self.subTest(text, seed=seed):
                    got = shown(talk := story(text, 2.0, seed=seed))
                    self.assertEqual([r for _, r in got][:2], ["warm_smile", "focused"], got)
                    self.assertLess(got[1][0], talk.over, "before the sentence is over")
                    for (at, _), n in zip(got, (order, problem)):
                        self.assertLessEqual(at - (talk.began + 0.28 * n), 0.8)

    def test_what_is_not_so_gets_no_smile(self):
        for text in ("Todavía no recibimos el pedido", "Si recibimos el pedido podemos empezar", "עוד לא קיבלנו את ההזמנה", "אם נקבל את ההזמנה אפשר להתחיל"):
            self.assertNotIn("warm_smile", [r for _, r in shown(story(text, 2.0))], text)

    def test_what_stops_him_and_what_does_not(self):
        question = (0.3, "Why do we have to do it on both sides?")
        for text, stops in (("Espera.", True), ("No.", True), ("רגע.", True), ("לא.", True), ("Ajá.", False), ("Sí, sí.", False), ("כן.", False), ("בסדר.", False)):
            with self.subTest(text):
                talk = Talk({"stop", "languages"}, hear=lambda t, text=text: t if len(t.split()) > 4 else text).run(*question, into("hm hm2" if " " in text else "hm", after=1.0), 12.0)
                self.assertEqual(any(m.hush for _, m in talk.sent("call")), stops, talk.call.record.events)
                self.assertEqual(bool(talk.sent("loud")), not stops)


class HisSentences(unittest.TestCase):
    def test_every_one_is_there_with_its_places(self):
        for code in ("hi", "he", "es"):
            self.assertEqual(frame.SAID[code].keys(), frame.SAID["hi"].keys())
            for english, other in frame.SAID[code].items():
                self.assertEqual(sorted(re.findall(r"\{\w+\}", english)), sorted(re.findall(r"\{\w+\}", other)), english)
                self.assertEqual(english.count("?") > 0, "?" in other, english)
        for english, other in frame.SAID["es"].items():
            self.assertEqual(other.count("?"), other.count("¿"), other)
            self.assertEqual(other.count("!"), other.count("¡"), other)
        for other in frame.SAID["he"].values():
            self.assertRegex(re.sub(r"\{\w+\}", "", other), "[א-ת]")

    def test_nothing_says_whether_the_student_is_a_man_or_a_woman(self):
        for other in (*frame.SAID["es"].values(), *frame.DANGER["es"]):
            self.assertNotRegex(other.lower(), r"\b(bienvenid[oa]|perdid[oa]|segur[oa]|list[oa]|sol[oa]|cansad[oa])\b", other)
        for other in (*frame.SAID["he"].values(), *frame.DANGER["he"]):
            self.assertNotRegex(other, r"(?<![א-ת])(אתה|את (?:יכולה|רוצה)|תגיד|תגידי|ספר לי|ספרי|חשוב עליו|תחשוב|תחשבי)(?![א-ת])", other)

    def test_he_knows_in_which_language_a_sentence_is_spoken(self):
        for code in ("hi", "he", "es"):
            for other in frame.SAID[code].values():
                text = other.format(name=", Dana", who="Dana", heard="x", teacher="Eitan")
                self.assertIn(frame.tongue_of(text), (code, "en") if text == "Hello, Dana." else (code,), text)
        for text in (FACT, "3x = 15.", "Why do we do it on both sides?", "So x is five.", "No, no."):
            self.assertEqual(frame.tongue_of(text), "en", text)


class EarsAndVoices(unittest.TestCase):
    def test_only_the_four(self):
        self.assertEqual(among({"he": 0.8, "ar": 0.1}), "he")
        self.assertEqual(among({"ar": 0.7, "he": 0.2}), "", "Arabic is never silently Hebrew")
        self.assertEqual(among({"yi": 0.5, "he": 0.3}), "")
        self.assertEqual(among({"pt": 0.5, "es": 0.2, "en": 0.1}), "es")
        self.assertTrue(fits("quiero saber por qué lo hacemos", "es"))
        self.assertFalse(fits("você não quer fazer isso comigo", "es"), "Portuguese, written down by an ear that was told Spanish")
        self.assertEqual(written("¿Por qué lo hacemos?", "es"), "¿Por qué lo hacemos?")
        self.assertEqual(written("למה עושים את זה?", "he"), "למה עושים את זה?")

    def test_none_of_them_is_asked_again(self):
        unknown = lambda sound: ("", "")  # noqa: E731
        self.assertEqual(TwoEars(lambda s: ("limada nafalu", 1.0, -1.2), unknown).hear(b""), ("", 0.0))
        self.assertEqual(TwoEars(lambda s: ("What does it mean?", 1.0, -0.2), unknown).hear(b""), ("What does it mean?", 1.0))
        ears = TwoEars(lambda s: ("k a say", 1.0, -0.9), lambda s: ("es", "¿Qué es eso?"))
        self.assertEqual((ears.hear(b""), ears.last), (("¿Qué es eso?", 1.0), "es"))

    def test_an_ear_that_is_too_late_still_says_which_language_it_was(self):
        """A slow computer: the English ear makes an English sentence of Hindi and trusts it. Nobody waited, but the next line is waited for: else every line of the talk is misheard."""
        done, lines = threading.Event(), ["Teen x ka matlab kya hai?", "Dono taraf kyun?"]
        ears = TwoEars(lambda s: ("Find the value of x.", 1.0, -0.3), lambda s: (time.sleep(0.15), ("hi", lines.pop(0)), done.set())[1])
        with mock.patch.object(two_ears, "SHORT", 0.02):
            self.assertEqual(ears.hear(b""), ("Find the value of x.", 1.0))
            done.wait(2), time.sleep(0.05)
            self.assertEqual((ears.last, ears.hear(b"")), ("hi", ("Dono taraf kyun?", 1.0)))
        ears = TwoEars(lambda s: ("X", 1.0, -0.1), lambda s: ("en", ""))
        ears.reads("¿Por qué lo hacemos en los dos lados?")
        self.assertEqual(ears.last, "es", "a typed line says it too")

    def test_the_letter_x_as_a_hindi_ear_writes_it(self):
        """It writes "एक्स", often in one word with what follows: no lesson is found with "eks"."""
        for said in ("teen eks ka matlab kya hai?", "teen ekaska matlab kya hai", "teen ekas ka matalap kya hai", "Teen eksaka matlab kya hai?"):
            self.assertEqual(mixed.question(said), "what does three x mean?", said)
        self.assertEqual(mixed.question("ek side pe kyun karte hain?"), mixed.question("Ek side pe kyun karte hain?"))
        self.assertNotIn("x", mixed.question("ek side pe kyun karte hain?"), "one is no x")

    def test_an_ear_that_says_the_hint_back_understood_nothing(self):
        """The English ear is told which lesson it is. Of a Hindi question it makes the title, and trusts it: seen in 8 of 8 tries of the walk of 2 January 2027."""
        hint, title = "A lesson: Find the value of x.", ("Find the value of x.", 1.0, -0.1)
        def late(code, words, after=0.15):
            return lambda s: (time.sleep(after), (code, words))[1]
        with mock.patch.object(two_ears, "SHORT", 0.02):
            self.assertEqual(TwoEars(lambda s: title, late("hi", "Teen x ka matlab kya hai?"), hint).hear(b""), ("Teen x ka matlab kya hai?", 1.0), "it is waited for the other ear")
            self.assertEqual(TwoEars(lambda s: title, late("en", ""), hint).hear(b""), ("Find the value of x.", 1.0), "he did say it")
            self.assertEqual(TwoEars(lambda s: title, lambda s: None, hint).hear(b""), ("Find the value of x.", 1.0), "without the other ear as before")
            for text in ("The value?", "What is the value of x?"):
                self.assertEqual(TwoEars(lambda s: (text, 1.0, -0.1), late("hi", "Kya?"), hint).hear(b""), (text, 1.0), "not the hint: nobody waits")
            with mock.patch.object(two_ears, "LONG", 0.03):
                self.assertEqual(TwoEars(lambda s: title, late("hi", "Kya?"), hint).hear(b""), ("", 0.0), "nobody knows what was said: he asks")
            busy = TwoEars(lambda s: title, late("hi", "Kya?"), hint)
            busy._works = Future()
            self.assertEqual(busy.hear(b""), ("", 0.0), "the other ear is still at the sound before: he asks")

    def test_the_ear_knows_it_and_the_words_only_perhaps(self):
        """"que significa 3x." without its signs is only perhaps Spanish. When the ear heard Spanish, one line is enough; a wish of the student stays."""
        for ear, before, now in (("es", language.Tongue("hi", sure=True), "es"), ("hi", language.Tongue("hi", sure=True), "hi"), ("es", language.Tongue("en", "en", sure=True), "en")):
            with self.subTest(ear, before=before.now):
                call = Call(Hands(hear=None, think=None, speak=None, heard_in=lambda: ear), None, parts=frozenset({"languages"}))
                call.tongue = before
                call._tongue_of("que significa 3x.")
                self.assertEqual(call.tongue.now, now)

    def test_who_speaks(self):
        with mock.patch.dict(os.environ, {"TRAINER_INTERACTION": "languages"}):
            self.assertEqual([spoken.tongue(t) for t in ("Vale, a ver.", "Haan, suniye.", "בסדר.", FACT)], ["es", "hi", "he", "en"])
            self.assertEqual(spoken.spoken("Vale, a ver."), "Vale, a ver.")
            self.assertNotRegex(spoken.spoken("Vale, son 15 minutos."), "[0-9]")
            self.assertRegex(spoken.spoken("Haan, suniye."), "[\u0900-\u097f]", "a voice reads Hindi only in its own letters")
            self.assertEqual([w for w, _, _ in times("Vale, ¿lo ves?", [], 1.0)], ["Vale,", "¿lo", "ves?"], "the words of the caption run with the voice")
            self.assertNotIn("kokoro", languages.voices("he"), "Hebrew is never read by the voice of another language")
            self.assertIn("kokoro", languages.voices("es"))
        with mock.patch.dict(os.environ, {"TRAINER_INTERACTION": ""}):
            self.assertEqual([spoken.tongue(t) for t in ("Vale, a ver.", "Haan, suniye.")], ["en", "en"])
        self.assertEqual(languages.CODES, ("en", "he", "ar"), "the pages and lessons stay in these three")

    def test_one_list(self):
        self.assertEqual(set(language.LANGUAGES), {"en", *frame.SAID})


if __name__ == "__main__":
    unittest.main()
