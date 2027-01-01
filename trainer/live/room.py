"""One microphone for the whole class, at the big screen. Before the ear listens, the recording is looked at: is somebody heard above the noise of the room, and is it one voice?

- The steady noise of the room (a fan, the air conditioning, the projector) is learned from the recording itself: what stays in the pauses between the words is noise. Nobody has
  to measure anything, and nothing is kept.
- Two who speak at the same time are asked kindly to speak one after the other. The ear would hear a mixture of both, and he would answer a question that nobody asked. A voice
  repeats itself with every swing of the vocal cords: taken away from itself one swing later, it is gone. When much is left, and a second swing of another length takes that
  away too, two people speak.
- Which voice it is, is never looked at. No voice is compared with another one, and no number of this is stored.

Measured with made voices and laid-over noise only (docs/school/papers/LANGUAGES.md), never in a room full of children: the limits below are first ones. They were chosen so that
a single voice is not refused: about four mixtures of ten are not noticed, and then the ear hears what it hears.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .sound import slower_rate

RATE, HALF = 16000, 8000
PIECE, STEP = 400, 400  # 50 ms at 8,000 values a second
SHORT, LONG = 20, 96  # the length of one swing: a pitch of 400 down to 83
LOUD_ENOUGH = 6.5  # dB above the noise of the room
SHORTEST = 0.3  # seconds of a voice
LEFT, AWAY, MORE = 0.2, 0.25, 0.4  # so much is left without the first voice; so little without both; and that little against what was left
TWO = 0.14  # in so many of the pieces
MOST = 100  # pieces that are looked at: of a long recording every second or third one


@dataclass(frozen=True)
class Look:
    """"" one voice, loud enough. "quiet": nobody spoke. "loud": the room is as loud as the voice. "two": more than one at the same time."""
    what: str = ""
    above: float = 0.0
    """The voice above the noise of the room, in dB."""
    two: float = 0.0
    """In which share of the pieces with a voice a second one was heard."""


_LENGTHS = np.arange(SHORT, LONG)
_A, _B = np.meshgrid(_LENGTHS, _LENGTHS, indexing="ij")
_AB = _A + _B
_OTHER = np.min([np.abs(_B / _A / r - 1) for r in (1, 2, 3, 4, 1 / 2, 1 / 3, 1 / 4)], axis=0) > 0.08  # half or twice as long is the same voice


def _two(piece: np.ndarray) -> bool:
    later = np.lib.stride_tricks.sliding_window_view(piece, PIECE)[::-1]  # line k: the same sound, k values earlier
    c = later @ later.T
    own = np.diag(c)
    first = ((own[0] + own[_LENGTHS] - 2 * c[0, _LENGTHS]) / (own[0] + own[_LENGTHS] + 1e-9)).min()
    if first <= LEFT:
        return False
    rest = own[0] + own[_A] + own[_B] + own[_AB] - 2 * c[0, _A] - 2 * c[0, _B] + 2 * c[0, _AB] + 2 * c[_A, _B] - 2 * c[_A, _AB] - 2 * c[_B, _AB]
    both = np.where(_OTHER, rest / (own[0] + own[_A] + own[_B] + own[_AB] + 1e-9), 1).min()
    return bool(both < AWAY and both < MORE * first)


def look(sound: bytes) -> Look:
    """16 bit, 16,000 values a second, one channel, as the page sends it."""
    s = np.frombuffer(sound[:len(sound) // 2 * 2], "<i2").astype(np.float32) / 32768
    if len(s) < RATE * SHORTEST:
        return Look("quiet")
    s = slower_rate(s, RATE, HALF)
    heights, at = np.fft.rfft(s), np.fft.rfftfreq(len(s), 1 / HALF)
    heights[(at < 70) | (at > 1500)] = 0  # where the swings of a voice are; a fan hums below, an s hisses above
    s = np.fft.irfft(heights, len(s)).astype(np.float32)
    pieces = np.lib.stride_tricks.sliding_window_view(s, PIECE + 2 * LONG)[::STEP]
    level = (pieces ** 2).mean(1)
    room = max(float(np.percentile(level, 10)), 1e-10)
    top = float(np.sort(level)[-max(1, len(level) // 5):].mean())
    above = round(10 * float(np.log10(max(top, 1e-10) / room)), 1)
    if top < 1e-6:
        return Look("quiet", above)
    if above < LOUD_ENOUGH:
        return Look("loud", above)
    voice = pieces[level > max(top * 0.03, room * 2)]
    if len(voice) * STEP / HALF < SHORTEST:
        return Look("quiet", above)
    voice = voice[::1 + len(voice) // MOST]
    share = float(np.mean([_two(p) for p in voice]))
    return Look("two" if share > TWO and len(voice) >= 8 else "", above, round(share, 2))
