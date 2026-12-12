"""Avatar renderer interface, behind which any avatar model sits.

The voice conversation feeds each turn's TTS audio here with presentation timestamps, and cancels
the turn on barge-in. Renderers deliver frames through ``on_frame``; a ``FrameGate`` drops every
frame of a turn that is no longer current, so late frames from a cancelled turn (from any GPU rank)
never reach the client.

Implementations:
- ``NullRenderer``: voice only (the default; the call behaves exactly as before).
- ``InfiniteTalkFeeder``: cuts a turn's audio into the clip windows the pinned InfiniteTalk code
  uses and hands each window to a ``ClipWorker`` as soon as enough audio exists. The GPU worker
  itself is not part of this repo yet; see benchmark/infinitetalk/README.md.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np

from . import infinitetalk_plan as itp

TTS_RATE = 24000
MODEL_AUDIO_RATE = 16000  # wav2vec2 input rate in the pinned code


@dataclass
class Frame:
    turn_id: int
    index: int            # frame number within the turn
    pts_s: float          # presentation time relative to the turn's first audio sample
    payload: bytes = b""  # encoded image (renderer-specific)


FrameSink = Callable[[Frame], None]


class AvatarRenderer(Protocol):
    name: str
    live: bool  # True only when frames are generated in step with the call

    def begin_turn(self, turn_id: int, emotion: str) -> None: ...
    def push_audio(self, turn_id: int, seq: int, audio_24k: np.ndarray, pts_s: float) -> None: ...
    def end_turn(self, turn_id: int) -> None: ...
    def cancel(self, turn_id: int) -> None: ...


class NullRenderer:
    name = "none"
    live = False

    def begin_turn(self, turn_id: int, emotion: str) -> None:
        pass

    def push_audio(self, turn_id: int, seq: int, audio_24k: np.ndarray, pts_s: float) -> None:
        pass

    def end_turn(self, turn_id: int) -> None:
        pass

    def cancel(self, turn_id: int) -> None:
        pass


class FrameGate:
    """Passes frames only for the current, uncancelled turn; counts what it drops."""

    def __init__(self, sink: FrameSink) -> None:
        self.sink = sink
        self.lock = threading.Lock()
        self.current: int | None = None
        self.cancelled: set[int] = set()
        self.dropped: dict[int, int] = {}

    def open(self, turn_id: int) -> None:
        with self.lock:
            self.current = turn_id

    def close(self, turn_id: int) -> None:
        with self.lock:
            self.cancelled.add(turn_id)
            if self.current == turn_id:
                self.current = None

    def __call__(self, frame: Frame) -> bool:
        with self.lock:
            ok = frame.turn_id == self.current and frame.turn_id not in self.cancelled
            if not ok:
                self.dropped[frame.turn_id] = self.dropped.get(frame.turn_id, 0) + 1
        if ok:
            self.sink(frame)
        return ok


# Facial-expression wording appended to the identity prompt per emotion. Whether the pinned
# model renders these visibly is unverified; the GPU experiment checks it.
EMOTION_PROMPTS = {
    "neutral": "calm, attentive expression",
    "happy": "warm, friendly smile",
    "sad": "gentle, sympathetic expression with softened eyes",
    "surprised": "raised eyebrows and slightly widened eyes, pleasantly surprised",
    "excited": "bright, enthusiastic smile with lively eyes",
    "angry": "slightly furrowed brow, serious and firm expression",
}


def emotion_prompt(base: str, emotion: str) -> str:
    return f"{base.rstrip('. ')}, {EMOTION_PROMPTS.get(emotion, EMOTION_PROMPTS['neutral'])}."


@dataclass
class ClipJob:
    turn_id: int
    clip: itp.Clip
    audio_16k: np.ndarray  # whole turn audio so far, up to clip.audio_needed_until_s
    prompt: str
    final: bool            # last clip of the turn (the worker pads the tail like upstream)


class ClipWorker(Protocol):
    def submit(self, job: ClipJob) -> None: ...
    def cancel(self, turn_id: int) -> None: ...


def resample_24k_to_16k(x: np.ndarray) -> np.ndarray:
    """Linear-phase-free 3:2 decimation via linear interpolation (good enough for scheduling;
    the worker re-reads the turn audio at full quality)."""
    n = int(len(x) * MODEL_AUDIO_RATE / TTS_RATE)
    if n == 0:
        return np.zeros(0, np.float32)
    t = np.arange(n) * (TTS_RATE / MODEL_AUDIO_RATE)
    return np.interp(t, np.arange(len(x)), x).astype(np.float32)


@dataclass
class _TurnState:
    emotion: str
    prompt: str
    audio: list[np.ndarray] = field(default_factory=list)
    samples: int = 0
    next_clip: int = 0
    ended: bool = False


class InfiniteTalkFeeder:
    """Submits each clip window as soon as the audio it needs exists.

    Clip k needs audio up to frame (start_k + 81 + 2). The final clip is sent when the turn's
    audio ends (the worker mirrors the tail, as the pinned code does).
    """

    name = "infinitetalk"
    live = False  # becomes True only after a measured run sustains real time

    def __init__(self, worker: ClipWorker, base_prompt: str) -> None:
        self.worker = worker
        self.base_prompt = base_prompt
        self.turns: dict[int, _TurnState] = {}
        self.lock = threading.Lock()
        self.submitted: list[tuple[int, int, float]] = []  # (turn_id, clip index, audio seconds at submit)

    def begin_turn(self, turn_id: int, emotion: str) -> None:
        with self.lock:
            self.turns[turn_id] = _TurnState(emotion, emotion_prompt(self.base_prompt, emotion))

    def push_audio(self, turn_id: int, seq: int, audio_24k: np.ndarray, pts_s: float) -> None:
        with self.lock:
            st = self.turns.get(turn_id)
            if st is None or st.ended:
                return
            a = resample_24k_to_16k(np.asarray(audio_24k, np.float32))
            st.audio.append(a)
            st.samples += len(a)
            self._submit_ready(turn_id, st)

    def end_turn(self, turn_id: int) -> None:
        with self.lock:
            st = self.turns.get(turn_id)
            if st is None or st.ended:
                return
            st.ended = True
            self._submit_ready(turn_id, st)

    def cancel(self, turn_id: int) -> None:
        with self.lock:
            self.turns.pop(turn_id, None)
        self.worker.cancel(turn_id)

    def _submit_ready(self, turn_id: int, st: _TurnState) -> None:
        have_s = st.samples / MODEL_AUDIO_RATE
        if not st.ended:
            # Only clips whose windows are fully covered by audio that already exists.
            plan = itp.clip_schedule(max(have_s, itp.FRAME_NUM / itp.FPS))
            ready = [c for c in plan if c.audio_needed_until_s <= have_s
                     and c.window_end + itp.AUDIO_CONTEXT_FRAMES <= int(have_s * itp.FPS)]
        else:
            ready = itp.clip_schedule(max(have_s, itp.FRAME_NUM / itp.FPS))
        audio = np.concatenate(st.audio) if st.audio else np.zeros(0, np.float32)
        for c in ready:
            if c.index < st.next_clip:
                continue
            final = st.ended and c.index == ready[-1].index
            self.worker.submit(ClipJob(turn_id, c, audio, st.prompt, final))
            self.submitted.append((turn_id, c.index, have_s))
            st.next_clip = c.index + 1
