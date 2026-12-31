"""Which voice an avatar has (voice_choice.py), with made-up sound: python -m tests.test_voice_choice

The last test needs the model of Kokoro on this computer (KOKORO_MODEL or its usual place); it says so when it is left out.
"""
from __future__ import annotations

import json
import os
import statistics
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from tests.sales_eval import FakeSTT, FakeWS, say
from tests.test_brain_call import CARDS, card
from uav_backend.brain import Brain, spoken
from uav_backend.config import Settings, load_settings
from uav_backend.conversation import Conversation
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM
from uav_backend.profiles import load
from uav_backend.speech import clean_for_speech, speech_pronunciation
from uav_backend.voice_choice import BEST, LOUD, PAUSE, RATE, SPEED, Laid, Mixed, as_loud, choose, kind_of, loudness, parts_of, read
from uav_backend.voices import _HOLDS, Voiced

REPO = Path(__file__).resolve().parents[2]
PROFILES, MODEL = load(), Path(os.environ.get("KOKORO_MODEL") or Path.home() / ".cache/uavatar-live/models/kokoro/kokoro-v1.0.onnx")
TWO = [*CARDS, card("b5", "sterile", "The Brisk syringe is sterile.")]


def tone(hertz: float, seconds: float, rate: int = RATE, high: float = .3) -> np.ndarray:
    return (high * np.sin(2 * np.pi * hertz * np.arange(int(seconds * rate)) / rate)).astype(np.float32)


class Kokoro:
    """Stand-in for speech.KokoroTTS: a tone, with silence around it as the real one leaves."""
    sample_rate = RATE

    def __init__(self):
        self.lock, self.k, self.made, self.plain = threading.Lock(), self, [], []

    def get_voice_style(self, name):
        return np.full((3, 1, 4), {"am_michael": 1, "am_fenrir": 2, "af_heart": 3, "af_bella": 4}[name], np.float32)

    def create(self, text, voice, speed, lang):
        self.made.append((text, voice, speed))
        return np.concatenate([np.zeros(2400, np.float32), tone(200, .8), np.zeros(4800, np.float32)]), RATE

    def synthesize_styled(self, text, cancel=None, *, rate_scale=1.0, voice=""):
        self.plain.append((voice, text))
        return tone(300, .5), 0.0


class Line(FakeWS):
    def __init__(self):
        super().__init__()
        self.sound = {}

    def send_bytes(self, b):
        self.sound.setdefault(struct.unpack("<I", b[:4])[0], []).append(np.frombuffer(b[8:], "<i2").astype(np.float32) / 32767)


def lay(folder: Path, sentences: dict[str, float], avatar: str = "eitan", rate: int = RATE, **more) -> None:
    """As benchmark/voices/ready_make.py writes it: <avatar>/index.json and the sound beside it."""
    import soundfile
    (folder / avatar).mkdir(parents=True, exist_ok=True)
    file, rows = folder / avatar / "index.json", {}
    if file.is_file():
        rows = json.loads(file.read_text("utf-8"))
    for text, hertz in sentences.items():
        name = f"{len(rows):04d}.flac"
        sound = tone(hertz, .6, rate)
        soundfile.write(folder / avatar / name, np.stack([sound, sound], 1) if rate != RATE else sound, rate, format="FLAC", subtype="PCM_16")
        rows[clean_for_speech(spoken(text))] = {"file": name, "text": text, "voice": f"VoxCPM2, reference-{avatar}.wav", "seed": 1, "seconds": .6, "heard": text, "state": "good"} | more
    file.write_text(json.dumps(rows), "utf-8")


def hertz(sound: np.ndarray) -> int:
    return round(float(np.abs(np.fft.rfft(sound)).argmax() * RATE / len(sound)) / 10) * 10


class Choice(unittest.TestCase):
    def setUp(self):
        _HOLDS.clear()  # the calls of the other tests
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder, self.tts, self.told = Path(place.name), Kokoro(), []

    def chosen(self, what: str, avatar: str = "eitan"):
        return choose(SimpleNamespace(voices={avatar: what} if what else {}, voice_ready_dir=str(self.folder)), PROFILES[avatar], self.tts, frozenset(), self.told.append)

    def call(self, voice, reply="It is a lovely sight. The light scatters."):
        settings, stt = Settings(), FakeSTT()
        conv = Conversation(Line(), stt, self.tts, FixtureLLM(0, 0, reply), settings, log=self.told.append, brain_for=lambda a: (Brain(PROFILES["eitan"], [Pack("made-up", TWO)]), voice))
        conv.local_voice_greeting = lambda: None
        conv.on_message({"type": "hello", "avatar": "eitan"})
        return conv, stt

    def test_without_a_setting_nothing_changes(self):
        for what in ("", "kokoro"):
            voice = self.chosen(what)
            self.assertIs(type(voice), Voiced)
            self.assertEqual(voice.voice, PROFILES["eitan"].voice)
        conv, stt = self.call(voice)
        turn = say(conv, stt, "What is the shelf life of the Brisk syringe and is it sterile?")
        self.assertGreater(turn.chunks_sent, 1)
        self.assertIsNone(turn.voice)
        for piece in conv.ws.sound[turn.turn_id]:  # to the last sample what the voice made: no pause, no other loudness
            np.testing.assert_array_equal(piece, (tone(300, .5) * 32767).astype("<i2").astype(np.float32) / 32767)
        self.assertFalse(self.tts.made)

    def test_the_settings_are_read(self):
        file = self.folder / "env"
        file.write_text(f"VOICE_EITAN=kokoro-best\nVOICE_NANCY=\nVOICE_READY_DIR={self.folder}\n", "utf-8")
        s = load_settings(file)
        self.assertEqual((s.voices, s.voice_ready_dir), ({"eitan": "kokoro-best"}, str(self.folder)))
        self.assertEqual(Settings().voices, {})

    def test_a_wrong_setting_is_told_and_the_voice_stays(self):
        lay(self.folder, {"Yes.": 500}, voice="Another, x")
        for avatar, what, words in (("eitan", "ready:voxcpm2", "no good sentence"), ("nancy", "ready:voxcpm2", "there is no"), ("nancy", "loud", "the choice is"), ("nancy", "ready:", "the choice is"), ("nancy", "kokoro-best:x", "the choice is")):
            voice = self.chosen(what, avatar)
            self.assertIs(type(voice), Voiced, what)
            self.assertEqual(voice.voice, PROFILES[avatar].voice)
            self.assertIn(f"VOICE_{avatar.upper()}={what} is NOT used", self.told[-1])
            self.assertIn(words, self.told[-1])
        self.tts = SimpleNamespace(sample_rate=RATE)
        self.assertIs(type(self.chosen("kokoro-best")), Voiced)
        self.assertIn("NOT used", self.told[-1])

    def test_the_kind_of_a_sentence(self):
        for text, kind in (("Which one do you mean?", "question"), ("I am sorry to hear that.", "regret"), ("Sorry, which one?", "question"), ("The code is Q X seven B five.", "code"), ("It has a shelf life of 5 years.", "number"),
                           ("Good morning!", "joy"), ("Thank you for calling. Goodbye.", "goodbye"), ("Of course.", "names"), ("Please write to care at norvelo dot com.", "code"),
                           ("The filter is made so that no air can come into the line.", "calm")):
            self.assertEqual(kind_of(text), kind, text)

    def test_the_mix_in_a_call(self):
        voice = self.chosen("kokoro-best")
        self.assertIsInstance(voice, Mixed)
        self.assertEqual((getattr(voice, "here_only", False), parts_of(voice.far)), (False, BEST["eitan"]))  # made on the card, when one is there
        conv, stt = self.call(voice)
        turn = say(conv, stt, "What is the shelf life of the Brisk syringe and is it sterile?")
        first, second = conv.ws.sound[turn.turn_id][:2]
        text, style, speed = self.tts.made[0]
        self.assertAlmostEqual(float(style.flat[0]), 1.3, 5)  # 0.7 of the one, 0.3 of the other
        self.assertEqual(speed, SPEED[kind_of(text)])
        self.assertLess(np.flatnonzero(np.abs(first) > .01)[0] / RATE, .035)  # nothing before the first word, not even Kokoro's own silence
        self.assertAlmostEqual(np.flatnonzero(np.abs(second) > .01)[0] / RATE, PAUSE.get(kind_of(turn.spoken_text[0]), .25) + .03, delta=.015)
        self.assertAlmostEqual(loudness(first), LOUD, delta=.4)
        self.assertFalse(self.tts.plain)

    def test_a_new_start_makes_no_sentence_of_a_card_again(self):
        kept, cards = self.folder / "kept", frozenset({"It is sterile.", "It is for one use."})

        def voice(tts, cards=cards):
            return choose(SimpleNamespace(voices={"eitan": "kokoro-best"}, voice_ready_dir="", voice_kept_dir=str(kept)), PROFILES["eitan"], tts, cards, self.told.append)
        first, second = Kokoro(), Kokoro()
        a = voice(first)
        a.lay_ready(("Hello.",))
        for _ in range(200):
            if len(list(kept.glob("*.npy"))) == 3:
                break
            time.sleep(.02)
        a.synthesize("You are Asha, right?")  # made for one caller
        self.assertEqual((len(first.made), len(list(kept.iterdir()))), (4, 3))
        b = voice(second)
        self.assertIsNone(b.laid("You are Asha, right?"))
        np.testing.assert_allclose(b.synthesize("It is sterile."), a.synthesize("It is sterile."), atol=1e-4)
        b.lay_ready(("Hello.",))
        for _ in range(200):
            if "Hello." in b.ready and len(b.kept) == 2:
                break
            time.sleep(.02)
        self.assertEqual((second.made, set(b.ready), set(b.kept)), ([], {"Hello."}, set(cards)))
        for f in kept.iterdir():
            f.write_bytes(f.read_bytes()[:60])  # broken: made again
        self.assertGreater(len(voice(second).synthesize("It is sterile.")), 1000)
        self.assertEqual(len(second.made), 1)
        plain = choose(SimpleNamespace(voices={}, voice_ready_dir="", voice_kept_dir=str(kept)), PROFILES["eitan"], second, cards, self.told.append)
        self.assertNotEqual(plain._file("It is sterile."), b._file("It is sterile."))  # another voice, another file

    def test_a_folder_that_may_only_be_read_ends_no_sentence(self):
        """The trial beside the live site: the kept sentences are used, a new one is made and not written, and even the clean-up is refused."""
        voice = choose(SimpleNamespace(voices={"eitan": "kokoro-best"}, voice_ready_dir="", voice_kept_dir=str(self.folder / "kept")), PROFILES["eitan"], self.tts, frozenset({"It is sterile."}), self.told.append)
        no = OSError(30, "Read-only file system")
        with mock.patch.object(Path, "mkdir", side_effect=no), mock.patch.object(Path, "unlink", side_effect=no):
            self.assertGreater(len(voice.synthesize("It is sterile.")), 1000)
        self.assertEqual((set(voice.kept), (self.folder / "kept").exists()), ({"It is sterile."}, False))

    def test_a_whole_answer_lies_ready_or_none_of_it(self):
        lay(self.folder, {"The Brisk syringe has a shelf life of 4 years.": 500})
        voice = self.chosen("ready:VoxCPM2")
        self.assertIsInstance(voice, Laid)
        self.assertIn("1 sentences", self.told[-1])
        conv, stt = self.call(voice)
        turn = say(conv, stt, "What is the shelf life of the Brisk syringe?")
        self.assertEqual([hertz(x) for x in conv.ws.sound[turn.turn_id]], [500])
        self.assertAlmostEqual(loudness(conv.ws.sound[turn.turn_id][0]), LOUD, delta=.4)
        self.assertFalse(self.tts.made)
        both = say(conv, stt, "What is the shelf life of the Brisk syringe and is it sterile?")  # one of its sentences is not there
        self.assertGreater(both.chunks_sent, 1)
        self.assertEqual({hertz(x[-9600:]) for x in conv.ws.sound[both.turn_id]}, {200})
        self.assertIs(both.voice, voice.other)
        free = say(conv, stt, "Why is the sky blue?")  # nobody knows yet what the language model will say
        self.assertIs(free.voice, voice.other)
        self.assertGreater(free.chunks_sent, 0)

    def test_the_rest_by_the_voice_as_before(self):
        lay(self.folder, {"Yes.": 500})
        voice = self.chosen("ready:voxcpm2+kokoro")
        self.assertIs(type(voice.other), Voiced)
        self.assertIs(voice.for_answer(("Yes.",)), voice)
        self.assertIs(voice.for_answer(("Yes.", "No.")), voice.other)
        self.assertIs(voice.for_answer(()), voice.other)

    def test_only_good_files_and_any_rate(self):
        lay(self.folder, {"Left out.": 500}, state="left out")
        lay(self.folder, {"SPM Medicare is here.": 440}, rate=48000)
        lay(self.folder, {"This one is gone.": 440})
        voice = self.chosen("ready:voxcpm2")
        self.assertIs(voice.for_answer(("Left out.",)), voice.other)
        for text in ("S P M Medicare is here.", "SPM Medicare is here."):  # an answer comes as it is spoken, the greeting as it is written
            self.assertIs(voice.for_answer((text,)), voice)
        sound = voice.synthesize("S P M Medicare is here.")
        self.assertEqual((hertz(sound), round(len(sound) / RATE, 2)), (440, .6))
        for file in (self.folder / "eitan").glob("*.flac"):
            if "0002" in file.name:
                file.unlink()
        self.assertIs(voice.for_answer(("This one is gone.",)), voice.other)
        self.assertIn("cannot be played", self.told[-1])

    def test_the_sentences_are_fetched_and_the_missing_ones_made_beside_the_call(self):
        lay(self.folder, {"Yes.": 500, "No.": 600})
        voice = self.chosen("ready:voxcpm2")
        voice.other.cards = frozenset(("Yes.", "A card that is missing."))
        voice.lay_ready(("Yes.", "Maybe."), lambda: ("No.",))
        end = time.monotonic() + 10
        while time.monotonic() < end and not (len(voice.kept) == 2 and voice.other.kept and voice.other.ready):
            time.sleep(.02)
        self.assertEqual((set(voice.kept), set(voice.other.ready), set(voice.other.kept)), ({"Yes.", "No."}, {"Maybe."}, {"A card that is missing."}))

    def test_as_on_the_page_that_the_owner_heard(self):
        sys.path.insert(0, str(REPO))
        try:
            from benchmark.voices import kokoro_voices, sound
        except ImportError:
            self.skipTest("the folder benchmark is not here")
        self.assertEqual((BEST, SPEED, PAUSE), (kokoro_voices.BEST, kokoro_voices.SPEED, kokoro_voices.PAUSE))
        noise = np.random.default_rng(1).normal(0, .1, 60000).astype(np.float32) * np.repeat([0, 1, 0, .5, 1], 12000)
        self.assertAlmostEqual(loudness(noise), sound.loudness(noise, RATE), 3)
        self.assertAlmostEqual(loudness(as_loud(noise * .5)), LOUD, 2)
        ours = Mixed(self.tts, BEST["eitan"])._say("Of course.")[0]
        theirs = sound.warmer(sound.trimmed(self.tts.create("", None, 1, "")[0], RATE), RATE)
        self.assertGreater(np.corrcoef(ours, theirs)[0, 1], .9999)

    @unittest.skipUnless(MODEL.is_file(), "the model of Kokoro is not on this computer")
    def test_the_real_kokoro(self):
        from uav_backend.speech import KokoroTTS
        tts = KokoroTTS(str(MODEL), os.environ.get("KOKORO_VOICES") or str(MODEL.with_name("voices-v1.0.bin")))
        tts.warm()
        text = "The team can tell you more about that."
        for avatar in BEST:
            before, best = Voiced(tts, PROFILES[avatar].voice), Mixed(tts, BEST[avatar])
            np.testing.assert_array_equal(before.synthesize(text), np.asarray(tts.k.create(speech_pronunciation(text), voice=PROFILES[avatar].voice, speed=1.0, lang="en-us")[0], np.float32))
            sound = best.synthesize(text)
            self.assertAlmostEqual(loudness(sound), LOUD, delta=.4)
            self.assertTrue(1.2 < len(sound) / RATE < 4)
            self.assertLess(np.abs(sound).max(), 1)
            took = {}
            for _ in range(5):
                for name, voice in (("before", before), ("best", best)):
                    began = time.perf_counter()
                    voice.synthesize(text)
                    took.setdefault(name, []).append(time.perf_counter() - began)
            print(f"{PROFILES[avatar].name}: first sentence before {statistics.median(took['before']):.2f} s, kokoro-best {statistics.median(took['best']):.2f} s", flush=True)


if __name__ == "__main__":
    unittest.main()
