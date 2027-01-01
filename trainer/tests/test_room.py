"""The one microphone of a class: one voice, two at the same time, a loud room and nobody. The voices are made of tones by this file: no person, no recording."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from ..live.room import look

RATE = 16000


def voice(pitch: float, seconds: float = 2.0, seed: int = 1) -> np.ndarray:
    """Syllables of a quarter of a second with pauses between them: a tone that rises and falls, with its overtones, and every syllable with another sound."""
    rng, out = np.random.default_rng(seed), [np.zeros(RATE // 5)]
    while sum(map(len, out)) < seconds * RATE:
        n = round(RATE * rng.uniform(0.18, 0.32))
        bend = pitch * (1 + 0.06 * np.sin(np.linspace(0, np.pi, n) * rng.uniform(0.6, 1.4)) + rng.uniform(-0.05, 0.05))
        phase, formants = 2 * np.pi * np.cumsum(bend) / RATE, rng.uniform((300, 900), (800, 1400))
        made = sum(np.exp(-min(abs(k * pitch - f) for f in formants) / 250) / k ** 0.3 * np.sin(k * phase) for k in range(1, int(3000 // pitch)))
        out += [made * np.hanning(n) ** 0.5, np.zeros(round(RATE * rng.uniform(0.02, 0.1)))]
    s = np.concatenate([*out, np.zeros(RATE // 3)])
    return s / np.abs(s).max() * 0.3


def heard(s: np.ndarray, noise: float = 0.0005) -> str:
    s = s + np.random.default_rng(3).standard_normal(len(s)) * noise
    return look((np.clip(s, -1, 1) * 32767).astype("<i2").tobytes()).what


def both(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    out = np.zeros(max(len(a), len(b)))
    out[:len(a)] += a
    out[:len(b)] += b
    return out


class Room(unittest.TestCase):
    def test_one_voice_is_never_refused(self) -> None:
        for pitch in (105, 140, 190, 240, 300):
            for seed in range(4):
                for noise in (0.0005, 0.01):
                    self.assertEqual(heard(voice(pitch, seed=seed), noise), "", (pitch, seed, noise))

    def test_two_at_the_same_time_are_noticed(self) -> None:
        found = [heard(both(voice(a, seed=seed), voice(b, seed=seed + 50))) for a, b in ((115, 205), (190, 262), (140, 235)) for seed in range(4)]
        self.assertGreaterEqual(found.count("two"), 9, found)

    def test_a_loud_room_and_nobody(self) -> None:
        self.assertEqual(heard(voice(200) * 0.05, 0.05), "loud")
        self.assertEqual(heard(np.zeros(RATE * 2), 0.00001), "quiet")
        self.assertEqual(look(b"").what, "quiet")
        knock = np.zeros(RATE * 2)
        knock[RATE:RATE + 800] = 0.5 * np.sin(np.arange(800) / 5)
        self.assertEqual(heard(knock), "quiet", "a door is no voice")

    def test_then_no_ear_is_asked(self) -> None:
        import asyncio

        from ..service.lessons import Lessons
        ear = mock.Mock(return_value=("what is a quotient", 0.9))
        service = SimpleNamespace(can=lambda id: SimpleNamespace(hears=["en"]), _speech=lambda id: SimpleNamespace(hear_sure=ear))

        def ask(s: np.ndarray, room: bool):  # noqa: ANN202
            async def body() -> bytes:
                return (s * 32767).astype("<i2").tobytes()
            return asyncio.run(Lessons.hear(service, "eitan", SimpleNamespace(body=body), "en", room))
        two = both(voice(115, seed=1), voice(205, seed=51))
        said = ask(two, True)
        self.assertEqual((said.text, said.room, ear.call_count), ("", "two", 0))
        self.assertEqual((ask(two, False).room, ask(voice(200), True).text, ear.call_count), ("", "what is a quotient", 2))


if __name__ == "__main__":
    unittest.main()
