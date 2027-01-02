"""Which voice an avatar has in a call: VOICE_EITAN, VOICE_NANCY (docs/REAL_CALL.md, "Choose the voice"). Without a setting it is voices.Voiced, as before.

    kokoro               the voice of the profile, as before
    kokoro-best          Mixed: two Kokoro voices as one, the pace after the kind of sentence, short pauses between sentences
    expressive:stand-in  expressive.py: the way for a voice that follows the manner of a sentence, with a tone in its place. No model is connected
    ready:<voice>        Laid: whole answers from VOICE_READY_DIR/<avatar>/, everything else by kokoro-best (ready:<voice>+kokoro: by the voice of the profile)

kokoro-best is made on the rented card when one is there (speech_worker.py runs the class Mixed too), else on this computer; what lies ready is always read here. Both are as
loud as on the listening page (-20 LUFS)."""
from __future__ import annotations

import json
import re
import threading
import time
from functools import lru_cache
from itertools import islice
from pathlib import Path

import numpy as np

from .speech import clean_for_speech, cpu_slot, speech_pronunciation
from .voices import LAID, Voiced, _wait_until_idle

RATE, LOUD = 24000, -20.0
# As in benchmark/voices/kokoro_voices.py, which the owner heard: tests/test_voice_choice.py compares both
BEST = {"eitan": {"am_michael": .7, "am_fenrir": .3}, "nancy": {"af_heart": .7, "af_bella": .3}}
SPEED = {"question": 1.0, "joy": 1.04, "regret": .92, "number": .96, "code": .88, "names": .95, "calm": .94, "goodbye": .97}
PAUSE = {"question": .22, "joy": .25, "regret": .4, "calm": .45, "goodbye": .28}  # seconds after such a sentence, besides the 0.12 that are left of its own silence
_KINDS = [(kind, re.compile(words)) for kind, words in (
    ("goodbye", r"(?i)\bgoodbye\b|\bthank you for calling\b"), ("question", r"\?[\"')]*$"), ("regret", r"(?i)\bsorry\b|\bupsetting\b|\bnot have a confirmed\b"),
    ("code", r"(?:\b(?:[A-Z]|eh|plus|zero|one|two|three|four|five|six|seven|eight|nine)\b[\s,]*){4}| dot \w"), ("number", r"\d"), ("joy", r"!$"),
    ("calm", r"^(?=(?:\S+\s+){9}).*\b(?:is|are|has|have|helps|prevents|works|lets)\b"))]


def kind_of(sentence: str) -> str:
    return next((kind for kind, words in _KINDS if words.search(sentence)), "names")


# ---------- sound, the same as in benchmark/voices/sound.py (the image of the server has no benchmark folder)
def _filtered(sound: np.ndarray, answer) -> np.ndarray:
    """`answer`: what a filter does with each frequency, for a size. Powers of two only: quick, and there are few of them to keep."""
    size = 1 << (len(sound) + 4800 - 1).bit_length()
    return np.fft.irfft(np.fft.rfft(sound, size) * answer(size), size)[:len(sound)]


@lru_cache(8)
def _weight(size: int) -> np.ndarray:
    f, rate = np.fft.rfftfreq(size), RATE
    z, out = np.exp(-2j * np.pi * f), 1
    for high, hertz, q, db in ((True, 1681.974450955533, 0.7071752369554196, 3.999843853973347), (False, 38.13547087602444, 0.5003270373238773, 0.0)):
        k, vh = np.tan(np.pi * hertz / rate), 10 ** (db / 20)
        vb, a0 = vh ** 0.4996667741545416, 1 + k / q + k * k
        b = ((vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0) if high else (1.0, -2.0, 1.0)
        out = out * (b[0] + b[1] * z + b[2] * z * z) / (1 + 2 * (k * k - 1) / a0 * z + (1 - k / q + k * k) / a0 * z * z)
    return out


@lru_cache(8)
def _warmth(size: int) -> np.ndarray:
    """A little more of the chest (below about 250 Hz) and a little less of the hard part around 3.5 kHz."""
    hertz = np.maximum(np.fft.rfftfreq(size) * RATE, 1.0)
    return 10 ** ((2.0 / (1 + (hertz / 250) ** 2) - 1.5 * np.exp(-.5 * (np.log2(hertz / 3500) / .6) ** 2)) / 20)


def loudness(sound: np.ndarray) -> float:
    """LUFS (ITU-R BS.1770), pauses left out."""
    x, size, step = _filtered(np.asarray(sound, np.float64), _weight) ** 2, int(.4 * RATE), RATE // 10
    x = np.pad(x, (0, max(0, size - len(x))))
    power = np.array([x[a:a + size].mean() for a in range(0, len(x) - size + 1, step)])
    lufs = lambda p: -0.691 + 10 * np.log10(np.maximum(p, 1e-12))  # noqa: E731
    power = power[lufs(power) > -70]
    return float(lufs(power[lufs(power) > lufs(power.mean()) - 10].mean())) if len(power) else -70.0


def as_loud(sound: np.ndarray) -> np.ndarray:
    now = loudness(sound)
    return np.asarray(sound, np.float32) if now <= -70 or abs(LOUD - now) < .3 else (sound * 10 ** ((LOUD - now) / 20)).astype(np.float32)


def trimmed(sound: np.ndarray, before: float = .03, after: float = .09) -> np.ndarray:
    step = RATE // 100
    loud = np.sqrt(np.square(sound[:len(sound) // step * step].astype(np.float64)).reshape(-1, step).mean(1))
    speech = np.flatnonzero(loud > .012 * loud.max()) if len(loud) and loud.max() > 0 else []
    return sound[max(0, int((speech[0] / 100 - before) * RATE)):int(((speech[-1] + 1) / 100 + after) * RATE)] if len(speech) else sound


def warmer(sound: np.ndarray) -> np.ndarray:
    return _filtered(np.asarray(sound, np.float64), _warmth).astype(np.float32)


def read(file: Path) -> np.ndarray:
    import soundfile
    sound, rate = soundfile.read(file, dtype="float32", always_2d=True)
    sound = sound.mean(1)
    if not len(sound):
        raise ValueError(f"{file.name} is empty")
    if rate != RATE:
        many, heights = round(len(sound) * RATE / rate), np.fft.rfft(sound)
        out = np.zeros(many // 2 + 1, complex)
        n = min(len(out), len(heights))
        out[:n] = heights[:n]
        sound = np.fft.irfft(out, many) * (many / len(sound))
    return as_loud(sound)


# ---------- the two new voices
def parts_of(far: str) -> dict[str, float]:
    """The voices and their shares out of the name that goes over the line, for the worker."""
    parts = {name: float(share) for name, _, share in (x.partition("=") for x in far.removeprefix("mix:").split(","))}
    if not far.startswith("mix:") or not 1 <= len(parts) <= 4 or not all(0 < s <= 1 for s in parts.values()) or abs(sum(parts.values()) - 1) > .01:
        raise ValueError("no such voice")
    return parts


class Mixed(Voiced):
    """On this computer, and in the speech worker on the card."""

    def __init__(self, tts, parts: dict[str, float], cards: frozenset[str] = frozenset()):
        super().__init__(tts, "best-" + "-".join(parts), cards)
        self.made_as = f"{','.join(f'{n}={s}' for n, s in parts.items())}|{sorted(SPEED.items())}|{LOUD}|1"  # another number when trimmed, warmer or as_loud change
        self.far = "mix:" + ",".join(f"{name}={share}" for name, share in parts.items())  # so the worker is asked for it
        self.style = sum(tts.k.get_voice_style(name) * share for name, share in parts.items()).astype(np.float32)

    def as_said(self, text: str) -> str:
        from .brain import _HEARD_WRONG
        for written, said in _HEARD_WRONG:  # the greeting comes as it is written
            text = written.sub(said, text)
        return super().as_said(text)

    def _say(self, text: str, cancel=None, rate_scale: float = 1.0):
        return self.make(self.as_said(text), cancel, rate_scale)

    def make(self, text: str, cancel=None, rate_scale: float = 1.0):
        """`text`: as_said. The worker has no brain.py."""
        asked = time.perf_counter()
        with cpu_slot(self.tts.lock, cancel) as free:
            waited = (time.perf_counter() - asked) * 1000
            if not free:
                return np.empty(0, np.float32), waited
            written, sounds = speech_pronunciation(text), {}
            if not text.isascii():  # Hindi letters come only with the part `languages`; a worker without speakable.py never gets here
                from .speakable import for_kokoro
                written, sounds = for_kokoro(written, self.tts.k)
            sound = self.tts.k.create(written, voice=self.style, speed=SPEED[kind_of(text)] * rate_scale, lang="en-us", **sounds)[0]
        return as_loud(warmer(trimmed(np.asarray(sound, np.float32)))), waited

    def rest(self, before: str) -> float:
        """Seconds of silence between this sentence and the next one of the same answer. The first sentence never waits for it."""
        return .1 if before.endswith(";") else PAUSE.get(kind_of(before), .25)


class Laid(Voiced):
    """Sentences that were made beforehand (benchmark/voices/ready_make.py). `other` says every answer of which one sentence is missing, the whole of it."""
    here_only = True

    def __init__(self, folder: Path, name: str, other: Voiced, log=print):
        from .brain import spoken
        plain = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower())  # noqa: E731
        file = folder / "index.json"
        if not file.is_file():
            raise ValueError(f"there is no {file}")
        rows, self.files = json.loads(file.read_text("utf-8")), {}
        for key, row in rows.items():
            if row.get("state") == "good" and plain(row.get("voice")).startswith(plain(name)):
                written = row.get("text") or key  # brain.spoken may have changed since the sound was made
                self.files |= dict.fromkeys((clean_for_speech(written), clean_for_speech(spoken(written)), key), folder / Path(row["file"]).name)
        if not self.files or not plain(name):
            raise ValueError(f"no good sentence of a voice {name!r} is in {file}")
        super().__init__(other.tts, f"ready-{plain(name)}", frozenset(self.files))
        self.other, self.log, self.many = other, log, len(set(self.files.values()))

    def for_answer(self, texts) -> Voiced:
        """`texts`: every sentence of this answer, or nothing when it is not known yet what will come. Two voices never speak in one answer."""
        if not texts or any(t not in self.files for t in texts):
            return self.other
        for t in texts:
            try:
                self.synthesize_styled(t)
            except Exception as e:  # noqa: BLE001 - a file that is gone or broken
                self.log(f"voice: {self.files.pop(t).name} cannot be played ({type(e).__name__}), its answers are made by the other voice")
                return self.other
        return self

    def _say(self, text: str, cancel=None, rate_scale: float = 1.0):
        return (read(self.files[text]), 0.0) if text in self.files else self.other._say(text, cancel, rate_scale)

    def rest(self, before: str) -> float:
        return max(0.0, PAUSE.get(kind_of(before), .25) - .11)  # these files end with 0.2 s of silence and begin with 0.03

    def lay_ready(self, lines, likely=tuple, skip=frozenset()) -> None:
        if self._begun:
            return
        self._begun = True
        from .brain import spoken
        said = lambda x: clean_for_speech(spoken(x))  # noqa: E731

        def fetch() -> None:
            for text in islice((t for x in (*lines, *likely()) if (t := said(x)) in self.files), LAID):
                _wait_until_idle()
                self.for_answer((text,))
        threading.Thread(target=fetch, daemon=True, name=f"voice-{self.voice}").start()
        self.other.lay_ready([x for x in lines if said(x) not in self.files], likely, frozenset(self.files))

    def warm(self) -> None:
        self.other.warm()


def choose(settings, profile, tts, cards: frozenset[str], log=print) -> Voiced:
    """The voice of this avatar. What is not possible is said in the log, and he keeps the voice he had."""
    voice = _chosen(settings, profile, tts, cards, log)
    if "languages" in getattr(settings, "interaction", ()):
        voice.hindi = getattr(voice, "other", voice).hindi = True
    return voice


def _chosen(settings, profile, tts, cards: frozenset[str], log) -> Voiced:
    what, setting = settings.voices.get(profile.id, "").strip(), f"VOICE_{profile.id.upper()}"
    way, _, name = what.partition(":")
    name, _, rest = name.partition("+")
    before = Voiced(tts, profile.voice, cards)
    before.folder = folder = Path(kept) if (kept := getattr(settings, "voice_kept_dir", "")) else None
    if way.lower() in ("", "kokoro", "kokoro-now"):
        log(f"voice: {profile.name} speaks with Kokoro, {profile.voice}, as before")
        return before
    try:
        if way.lower() not in ("kokoro-best", "ready", "expressive") or (way.lower() != "kokoro-best") != bool(name) or rest.lower() not in ("", "kokoro", "kokoro-best"):
            raise ValueError("the choice is kokoro, kokoro-best, ready:<voice> or ready:<voice>+kokoro")
        if rest.lower() == "kokoro":
            other, told = before, f"Kokoro, {profile.voice}"
        elif profile.id not in BEST or not hasattr(tts, "k"):
            raise ValueError("kokoro-best is only for " + " and ".join(BEST) + ", with Kokoro as the voice of this server")
        else:
            other, told = Mixed(tts, BEST[profile.id], cards), "kokoro-best"
            other.folder = folder
        if way.lower() == "expressive":
            from .expressive import expressive
            return expressive(name, profile.id, other, log)
        if way.lower() == "ready":
            voice = Laid(Path(settings.voice_ready_dir) / profile.id, name, other, log)
            log(f"voice: {profile.name} speaks with {name} where every sentence of an answer lies ready ({voice.many} sentences), all other answers with {told}")
            return voice
        log(f"voice: {profile.name} speaks with {told}")
        return other
    except Exception as e:  # noqa: BLE001 - a wrong setting must not end the calls
        log(f"voice: {setting}={what} is NOT used: {e if isinstance(e, ValueError) else type(e).__name__ + ': ' + str(e)}. {profile.name} keeps the voice as before, Kokoro {profile.voice}")
        return before
