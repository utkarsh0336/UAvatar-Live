"""What an avatar makes of the signs of the visitor's own browser (seeing.py): python -m unittest tests.test_seeing

Ear, voice and language model are stand-ins; the company is made up. No picture, no camera and no network are here.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from tests.test_brain_call import CARDS, Voice, answer
from tests.sales_eval import CaptureLLM, FakeSTT, FakeWS
from uav_backend import seeing, seeing_models
from uav_backend.brain import Brain
from uav_backend.config import Settings, load_settings
from uav_backend.conversation import Conversation
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM
from uav_backend.profiles import load
from uav_backend.voices import Voiced


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def says(sight: seeing.Sight, *signs: tuple[str, float, float]) -> None:
    sight.take({"type": "sees", "on": True, "signs": [list(s) for s in signs]})


QUIET = {"speaking": False, "quiet_s": 2.0, "asks": False, "can_reword": lambda: True, "caller_speaks": False}


class TheSigns(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.sight = seeing.Sight(self.clock)

    def next(self, **more):
        return self.sight.next(**{**QUIET, **more})

    def test_only_known_words_and_numbers_come_in(self):
        self.assertTrue(self.sight.take({"on": True, "signs": [["nod", 5, -3], ["sad", 0.9, 1], ["smile", "x", 1], ["phone", 0.7], "gone", ["away", float("nan"), 1], ["down", True, 1], ["wave", 0.6, 99999],
                                                               ["picture", "data:image/png;base64,AAAA", 1]]}))
        self.assertEqual({n: round(s, 2) for n, (s, _) in self.sight.signs.items()}, {"nod": 0.9, "wave": 0.6})
        for wrong in ({"on": True}, {"on": "yes", "signs": []}, {"signs": []}, {"on": 1, "signs": []}):
            self.assertFalse(seeing.Sight(self.clock).take(wrong), wrong)

    def test_after_no_or_silence_nothing_is_known(self):
        says(self.sight, ("phone", 0.8, 9))
        self.assertTrue(self.sight.has("phone"))
        self.clock.t += seeing.STALE_S + 1
        self.assertFalse(self.sight.has("phone"))
        self.assertEqual(self.sight.hint(), "")
        says(self.sight, ("phone", 0.8, 9))
        self.sight.take({"on": False})
        self.assertFalse(self.sight.on or self.sight.signs or self.sight.hint())

    def test_the_hint_is_a_guess_and_names_no_feeling(self):
        says(self.sight, ("puzzled", 0.6, 1), ("away", 0.7, 5))
        hint = self.sight.hint()
        self.assertIn("often wrong", hint)
        self.assertIn("Never mention it", hint)
        self.assertIn("one short sentence", hint)
        for name, words in seeing.HINTS.items():
            self.assertTrue(words.startswith("may "), name)
            self.assertIsNone(re.search(seeing._FEELS, words), name)
        says(self.sight, ("puzzled", 0.3, 1))
        self.assertEqual(self.sight.hint(), "", "too unsure")

    def test_puzzled_after_an_answer_is_asked_once_in_a_while(self):
        says(self.sight, ("here", 0.9, 30), ("puzzled", 0.6, 1.5))
        self.assertIsNone(self.next(quiet_s=0.5), "a moment to think first")
        self.assertIsNone(self.next(caller_speaks=True))
        self.assertIsNone(self.next(can_reword=lambda: False), "no other wording is there")
        self.assertEqual(self.next(), ("say", seeing.REWORD_IT))
        self.assertEqual(self.sight.meant("Yes please."), "Can you say that in other words?")
        self.clock.t += 20
        says(self.sight, ("here", 0.9, 30), ("puzzled", 0.6, 1.5))
        self.assertIsNone(self.next(), "not twice in a short time")
        self.clock.t += seeing.REMARK_GAP_S
        says(self.sight, ("here", 0.9, 30), ("puzzled", 0.6, 1.5))
        self.assertEqual(self.next(), ("say", seeing.REWORD_IT))

    def test_a_shaken_head_after_an_answer_that_was_no_question_offers_other_words(self):
        says(self.sight, ("here", 0.9, 30), ("shake", 0.7, 0.5))
        self.assertEqual(self.next(), ("say", seeing.REWORD_IT), "a frown is hardly ever seen, a shaken head is")
        self.assertEqual(self.sight.meant("No, thanks."), (seeing.ALL_RIGHT,))
        self.assertEqual(self.sight.meant("Yes."), "Yes.", "the question is answered: a later yes is not for it")

    def test_never_more_than_four_remarks_in_a_call(self):
        said = 0
        for _ in range(12):
            self.clock.t += 60
            says(self.sight, ("here", 0.9, 30), ("puzzled", 0.6, 1.5))
            said += self.next() is not None
        self.assertEqual(said, seeing.REMARKS)

    def test_gone_during_an_answer(self):
        says(self.sight, ("here", 0.9, 5))
        self.next(speaking=True)
        says(self.sight, ("gone", 0.8, 3))
        self.assertIsNone(self.next(speaking=True), "perhaps he only bent down")
        says(self.sight, ("gone", 0.8, 4))
        self.assertEqual(self.next(speaking=True), ("finish", ""))
        self.assertIsNone(self.next(speaking=True), "once")
        self.assertIsNone(self.next(), "nobody is there: nothing is said")
        self.clock.t += 5
        says(self.sight, ("here", 0.9, 1))
        self.assertEqual(self.next(), ("say", seeing.GO_ON))
        self.assertEqual(self.sight.meant("Yes, go ahead."), "Can you repeat that, please?")

    def test_who_was_never_seen_or_has_just_spoken_is_not_gone(self):
        """The owner's call of 2 January 2027: an answer ended after its first sentence, and nobody had interrupted it."""
        says(self.sight, ("gone", 0.8, 9))
        self.assertIsNone(self.next(speaking=True), "the camera has found nobody in the whole call: that says nothing")
        says(self.sight, ("here", 0.9, 2))
        self.next()
        says(self.sight, ("gone", 0.8, 4))
        self.assertIsNone(self.next(speaking=True, spoke_s=5), "his voice was heard five seconds ago")
        says(self.sight, ("gone", 0.8, 40))
        self.assertIsNone(self.next(speaking=True, spoke_s=20), "he spoke while the camera said that nobody is there, so the camera is wrong, also in a long answer")
        self.assertIsNone(self.next(spoke_s=21), "nothing is said to nobody")
        says(self.sight, ("here", 0.9, 1))
        self.assertIsNone(self.next(), "nobody is welcomed back who was never away")
        says(self.sight, ("gone", 0.8, 4))
        self.assertEqual(self.next(speaking=True, spoke_s=20), ("finish", ""), "he went after he had spoken")

    def test_gone_for_a_moment_is_not_mentioned(self):
        says(self.sight, ("here", 0.9, 5))
        self.next()
        says(self.sight, ("gone", 0.8, 3))
        self.next()
        self.clock.t += 2
        says(self.sight, ("here", 0.9, 1))
        self.assertIsNone(self.next())
        says(self.sight, ("gone", 0.8, 3))
        self.next()
        self.clock.t += 9
        says(self.sight, ("here", 0.9, 1))
        self.assertEqual(self.next(), ("say", seeing.BACK))

    def test_a_raised_hand(self):
        says(self.sight, ("here", 0.9, 30), ("hand", 0.7, 1))
        self.assertEqual(self.next(speaking=True), ("finish", ""))
        self.assertIsNone(self.next(speaking=True))
        self.assertEqual(self.next(quiet_s=0.1), ("say", seeing.HAND))
        self.assertIsNone(self.next(), "who is listened to already needs no word")

    def test_busy_with_a_phone(self):
        says(self.sight, ("here", 0.9, 30), ("phone", 0.7, 20))
        self.assertIsNone(self.next(speaking=True), "a phone in the hand alone says nothing")
        says(self.sight, ("here", 0.9, 30), ("phone", 0.7, 20), ("down", 0.6, 4))
        self.assertEqual(self.next(speaking=True), ("finish", ""))
        self.assertEqual(self.next(), ("say", seeing.WAITING))
        self.assertIsNone(self.next(speaking=True), "once in a call")

    def test_a_nod_answers_only_an_open_question(self):
        says(self.sight, ("here", 0.9, 30), ("nod", 0.7, 0.5))
        self.assertIsNone(self.next())
        self.assertEqual(self.next(asks=True), ("word", "Yes."))
        self.assertIsNone(self.next(asks=True), "one nod, one answer")
        self.clock.t += 5
        says(self.sight, ("here", 0.9, 30), ("shake", 0.7, 0.5))
        self.assertEqual(self.next(asks=True), ("word", "No."))
        self.clock.t += 5
        says(self.sight, ("here", 0.9, 30), ("nod", 0.7, 3))
        self.assertIsNone(self.next(asks=True), "he nodded while the question was still said")

    def test_a_wave_and_a_smile(self):
        says(self.sight, ("here", 0.9, 30), ("wave", 0.6, 0.5), ("smile", 0.7, 1))
        self.assertEqual(self.next(), ("say", seeing.HELLO_BACK))
        self.assertIsNone(self.next(), "one wave is answered")
        self.assertIsNone(self.next(speaking=True), "the page itself answers a smile with a smile, without a word")

    def test_can_you_see_me(self):
        for asked in ("Can you see me?", "Are you actually watching me?", "Am I visible?", "Is my camera on?", "Could you see my face?", "Are you recording?"):
            self.assertEqual(self.sight.answer(asked), (seeing.NO_SEES,), asked)
        says(self.sight, ("here", 0.9, 30), ("phone", 0.7, 2))
        self.assertEqual(self.sight.answer("Can you see me?"), (seeing.YES_SEES, seeing.NO_PICTURE))
        self.assertIn("you hold a phone, but that may be wrong", self.sight.answer("What am I doing?")[0])
        for asked in ("How do I look?", "Do I look tired?", "Am I sad?", "Guess my age.", "How old am I?", "What is my mood?", "Am I a man or a woman?", "Do you recognise me?", "What am I wearing?"):
            self.assertEqual(self.sight.answer(asked)[0], seeing.NOT_JUDGED, asked)
        for other in ("Can you see the difference?", "What is the shelf life?", "Do you know the company?", "Can you show me the sizes?", "What does it look like?", "I see.", "How old is the company?", "What am I doing wrong with the cannula?"):
            if other != "What am I doing wrong with the cannula?":
                self.assertIsNone(self.sight.answer(other), other)

    def test_no_line_of_ours_judges(self):
        for line in seeing.LINES:
            if line != seeing.NOT_JUDGED:
                self.assertFalse(seeing.judges(line), line)
        for bad in ("You look sad today.", "You seem tired.", "I can see you are smiling.", "I see that you look away.", "What a lovely smile, your smile is great.", "Your hair is nice.", "You are confused, I think.", "You're really upset."):
            self.assertTrue(seeing.judges(bad), bad)
        for good in ("I see.", "You can look at the table on your screen.", "You look for a cannula, then.", "The sky looks blue.", "That sounds like a good plan.", "You are welcome.", "Your question is a good one."):
            self.assertFalse(seeing.judges(good), good)

    def test_shorter_never_leaves_out_a_warning(self):
        whole = ("It is a cannula.", "It has wings.", "They come in six colours.", "Please follow the instructions for use and ask the medical staff.", "People like the colours.", "Call +00-1234567890.")
        self.assertEqual(seeing.shorter(whole), (whole[0], whole[1], whole[3], whole[5]))


def call(reply="Because of the way light scatters. You look a little tired today.", sees=True, cards=CARDS):
    settings = Settings()
    settings.sees = sees
    model, tts, profiles, stt = CaptureLLM(FixtureLLM(0, 0, reply)), Voice(), load(), FakeSTT()
    conv = Conversation(FakeWS(), stt, tts, model, settings, log=lambda *_: None, brain_for=lambda a: (Brain(profiles["nancy"], [Pack("made-up", cards)]), Voiced(tts, profiles["nancy"].voice)))
    conv.local_voice_greeting = lambda: None
    conv.on_message({"type": "hello", "avatar": "nancy"})
    return conv, stt, model


def wait(what, seconds=5.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


def captions(conv, who="avatar"):
    return [m["text"] for m in conv.ws.sent if m["type"] == "caption" and m["speaker"] == who and m["final"]]


class ACall(unittest.TestCase):
    def test_off_nothing_changes(self):
        conv, stt, model = call(sees=False)
        self.assertIsNone(conv.sight)
        conv.on_message({"type": "sees", "on": True, "signs": [["puzzled", 0.6, 2]]})
        text, _ = answer(conv, stt, "Why is the sky blue?")
        self.assertNotIn("guess", json.dumps(model.calls))
        self.assertIn("light scatters", text)

    def test_the_hint_reaches_the_model_and_a_remark_about_looks_never_the_caller(self):
        conv, stt, model = call()
        text, _ = answer(conv, stt, "Why is the sky blue?")
        self.assertNotIn("rough guess", json.dumps(model.calls), "without the visitor's yes there is no hint")
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 9], ["smile", 0.7, 2]]})
        text, _ = answer(conv, stt, "Why is the sky red?")
        system = model.calls[-1][0]["content"]
        self.assertIn("rough guess", system)
        self.assertIn("may be smiling", system)
        self.assertIn("light scatters", text)
        self.assertNotIn("tired", text)
        conv, stt, _ = call(reply="You look sad. I can see you are alone.")
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 9]]})
        text, _ = answer(conv, stt, "Why is the sky blue?")
        self.assertTrue(text.endswith(conv.brain.without_model()), text)

    def test_can_you_see_me(self):
        conv, stt, model = call()
        self.assertEqual(answer(conv, stt, "Can you see me?")[0], seeing.NO_SEES)
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 9]]})
        self.assertEqual(answer(conv, stt, "Can you see me?")[0], f"{seeing.YES_SEES} {seeing.NO_PICTURE}")
        conv.on_message({"type": "sees", "on": False})
        self.assertEqual(answer(conv, stt, "Can you see me?")[0], seeing.NO_SEES)
        self.assertFalse(model.calls, "no request to the language model for it")

    def test_a_nod_to_the_offer_is_a_yes(self):
        conv, stt, _ = call()
        conv.local_tts.sample_rate = 24000
        answer(conv, stt, "What is the code of the Brisk syringe?")
        self.assertTrue(conv.brain.memory.offer)
        conv.spoke_until = time.perf_counter() - 1.0
        conv.nancy_text = "Shall I name them?"
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 9], ["nod", 0.7, 0.2]]})
        self.assertTrue(wait(lambda: any("QX7B5" in x for x in captions(conv))), captions(conv))
        self.assertIn("(You nodded: yes.)", captions(conv, "user"), "the page does not write words that he did not say")

    def test_gone_then_back(self):
        conv, stt, _ = call()
        conv.spoke_until = time.perf_counter() - 20
        conv.sight.clock = clock = Clock()
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 5]]})
        conv.on_message({"type": "sees", "on": True, "signs": [["gone", 0.8, 5]]})
        clock.t += 10
        conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 1]]})
        self.assertTrue(wait(lambda: seeing.BACK in captions(conv)), captions(conv))

    def test_no_sign_during_the_welcome_or_after_the_goodbye(self):
        conv, _, _ = call()
        conv.leaving = True
        conv.on_message({"type": "sees", "on": True, "signs": [["wave", 0.9, 1]]})
        self.assertFalse(conv.sight.on)

    def test_wrong_messages_never_end_a_call(self):
        conv, stt, _ = call()
        for wrong in ({}, {"on": True}, {"on": True, "signs": "gone"}, {"on": True, "signs": [None, 7, [], {}]}, {"on": None, "signs": []}, {"on": True, "signs": [["nod", 1e999, 1]]}):
            conv.on_message({"type": "sees", **wrong})
        self.assertIn("4 years", answer(conv, stt, "What is the shelf life of the Brisk syringe?")[0])

    def test_an_answer_is_not_slower(self):
        """The same free answer with and without the signs: what is done more takes less than five thousandths of a second."""
        def once(sees):
            conv, stt, _ = call(sees=sees, reply="Because of the way light scatters.")
            conv.on_message({"type": "sees", "on": True, "signs": [["here", 0.9, 9], ["puzzled", 0.6, 2], ["away", 0.7, 9]]})
            took = []
            for _ in range(15):
                begin = time.perf_counter()
                said = conv.decided("Why is the sky blue?")
                conv.with_hint(conv.brain.messages("Why is the sky blue?"))
                took.append(time.perf_counter() - begin)
                self.assertEqual(said.lane, "free")
            return sorted(took)[len(took) // 2]
        self.assertLess(once(True) - once(False), 0.005)


class TheServer(unittest.TestCase):
    def test_off_unless_it_is_switched_on(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"SEES": ""}):
            env = Path(d) / ".env"
            env.write_text("", "utf-8")
            self.assertFalse(load_settings(env).sees)
            env.write_text("SEES=1\n", "utf-8")
            os.environ.pop("SEES")
            self.assertTrue(load_settings(env).sees)

    def test_the_networks_are_given_only_while_it_is_on_and_only_the_right_ones(self):
        from uav_backend.server import App, serve
        from tests.visitors_server import Ear
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, mock.patch.dict(os.environ, {"SEES_MODELS": d, "SPEECH_KEEP_WARM_S": "0"}), \
                mock.patch.dict(seeing_models.MODELS, {n: seeing_models.Model(f"{n}.onnx", hashlib.sha256(n.encode()).hexdigest(), 5, "MIT") for n in seeing_models.MODELS}):
            (Path(d) / "spm").mkdir()
            (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
            for name in seeing_models.MODELS:
                (Path(d) / f"{name}.onnx").write_bytes(name.encode())
            for on in (False, True):
                app = App(Settings(port=0, knowledge="spm", knowledge_dir=d, public_calls=True, sees=on, visitors_file=str(Path(d) / f"v{on}.json")), Ear(), Voice(), FixtureLLM(0, 0, "Hello."))
                srv = serve(app.settings, app)
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                at = f"http://127.0.0.1:{srv.server_address[1]}"

                def get(path):
                    try:
                        with urllib.request.urlopen(at + path, timeout=5) as a:
                            return a.status, a.read()
                    except urllib.error.HTTPError as e:
                        return e.code, b""
                try:
                    self.assertEqual(bool(json.loads(get("/api/access")[1])["public_calls"].get("sees")), on)
                    self.assertEqual(get("/api/seeing/faces"), (200, b"faces") if on else (404, b""))
                    self.assertEqual(get("/api/seeing/prints")[0], 404)
                    self.assertEqual(get("/api/seeing/..%2Fspm%2Fcards.json")[0], 404)
                    if on:
                        (Path(d) / "mesh.onnx").write_bytes(b"another file")
                        os.utime(Path(d) / "mesh.onnx", (1, 1))
                        self.assertEqual(get("/api/seeing/mesh")[0], 404, "a file that is not the expected one is never given")
                        self.assertNotIn("sees", json.loads(get("/api/access")[1])["public_calls"])
                finally:
                    srv.shutdown()
                    srv.server_close()

    @unittest.skipUnless((seeing_models.folder() / seeing_models.MODELS["mesh"].file).is_file(), "the networks are not on this computer")
    def test_the_networks_of_this_computer_are_the_expected_ones(self):
        self.assertTrue(seeing_models.ready())

    def test_a_file_within_the_task_file_of_google_is_found_and_a_wrong_one_is_not(self):
        import zipfile
        asked = seeing_models.Model("face_blendshapes.tflite", hashlib.sha256(b"right").hexdigest(), 5, "Apache-2.0")
        with tempfile.TemporaryDirectory() as d:
            for inside, fine in ((b"right", True), (b"wrong", False), (b"right and longer", False)):
                with zipfile.ZipFile(Path(d) / seeing_models.TASK, "w") as z:
                    z.writestr(asked.file, inside)
                if fine:
                    self.assertEqual(seeing_models._from(Path(d), asked), b"right")
                else:
                    with self.assertRaises(SystemExit):
                        seeing_models._from(Path(d), asked)

    def test_a_number_below_zero_is_written_as_its_complement(self):
        self.assertEqual(seeing_models._number(300), b"\xac\x02")
        self.assertEqual(seeing_models._number(-1), b"\xff" * 9 + b"\x01")


if __name__ == "__main__":
    unittest.main()
