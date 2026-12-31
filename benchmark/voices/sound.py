"""Sound with numpy alone, because every model has a Python of its own and all of them use this file: files, one loudness for all (ITU-R BS.1770), a little
warmth, and what can be measured of a way of speaking. No number here says "natural": that is for the owner's ear."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE, LOUD, PEAK = 24000, -20.0, 0.89  # as the call plays it; LUFS; never above -1 dB
BEFORE, AFTER = 0.15, 0.35  # seconds of silence around every clip, so that no voice is known by its beginning


def save(file: Path, sound: np.ndarray, rate: int) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(file), "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())


def read(file: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(file)) as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"{file.name}: one channel with 16 bits is wanted")
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()


def to_rate(sound: np.ndarray, rate: int, to: int = RATE) -> np.ndarray:
    if rate == to or not len(sound):
        return np.asarray(sound, np.float32)
    many = round(len(sound) * to / rate)
    heights = np.fft.rfft(sound)
    out = np.zeros(many // 2 + 1, complex)
    n = min(len(out), len(heights))
    out[:n] = heights[:n]
    return (np.fft.irfft(out, many) * (many / len(sound))).astype(np.float32)


def _filtered(sound: np.ndarray, answer) -> np.ndarray:
    """`answer`: what a filter does with each frequency, as a function of the frequencies. Silence at the end, so that nothing comes around to the beginning."""
    n = len(sound) + 4800
    return np.fft.irfft(np.fft.rfft(sound, n) * answer(np.fft.rfftfreq(n)), n)[:len(sound)]


def loudness(sound: np.ndarray, rate: int) -> float:
    """LUFS of one channel, pauses left out as the standard says."""
    def weight(f):  # the two filters of the standard, for any rate (as in the paper of pyloudnorm)
        z, out = np.exp(-2j * np.pi * f), 1
        for high, hertz, q, db in ((True, 1681.974450955533, 0.7071752369554196, 3.999843853973347), (False, 38.13547087602444, 0.5003270373238773, 0.0)):
            k, vh = np.tan(np.pi * hertz / rate), 10 ** (db / 20)
            vb, a0 = vh ** 0.4996667741545416, 1 + k / q + k * k
            b = ((vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0) if high else (1.0, -2.0, 1.0)
            out = out * (b[0] + b[1] * z + b[2] * z * z) / (1 + 2 * (k * k - 1) / a0 * z + (1 - k / q + k * k) / a0 * z * z)
        return out
    x, size, step = _filtered(np.asarray(sound, np.float64), weight) ** 2, int(0.4 * rate), int(0.1 * rate)
    if len(x) < size:
        x = np.pad(x, (0, size - len(x)))
    power = np.array([x[a:a + size].mean() for a in range(0, len(x) - size + 1, step)])
    lufs = lambda p: -0.691 + 10 * np.log10(np.maximum(p, 1e-12))  # noqa: E731
    power = power[lufs(power) > -70]
    if not len(power):
        return -70.0
    return float(lufs(power[lufs(power) > lufs(power.mean()) - 10].mean()))


def level(sound: np.ndarray, rate: int) -> np.ndarray:
    """The loudness of each hundredth of a second."""
    step = rate // 100
    return np.sqrt(np.square(sound[:len(sound) // step * step].astype(np.float64)).reshape(-1, step).mean(1))


def trimmed(sound: np.ndarray, rate: int, before: float = 0.03, after: float = 0.09) -> np.ndarray:
    loud = level(sound, rate)
    speech = np.flatnonzero(loud > 0.012 * loud.max()) if len(loud) and loud.max() > 0 else []
    if not len(speech):
        return np.asarray(sound, np.float32)
    return np.asarray(sound[max(0, int((speech[0] / 100 - before) * rate)):int(((speech[-1] + 1) / 100 + after) * rate)], np.float32)


def even(sound: np.ndarray, rate: int, before: float = BEFORE, after: float = AFTER) -> np.ndarray:
    """How every clip of the page is made: the same rate, the same loudness, the same silence around it. Single peaks are bent, not cut."""
    out = np.array(trimmed(to_rate(sound, rate), RATE), np.float64)
    ends = int(0.01 * RATE)
    out[:ends] *= np.linspace(0, 1, ends)
    out[-ends:] *= np.linspace(1, 0, ends)
    out = np.concatenate([np.zeros(int(before * RATE)), out, np.zeros(int(after * RATE))])
    for _ in range(4):  # bending takes a little loudness away
        out = out * 10 ** ((LOUD - loudness(out, RATE)) / 20)
        size, knee = np.abs(out), 0.7
        out = np.sign(out) * np.where(size > knee, knee + (PEAK - knee) * np.tanh((size - knee) / (PEAK - knee)), size)
    return out.astype(np.float32)


def warmer(sound: np.ndarray, rate: int, low: float = 2.0, sharp: float = -1.5) -> np.ndarray:
    """A little more of the chest (below about 250 Hz) and a little less of the hard part around 3.5 kHz, in dB."""
    def answer(f):
        hertz = np.maximum(f * rate, 1.0)
        return 10 ** ((low / (1 + (hertz / 250) ** 2) + sharp * np.exp(-0.5 * (np.log2(hertz / 3500) / 0.6) ** 2)) / 20)
    return _filtered(np.asarray(sound, np.float64), answer).astype(np.float32)


def melody(sound: np.ndarray, rate: int) -> np.ndarray:
    """The height of the voice in Hz for each hundredth of a second, 0 where none is to be heard."""
    x, step, size = to_rate(sound, rate, 16000).astype(np.float64), 160, 800
    if len(x) <= size:
        return np.zeros(0)
    parts = np.lib.stride_tricks.sliding_window_view(x, size)[::step] * np.hanning(size)
    window = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(size), 2048)) ** 2)
    same = np.fft.irfft(np.abs(np.fft.rfft(parts - parts.mean(1, keepdims=True), 2048)) ** 2, axis=1)
    near, far = 16000 // 400, 16000 // 65
    like = same[:, near:far] / np.maximum(same[:, :1], 1e-9) / (window[near:far] / window[0])
    # the shortest way that is nearly as good as the best: otherwise it falls an octave too low
    best = (like > 0.92 * like.max(1, keepdims=True)).argmax(1)
    for n in range(len(best)):  # up to the top of this hill
        while best[n] + 1 < like.shape[1] and like[n, best[n] + 1] > like[n, best[n]]:
            best[n] += 1
    loud = np.sqrt(np.square(parts).mean(1))
    return np.where((like.max(1) > 0.6) & (loud > 0.08 * loud.max()), 16000 / (best + near), 0.0)


def manner(sound: np.ndarray, rate: int, words: int) -> dict:
    """What can be counted: height, how much the voice moves (a flat one has little), whether it goes up at the end, words a second, seconds of silence inside."""
    sound, high = trimmed(sound, rate), melody(trimmed(sound, rate), rate)
    voiced = high[high > 0]
    loud = level(sound, rate)
    quiet = np.sort(loud)[:max(1, len(loud) // 20)].mean()
    out = {"seconds": round(len(sound) / rate, 2), "words_a_second": round(words / max(0.1, len(sound) / rate), 2),
           "silence_s": round(float((loud < 0.03 * loud.max()).sum()) / 100, 2), "quietest_db": round(20 * float(np.log10(max(quiet, 1e-6) / max(loud.max(), 1e-6))), 1)}
    if len(voiced) < 10:
        return out | {"hertz": 0, "moves": 0.0, "ends": 0.0}
    middle = float(np.median(voiced))
    tones = 12 * np.log2(voiced / middle)
    tones = tones[np.abs(tones) < 12]
    last = voiced[-25:]
    return out | {"hertz": round(middle), "moves": round(float(np.percentile(tones, 90) - np.percentile(tones, 10)), 1),
                  "ends": round(float(12 * np.log2(np.median(last[-6:]) / np.median(last[:12]))), 1)}
