"""How a person speaks just now, against his own last seconds: louder or softer, higher or lower, faster or slower, and whether the voice goes up at the end (docs/STRICT_INTERACTION.md).

It measures sound and nothing else. It never names a feeling: what is done with it stands in clauses.py, where a tone may only make a reaction stronger or weaker.
Cheap: numpy only, far less than 2 ms for 100 ms of sound. Nothing is kept but a few numbers for each fiftieth of a second of the last seconds.
class Ear in frontend/src/session/clauses.js does the same; the tests hold both to the same numbers.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np

STEP = 80  # samples at 4 kHz: a fiftieth of a second
WIDE = 160  # and what is looked at for the pitch
LOW, HIGH = 10, 66  # lags: 400 down to 60 Hz
OWN_S = 10.0  # so long are "his own last seconds"
NOW_S = .7
LEAST_S = .8  # of voice, before anything is said about it
END_S = .32  # the end of a thought
ABOVE_DB, SURE = 7.0, .55  # so far above the noise of the room, and so regular, is a voice


@dataclass(frozen=True)
class Tone:
    """Each from -1 to 1, 0 is as usual for this person."""
    loud: float = 0.0
    pitch: float = 0.0
    pace: float = 0.0
    rising: float | None = None  # the end goes up (a question, or he goes on) or down; None: not known


def _held(x: float) -> float:
    return max(-1.0, min(1.0, x))


class Ear:
    """Of one person. `feed` every packet of sound, ask for `tone()` whenever it is needed."""

    def __init__(self, rate: int = 16000):
        if rate % 4000:
            raise ValueError("the sound must have a whole number of samples for one at 4 kHz")
        self.every = rate // 4000
        self.rest = np.zeros(0)  # at the full rate, less than one sample at 4 kHz
        self.sound = np.zeros(WIDE - STEP)  # at 4 kHz, what still belongs to the next step
        self.steps: deque[tuple[float, float]] = deque(maxlen=round(OWN_S * 50))  # loudness in dB and pitch in half tones (nan: no voice)

    def begins(self) -> None:
        """A new line. What is usual for him stays, what he said last does not count as the end of the new one."""
        self.steps.extend([(math.nan, math.nan)] * 5)

    def feed(self, pcm) -> None:
        x = np.concatenate([self.rest, np.asarray(pcm, dtype=np.float64)])
        n = len(x) // self.every
        self.rest = x[n * self.every:]
        self.sound = np.concatenate([self.sound, x[:n * self.every].reshape(n, self.every).mean(1)])
        k = (len(self.sound) - (WIDE - STEP)) // STEP
        if k <= 0:
            return
        wide = np.lib.stride_tricks.sliding_window_view(self.sound[:k * STEP + WIDE - STEP], WIDE)[::STEP]
        wide = wide - wide.mean(1, keepdims=True)
        loud = 10 * np.log10((wide[:, WIDE - STEP:] ** 2).mean(1) + 1e-10)
        square = np.concatenate([np.zeros((k, 1)), np.cumsum(wide ** 2, axis=1)], axis=1)
        both = np.fft.irfft(np.abs(np.fft.rfft(wide, 2 * WIDE)) ** 2)[:, LOW:HIGH + 1]  # each piece of sound times itself, so many samples later
        like = both / np.sqrt(square[:, WIDE - HIGH:WIDE - LOW + 1][:, ::-1] * (square[:, WIDE:] - square[:, LOW:HIGH + 1]) + 1e-12)
        self.steps.extend((d, _pitch(x)) for d, x in zip(loud.tolist(), like.tolist()))
        self.sound = self.sound[k * STEP:]

    def tone(self) -> Tone:
        steps = list(self.steps)
        known = sorted(d for d, _ in steps if d == d)
        if not known:
            return Tone()
        floor = known[len(known) // 10]  # the room
        voice = [i for i, (d, p) in enumerate(steps) if p == p and d > floor + ABOVE_DB]
        if len(voice) < LEAST_S * 50:
            return Tone()
        here = [i for i in voice if i >= len(steps) - NOW_S * 50]
        rising = _rise(steps, voice)
        if len(here) < 6:
            return Tone(rising=rising)
        loud = _middle([steps[i][0] for i in here]) - _middle([steps[i][0] for i in voice])
        pitch = _middle([steps[i][1] for i in here]) - _middle([steps[i][1] for i in voice])
        return Tone(_held(loud / 8), _held(pitch / 5), _pace(steps, floor), rising)


def _middle(x: list[float]) -> float:
    x = sorted(x)
    return (x[(len(x) - 1) // 2] + x[len(x) // 2]) / 2


def _pitch(like: list[float]) -> float:
    """In half tones, from how well the sound fits itself a little later. The shortest lag that fits nearly as well as the best one: else it would be an octave too low.
    The true top lies between two samples, so it is taken from the curve through three of them: for a high voice that decides."""
    if max(like) < SURE:
        return math.nan
    tops = []
    for j in range(1, len(like) - 1):
        a, b, c = like[j - 1], like[j], like[j + 1]
        bend = a - 2 * b + c
        if b >= a and b >= c and bend < 0:
            tops.append((b - (a - c) ** 2 / (8 * bend), j + .5 * (a - c) / bend))
    if not tops:
        return math.nan
    best = max(t for t, _ in tops)
    return -12 * math.log2(LOW + next(j for t, j in tops if t >= .87 * best)) if best >= SURE else math.nan


def _rise(steps: list[tuple[float, float]], voice: list[int]) -> float | None:
    """The line through the last third of a second of his voice: three half tones up are 1."""
    end = voice[-1]
    last = [i for i in voice if i > end - END_S * 50]
    if len(last) < 8 or len(steps) - end > 50:
        return None
    usual = _middle([steps[i][1] for i in last])
    last = [i for i in last if abs(steps[i][1] - usual) < 7]  # a slip of an octave is no melody
    if len(last) < 8:
        return None
    x0, y0 = sum(last) / len(last), sum(steps[i][1] for i in last) / len(last)
    slope = sum((i - x0) * (steps[i][1] - y0) for i in last) / sum((i - x0) ** 2 for i in last)
    return _held(slope * END_S * 50 / 3)


def _pace(steps: list[tuple[float, float]], floor: float) -> float:
    """Waves of loudness in a second of speech, now against usual. They are about the syllables."""
    def waves(part: list[float]) -> float:
        soft = [(a + b + c) / 3 for a, b, c in zip([part[0], *part], part, [*part[1:], part[-1]])]
        speech = sum(1 for d in soft if d > floor + ABOVE_DB)
        if speech < 25:
            return 0.0
        n, low, high, up = 0, soft[0], soft[0], False
        for d in soft:  # a wave counts when it is 3 dB high
            if up:
                high = max(high, d)
                if d < high - 3:
                    up, low = False, d
            else:
                low = min(low, d)
                if d > low + 3 and d > floor + ABOVE_DB:
                    up, high, n = True, d, n + 1
        return n / speech
    loud = [d if d == d else floor for d, _ in steps]
    now, usual = waves(loud[-75:]), waves(loud)
    return _held((now / usual - 1) / .5) if now and usual else 0.0
