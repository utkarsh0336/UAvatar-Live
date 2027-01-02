"""The expressive voice never gives a caller silence (expressive.py): python -m tests.test_expressive. Made-up sound, no model."""
from __future__ import annotations

import base64
import io
import threading
import unittest
import wave

import numpy as np

from uav_backend.expressive import RATE, Expressive, StandIn, spoken_at_all
from uav_backend.voices import Voiced

SORRY = "I am so sorry to hear that."


def hum(seconds: float, high: float = .2) -> np.ndarray:
    return (high * np.sin(2 * np.pi * 150 * np.arange(int(seconds * RATE)) / RATE)).astype(np.float32)


class Says(StandIn):
    def __init__(self, sound: np.ndarray):
        super().__init__()
        self.sound = sound

    def ask(self, message: dict, within: float) -> dict:
        self.asked.append(message)
        out = io.BytesIO()
        with wave.open(out, "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE), f.writeframes((self.sound * 32767).astype("<i2").tobytes())
        return {"wav": base64.b64encode(out.getvalue()).decode()}


class Kokoro:
    sample_rate, lock = RATE, threading.Lock()

    def synthesize_styled(self, text, cancel=None, *, rate_scale=1.0, voice=""):
        return hum(1), 0.0


class NoSilence(unittest.TestCase):
    def test_silence_hiss_and_a_sentence_cut_off_are_not_speech(self) -> None:
        noise = np.random.default_rng(1).normal(0, .0005, 4 * RATE).astype(np.float32)
        for bad in (np.zeros(0, np.float32), np.zeros(4 * RATE, np.float32), noise, np.concatenate([hum(.2), np.zeros(3 * RATE, np.float32)])):
            self.assertFalse(spoken_at_all(bad, SORRY))
        self.assertTrue(spoken_at_all(hum(1.6), SORRY))
        self.assertTrue(spoken_at_all(hum(1.6, .02), SORRY))  # a soft voice is a voice
        self.assertTrue(spoken_at_all(hum(.3), "Yes."))

    def test_the_other_voice_says_the_answer_then(self) -> None:
        other, said = Voiced(Kokoro(), "am_fenrir"), []
        voice = Expressive(Says(np.zeros(4 * RATE, np.float32)), "eitan", other, log=said.append)
        self.assertIs(voice.for_answer((SORRY,)), other)
        self.assertEqual(len(said), 1)
        self.assertIsNone(voice.laid(SORRY))  # silence is never kept
        good = Expressive(Says(hum(1.6)), "eitan", other, log=said.append)
        self.assertIs(good.for_answer((SORRY,)), good)

    def test_hindi_words_go_to_the_model_in_their_own_letters_when_it_is_switched_on(self) -> None:
        voice = Expressive(Says(hum(3)), "eitan", Voiced(Kokoro(), "am_fenrir"))
        voice.for_answer(("Delivery kal hogi.",))
        voice.hindi = True
        voice.for_answer(("Delivery aaj hogi.",))
        self.assertEqual([m["say"] for m in voice.program.asked], ["Delivery kal hogi.", "Delivery आज होगी."])


if __name__ == "__main__":
    unittest.main()
