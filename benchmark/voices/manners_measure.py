"""Is a manner really in the sound? Numbers of one clip, and whether a difference is more than the chance between two tries of the same sentence. numpy alone.
No number here says "natural" or "fits": that is for an ear."""
from __future__ import annotations

from collections.abc import Callable

import numpy as np

from .sound import RATE, level, loudness, melody, to_rate, trimmed

PAUSE = .15  # seconds: shorter silences belong to a word (the closed lips before a p or t)
NUMBERS = ("quick", "pauses", "high", "wide", "loud", "bright", "ends")
UNITS = {"quick": "words/s", "pauses": "s", "high": "semitones", "wide": "semitones", "loud": "dB", "bright": "dB", "ends": "semitones"}


def silences(sound: np.ndarray, rate: int, longest_word: float = PAUSE) -> list[float]:
    """The seconds of each silence inside (not before the first and after the last sound)."""
    loud = level(sound, rate)
    if not len(loud) or loud.max() <= 0:
        return []
    quiet = loud < .04 * np.percentile(loud, 95)
    speech = np.flatnonzero(~quiet)
    out, run = [], 0
    for q in quiet[speech[0]:speech[-1] + 1]:
        if q:
            run += 1
        else:
            if run / 100 >= longest_word:
                out.append(run / 100)
            run = 0
    return out


def measure(sound: np.ndarray, rate: int, words: int) -> dict:
    """quick: words a second while he speaks, pauses left out. hertz: middle height. wide: semitones between the lowest and the highest tenth. ends: the last piece of the melody, up or
    down. loud: LUFS as it was made. bright: 1.5 to 5 kHz against 80 to 1,000 Hz."""
    loud = loudness(sound, rate)
    x = to_rate(trimmed(sound, rate), rate)
    seconds, still = len(x) / RATE, silences(x, RATE)
    power, hertz = np.abs(np.fft.rfft(x)) ** 2, np.fft.rfftfreq(len(x), 1 / RATE)
    part = lambda a, b: power[(hertz >= a) & (hertz < b)].sum()  # noqa: E731
    out = {"seconds": round(seconds, 2), "quick": round(words / max(.2, seconds - sum(still)), 3), "pauses": round(sum(still), 2), "longest": max(still, default=0.0), "loud": round(loud, 2),
           "bright": round(float(10 * np.log10(max(part(1500, 5000), 1e-12) / max(part(80, 1000), 1e-12))), 2)}
    voiced = melody(x, RATE)
    voiced = voiced[voiced > 0]
    if len(voiced) < 10:
        return out | {"hertz": 0.0, "wide": 0.0, "ends": 0.0}
    middle = float(np.median(voiced))
    tones = 12 * np.log2(voiced / middle)
    tones, last = tones[np.abs(tones) < 12], voiced[-25:]
    return out | {"hertz": round(middle, 1), "wide": round(float(np.percentile(tones, 90) - np.percentile(tones, 10)), 2), "ends": round(float(12 * np.log2(np.median(last[-6:]) / np.median(last[:12]))), 2)}


def against(row: dict, usual_hertz: float) -> dict:
    """The height in semitones above the usual one of this voice: 10 Hz are much for a man and little for a woman."""
    return {k: row[k] for k in NUMBERS if k != "high"} | {"high": 12 * np.log2(row["hertz"] / usual_hertz) if row["hertz"] else np.nan}


def higher(a: np.ndarray, b: np.ndarray) -> float:
    """How often a try of `a` has more than a try of `b`: 0.5 is chance, 1 always."""
    a, b = a[~np.isnan(a)][:, None], b[~np.isnan(b)][None]
    return float((a > b).mean() + .5 * (a == b).mean()) if a.size and b.size else .5


def told_apart(cells: list[tuple[np.ndarray, np.ndarray]], rounds: int = 2000, seed: int = 1) -> dict:
    """`cells`: for each voice and line the numbers of the tries with and without the manner. by: the middle difference. share: see `higher`. chance: how often mere shuffling of the tries
    inside their own cell gives a share at least as far from 0.5."""
    dice, share = np.random.default_rng(seed), float(np.mean([higher(a, b) for a, b in cells]))
    far, hits = abs(share - .5), 0
    both = [(np.concatenate(c), len(c[0])) for c in cells]
    for _ in range(rounds):
        mixed = []
        for all_, n in both:
            p = dice.permutation(all_)
            mixed.append(higher(p[:n], p[n:]))
        hits += abs(np.mean(mixed) - .5) >= far - 1e-12
    return {"by": round(float(np.median([np.nanmedian(a) - np.nanmedian(b) for a, b in cells])), 2), "share": round(share, 2), "chance": round((hits + 1) / (rounds + 1), 4), "cells": len(cells)}


def guessed(rows: np.ndarray, names: list[str]) -> list[str]:
    """Each clip is guessed from the others alone: the manner whose middle is nearest, every number counted in its usual spread. So: do the numbers tell which manner it was?"""
    rows, names = np.nan_to_num(rows), np.array(names)
    kinds, out = sorted(set(names)), []
    inside = np.sqrt(np.mean([rows[names == k].var(0) for k in kinds], 0)) + 1e-6
    for n in range(len(rows)):
        rest = np.arange(len(rows)) != n
        out.append(min(kinds, key=lambda k: float((((rows[n] - rows[rest & (names == k)].mean(0)) / inside) ** 2).sum()) if (rest & (names == k)).any() else np.inf))
    return out


def one_sound(a: np.ndarray, b: np.ndarray) -> float:
    """1: both are the same sound, however loud and however much silence stands before it."""
    n = 1 << (len(a) + len(b)).bit_length()
    same = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    return float(same.max() / max(1e-9, np.linalg.norm(a) * np.linalg.norm(b)))


def clocks(at: list[float], long: list[float], loud: list[float]) -> dict:
    """`at`: when each piece came, `long`: its seconds, `loud`: its highest point."""
    played, gap = at[0] + long[0], 0.0
    for when, seconds in zip(at[1:], long[1:]):
        gap = max(gap, when - played)
        played = max(played, when) + seconds
    heard = next((t for t, x in zip(at, loud) if x > .05), at[-1])
    return {"first": round(at[0], 3), "heard": round(heard, 3), "share": round(at[-1] / sum(long), 3), "gap": round(gap, 3), "pieces": len(at)}


def best_limit(same: np.ndarray, other: np.ndarray) -> tuple[float, float]:
    """(limit, share of mistakes): the likeness at which as many of the same voice are turned away as others are let in."""
    limits = np.unique(np.concatenate([same, other]))
    wrong: Callable[[float], float] = lambda t: max((same < t).mean(), (other >= t).mean())
    limit = min(limits, key=wrong)
    return float(limit), float(wrong(limit))


def middle_and_worst(values: list[float]) -> dict:
    v = np.sort(np.asarray(values, float))
    return {"middle": round(float(np.median(v)), 3), "p95": round(float(np.percentile(v, 95)), 3), "worst": round(float(v[-1]), 3), "of": len(v)} if len(v) else {"of": 0}
