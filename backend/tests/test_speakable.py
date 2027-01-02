"""Hinglish for the voice (speakable.py): python -m tests.test_speakable. No model, no card, no sound."""
from __future__ import annotations

import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from uav_backend.profiles import load
from uav_backend.speakable import DIGITS, for_kokoro, has_hindi, is_hindi_word, number, sounds, speakable
from uav_backend.voice_choice import choose

REPO = Path(__file__).resolve().parents[2]


class Words(unittest.TestCase):
    def same(self, pairs: dict) -> None:
        for text, want in pairs.items():
            with self.subTest(text):
                self.assertEqual(speakable(text), want)

    def test_hindi_in_its_own_letters_and_english_in_latin_ones(self) -> None:
        self.same({"Order mil gaya, lekin delivery mein problem hai.": "Order मिल गया, लेकिन delivery में problem है.",
                   "Achha, theek hai. Pehle yeh batao, deadline kab hai?": "अच्छा, ठीक है. पहले यह बताओ, deadline कब है?",
                   "Login ke baad dashboard par upload button dabaiye.": "Login के बाद dashboard पर upload button दबाइए.",
                   "Camera allow kijiye, phir page refresh kijiye.": "Camera allow कीजिए, फिर page refresh कीजिए.",
                   "थोड़ा रुकिए, मैं ज़रूर देखकर बताऊँगी।": "थोड़ा रुकिए, मैं ज़रूर देखकर बताऊँगी।"})

    def test_english_comes_back_byte_for_byte(self) -> None:
        for text in ("Okay, what happened?", "The main problem is the use of the log file.", "Do not lie to me, the mere idea is odd.", "We do this for both of us, so come to me.", "It costs $2,500 and takes 3 days at 4:30.",
                     "  Two  spaces stay. ", "The PE bag and the KA band.", "A niche product, per se.", ""):
            self.assertIs(speakable(text), text)

    def test_every_english_text_of_the_repository_comes_back_as_it_is(self) -> None:
        texts = []

        def walk(x) -> None:
            if isinstance(x, str):
                texts.append(x)
            elif isinstance(x, (dict, list)):
                for y in x.values() if isinstance(x, dict) else x:
                    walk(y)
        for file in [*(REPO / "frontend/src/profiles").glob("*.json"), *(REPO / "frontend/src/school").rglob("en.json")]:
            walk(json.loads(file.read_text("utf-8")))
        texts = [t for t in texts if t.isascii()]
        self.assertGreater(len(texts), 500)
        self.assertEqual([t for t in texts if speakable(t) != t], [])

    def test_words_that_are_both_follow_their_neighbours(self) -> None:
        self.same({"Main problem yeh hai ki main start nahi kar pa raha.": "Main problem यह है कि मैं start नहीं कर पा रहा.",
                   "The order is late aur mujhe refund chahiye.": "The order is late और मुझे refund चाहिए.",
                   "Is project ki deadline kya hai?": "इस project की deadline क्या है?",
                   "Deadline is Friday, theek hai?": "Deadline is Friday, ठीक है?",
                   "Woh log wahan the, to hum bhi gaye.": "वह लोग वहाँ थे, तो हम भी गए.",
                   "Network mein lag hai, par kaam chal raha hai.": "Network में lag है, पर काम चल रहा है.",
                   "I want to do this, lekin time nahi hai.": "I want to do this, लेकिन time नहीं है.",
                   "Usne kaha ki delivery kal hogi.": "उसने कहा कि delivery कल होगी.",
                   "Aap kaha ho?": "आप कहाँ हो?",
                   "PE bag chahiye?": "PE bag चाहिए?"})

    def test_an_unknown_word_stays_and_nothing_raises(self) -> None:
        self.assertEqual(speakable("Mera xyzzyq nahi chal raha hai."), "मेरा xyzzyq नहीं चल रहा है.")
        for text in ("hai", "?!", "haan haan haan", "nahi 9" * 40, "₹ hai", "1:99 hai", "12,,3 hai", "हैmain", "\u200dhai\u200c", "nahi 999999999999 hai"):
            self.assertIsInstance(speakable(text), str)

    def test_which_words_are_surely_hindi(self) -> None:
        self.assertTrue(all(map(is_hindi_word, "nahi hai kya Lekin बताओ chahiye".split())))
        self.assertFalse(any(map(is_hindi_word, "main the to do is problem order lie mere ho delivery".split())))


class Figures(unittest.TestCase):
    def test_numbers_as_they_are_said_in_india(self) -> None:
        self.assertEqual(len(DIGITS), 100)
        self.assertEqual(len(set(DIGITS)), 100)
        for n, said in {0: "शून्य", 25: "पच्चीस", 100: "एक सौ", 247: "दो सौ सैंतालीस", 1000: "एक हज़ार", 125_000: "एक लाख पच्चीस हज़ार", 30_000_000: "तीन करोड़"}.items():
            self.assertEqual(number(n), said)

    def test_prices_units_and_times_in_a_hindi_sentence(self) -> None:
        for text, want in {"Iska price ₹2,500 hai.": "इसका price दो हज़ार पाँच सौ रुपये है.", "Budget Rs. 2.5 lakh hai.": "Budget ढाई लाख रुपये है.", "Yeh 1,25,000 ka hai.": "यह एक लाख पच्चीस हज़ार का है.",
                           "Box 25 kg ka hai.": "Box पच्चीस किलो का है.", "20% baaki hai.": "बीस परसेंट बाकी है.", "Meeting 4:30 baje hai.": "Meeting साढ़े चार बजे है.", "Kal 9:45 baje aana.": "कल पौने दस बजे आना.",
                           "3-4 din lagenge.": "तीन चार दिन लगेंगे.", "1.5 lakh orders aaye hain.": "डेढ़ लाख orders आए हैं.", "Version 2.4 chal raha hai.": "Version दो पॉइंट चार चल रहा है.", "Kal 12:10 baje aana.": "कल बारह बजकर दस मिनट आना."}.items():
            with self.subTest(text):
                self.assertEqual(speakable(text), want)

    def test_codes_stay_together_and_english_sentences_keep_their_figures(self) -> None:
        self.assertEqual(speakable("Code B4 hai, 7QX415 nahi."), "Code B4 है, 7QX415 नहीं.")
        self.assertEqual(speakable("It is 25 kg. Box 25 kg ka hai."), "It is 25 kg. Box पच्चीस किलो का है.")


class Sounds(unittest.TestCase):
    def test_each_word_is_read_in_its_own_language(self) -> None:
        asked = []

        def read(text, language):
            asked.append((text, language))
            return f"<{text}>"
        self.assertEqual(sounds("Order मिल गया, लेकिन delivery में problem है।", read), "<Order> <मिल गया>, <लेकिन> <delivery> <में> <problem> <है>.")
        self.assertEqual({language for text, language in asked if has_hindi(text)}, {"hi"})
        self.assertEqual({language for text, language in asked if not has_hindi(text)}, {"en-us"})

    def test_faults_of_the_sound_step_are_mended(self) -> None:
        for wrong, right in {"bˈʌr.aː": "bˈʌɽaː", "jˌəh": "jˈeː", "ʋˌəh": "ʋˈoː", "pˈʌhəlˌeː": "pˈɛhleː", "sˈʊnəkˌəɾ": "sˈʊnkˌəɾ"}.items():
            with self.subTest(wrong):
                self.assertEqual(sounds("है", lambda t, language, w=wrong: w).replace("ˌ", ""), right.replace("ˌ", ""))

    def test_english_goes_to_kokoro_as_it_is(self) -> None:
        self.assertEqual(for_kokoro("What happened?", None), ("What happened?", {}))


class Kokoro:
    sample_rate = 24000

    def __init__(self) -> None:
        self.lock, self.k, self.made, self.plain = threading.Lock(), self, [], []
        self.tokenizer = SimpleNamespace(phonemize=lambda text, language: f"<{language}:{text}>")

    def get_voice_style(self, name):
        return np.ones((3, 1, 4), np.float32)

    def create(self, text, voice, speed, lang, **more):
        self.made.append((text, more))
        return np.sin(np.arange(24000) / 20).astype(np.float32) * .3, 24000

    def synthesize_styled(self, text, cancel=None, *, rate_scale=1.0, voice=""):
        self.plain.append(text)
        return np.zeros(2400, np.float32), 0.0


class InTheCall(unittest.TestCase):
    SAYS = "Order mil gaya, lekin delivery mein problem hai."

    def voice(self, parts: tuple, what: str = ""):
        tts = Kokoro()
        return choose(SimpleNamespace(voices={"nancy": what}, interaction=parts), load()["nancy"], tts, frozenset(), log=lambda *_: None), tts

    def test_off_gives_kokoro_what_it_got_before(self) -> None:
        for parts in ((), ("listen", "stop")):
            voice, tts = self.voice(parts)
            voice.synthesize(self.SAYS)
            self.assertEqual(tts.plain, [self.SAYS])
            self.assertIs(voice.as_said(self.SAYS), self.SAYS)
            voice, tts = self.voice(parts, "kokoro-best")
            voice.synthesize(self.SAYS)
            self.assertEqual(tts.made, [(self.SAYS, {})])

    def test_on_gives_hindi_as_hindi_and_english_as_before(self) -> None:
        voice, tts = self.voice(("languages",))
        voice.synthesize(self.SAYS)
        voice.synthesize("What happened?")
        self.assertEqual(tts.plain, ["Order मिल गया, लेकिन delivery में problem है.", "What happened?"])
        voice, tts = self.voice(("languages",), "kokoro-best")
        voice.synthesize(self.SAYS)
        voice.synthesize("What happened?")
        (hindi, how), english = tts.made
        self.assertEqual(how, {"is_phonemes": True})
        self.assertIn("<hi:मिल गया>", hindi)
        self.assertEqual(english, ("What happened?", {}))

    def test_a_kept_english_sentence_is_found_again_when_it_is_switched_on(self) -> None:
        names = []
        for parts in ((), ("languages",)):
            voice, _ = self.voice(parts, "kokoro-best")
            voice.folder = Path("somewhere")
            names.append((voice._file("What happened?"), voice._file(self.SAYS)))
        self.assertEqual(names[0][0], names[1][0])
        self.assertNotEqual(names[0][1], names[1][1])


if __name__ == "__main__":
    unittest.main()
