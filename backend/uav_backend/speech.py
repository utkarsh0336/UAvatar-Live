"""Local speech adapters: STT (faster-whisper) and TTS (Kokoro ONNX), plus text chunking."""
from __future__ import annotations

import os
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Protocol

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


@dataclass
class Transcript:
    text: str
    avg_logprob: float = 0.0
    compression_ratio: float = 0.0
    no_speech_prob: float = 0.0
    second_pass: str = ""  # "" | "used" | "kept_first": the larger model was asked

    def unsure(self) -> bool:
        return (self.avg_logprob < ESCALATE_BELOW or self.compression_ratio > 2.4
                or bool(_NON_LATIN.search(self.text)))

    def unusable_reason(self) -> str | None:
        """Local English gate. Deliberately loose so accented English passes; the LLM catches the rest."""
        if not any(ch.isalnum() for ch in self.text):
            return "empty"
        if _NON_LATIN.search(self.text):
            return "non_latin_script"
        if self.avg_logprob < -1.0:  # Whisper's own low-confidence threshold
            return "low_confidence"
        if self.compression_ratio > 2.4:  # repetitive hallucination
            return "repetitive"
        if self.no_speech_prob > 0.6 and self.avg_logprob < -0.7:
            return "no_speech"
        return None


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
            audio, sr = self.k.create(speech_pronunciation(text), voice=voice or self.voice, speed=self.speed * rate_scale, lang="en-us")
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
