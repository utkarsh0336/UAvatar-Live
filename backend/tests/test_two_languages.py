"""The ear for English, Hindi, Hebrew and Spanish, and the voice for an answer in them (UAV_INTERACTION=languages), with stand-ins for both models: the logic, not how well they hear. Made-up lines."""
import socket
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from tests.talking import Ear, Talk, said
from tests.test_interaction import worker
from uav_backend import seeing
from uav_backend.conversation import FALLBACK_REPLY, UNCLEAR_CAPTION
from uav_backend.language import LANGUAGES, Tongue, kind
from uav_backend.patience import OPEN, WHOLE, other
from uav_backend.remote_speech import RemoteSTT
from uav_backend.speech import Transcript, TwoEars, WhisperSTT, Word, invented, is_hindi, once, repeats, shares, which


def scores(**p):
    return [(f"<|{k}|>", v) for k, v in p.items()]


class WhichLanguage(unittest.TestCase):
    """The numbers are of made-up voices through the small model (2 January 2027): its score for the language, and how sure it is of the line in each of them."""

    def test_only_english_or_hindi(self):
        self.assertAlmostEqual(shares(scores(en=.1, hi=.3, ur=.52))["hi"], .82 / .92)  # spoken Urdu and spoken Hindi are written in two ways
        self.assertAlmostEqual(shares(scores(ar=.5, en=.1, hi=.3))["hi"], .6, msg="another language is never an answer")
        self.assertEqual(sum(shares(scores(ar=1.0)).values()), 0)

    def test_hebrew_and_spanish(self):
        self.assertEqual(which(shares(scores(es=.98, en=.02))), "es")
        self.assertEqual(which(shares(scores(pt=.69, en=.08))), "es", "if the words fit (hears)")
        self.assertEqual(which(shares(scores(he=.9, en=.05))), "he")
        self.assertEqual(shares(scores(ar=.8, he=.1, en=.1))["he"], 0, "Arabic is never taken for Hebrew")
        self.assertEqual(which(shares(scores(zh=.4, fr=.19, es=.05, en=.05)), "es"), "es", "not clear: the language of the talk")
        self.assertEqual(which(shares(scores(en=.95, es=.03)), "es"), "hi", "clear English is not written in Spanish: the model would translate it")

    def test_english(self):
        for share, english, hindi in ((0, -.28, -1.0), (.16, -.25, -.81), (0, -.05, -1.01), (0, -.14, -.96), (0, -.7, -1.1)):
            self.assertFalse(is_hindi(share, english, hindi), (share, english, hindi))

    def test_hindi_and_mixed(self):
        """In a mixed line the score of the language says "English" (0.95 for "Server down hai, isliye ..."): how sure the line is in Hindi decides."""
        for share, english, hindi in ((1, -.69, -.35), (.99, -.94, -.42), (.03, -.41, -.5), (.02, -.61, -.55), (0, -.36, -.67), (.1, -.93, -.52), (.02, -.48, -.49)):
            self.assertTrue(is_hindi(share, english, hindi), (share, english, hindi))

    def test_when_both_are_close_it_stays_with_the_last_one(self):
        self.assertFalse(is_hindi(.2, -.3, -.7))
        self.assertTrue(is_hindi(.2, -.3, -.7, "hi"))
        self.assertFalse(is_hindi(0, -.1, -.9, "hi"), "a clear one changes it")

    def test_a_line_that_nobody_understands_is_no_hindi(self):
        self.assertFalse(is_hindi(.9, -1.2, -1.4))


class Repeats(unittest.TestCase):
    def test_one_word_without_end(self):
        for text in ("अगर अगर अगर अगर अगर अगर", "go go go go go go go", "the order the order the order the order the order"):
            self.assertTrue(repeats(text), text)
        for text in ("haan haan haan", "no no no no", "what is the price of the syringe?", "हाँ हाँ, ठीक है", "", "bahut bahut shukriya"):
            self.assertFalse(repeats(text), text)

    def test_a_line_written_twice(self):
        for text, want in (("si vale si vale si vale", "si vale"), ("Tell me about the gloves. Tell me about the gloves.", "Tell me about the gloves."), ("no no", "no no"), ("What is it?", "What is it?")):
            self.assertEqual(once(text), want)

    def test_hindi_that_is_none(self):
        """What the large ear wrote for short English sounds: "I see", a cough, "No, wait", "Jarvis, stop". And what it wrote for Hindi."""
        for text in ("\u0905\u091c\u0940 \u0905\u091c\u0940 \u0905\u091c\u0940", "\u0905\u092a \u0905\u092a", "no weight", "\u091c\u0930\u094d\u0935\u093f\u0938 \u0938\u094d\u0924\u093e\u092a", ""):
            self.assertTrue(invented(text), text)
        for text in ("\u0930\u0941\u0915\u094b\u0964", "\u090f\u0915 \u092e\u093f\u0928\u093e\u0924", "\u092c\u0938\u0964", "\u0939\u093e\u0901 \u0939\u093e\u0901", "\u0928\u0939\u0940\u0902 \u0928\u0939\u0940\u0902", "\u0907\u0938\u0915\u093e \u0926\u093e\u092e \u0915\u094d\u092f\u093e \u0939\u0948?", "ruko ruko"):
            self.assertFalse(invented(text), text)

    def test_two_ears_must_agree_on_a_short_unsure_sound(self):
        """At a card both ears hear the first words over an answer. "Uh-huh" was "That's high" for one of them."""
        w = lambda *of: [Word(t, .4, p) for t, p in of]  # noqa: E731
        for wide, quick, capped in ((w(("That's", .52), ("high.", .89)), w(("Uh", .3), ("huh", .5)), True), (w(("Yellow.", .43)), w(("Yeah", .6)), True), (w(("Actually", .5)), w(("actually", .3)), False),
                                    (w(("Hold", .9)), w(("Help", .1)), False), (w(("How", .3), ("much", .5), ("is", .6)), w(("Ha", .3)), False), (w(("\u090f\u0915", .5)), w(("Ache", .3)), False)):
            ears = TwoEars(SimpleNamespace(device="cuda", lock=threading.Lock(), partial=lambda x, quick=quick: quick), SimpleNamespace(device="cuda", lock=threading.Lock(), partial=lambda x, language="en", wide=wide: wide, guess=lambda x, last="": ("es", [])))
            ears.spoken = "en"
            said = ears.a_line()(np.zeros(16000, np.float32))
            self.assertEqual(ears.a_line()(np.zeros(8000, np.float32)), quick, "the small ear alone for the first half second")
            self.assertEqual([x.sure for x in said], [min(x.sure, .39) for x in wide] if capped else [x.sure for x in wide], wide)

    def test_it_is_thrown_away(self):
        self.assertEqual(Transcript("अगर " * 9, -.3, language="hi").unusable_reason(), "repetitive")

    def test_hindi_letters_are_only_fine_when_it_heard_hindi(self):
        self.assertIsNone(Transcript("ऑर्डर मिल गया", -.4, language="hi").unusable_reason())
        self.assertEqual(Transcript("ऑर्डर मिल गया", -.4).unusable_reason(), "non_latin_script")
        self.assertEqual(Transcript("Привет", -.4, language="hi").unusable_reason(), "non_latin_script")


class Quick:
    """Stands for base.en: it writes English words whatever it hears, and is unsure of Hindi."""
    takes_hints, device = True, "cpu"

    def __init__(self, line, sure=-.2):
        self.line, self.sure, self.asked, self.lock = line, sure, 0, threading.Lock()

    def transcribe(self, pcm16, rate, *, cancel=None, hints=""):
        self.asked += 1
        return Transcript(self.line, self.sure)

    def partial(self, audio):
        self.asked += 1
        return [Word(w, i * .3, .9 if self.sure > -.5 else .3) for i, w in enumerate(self.line.split())]

    def warm(self):
        pass


class Wide(Quick):
    """Stands for the model of many languages."""

    def __init__(self, line, language, sure=-.3):
        super().__init__(line, sure)
        self.language, self.last = language, []

    def hears(self, audio, last="", hints="", english=None):
        self.asked += 1
        self.last.append(last)
        if self.language == "en" and english is not None:
            return english  # the same language: the line of the first ear stays
        return Transcript(self.line, self.sure, language=self.language)

    def guess(self, audio, last=""):
        return self.language, self.partial(audio, self.language)

    def partial(self, audio, language="en"):
        self.asked += 1
        self.last.append(language)
        return [Word(w, i * .3, .8 if language == self.language else .3) for i, w in enumerate(self.line.split())]


SOUND = np.ones(16000, "<i2").tobytes()
HINDI = "ऑर्डर मिल गया लेकिन डिलिवरी में प्रॉब्लम है"


class BothEars(unittest.TestCase):
    def ears(self, *quick, wide=(HINDI, "hi"), **more):
        q, w = Quick(*quick), Wide(*wide, **more)
        return q, w, TwoEars(q, w).call()

    def test_english_costs_nothing_more(self):
        q, w, ear = self.ears("What is the price?")
        said = ear.transcribe(SOUND, 16000)
        self.assertEqual((said.text, said.language, q.asked, w.asked), ("What is the price?", "en", 1, 0))

    def test_hindi(self):
        q, w, ear = self.ears("Or there mill, Gaia, lake in", -.9)
        said = ear.transcribe(SOUND, 16000)
        self.assertEqual((said.text, said.language, said.second_pass), (HINDI, "hi", "used"))
        self.assertIsNone(said.unusable_reason())
        ear.transcribe(SOUND, 16000)
        self.assertEqual((w.asked, w.last), (2, ["", "hi"]), "it knows what he spoke last")

    def test_back_to_english(self):
        q, w, ear = self.ears("Or there mill", -.9)
        ear.transcribe(SOUND, 16000)
        q.line, q.sure = "What is the price?", -.1
        self.assertEqual((ear.transcribe(SOUND, 16000).language, ear.spoken), ("en", "en"))
        self.assertEqual((q.asked, w.asked), (2, 1))

    def test_after_hindi_english_must_be_clearer(self):
        q, w, ear = self.ears("Or there mill", -.9)
        ear.transcribe(SOUND, 16000)
        q.sure = -.28
        ear.transcribe(SOUND, 16000)
        self.assertEqual(w.last, ["", "hi"])

    def test_hindi_words_in_english_letters(self):
        """The small ear writes them by ear and may be quite sure: then the other one is asked too."""
        q, w, ear = self.ears("Camera and microphone ki permission nahi hai", -.2)
        self.assertEqual(ear.transcribe(SOUND, 16000).text, HINDI)

    def test_an_unsure_line_does_not_change_the_language(self):
        q, w, ear = self.ears("uh", -.9, sure=-1.3)
        ear.transcribe(SOUND, 16000)
        self.assertEqual(ear.spoken, "")

    def test_english_with_an_accent(self):
        q, w, ear = self.ears("What is the prize of it?", -.6, wide=("x", "en"))
        said = ear.transcribe(SOUND, 16000)
        self.assertEqual((said.text, said.language, said.second_pass, w.asked), ("What is the prize of it?", "en", "kept_first", 1))

    def test_silence_is_asked_once(self):
        q, w, ear = self.ears("", 0)
        self.assertEqual(ear.transcribe(SOUND, 16000).text, "")
        self.assertEqual(w.asked, 0)

    def test_every_call_has_its_own_memory(self):
        q, w, ear = self.ears("Or there mill", -.9)
        ear.transcribe(SOUND, 16000)
        self.assertEqual((ear.spoken, ear.call().spoken), ("hi", ""))
        self.assertIs(ear.lock, q.lock)

    def test_on_a_card_the_one_ear_hears_all(self):
        q, w = Quick("What is"), Wide("What is the price?", "en")
        w.device = "cuda"
        ear = TwoEars(q, w).call()
        self.assertEqual(ear.transcribe(SOUND * 3, 16000).text, "What is the price?")  # longer than ONE_WORD_S: see AtTheCard
        self.assertEqual(q.asked, 0)

    def test_guesses_of_one_line_stay_with_one_ear(self):
        """Else the sure part of a guess would be half English letters and half Hindi ones."""
        q, w, ear = self.ears("Or there mill, Gaia, lake in", -.9)
        look = ear.a_line()
        self.assertEqual(" ".join(x.text for x in look(np.zeros(16000, np.float32))), HINDI)
        look(np.zeros(16000, np.float32))
        self.assertEqual((q.asked, w.asked), (1, 2))
        ear.spoken = "hi"
        ear.a_line()(np.zeros(16000, np.float32))
        self.assertEqual(q.asked, 1, "after a Hindi line the one that knows Hindi is asked at once")
        q2, w2, ear = self.ears("What is the price of it?")
        look = ear.a_line()
        look(np.zeros(16000, np.float32))
        look(np.zeros(16000, np.float32))
        self.assertEqual((q2.asked, w2.asked), (2, 0))


ES, HE = "¿Cuánto cuesta la jeringa?", "כמה עולה המזרק?"


class Model:
    """Stands for the program of the model: which language was asked, and how long the answer may be."""
    is_multilingual = True

    def __init__(self, lines, share):
        self.lines, self.share, self.asked = lines, share, []
        self.model = self.hf_tokenizer = self
        self.feature_extractor = lambda x: np.zeros((80, len(x) // 160 + 1), np.float32)

    def encode(self, sound):
        self.width = sound.shape[-1]
        return sound

    def detect_language(self, seen):
        return [scores(**self.share) if isinstance(self.share, dict) else scores(en=1 - self.share, hi=self.share)]

    def generate(self, seen, prompts, **how):
        language = next(x for x in prompts[0] if isinstance(x, str))
        self.asked.append((language, how["max_length"]))
        tokens, sure = self.lines[language]
        return [SimpleNamespace(sequences_ids=[tokens[:how["max_length"] // 2]], scores=[sure], no_speech_prob=.1)]


class Letters:
    """Stands for its table of words: a number is a word."""
    eot, no_timestamps, sot_prev = 99, 98, 96

    def __init__(self, language):
        self.sot_sequence = [language]

    def decode(self, tokens, *_):
        if isinstance(tokens, str):
            return tokens
        return " ".join(f"word{t}" for t in tokens)

    def encode(self, text):
        return [97]


class AtTheCard(unittest.TestCase):
    """There the ear of four languages hears everything by itself, except what is short: "Actually." became Hindi letters without a meaning."""

    def hear(self, seconds, sure):
        asked = []
        first = lambda pcm, rate, **_: asked.append("one") or Transcript("Actually.", sure)
        many = lambda sound, last="", hints="", english=None: asked.append("four") or Transcript("\u0930\u0941\u0915\u094b", -.3, language="hi")
        ears = TwoEars(SimpleNamespace(device="cuda", lock=threading.Lock(), transcribe=first), SimpleNamespace(device="cuda", hears=many))
        said = ears.transcribe(np.zeros(int(seconds * 16000), "<i2").tobytes(), 16000)
        return said.language, asked

    def test_a_short_sound_goes_to_the_english_ear_first(self):
        self.assertEqual(self.hear(1.5, -.2), ("en", ["one"]))
        self.assertEqual(self.hear(1.5, -.8), ("hi", ["one", "four"]))

    def test_a_long_one_does_not(self):
        self.assertEqual(self.hear(3, -.2), ("hi", ["four"]))


class OneModel(unittest.TestCase):
    def setUp(self):
        by = patch("uav_backend.speech.invented", lambda text: False)  # the words of the stand-in are numbers and in no language
        self.really = by.start()
        self.addCleanup(by.stop)

    def test_invented_hindi_is_not_taken(self):
        with patch("uav_backend.speech.invented", invented), patch.object(Letters, "decode", lambda self, tokens, *_: "\u0905\u091c\u0940 \u0905\u091c\u0940 \u0905\u091c\u0940" if self.sot_sequence == ["hi"] else "I see."):
            said, _ = self.hear(1, .9, Transcript("I see.", -.5, language="en"), hi=([5], -.2))
        self.assertEqual((said.text, said.language), ("I see.", "en"))
        with patch("uav_backend.speech.invented", lambda text: True):
            said, _ = self.hear(1, .9, Transcript("Look away.", -.8, language="en"), "hi", hi=([5], -.5))
        self.assertEqual(said.language, "hi", "he has spoken Hindi: a word that the ear did not catch is Hindi too, and no English")

    def hear(self, seconds, share, english=None, last="", **lines):
        ear = WhisperSTT.__new__(WhisperSTT)
        ear.model, ear.lock, ear.tongues = Model(lines, share), threading.Lock(), {k: Letters(k) for k in LANGUAGES}
        return ear.hears(np.zeros(int(16000 * seconds), np.float32), english=english, last=last), ear.model

    def test_it_listens_to_a_short_window(self):
        """Not to the usual 30 seconds: on a processor that is ten times as long."""
        said, model = self.hear(3, .9, hi=([1, 2, 3], -.3))
        self.assertEqual((said.text, said.language, model.width, [a for a, _ in model.asked]), ("word1 word2 word3", "hi", 450, ["hi"]))

    def test_both_languages_only_in_doubt(self):
        said, model = self.hear(3, 0, en=([1, 2], -.1), hi=([5], -.9))
        self.assertEqual((said.language, [a for a, _ in model.asked]), ("en", ["en"]))
        said, model = self.hear(3, .05, en=([1, 2], -.6), hi=([5], -.5))
        self.assertEqual((said.language, [a for a, _ in model.asked]), ("hi", ["en", "hi"]))
        said, model = self.hear(3, .05, Transcript("Order mill guy", -.6), hi=([5], -.5))
        self.assertEqual((said.text, [a for a, _ in model.asked]), ("word5", ["hi"]), "the line of the first ear is not made again")

    def test_hebrew_and_spanish(self):
        class Words(str):  # so many tokens as it has words
            def __len__(self):
                return len(self.split())

            def __getitem__(self, _):
                return self

            def __iter__(self):
                return iter(())
        for share, line, last, want in ((dict(es=.98, en=.01), ES, "", "es"), (dict(pt=.69, en=.08), ES, "", "es"), (dict(he=.95, en=.02), HE, "", "he"), (dict(zh=.4, en=.02), "Sí, vale.", "es", "es")):
            with patch.object(Letters, "decode", lambda self, tokens, line=line: line if self.sot_sequence == [want] else "x"):
                said, model = self.hear(2, share, Transcript("Kien es usted", -.9), last, **{want: ([1, 2], -.3)})
            self.assertEqual((said.language, said.text, [a for a, _ in model.asked]), (want, line, [want]))

    def test_an_english_line_is_not_translated(self):
        """Forced to write Spanish, the model writes good Spanish for English speech and is sure of it."""
        for last in ("", "es", "he"):
            said, model = self.hear(2, dict(en=.97, es=.01), None, last, en=([1, 2], -.1), es=([5], -.1), he=([5], -.1), hi=([6], -1.2))
            self.assertEqual((said.language, [a for a, _ in model.asked]), ("en", ["en"]))

    def test_portuguese_words_are_not_spanish(self):
        with patch.object(Letters, "decode", lambda self, tokens: "what is it that you want from me"):
            said, _ = self.hear(2, dict(pt=.9, en=.08), None, "", en=([1], -.4), es=([5], -.2), hi=([6], -1.2))
        self.assertEqual(said.language, "en")

    def test_there_is_an_end_to_it(self):
        """In the wrong language it repeats one word without end."""
        said, model = self.hear(2, .9, Transcript("Let us see", -.5), hi=([7] * 400, -.05))
        self.assertEqual(said.text, "Let us see")
        self.assertLess(model.asked[0][1], 2 * 60)


class Hindi(Ear):
    """The stand-in ear of a call; it says in which language a line was."""

    def transcribe(self, pcm16, sample_rate, **more):
        said = super().transcribe(pcm16, sample_rate, **more)
        return replace(said, language="hi" if any("\u0900" <= c <= "\u097f" for c in said.text) else "he" if any("\u05d0" <= c <= "\u05ea" for c in said.text) else "es" if kind(said.text)[:2] == "es" else "en") if said.text else replace(said, text="the grey of it runs", avg_logprob=-1.2, no_speech_prob=.1)


class InACall(unittest.TestCase):
    def talk(self, parts, script, noise=()):
        t = Talk(parts, script, noise=noise, live=True)
        self.addCleanup(t.over)
        t.conv.stt.__class__ = Hindi
        return t

    def captions(self, t, speaker):
        return [m for m in t.sent("caption") if m["speaker"] == speaker and m["final"]]

    def test_a_hindi_question(self):
        t = self.talk(("languages",), said(.4, "ब्रिस्क सिरिंज की शेल्फ लाइफ क्या है?"))
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        his, its = self.captions(t, "user")[-1], self.captions(t, "avatar")[-1]
        self.assertEqual((his["lang"], his["text"]), ("hi", "ब्रिस्क सिरिंज की शेल्फ लाइफ क्या है?"))
        self.assertEqual(its["lang"], "hi")

    def test_an_english_question(self):
        t = self.talk(("languages",), said(.4, "what is the shelf life of the brisk syringe?"))
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        self.assertEqual([c["lang"] for c in (self.captions(t, "user")[-1], self.captions(t, "avatar")[-1])], ["en", "en"])

    def test_without_the_part_there_is_no_language(self):
        for parts in ((), ("listen", "stop")):
            t = self.talk(parts, said(.4, "what is the shelf life of the brisk syringe?"))
            t.goes(4.6)
            t.until(lambda: self.captions(t, "avatar"))
            self.assertFalse([m for m in t.sent("caption") if "lang" in m], parts)

    def test_its_own_sentences_are_in_his_language(self):
        t = self.talk(("languages", "manner"), ())
        self.assertEqual(t.conv.own(FALLBACK_REPLY), t.conv.brain.say(FALLBACK_REPLY))
        t.conv.brain.memory.tongue = Tongue("hi", sure=True)
        self.assertNotEqual(t.conv.own(FALLBACK_REPLY), FALLBACK_REPLY)
        self.assertNotIn("English", t.conv.own(FALLBACK_REPLY))
        for parts in ((), ("listen",)):
            off = self.talk(parts, ())
            for line in (FALLBACK_REPLY, *seeing.LINES, "Hello. This is made up."):
                self.assertEqual(off.conv.own(line), line)

    def test_he_said_something_that_nobody_understood(self):
        for parts, want in ((("languages",), "(Not understood. Please say it again.)"), ((), UNCLEAR_CAPTION)):
            t = self.talk(parts, (), noise=((.4, 2.0),))
            t.goes(3.6)
            self.assertTrue(t.until(lambda: self.captions(t, "user")))
            self.assertEqual(self.captions(t, "user")[-1]["text"], want)

    def test_hebrew_stands_in_writing(self):
        """Nobody here can speak it: no voice of another language reads it, and no mouth moves."""
        t = self.talk(("languages",), said(.4, HE))
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        its = self.captions(t, "avatar")[-1]
        self.assertEqual(self.captions(t, "user")[-1]["lang"], "he")
        self.assertEqual((its["lang"], its.get("written")), ("he", True), its["text"])
        self.assertFalse(t.sent("_sounds"))
        self.assertFalse([m for m in t.sent("caption") if m["speaker"] == "avatar" and not m["final"]], "in one piece")
        self.assertEqual(t.sent("state")[-1]["state"], "listening")

    def test_spanish_without_a_voice_stands_in_writing_too(self):
        t = self.talk(("languages",), said(.4, "¿Quién es usted?"))
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        its = self.captions(t, "avatar")[-1]
        self.assertEqual((its["lang"], its.get("written")), ("es", True), its["text"])
        self.assertFalse(t.sent("_sounds"))

    def test_hebrew_with_a_voice(self):
        t, asked = self.talk(("languages",), said(.4, HE)), []

        class Mouth:
            voice, here_only = "made", True

            def synthesize_cancelable(self, text, cancel=None):
                asked.append(text)
                return np.zeros(24000, np.float32), 0.0
        t.conv.voice_in = lambda avatar, tongue: Mouth() if tongue == "he" else None
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        self.assertNotIn("written", self.captions(t, "avatar")[-1])
        self.assertTrue(asked and t.sent("_sounds"))

    def test_spanish_has_a_voice_of_its_own(self):
        t, asked = self.talk(("languages",), said(.4, ES)), []

        class Mouth:
            voice = "em_alex"

            def synthesize_cancelable(self, text, cancel=None):
                asked.append(text)
                return np.zeros(24000, np.float32), 0.0
        t.conv.voice_in = lambda avatar, tongue: Mouth() if (avatar, tongue) == ("eitan", "es") else None
        t.goes(4.6)
        self.assertTrue(t.until(lambda: self.captions(t, "avatar")))
        for line in asked:
            self.assertEqual(t.conv.tongue_of(line), "es", line)
        self.assertEqual(bool(asked), self.captions(t, "avatar")[-1]["lang"] == "es")

    def test_pauses(self):
        for line, tongue, want in (("quiero saber sobre", "es", OPEN), ("recibimos el pedido, pero", "es", OPEN), ("¿cuánto cuesta?", "es", WHOLE), ("כמה זה עולה?", "he", WHOLE)):
            self.assertEqual(other(line, tongue), want, line)

    def test_stop_in_the_other_two(self):
        for line in ("espera, ¿cuánto cuesta?", "רגע, כמה זה עולה?"):
            t = self.talk(("listen", "stop", "languages"), said(1.0, line))
            t.speaks("The brisk syringe has a shelf life of four years.", "It comes in a box of one hundred.")
            t.goes(3.0)
            self.assertTrue(t.when("interrupt"), line)
            self.assertLess(t.when("interrupt")[0], 2.0, line)
        for line in ("sí, vale", "כן"):
            t = self.talk(("listen", "stop", "languages"), said(1.0, line))
            t.conv.brain.memory.tongue = Tongue("es" if "v" in line else "he", sure=True)
            t.speaks("The brisk syringe has a shelf life of four years.", "It comes in a box of one hundred.")
            t.goes(3.0)
            self.assertFalse(t.when("interrupt"), line)

    def test_ruko(self):
        """Hindi letters stop him too."""
        t = self.talk(("listen", "stop", "languages"), said(1.0, "रुको, दाम क्या है?"))
        t.speaks("The brisk syringe has a shelf life of four years.", "It comes in a box of one hundred.")
        t.goes(3.5)
        self.assertTrue(t.when("interrupt"))
        self.assertLess(t.when("interrupt")[0], 2.0)


class AtTheGpu(unittest.TestCase):
    """The real worker over a real line, with the stand-ins for both ears."""

    def ear(self, wide, **more):
        w = worker()
        w.WIDE = wide
        door = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(door.close)

        def goes():
            while True:
                try:
                    c = door.accept()[0]
                except OSError:
                    return
                threading.Thread(target=w.serve, args=(c, self.near, SimpleNamespace(voice="am_fenrir", synthesize_styled=None)), daemon=True).start()
        threading.Thread(target=goes, daemon=True).start()
        far = RemoteSTT(door.getsockname()[1], more.pop("fallback", None), lambda *_: None, **more)
        self.addCleanup(far.close)
        return far

    def setUp(self):
        self.near = Quick("Or there mill", -.9)

    def test_it_chooses_there(self):
        wide = Wide(HINDI, "hi")
        said = self.ear(wide, languages=True).transcribe(SOUND, 16000)
        self.assertEqual((said.text, said.language), (HINDI, "hi"))

    def test_nobody_asked_for_it(self):
        wide = Wide(HINDI, "hi")
        said = self.ear(wide).transcribe(SOUND, 16000)
        self.assertEqual((said.text, said.language, wide.asked), ("Or there mill", "", 0))

    def test_a_worker_that_knows_only_english(self):
        """Then this computer hears the lines that were no English."""
        here = TwoEars(Quick("not asked"), Wide(HINDI, "hi")).call()
        far = self.ear(None, languages=True, fallback=here)
        self.assertEqual(far.transcribe(SOUND, 16000).text, HINDI)
        self.assertEqual(here.quick.asked, 0)
        self.near.line, self.near.sure = "What is the price?", -.1
        self.assertEqual(far.transcribe(SOUND, 16000).text, "What is the price?")
        self.assertEqual(here.wide.asked, 1)

    def test_the_better_ear_and_the_small_one(self):
        w, made = worker(), []

        def make(folder, device, kind_, escalate_dir=""):
            made.append(Path(folder).name)
            if Path(folder).name == "large-v3-turbo" and broken:
                raise RuntimeError("no such file")
            return SimpleNamespace(device=device, hears=lambda x: None)
        for broken, want in ((False, "large-v3-turbo"), (True, "small")):
            made.clear()
            self.assertEqual(w.languages_ear(make, Path("whisper"), "large-v3-turbo", "cuda")[1], want)
        same = object()
        self.assertEqual(w.languages_ear(make, Path("whisper"), "large-v3-turbo", "cuda", same), (same, "large-v3-turbo"), "not loaded twice")

    def test_guesses(self):
        there = self.ear(Wide(HINDI, "hi"), languages=True).rolling()
        there.open()
        self.addCleanup(there.close)
        self.assertEqual(there.look(1, 1, np.ones(16000, np.float32) * .1)[0], HINDI)


if __name__ == "__main__":
    unittest.main()
