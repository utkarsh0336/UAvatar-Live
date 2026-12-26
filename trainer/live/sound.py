"""Small tools for a voice, with numpy alone: used by the two programs that speak (speech_program.py, steps/voice_program.py), by the jobs and by the service."""
from __future__ import annotations

import io
import re
import wave
from difflib import SequenceMatcher

import numpy as np

from ..checks.voice import words

LOUD, PEAK = 0.126, 0.89  # everybody speaks at -18 dB, as loud as the sounds of the kit in the middle, measured only where there is speech, and never above -1 dB
QUIET = 0.02  # a fiftieth of the loudest moment: silence
SOFT = 0.007  # an f at the beginning of a word is hardly louder than that
BEFORE, AFTER = 0.03, 0.12  # seconds that stay before the first and after the last sound


def level(sound: np.ndarray, rate: int) -> np.ndarray:
    """The loudness of each hundredth of a second, over three of them."""
    step = rate // 100
    power = np.square(sound[:len(sound) // step * step].astype(np.float64)).reshape(-1, step).mean(1)
    return np.sqrt(np.convolve(power, np.ones(3) / 3, "same")[:len(power)]) if len(power) else power


def loudness(sound: np.ndarray, rate: int) -> float:
    """Of the speech alone: pauses do not count."""
    loud = level(sound, rate)
    return float(np.sqrt(np.square(loud[loud > 0.1 * loud.max()]).mean())) if len(loud) and loud.max() > 0 else 0.0


def even(sound: np.ndarray, rate: int) -> np.ndarray:
    """The same loudness for every sentence and every voice, without the silence before and after. Single peaks are bent, not cut."""
    loud = level(sound, rate)
    speech = np.flatnonzero(loud > QUIET * loud.max()) if len(loud) and loud.max() > 0 else []
    if not len(speech):
        return sound.astype(np.float32)
    sound = sound[max(0, int((speech[0] / 100 - BEFORE) * rate)):int(((speech[-1] + 1) / 100 + AFTER) * rate)]
    sound = sound * (LOUD / loudness(sound, rate))
    size, knee = np.abs(sound), 0.6
    bent = np.where(size > knee, knee + (PEAK - knee) * np.tanh((size - knee) / (PEAK - knee)), size)
    ends = np.minimum(1, np.minimum(np.arange(1, len(sound) + 1), np.arange(len(sound), 0, -1)) / (0.01 * rate))  # no click at the ends
    return (np.sign(sound) * bent * ends).astype(np.float32)


def slower_rate(sound: np.ndarray, rate: int, to: int) -> np.ndarray:
    """For the ear, which wants 16,000 a second. Everything above half of that is left out."""
    many = round(len(sound) * to / rate)
    heights = np.fft.rfft(sound)[:many // 2 + 1]
    return (np.fft.irfft(heights, many) * (many / len(sound))).astype(np.float32)


def wav(sound: np.ndarray, rate: int) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


def open_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()


def times(shown: str, heard: list[tuple[str, float, float]], seconds: float) -> list[list]:
    """[word, begins, lasts] for each word of `shown`. The ear writes “3x” where “three x” is spoken: both are compared as words. A word that it did not
    understand lies between its neighbours."""
    back = [(small, begin + (end - begin) * i / len(parts), begin + (end - begin) * (i + 1) / len(parts))
            for word, begin, end in heard if (parts := words(word)) for i, small in enumerate(parts)]
    mine = [(small, n) for n, word in enumerate(shown.split()) for small in words(word)]
    where: dict[int, list[float]] = {}
    for a, b, size in SequenceMatcher(None, [w for w, _ in mine], [w for w, _, _ in back], autojunk=False).get_matching_blocks():
        for (_, n), (_, begin, end) in zip(mine[a:a + size], back[b:b + size]):
            where.setdefault(n, [begin, end])[1] = end
    said, out, n = shown.split(), [], 0
    while n < len(said):
        if n in where:
            out.append([said[n], *where[n]])
            n += 1
            continue
        until = next((m for m in range(n, len(said)) if m in where), len(said))
        begin, end = out[-1][2] if out else 0.0, where[until][0] if until in where else seconds
        share = [len(re.sub(r"\W", "", w)) + 1.5 for w in said[n:until]]  # each gets its part of what lies between the neighbours
        ends = begin + max(0.0, end - begin) * np.cumsum(share) / sum(share)
        out += [[w, float(b), float(e)] for w, b, e in zip(said[n:until], [begin, *ends], ends)]
        n = until
    return [[w, round(b, 3), round(max(0.0, e - b), 3)] for w, b, e in out]


def pauses(sound: np.ndarray, rate: int, least: int = 3) -> list[tuple[int, int]]:
    """Where nothing is to be heard, from and until in hundredths of a second. `least`: shorter ones do not count."""
    loud = level(sound, rate)
    quiet = np.concatenate([[False], loud <= 0.05 * (loud.max() if len(loud) else 0), [False]])
    turns = np.flatnonzero(quiet[1:] != quiet[:-1])
    return [(int(a), int(b)) for a, b in zip(turns[::2], turns[1::2]) if b - a >= least]


def without_pauses(spoken: list[list], sound: np.ndarray, rate: int) -> list[list]:
    """The ear counts a pause to the word before or after it. Here each word begins and ends where something is to be heard."""
    silent, out = pauses(sound, rate, 8), []
    for word, begin, lasts in spoken:
        a, b = round(100 * begin), round(100 * (begin + lasts))
        for x, y in silent:
            if a < y and x < b and b - a > 5:  # the longer side of the word stays
                a, b = (a, max(a, x)) if x - a > b - y else (min(b, y), b)
        out.append([word, round(a / 100, 3), round(max(0.05, (b - a) / 100), 3)])
    return out


def cut(sound: np.ndarray, rate: int, parts: list[str]) -> list[np.ndarray]:
    """The sentence in its parts, without the silence at the cuts. The ear is too early or late for that. The k of “equals” is a short silence too: so the cuts are
    those pauses that are long and give each part about the time that its letters need."""
    loud, long = level(sound, rate), len(sound) * 100 // rate
    speech = np.flatnonzero(loud > SOFT * loud.max())
    first, last = int(speech[0]), int(speech[-1]) + 1
    silent = [(a, b) for a, b in pauses(sound, rate) if first < a and b < last]
    talks = np.ones(long + 1)  # where he speaks. A pause is not counted to the parts
    for a, b in silent:
        talks[a:b] = 0
    spoken = np.concatenate([[0], np.cumsum(talks)])
    # he speaks on without a pause: then the quietest moments
    places = silent + [(n, n) for n in range(first + 5, last - 5) if talks[n] and loud[n] == loud[n - 5:n + 6].min()]
    share = np.array([sum(1.5 + (3 if len(w) == 1 else len(w)) for w in words(p)) for p in parts], float)  # x is spoken “eks”
    wanted = share / share.sum() * (spoken[last] - spoken[first])
    ways = {(first, first): (0.0, [])}  # where the part before ended and this one begins: how bad the way there is, and its cuts
    for n, needs in enumerate(wanted):
        ends = [(last, last)] if n == len(wanted) - 1 else places
        ways = {(a, b): min(((bad + abs(spoken[a] - spoken[begin] - needs) - min(b - a, 30), [*way, (a, b)]) for (_, begin), (bad, way) in ways.items() if begin < a), default=(np.inf, []))
                for a, b in ends}
        ways = {place: way for place, way in ways.items() if way[1]}
    cuts = min(ways.values())[1] if ways else [(round(first + (last - first) * q),) * 2 for q in np.cumsum(share) / share.sum()]
    begins, ends, out = [first], [], []
    for a, b in cuts[:-1]:  # soft sounds at the edges of a pause belong to the words
        middle = a + int(np.argmin(loud[a:b + 1]))
        before, after = np.flatnonzero(loud[a:middle] > SOFT * loud.max()), np.flatnonzero(loud[middle:b] > SOFT * loud.max())
        ends.append(a + int(before[-1]) + 1 if len(before) else a)
        begins.append(middle + int(after[0]) if len(after) else b)
    for a, b in zip(begins, [*ends, last]):
        part = sound[max(0, int((a / 100 - BEFORE) * rate)):int((b / 100 + BEFORE) * rate)]
        soft = np.minimum(1, np.minimum(np.arange(1, len(part) + 1), np.arange(len(part), 0, -1)) / (0.005 * rate))
        out.append((part * soft).astype(np.float32))
    return out
