"""Is this reading of a sentence one of his, or does it break out? Every reading of his own voice is measured before it is spoken, with numpy alone. The ear (faster-whisper)
only knows whether every word is there; a judge of 27 December 2026 heard a whispered sentence, one in a head voice, a hole inside a phrase and a greeting without any melody.
The limits stand here in one place; they were set on the 60 readings of the four talks of that day: each of the places that the judge named is found, and no other one but
"Hello, Ben." (tests/test_reading.py has the shapes, no sound of his).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from .sound import level, open_wav, pauses

LOW, HIGH = 65.0, 420.0  # hertz: where the height of a voice is looked for
CLEAR = 0.5  # how alike two periods are when there is a tone
WHISPERED, HISS = 0.5, -5.0  # less clear tone than that and more hiss (dB): whispered. His whispered one had 0.47 and -1, the others 0.54 to 0.94 and -4.6 to -23
HEAD = 8.0  # semitones above his middle: a head voice. His had 11.7, the others at most 6.0
HOLE = 0.16  # seconds of nothing inside a phrase. "You are ... welcome" had 0.25
FLAT = 5.9  # semitones between the lowest and the highest tenth of a greeting, a praise or a goodbye. The flat ones had 3.1 and 5.3, the others 6.6 to 11.6
AFTER = set("means equals so then".split())  # after these a short stop belongs to an explanation: "Three x means ... three times x."
LIVELY = re.compile(r"^(hello|hi|bye|goodbye|good|nice|great|well done|you are welcome|gladly|any time|see you|it fits)\b|!", re.I)  # these live from their melody


@dataclass(frozen=True)
class Measured:
    clear: float  # share of the speech with a tone
    hiss: float  # dB: what is above 1.6 kHz against what is below
    middle: float  # hertz
    melody: float  # semitones between the lowest and the highest tenth
    hole: float  # seconds: the longest nothing inside a phrase


def heights(sound: np.ndarray, rate: int) -> np.ndarray:
    """The height of the voice for each hundredth of a second, 0 where there is no tone."""
    to = 8000
    many = int(len(sound) * to / rate)
    if many < 800:
        return np.zeros(0)
    x = np.fft.irfft(np.fft.rfft(sound)[:many // 2 + 1], many) * (many / len(sound))
    size, step = 400, 80  # 50 ms, 10 ms
    x = np.pad(x, size // 2)
    pieces = np.lib.stride_tricks.sliding_window_view(x, size)[::step] * np.hanning(size)
    window = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(size), 1024)) ** 2)[:size]
    same = np.fft.irfft(np.abs(np.fft.rfft(pieces - pieces.mean(1, keepdims=True), 1024, axis=1)) ** 2, axis=1)[:, :size]
    same = same / np.maximum(same[:, :1], 1e-9) / np.maximum(window / window[0], 1e-3)
    a, b = int(to / HIGH), int(to / LOW)
    out, loud = np.zeros(len(pieces)), np.sqrt(np.mean(pieces ** 2, axis=1))
    for n, line in enumerate(same):
        if loud[n] < 0.08 * loud.max():
            continue
        part = line[a:b + 1]
        best = float(part.max())
        if best < CLEAR:
            continue
        tops = [i for i in range(1, len(part) - 1) if part[i] >= part[i - 1] and part[i] >= part[i + 1] and part[i] > 0.87 * best]
        if tops:  # the first one that is nearly as high as the best: not the half of the height
            out[n] = to / (a + tops[0])
    kept = np.zeros(len(out))
    for n in np.flatnonzero(out):  # single wrong ones, at an s or a t, go
        near = out[max(0, n - 3):n + 4]
        near = near[near > 0]
        if len(near) >= 5 and abs(12 * np.log2(out[n] / np.median(near))) < 1.5:
            kept[n] = out[n]
    return kept


def measured(data: bytes, words: tuple = ()) -> Measured | None:
    sound, rate = open_wav(data)
    loud = level(sound, rate)
    if not len(loud) or loud.max() <= 0:
        return None
    speech = loud > 0.1 * loud.max()
    h = heights(sound, rate)
    n = min(len(h), len(speech))
    tone = h[h > 0]
    power = np.abs(np.fft.rfft(sound)) ** 2
    hertz = np.fft.rfftfreq(len(sound), 1 / rate)
    hiss = 10 * np.log10(power[hertz > 1600].sum() / max(power[(hertz > 60) & (hertz <= 1600)].sum(), 1e-12) + 1e-12)
    low, middle, top = np.percentile(tone, (10, 50, 90)) if len(tone) >= 5 else (0.0, 0.0, 0.0)
    return Measured(round(len(tone) / max(1, int(speech[:n].sum())), 3), round(float(hiss), 1), round(float(middle), 1),
                    round(float(12 * np.log2(top / low)), 1) if low else 0.0, round(hole(sound, rate, words), 2))


def hole(sound: np.ndarray, rate: int, words: tuple) -> float:
    """The longest nothing between two words that belong together: not after a comma or a full stop, and not at the ends."""
    ends = [(b + s, w) for w, b, s in words]
    seconds, longest = len(sound) / rate, 0.0
    first, last = (words[0][1], ends[-1][0]) if words else (0.1, seconds - 0.1)
    for a, b in pauses(sound, rate, 8):
        a, b = a / 100, b / 100
        if a <= first + 0.05 or b >= last - 0.05:
            continue
        near = min(ends, key=lambda e: abs(e[0] - a), default=(0, ""))
        if near[1][-1:] not in tuple(",.;:?!") and re.sub(r"\W", "", near[1].lower()) not in AFTER:
            longest = max(longest, b - a)
    return longest


def breaks_out(m: Measured | None, text: str, middle: float) -> list[str]:
    """Why this reading is not one of his: empty, it is. `middle`: the usual height of his voice in hertz (0: not known)."""
    if m is None:
        return ["no sound"]
    out = []
    if m.clear < WHISPERED and m.hiss > HISS:
        out.append("whispered")
    if middle and m.middle and 12 * np.log2(m.middle / middle) > HEAD:
        out.append("head voice")
    if m.hole >= HOLE:
        out.append("a hole")
    if LIVELY.search(text) and m.melody < FLAT:
        out.append("flat")
    return out
