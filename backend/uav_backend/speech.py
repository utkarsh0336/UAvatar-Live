"""Local speech adapters: STT (faster-whisper) and TTS (Kokoro ONNX), plus text chunking."""
from __future__ import annotations

import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import NamedTuple, Protocol

import numpy as np

_CUDA_READY = False


def use_cuda_libs() -> None:
    """Windows: put the pip-installed CUDA libraries (nvidia/*/bin on sys.path) where CTranslate2 and ONNX Runtime
    look for them. They load cuBLAS/cuDNN lazily by name, so PATH is needed as well as add_dll_directory."""
    global _CUDA_READY
    if _CUDA_READY or os.name != "nt":
        return
    import glob
    import sys
    bins = sorted({b for p in sys.path if p for b in glob.glob(os.path.join(p, "nvidia", "*", "bin"))})
    os.environ["PATH"] = os.pathsep.join(bins + [os.environ.get("PATH", "")])
    for b in bins:
        os.add_dll_directory(b)
    _CUDA_READY = True


# Names and product terms that must survive transcription unchanged.
PRODUCT_TERMS = ["UAvatar-Live", "Nancy", "UBOSS", "UCXO"]
STT_PROMPT = ", ".join(PRODUCT_TERMS) + "."
# Second opinion (hosted CPU, 2026-12-23): base.en stays the fast path (~0.7 s on the 4-vCPU VPS); a line it
# is unsure of is heard again by small.en (~1.5 s) with the module names in its prompt. Synthetic Kokoro
# lines with light noise (scaffolding evidence): base.en 13.3% WER, small.en with this prompt 2.7%.
# Before, an unsure line fell back through higher temperatures on base.en: 4.2 s and still unusable.
ESCALATE_BELOW = float(os.environ.get("WHISPER_ESCALATE_BELOW", "-0.4"))
STT_PROMPT_EXT = "UBOSS, UCXO, UAvatar AI, UApprove, UPingMe, UDashView, Nancy."
_WORD = re.compile(r"[a-z0-9']+")
_PROMPT_WORDS = frozenset(_WORD.findall((STT_PROMPT + " " + STT_PROMPT_EXT).lower()))


def prompt_echo(text: str) -> bool:
    """small.en sometimes answers unclear audio with its own prompt ("UAvatar AI, UAvatar AI")."""
    words = _WORD.findall(text.lower())
    return len(words) >= 2 and all(w in _PROMPT_WORDS for w in words)
# Known mis-hearings of those terms by base.en (whole words, case-insensitive).
_TERM_FIXES = [
    (re.compile(r"\bU-?BOS\b", re.I), "UBOSS"),
    (re.compile(r"\bU-?C-?X-?O\b|\bU-?XO\b", re.I), "UCXO"),
    (re.compile(r"\b(you|u)[ -]?avatar[ -]live\b", re.I), "UAvatar-Live"),
    (re.compile(r"\byou boss\b", re.I), "UBOSS"),
    # Module names heard as English words (Phase 2 scenario: "What does UApprove do?" -> "you approve due").
    (re.compile(r"\b(?:does|is|about|of) (?:the )?you[ -]?approve(?= (?:do|due|does|for|module)\b)", re.I), lambda m: m.group(0)[:m.group(0).lower().rfind("you")] + "UApprove"),
    (re.compile(r"\bUApprove due\b", re.I), "UApprove do"),
    (re.compile(r"\byou ping me\b", re.I), "UPingMe"),
    (re.compile(r"\byou dash view\b", re.I), "UDashView"),
    # A lone "by" (optionally "by Nancy") is the farewell "Bye", never the preposition.
    (re.compile(r"^\s*by\b(?=[\s,.!]*(nancy)?[\s.!]*$)", re.I), "Bye"),
]
# The product-term prompt helps long utterances (UBOSS, UCXO...) but on short ones it makes base.en
# invent a continuation ("What?" -> "What the...", "Sure." -> "Sure, eh?"). Measured on 144 synthetic clips,
# 6 voices incl. Hindi-accent: prompt always + beam 1 = 129/144; prompt only above 1.6 s + beam 5 = 138/144,
# same median time (UAvatar-private/stt-ab-01/).
STT_PROMPT_MIN_S = 1.6
STT_BEAM = 5
_NON_LATIN = re.compile(r"[\u0900-\u0DFF\u0600-\u06FF\u0400-\u04FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]")


_HEBREW = re.compile(r"[\u05d0-\u05ea]")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]+")


@dataclass
class Transcript:
    text: str
    avg_logprob: float = 0.0
    compression_ratio: float = 0.0
    no_speech_prob: float = 0.0
    second_pass: str = ""  # "" | "used" | "kept_first": the larger model was asked
    language: str = ""  # "en" or "hi" when the ear knows both (TwoEars), else ""

    def unsure(self) -> bool:
        return (self.avg_logprob < ESCALATE_BELOW or self.compression_ratio > 2.4
                or bool(_NON_LATIN.search(self.text)))

    def unusable_reason(self) -> str | None:
        """Local English gate. Deliberately loose so accented English passes; the LLM catches the rest."""
        if not any(ch.isalnum() for ch in self.text):
            return "empty"
        if _NON_LATIN.search(_DEVANAGARI.sub("", self.text) if self.language == "hi" else self.text):
            return "non_latin_script"
        if self.language and repeats(self.text):
            return "repetitive"
        if self.avg_logprob < -1.0:  # Whisper's own low-confidence threshold
            return "low_confidence"
        if self.compression_ratio > 2.4:  # repetitive hallucination
            return "repetitive"
        if self.no_speech_prob > 0.6 and self.avg_logprob < -0.7:
            return "no_speech"
        return None


# ---------- English, Hindi, Hebrew or Spanish (UAV_INTERACTION=languages); the list is language.LANGUAGES
SURE_ENGLISH = -0.33  # base.en is that sure of real English only (made-up voices: English -0.05 to -0.28, Hindi and mixed lines -0.36 to -1.06)
SURER_ENGLISH = -0.2  # ...and when he spoke Hindi just before
LATINS, TOKENS = ("pt", "gl", "ca", "it"), {"en": 8, "es": 8, "he": 14, "hi": 16}  # taken for Spanish when the words fit; letters of the model for a second of speech, at most
LEAST_HINDI, NEAR = -0.8, 0.35  # English speech written as Hindi: -0.81 and less, and far behind the same line in English. Hindi: -0.24 to -0.67


def repeats(text: str) -> bool:
    """One word, or two or three, again and again: a model in the wrong language does that without end."""
    words = [w for w in re.split(r"[\s,.!?\u0964]+", text.lower()) if w]
    for n in (1, 2, 3):
        run = 0
        for a, b in zip(words, words[n:]):
            run = run + 1 if a == b else 0
            if run >= (4 if n == 1 else 2 * n + 1):
                return True
    return False


def shares(scores) -> dict[str, float]:
    """How much speaks for each of the four languages, of these alone. Spoken Urdu is spoken Hindi; Arabic and Yiddish are never taken for Hebrew."""
    p = {k.strip("<|>"): v for k, v in scores}
    of = {"en": p.get("en", 0), "hi": p.get("hi", 0) + p.get("ur", 0), "he": p.get("he", 0) if p.get("he", 0) >= p.get("ar", 0) + p.get("yi", 0) else 0,
          "es": p.get("es", 0) + sum(p.get(k, 0) for k in LATINS)}
    return {k: v / max(.5, sum(of.values())) for k, v in of.items()}  # all of them small: none is clear


def which(share: dict[str, float], last: str = "") -> str:
    """The language besides English in which a line is tried. A model that has to write Spanish or Hebrew translates English speech, and is sure of it: so for these two the share must be clear.
    Hindi is tried in every doubt, because the share is wrong for mixed lines."""
    clear = max(("hi", "he", "es"), key=share.get)
    if share[clear] > .5:
        return clear
    return last if last in ("he", "es") and share["en"] < .8 else "hi"


def kind(text: str) -> str:
    """language.kind, two letters. (At the GPU this file may stand alone: then the model alone decides.)"""
    try:
        from . import language
    except ImportError:
        return ""
    return language.kind(text)[:2]


_HI_SHORT = re.compile(r"^(?:ek min|ek sec|ruk|bas\b|sun[oi]|ha+n|ji\b|acc?h|[bdt]?h?eek|na(?:hi|hin)\b|shuk|dhany|nama|kya\b|k[aiy])")


def invented(text: str) -> bool:
    """Hindi that is none: for a short English sound the large ear writes something like "aji aji aji" ("I see"), "no weight" or "ap ap" (a cough). In few words one must be known to be Hindi."""
    try:
        from . import language
    except ImportError:
        return False  # this file alone at the GPU: as before
    words = language.words(text)
    if not words or language.kind(text)[:2] == "hi" or _HI_SHORT.match(" ".join(words)) and len(set(words)) == len(words):
        return not words
    return len(words) <= 3 or len(set(words)) < len(words) / 2


def once(text: str) -> str:
    """A short line was sometimes written two or three times: "si vale si vale si vale"."""
    words = text.split()
    bare = [re.sub(r"\W", "", w.lower()) for w in words]
    for n in range(2, len(words) // 2 + 1):
        if len(words) % n == 0 and bare == bare[:n] * (len(words) // n):
            return " ".join(words[:n])
    return text


def is_hindi(share: float, english: float, hindi: float, last: str = "") -> bool:
    """`english`, `hindi`: how sure the ear is of the line in each of them. The share alone is wrong for mixed lines: "Server down hai, isliye ..." was 0.95 English."""
    if share > .5 and hindi > -1.0 and hindi > english - NEAR:
        return True
    return hindi > LEAST_HINDI and hindi > english - NEAR - (.1 if last == "hi" else 0)


def fix_terms(text: str) -> str:
    for rx, repl in _TERM_FIXES:
        text = rx.sub(repl, text)
    return text


@dataclass(frozen=True)
class Style:
    """How one voice says a sentence (reactions.py): a little slower or faster, a longer breath before the next sentence, a little softer or louder. Never another voice."""
    pace: float = 1.0
    pause_s: float = 0.0  # besides the usual pause
    gain_db: float = 0.0

    PACE, PAUSE_S, GAIN_DB = (0.92, 1.06), (0.0, 0.3), (-2.0, 1.0)  # no setting goes beyond these

    def __post_init__(self):
        for name, (least, most) in (("pace", self.PACE), ("pause_s", self.PAUSE_S), ("gain_db", self.GAIN_DB)):
            object.__setattr__(self, name, min(most, max(least, float(getattr(self, name)))))

    @property
    def key(self) -> str:
        """For everything that is kept of a sentence. "": as always."""
        return "" if self == PLAIN else f"{self.pace:g},{self.gain_db:g}"

    def factor(self, sound: np.ndarray) -> float:
        """For all pieces of a sentence, from its first one: louder only as far as the sound has room for it."""
        most = float(np.abs(sound).max()) if len(sound) else 0.0
        return min(10 ** (self.gain_db / 20), max(1.0, 0.9 / most)) if most else 1.0


PLAIN = Style()


class STT(Protocol):
    def transcribe(self, pcm16: bytes, sample_rate: int) -> Transcript: ...


class TTS(Protocol):
    sample_rate: int

    def synthesize(self, text: str) -> np.ndarray: ...  # float32 mono


@contextmanager
def cpu_slot(lock, cancel: threading.Event | None = None):
    """A speculative or interrupted turn should not start inference after waiting."""
    if cancel is None:
        with lock:
            yield True
        return
    while not cancel.is_set():
        if lock.acquire(timeout=0.025):
            try:
                yield not cancel.is_set()
            finally:
                lock.release()
            return
    yield False


GLANCE_S = 10


class Word(NamedTuple):
    """A word of a line that still goes on (interim.py)."""
    text: str
    end: float  # second of the sound where it ends
    sure: float  # 0 to 1


class WhisperSTT:
    """English-only: base.en with language="en", task="transcribe" (no translation)."""
    takes_hints = True

    one_try = False  # True for Jarvis and Nancy (server.py)

    def __init__(self, model_dir: str, device: str = "cpu", compute_type: str = "int8",
                 escalate_dir: str | None = None):
        from faster_whisper import WhisperModel

        threads = int(os.environ.get("WHISPER_CPU_THREADS", "8"))  # lower it on small hosts (e.g. 3 on a 4-vCPU VPS)
        self.device = device
        if device == "cuda":
            try:
                use_cuda_libs()
                self.model = WhisperModel(model_dir, device="cuda", compute_type=compute_type)
                # CUDA libraries load on first use: fail here at startup, never in the middle of a call
                list(self.model.transcribe(np.zeros(8000, dtype=np.float32), language="en", beam_size=1,
                                           without_timestamps=True)[0])
            except Exception as e:  # noqa: BLE001 - any CUDA problem means CPU speech, not a dead call
                print(f"[speech] Whisper on CUDA failed ({type(e).__name__}); using CPU", flush=True)
                self.device, compute_type = "cpu", "int8"
        if self.device != "cuda":
            # two lines can be heard at once: the quick look for "stop" (glance) waited half a second behind a usual look, now it takes 0.18 s
            self.model = WhisperModel(model_dir, device=self.device, compute_type=compute_type, cpu_threads=threads, num_workers=2)
        self.escalate = None
        esc = os.environ.get("WHISPER_ESCALATE_MODEL_DIR", "") if escalate_dir is None else escalate_dir
        if esc and os.path.isfile(os.path.join(esc, "model.bin")):
            self.escalate = WhisperModel(esc, device=self.device, compute_type=compute_type, cpu_threads=threads)
        self.lock = threading.Lock()
        self._words = None  # for glance()
        self.tongues = {}  # language -> its Tokenizer, for partial() and hears()

    def transcribe_cancelable(self, pcm16: bytes, sample_rate: int,
                              cancel: threading.Event | None = None) -> Transcript:
        return self.transcribe(pcm16, sample_rate, cancel=cancel)

    def transcribe(self, pcm16: bytes, sample_rate: int, *,
                   cancel: threading.Event | None = None, hints: str = "") -> Transcript:
        """`hints`: names that may come up in this call (products), before the fixed terms of the prompt."""
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        if sample_rate != 16000:
            n = int(len(audio) * 16000 / sample_rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
        with cpu_slot(self.lock, cancel) as ready:
            if not ready:
                return Transcript("")
            # With a second model, or in a call that asks again when it is unsure (one_try), no temperature fallback: it cost seconds and rarely rescued a line.
            first = self._decode(self.model, audio, f"{hints} {STT_PROMPT}".strip(), greedy=self.escalate is not None or self.one_try)
            if (self.escalate is None or not first.text or not first.unsure()
                    or (cancel is not None and cancel.is_set())):
                return first
            second = self._decode(self.escalate, audio, STT_PROMPT_EXT, greedy=True)
        if second.text and not prompt_echo(second.text) and second.avg_logprob > first.avg_logprob:
            return replace(second, second_pass="used")
        return replace(first, second_pass="kept_first")

    def glance(self, audio: np.ndarray) -> tuple[str, float]:
        """The words of a very short sound (16 kHz) and how sure the ear is of them, in about a third of the time: the model hears GLANCE_S seconds instead of its usual 30.
        It mishears more, so this is only for the question whether somebody said "stop"."""
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer

        if self._words is None:
            self._words = Tokenizer(self.model.hf_tokenizer, self.model.model.is_multilingual, task="transcribe", language="en")
        t = self._words
        sound = pad_or_trim(self.model.feature_extractor(audio)[..., :len(audio) // 160 + 1], GLANCE_S * 100)
        out = self.model.model.generate(self.model.encode(sound), [[t.sot, t.no_timestamps] if not self.model.model.is_multilingual else [*t.sot_sequence, t.no_timestamps]],
                                        beam_size=1, max_length=16, return_scores=True)[0]
        return t.decode([i for i in out.sequences_ids[0] if i < t.eot]).strip(), out.scores[0]

    def tongue(self, language: str):
        if language not in self.tongues:
            from faster_whisper.tokenizer import Tokenizer
            self.tongues[language] = Tokenizer(self.model.hf_tokenizer, self.model.model.is_multilingual, task="transcribe", language=language)
        return self.tongues[language]

    def hears(self, audio: np.ndarray, last: str = "", hints: str = "", english: Transcript | None = None) -> Transcript:
        """A whole line in English or Hindi; only for a model of many languages. `last`: what he spoke before; `english`: what another ear made of it in English.
        The model hears this line and not its usual 30 seconds: with the same words, and on a processor in a tenth of the time."""
        from faster_whisper.audio import pad_or_trim

        audio = audio[-28 * 16000:]
        seconds = len(audio) / 16000
        seen = self.model.encode(pad_or_trim(self.model.feature_extractor(audio)[..., :len(audio) // 160 + 1], int(100 * (seconds + 1.5))))
        scores = self.model.model.detect_language(seen)[0]
        share = shares(scores)
        other = which(share, last)
        if other != "hi":
            said = self._line(seen, other, seconds)
            if self._fits(said, share, scores, last):
                return said
        if english is None and share["hi"] <= .5:
            english = self._line(seen, "en", seconds, f"{hints} {STT_PROMPT}".strip())
            if english.avg_logprob > (SURE_ENGLISH if last in ("", "en") else SURER_ENGLISH) and kind(english.text) in ("", "en"):
                return english
        hindi = self._line(seen, "hi", seconds)
        sure = -9.0 if not hindi.text or repeats(hindi.text) or last != "hi" and invented(hindi.text) else hindi.avg_logprob
        if english is None:
            if is_hindi(share["hi"], sure - .1, sure, last):
                return hindi
            english = self._line(seen, "en", seconds)
        return hindi if is_hindi(share["hi"], english.avg_logprob, sure, last) else english

    @staticmethod
    def _fits(said: Transcript, share: dict, scores, last: str) -> bool:
        """Is it really Spanish or Hebrew? A single short word is never sure ("Espera."), so there a very clear share is enough; whoever reads it sees that it is unsure."""
        if not any(c.isalpha() for c in said.text) or repeats(said.text) or said.avg_logprob <= -9 or said.avg_logprob < -1.0 and share[said.language] < .8 and last != said.language:
            return False
        if said.language == "he":
            return bool(_HEBREW.search(said.text))
        p = {k.strip("<|>"): v for k, v in scores}
        return kind(said.text) in ("", "es") and (last == "es" or p.get("es", 0) >= sum(p.get(k, 0) for k in LATINS) or kind(said.text) == "es")

    def _line(self, seen, language: str, seconds: float, prompt: str = "") -> Transcript:
        t = self.tongue(language)
        before = [t.sot_prev, *t.encode(" " + prompt)] if prompt and seconds > STT_PROMPT_MIN_S else []
        most = 12 + int(TOKENS[language] * seconds)
        begin = [*before, *t.sot_sequence, t.no_timestamps]
        # Of max_length it uses half, and what the beginning leaves of it
        out = self.model.model.generate(seen, [begin], beam_size=STT_BEAM, max_length=max(2 * most, most + len(begin)), no_repeat_ngram_size=16 if language in ("hi", "he") else 6, return_scores=True, return_no_speech_prob=True)[0]
        tokens = [i for i in out.sequences_ids[0] if i < t.eot]
        text = once(fix_terms(t.decode(tokens).strip(" \u202b\u202c\u200f")))
        if len(tokens) >= most:  # nobody speaks so fast: it did not find the end
            return Transcript(text.rstrip("\ufffd"), -9.0, 9.0, out.no_speech_prob, language=language)
        return Transcript(text, out.scores[0], 0.0, out.no_speech_prob, language=language)

    def guess(self, audio: np.ndarray, last: str = "") -> tuple[str, list[Word]]:
        """partial() in the language, besides English, that fits best. -> ("hi", "he" or "es", the words)"""
        if len(audio) < 1600:
            return "", []
        seen = self._seen(audio)
        other = which(shares(self.model.model.detect_language(seen)[0]), last)
        return other, self._guessed(seen, other, audio)

    def _seen(self, audio: np.ndarray):
        from faster_whisper.audio import pad_or_trim
        return self.model.encode(pad_or_trim(self.model.feature_extractor(audio)[..., :len(audio) // 160 + 1], int(100 * max(GLANCE_S, len(audio) / 16000 + 1))))

    def partial(self, audio: np.ndarray, language: str = "en") -> list[Word]:
        """The words of a line that still goes on (16 kHz, up to about 10 s), each with its end and how sure the ear is of it: the rolling ear (interim.py). One look costs about as much as a
        glance. Less than GLANCE_S would be faster, but then the small ear wrote only the first two words; and after a prompt with the words before this sound it broke off.
        Without `lock`: the last hearing never waits for this one."""
        return self._guessed(self._seen(audio), language, audio) if len(audio) >= 1600 else []

    def _guessed(self, seen, language: str, audio: np.ndarray) -> list[Word]:
        t, seconds = self.tongue(language), len(audio) / 16000
        begin = list(t.sot_sequence) if self.model.model.is_multilingual else [t.sot]
        out = self.model.model.generate(seen, [[*begin, t.no_timestamps]], beam_size=1, max_length=2 * (12 + int(TOKENS[language] * seconds)), no_repeat_ngram_size=16 if language in ("hi", "he") else 4)[0]  # it uses half of max_length; a word of Hindi is three to six tokens
        tokens = [i for i in out.sequences_ids[0] if i < t.eot]
        if not tokens:
            return []
        found = self.model.model.align(seen, begin, [tokens], len(audio) // 160)[0]
        while tokens and t.decode(tokens).endswith("\ufffd"):
            tokens.pop()  # half a letter: the sound ended in it
        words, parts = t.split_to_word_tokens([*tokens, t.eot])
        after = np.cumsum([len(p) for p in parts])  # the token that begins the next word
        begins = {}
        for token, frame in found.alignments:
            begins.setdefault(token, frame / 50)
        said = []
        for i, word in enumerate(words[:-1]):
            sure = found.text_token_probs[after[i] - len(parts[i]):after[i]]
            end = min(seconds, begins.get(int(after[i]), seconds))
            if said and not any(c.isalnum() for c in word):  # a mark belongs to the word before it
                said[-1] = said[-1]._replace(text=said[-1].text + word.strip())
            elif word.strip():
                said.append(Word(word.strip(), end, round(float(np.mean(sure)), 2) if sure else 0.0))
        return said

    def _decode(self, model, audio: np.ndarray, prompt_text: str, *, greedy: bool) -> Transcript:
        prompt = prompt_text if len(audio) > STT_PROMPT_MIN_S * 16000 else None
        extra = {"temperature": 0.0} if greedy else {}
        segments, _ = model.transcribe(audio, language="en", task="transcribe", beam_size=STT_BEAM,
                                       vad_filter=False, condition_on_previous_text=False,
                                       without_timestamps=True, initial_prompt=prompt, **extra)
        segs = list(segments)
        if not segs:
            return Transcript("")
        weights = [max(1, len(s.tokens)) for s in segs]
        lp = sum(s.avg_logprob * w for s, w in zip(segs, weights)) / sum(weights)
        return Transcript(fix_terms(" ".join(s.text for s in segs).strip()), lp,
                          max(s.compression_ratio for s in segs), max(s.no_speech_prob for s in segs))

    def warm(self) -> None:
        self.transcribe(np.zeros(8000, dtype="<i2").tobytes(), 16000)
        if self.escalate is not None:
            with self.lock:
                list(self.escalate.transcribe(np.zeros(8000, dtype=np.float32), language="en", beam_size=1,
                                              without_timestamps=True)[0])


def speech_pronunciation(text: str) -> str:
    """Speech-only brand spelling; leave captions and conversation text intact."""
    text = re.sub(r"\bAccu(?=-)", "Ackew", text)  # it would say "uh-COO"
    return re.sub(r"\bUCXO\b", "you see ex oh", text, flags=re.I)


class TwoEars:
    """English, Hindi, Hebrew and Spanish (UAV_INTERACTION=languages). `quick` (base.en) hears first, as before, and a line of which it is sure is English. Every other line is also heard by `wide`, a model of
    many languages that may choose only between these four. On a card `wide` is fast enough to hear all by itself.
    One for each call (call()): it remembers what he spoke last. So it can be used wherever a WhisperSTT is."""
    takes_hints = True

    def __init__(self, quick, wide):
        self.quick, self.wide, self.spoken = quick, wide, ""
        self.lock, self.device = quick.lock, quick.device

    def call(self) -> "TwoEars":
        return TwoEars(self.quick, self.wide)

    @property
    def one_try(self) -> bool:
        return self.quick.one_try

    @one_try.setter
    def one_try(self, on: bool) -> None:
        self.quick.one_try = on

    @property
    def alone(self) -> bool:
        return self.wide.device == "cuda"

    def warm(self) -> None:
        self.quick.warm()
        self.wide.hears(np.zeros(16000, dtype=np.float32))

    def transcribe_cancelable(self, pcm16: bytes, sample_rate: int, cancel: threading.Event | None = None) -> Transcript:
        return self.transcribe(pcm16, sample_rate, cancel=cancel)

    def transcribe(self, pcm16: bytes, sample_rate: int, *, cancel: threading.Event | None = None, hints: str = "") -> Transcript:
        if self.alone and len(pcm16) >= ONE_WORD_S * 2 * sample_rate:
            return self.again(pcm16, sample_rate, None, cancel=cancel, hints=hints)
        return self.after(self.quick.transcribe(pcm16, sample_rate, cancel=cancel, hints=hints), pcm16, sample_rate, cancel=cancel, hints=hints)

    def after(self, first: Transcript, pcm16: bytes, sample_rate: int, *, cancel: threading.Event | None = None, hints: str = "") -> Transcript:
        """Is the line of an ear that knows only English a good one? Else the other ear hears it too."""
        if not first.text or cancel is not None and cancel.is_set():
            return first
        if first.avg_logprob > (SURE_ENGLISH if self.spoken in ("", "en") else SURER_ENGLISH) and kind(first.text) in ("", "en"):
            self.spoken = "en"
            return replace(first, language="en")
        return self.again(pcm16, sample_rate, first, cancel=cancel, hints=hints)

    def again(self, pcm16: bytes, sample_rate: int, first: Transcript | None, *, cancel: threading.Event | None = None, hints: str = "") -> Transcript:
        """The ear that knows both. `first`: what another one made of the line in English."""
        audio = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        if sample_rate != 16000:
            n = int(len(audio) * 16000 / sample_rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)
        with cpu_slot(self.lock, cancel) as ready:
            if not ready:
                return first or Transcript("")
            said = self.wide.hears(audio, last=self.spoken, hints=hints, english=first)
        if said.text and said.avg_logprob > -1.0 and not (len(said.text.split()) < 2 and self.spoken) and not (said is first and said.avg_logprob < ESCALATE_BELOW):
            self.spoken = said.language or "en"
        return said if first is None else replace(said, language=said.language or "en", second_pass="kept_first" if said is first else "used")

    def glance(self, audio: np.ndarray) -> tuple[str, float]:
        return self.quick.glance(audio)

    def a_line(self):
        """partial() for one line that still goes on. Once it was heard in another language than English, it stays so: a guess must not be half in one kind of letters and half in the other."""
        now = self.spoken if self.spoken != "en" else ""

        def look(audio: np.ndarray) -> list[Word]:
            if self.alone and not now and len(audio) < SOON_S * 16000:
                return self.quick.partial(audio)  # the first half second: "stop", "wait" and "no" are heard by the small ear as well, in a third of the time, and no ear knows another language in so little
            found = first_look(audio)
            if self.alone and 0 < len(found) <= 2 and len(audio) < SHORT_S * 16000 and min(w.sure for w in found) < LEAST_SURE + .1 and not _DEVANAGARI.search(found[0].text):
                heard = [w.text for w in self.quick.partial(audio)]  # a fiftieth of a second at the GPU
                if not alike([w.text for w in found], heard):
                    return [w._replace(sure=min(w.sure, UNLIKE)) for w in found]
            return found

        def first_look(audio: np.ndarray) -> list[Word]:
            nonlocal now
            if now:
                found = self.wide.partial(audio, now)
                if len(found) < 3 or _sure(found) >= LEAST_SURE - .1:
                    return found
                now = ""  # he is back to English, or it is the third language
            first = self.wide.partial(audio) if self.alone else self.quick.partial(audio)
            if not first or _sure(first) >= LEAST_SURE and kind(" ".join(w.text for w in first)) in ("", "en"):
                return first
            other, found = self.wide.guess(audio, self.spoken)
            if not found or other == "hi" and (_sure(found) <= _sure(first) + .05 or invented(" ".join(w.text for w in found))):
                return first
            now = other if len(found) > 1 else ""
            return found
        return look


def alike(a: list[str], b: list[str]) -> bool:
    """Two ears heard the same: one word of both, or the same beginning of the first."""
    a, b = ([re.sub(r"\W", "", w.lower()) for w in x] for x in (a, b))
    return bool({*a} & {*b} - {""}) or bool(a and b and len(a[0]) > 3 and a[0][:4] == b[0][:4])


SHORT_S, UNLIKE = 1.3, 0.39  # of one or two unsure words in so short a sound both ears must hear the same, else they count less: "uh-huh" was "like her" for one and "uh huh" for the other
SOON_S = 0.85  # with the 0.3 s before the sound
ONE_WORD_S = 2.0  # with the silence around it: of a word or two the ear of four languages often makes Hindi that is none, so the English ear hears it first, also at the card (0.05 s)
LEAST_SURE = 0.6  # of the words of a guess, on average. Made-up voices: Hindi through base.en 0.17 to 0.57, through the other ear 0.48 to 0.85; English 0.76 to 0.97 and 0.31 to 0.43


def _sure(words: list[Word]) -> float:
    return sum(w.sure for w in words) / len(words)


def both_languages(quick, folder: str, log=print):
    """`quick` with the model of many languages beside it. Without that model: `quick` alone, and it is said."""
    if not os.path.isfile(os.path.join(folder, "model.bin")):
        log("languages: the ear knows only English, because WHISPER_LANGUAGES_DIR has no model")
        return quick
    wide = WhisperSTT(folder, quick.device, "float16" if quick.device == "cuda" else "int8", escalate_dir="")
    if not wide.model.model.is_multilingual:
        log("languages: the ear knows only English, because the model in WHISPER_LANGUAGES_DIR does so too")
        return quick
    log(f"languages: the ear knows English, Hindi, Hebrew and Spanish ({os.path.basename(os.path.normpath(folder))} on {wide.device})")
    return TwoEars(quick, wide)


class KokoroTTS:
    sample_rate = 24000

    def __init__(self, model_path: str, voices_path: str, voice: str = "af_heart", speed: float = 1.0):
        from kokoro_onnx import Kokoro

        threads = int(os.environ.get("KOKORO_CPU_THREADS", "0"))  # 0 = onnxruntime default (all cores)
        want_cuda = os.environ.get("KOKORO_DEVICE", "cpu").strip().lower() == "cuda"
        self.device = "cpu"
        if threads > 0 or want_cuda:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            if threads > 0:
                opts.intra_op_num_threads = threads
                opts.inter_op_num_threads = 1
            providers: list = ["CPUExecutionProvider"]
            if want_cuda:
                use_cuda_libs()
                # heuristic cuDNN choice and no arena over-growth: no first-call search spikes, small VRAM share
                providers.insert(0, ("CUDAExecutionProvider", {"cudnn_conv_algo_search": "HEURISTIC",
                                                               "arena_extend_strategy": "kSameAsRequested"}))
            sess = ort.InferenceSession(model_path, sess_options=opts, providers=providers)
            if sess.get_providers()[0] == "CUDAExecutionProvider":
                self.device = "cuda"
            elif want_cuda:
                print("[speech] Kokoro on CUDA unavailable (needs onnxruntime-gpu for CUDA 12); using CPU", flush=True)
            self.k = Kokoro.from_session(sess, voices_path)
        else:
            self.k = Kokoro(model_path, voices_path)
        self.voice = voice
        self.speed = speed
        self.lock = threading.Lock()

    def synthesize(self, text: str) -> np.ndarray:
        audio, _ = self.synthesize_timed(text)
        return audio

    def synthesize_timed(self, text: str) -> tuple[np.ndarray, float]:
        return self.synthesize_cancelable(text)

    def synthesize_cancelable(self, text: str,
                              cancel: threading.Event | None = None) -> tuple[np.ndarray, float]:
        return self.synthesize_styled(text, cancel, rate_scale=1.0)

    def synthesize_styled(self, text: str, cancel=None, *, rate_scale: float = 1.0, voice: str = "") -> tuple[np.ndarray, float]:
        if not Style.PACE[0] <= rate_scale <= Style.PACE[1]:
            raise ValueError("Unsupported speaking-rate preset")
        requested = time.perf_counter()
        with cpu_slot(self.lock, cancel) as ready:
            wait_ms = (time.perf_counter() - requested) * 1000
            if not ready:
                return np.empty(0, dtype=np.float32), wait_ms
            said, sounds, spanish = speech_pronunciation(text), {}, (voice or self.voice)[:3] in ("ef_", "em_")
            if spanish:
                said = text
            elif not text.isascii():  # Hindi letters come only with the part `languages`
                from .speakable import for_kokoro
                said, sounds = for_kokoro(said, self.k)
            audio, sr = self.k.create(said, voice=voice or self.voice, speed=self.speed * rate_scale, lang="es" if spanish else "en-us", **sounds)
        self.sample_rate = sr
        return np.asarray(audio, dtype=np.float32), wait_ms

    def warm(self) -> None:
        self.synthesize("Hello.")


_SENTENCE_END = re.compile(r"([.!?]+[\"')\]]*)(\s+|$)")
_CLAUSE_BREAK = re.compile(r"([,;:]|\s[-\u2013\u2014])\s")
FIRST_CLAUSE_MIN = 16   # chars before the first clause break may end the first chunk
FIRST_SOFT_MAX = 48     # no break yet: cut at a word boundary beyond this
FIRST_CHUNK_MODE = os.environ.get("UAV_FIRST_CHUNK", "clause")  # "legacy" = pre-2026-12-12 behaviour (A/B only)
_SPEAKABLE = re.compile(r"[*_`#>|~]|\[(.*?)\]\(.*?\)")


def clean_for_speech(text: str) -> str:
    text = _SPEAKABLE.sub(lambda m: m.group(1) or "", text)
    return re.sub(r"\s+", " ", text).strip()


class SentenceChunker:
    """Cuts a token stream into speakable chunks.

    The first chunk may be cut early (at a comma once it is long enough) so the first
    audio starts sooner; later chunks wait for a sentence end, or a comma in long text.
    """

    def __init__(self, first_min_chars: int = 10, min_chars: int = 40, max_chars: int = 220,
                 *, sentence_first: bool = False):
        self.buf = ""
        self.sentence_first = sentence_first
        self.emitted = 0
        self.first_min_chars = first_min_chars
        self.min_chars = min_chars
        self.max_chars = max_chars

    def feed(self, delta: str) -> list[str]:
        self.buf += delta
        out: list[str] = []
        while True:
            chunk = self._cut()
            if chunk is None:
                break
            out.append(chunk)
        return out

    def _cut(self) -> str | None:
        min_len = self.first_min_chars if self.emitted == 0 else self.min_chars
        if self.sentence_first:
            # Local voice: don't split a short answer in the middle of a sentence.
            # A complete opening sentence lets the next synthesis overlap playback.
            for m in _SENTENCE_END.finditer(self.buf):
                end = m.end(1)
                if min_len <= end <= self.max_chars and m.group(2):
                    before = self.buf[:end]
                    if re.search(r"\b(?:[A-Za-z]|Mr|Mrs|Ms|Dr|vs|etc)\.$", before, re.I):
                        continue
                    return self._take(end)
            if self.emitted == 0 and len(self.buf) > 72:
                # For a longer opening, prefer a substantial clause, never a tiny lead-in.
                for m in _CLAUSE_BREAK.finditer(self.buf, 34, 80):
                    if m.end(1) <= 78:
                        return self._take(m.end(1))
            if len(self.buf) > self.max_chars:
                safe = max(self.buf.rfind(", ", 0, self.max_chars), self.buf.rfind("; ", 0, self.max_chars))
                if safe >= self.max_chars // 2:
                    return self._take(safe + 1)
                space = self.buf.rfind(" ", 0, self.max_chars)
                return self._take(space if space > 0 else self.max_chars)
            return None
        if self.emitted == 0 and FIRST_CHUNK_MODE == "clause":  # first chunk: first natural break
            ends = [m.end(1) for m in _SENTENCE_END.finditer(self.buf) if m.end(1) >= min_len and m.group(2)]
            ends += [m.end(1) for m in _CLAUSE_BREAK.finditer(self.buf, FIRST_CLAUSE_MIN)]
            if ends:
                return self._take(min(ends))
            if len(self.buf) > FIRST_SOFT_MAX:
                sp = self.buf.rfind(" ", FIRST_CLAUSE_MIN, FIRST_SOFT_MAX)
                if sp > 0:
                    return self._take(sp)
            return None
        for m in _SENTENCE_END.finditer(self.buf):
            end = m.end(1)
            if end >= min_len:
                if m.group(2) == "":  # sentence end at buffer end: wait for the next token
                    return None
                return self._take(end)
        # Early chunks are kept short so synthesis of the next chunk finishes before playback runs dry.
        soft_max = (60, 50, 120)[min(self.emitted, 2)]
        if len(self.buf) > soft_max:
            idx = max(self.buf.rfind(", ", 0, self.max_chars), self.buf.rfind("; ", 0, self.max_chars))
            if idx >= min_len:
                return self._take(idx + 1)
            if len(self.buf) > self.max_chars:
                sp = self.buf.rfind(" ", 0, self.max_chars)
                return self._take(sp if sp > 0 else self.max_chars)
        return None

    def _take(self, end: int) -> str | None:
        chunk, self.buf = self.buf[:end], self.buf[end:].lstrip()
        chunk = clean_for_speech(chunk)
        if not chunk:
            return None
        self.emitted += 1
        return chunk

    def flush(self) -> list[str]:
        rest = clean_for_speech(self.buf)
        self.buf = ""
        if rest:
            self.emitted += 1
            return [rest]
        return []
