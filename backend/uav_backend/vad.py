"""Streaming voice-activity detection with the Silero VAD v6 model bundled in faster-whisper.

Feed 16 kHz float32 audio in any block size; get speech start/end events back.
"""
from __future__ import annotations

import math
import os
from collections import deque
from dataclasses import dataclass

import numpy as np

WINDOW = 512  # 32 ms at 16 kHz
CONTEXT = 64


def bundled_model_path() -> str:
    import faster_whisper

    return os.path.join(os.path.dirname(faster_whisper.__file__), "assets", "silero_vad_v6.onnx")


@dataclass
class VadEvent:
    kind: str  # "speech_start" | "speech_pause" | "speech_resume" | "speech_end"
    # Index (in 16 kHz samples since stream start) where speech began / last voiced window ended.
    sample: int
    voiced_ms: int = 0  # speech_pause / speech_end: voiced (prob >= threshold) time inside the utterance
    level_db: float | None = None  # speech_pause / speech_end: typical level (dBFS) of its voiced windows



# Level gate (noise, other voices, echo). Silero hears any voice, near or far. The caller sits at the mic;
# room noise, a TV, other people and leftover echo of Nancy arrive quieter. VAD_LEVEL_GATE=0 turns it off.
ONSET_SNR_DB = 10.0  # speech starts only this far above the room's noise floor...
STRICT_ONSET_SNR_DB = 14.0  # ...more while Nancy thinks or talks (a false barge-in cuts her off)
HOLD_SNR_DB = 4.0  # inside speech, a window this close to the floor counts as silence: the endpoint still comes
SPEAKER_DROP_DB = 15.0  # once the caller's own level is known, speech must start within this of it
STRICT_SPEAKER_DROP_DB = 10.0
SPEAKER_HOLD_DB = 12.0  # inside speech, a window this far below the caller counts as silence (a quieter voice)
ONSET_LOUD_WINDOWS = 3  # that many windows of the voiced run must reach the onset level (one loud blip is not enough)
HANG_WINDOWS = 8  # a quiet window still counts as speech this soon (256 ms) after the caller's voice, as
# Silero's own tail does; after that, quieter sound the model still calls speech is a background voice
NOISE_WINDOWS = 94  # ~3 s of windows the model calls non-speech
NOISE_MIN_WINDOWS = 16  # 0.5 s before the floor is trusted


def level_db(win: np.ndarray) -> float:
    return 10.0 * math.log10(float(np.mean(win * win)) + 1e-12)


class StreamingVAD:
    def __init__(self, threshold: float = 0.5, neg_threshold: float = 0.35,
                 min_speech_ms: int = 96, min_silence_ms: int = 600, model_path: str | None = None,
                 pause_ms: int = 0, level_gate: bool | None = None):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.log_severity_level = 4
        self.session = ort.InferenceSession(model_path or bundled_model_path(),
                                            providers=["CPUExecutionProvider"], sess_options=opts)
        self.threshold = threshold
        self.neg_threshold = neg_threshold
        self.min_speech_windows = max(1, round(min_speech_ms / 32))
        self.min_silence_windows = max(1, round(min_silence_ms / 32))
        # speech_pause after this much silence inside speech (0: off): lets the caller start work speculatively
        # before the endpoint; speech_resume if the caller speaks again before speech_end.
        self.pause_windows = round(pause_ms / 32) if 0 < pause_ms < min_silence_ms else 0
        # Level-gate state survives reset(): same caller, same room.
        self.level_gate = os.environ.get("VAD_LEVEL_GATE", "1") != "0" if level_gate is None else level_gate
        self.noise: deque[float] = deque(maxlen=NOISE_WINDOWS)
        self.speaker_db: float | None = None  # the caller's own speech level, learned from clean lines
        self.strict = False  # Nancy is thinking or talking
        self.reset()

    def reset(self) -> None:
        self.h = np.zeros((1, 1, 128), dtype=np.float32)
        self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.context = np.zeros(CONTEXT, dtype=np.float32)
        self.pending = np.zeros(0, dtype=np.float32)
        self.samples_seen = 0
        self.in_speech = False
        self.voiced_run = 0
        self.silent_run = 0
        self.run_start = 0
        self.last_voiced_end = 0
        self.last_prob = 0.0
        self.utt_voiced = 0  # windows with prob >= threshold in the current utterance
        self.run: deque[tuple[int, float]] = deque(maxlen=16)  # (start sample, dBFS) of the voiced run
        self.utt_levels: list[float] = []  # dBFS of the voiced windows in the current utterance
        self.since_loud = 0  # windows since the last one that passed the level gate

    def set_min_speech_ms(self, ms: int) -> None:
        self.min_speech_windows = max(1, round(ms / 32))

    def set_strict(self, strict: bool) -> None:
        self.strict = strict

    def learn_speaker(self, level: float | None) -> None:
        """The caller's own level, from a line that transcribed cleanly. Leans to the louder (nearer) voice."""
        if level is None or not -70.0 < level < 0.0:
            return
        if self.speaker_db is None:
            self.speaker_db = level
        else:
            w = 0.5 if level > self.speaker_db else 0.2
            self.speaker_db += w * (level - self.speaker_db)

    def utt_level(self) -> float | None:
        return round(float(np.percentile(self.utt_levels, 75)), 1) if self.utt_levels else None

    def gates(self) -> tuple[float, float]:
        """(hold, onset) in dBFS. A window quieter than `hold` is silence whatever the model says; speech
        starts only when the loudest window of the voiced run reaches `onset`."""
        if not self.level_gate:
            return -math.inf, -math.inf
        hold = onset = -math.inf
        if len(self.noise) >= NOISE_MIN_WINDOWS:
            floor = float(np.median(self.noise))
            hold = floor + HOLD_SNR_DB
            onset = floor + (STRICT_ONSET_SNR_DB if self.strict else ONSET_SNR_DB)
        ref = self.speaker_db
        if self.in_speech and len(self.utt_levels) >= 8:  # this utterance's own level (first line of a call)
            cur = float(np.percentile(self.utt_levels, 75))
            ref = cur if ref is None else max(ref, cur)
        if ref is not None:
            hold = max(hold, ref - SPEAKER_HOLD_DB)
        if self.speaker_db is not None:
            onset = max(onset, self.speaker_db - (STRICT_SPEAKER_DROP_DB if self.strict else SPEAKER_DROP_DB))
        return hold, onset

    def feed(self, audio: np.ndarray) -> list[VadEvent]:
        events: list[VadEvent] = []
        self.pending = np.concatenate([self.pending, audio.astype(np.float32, copy=False)])
        while len(self.pending) >= WINDOW:
            win, self.pending = self.pending[:WINDOW], self.pending[WINDOW:]
            x = np.concatenate([self.context, win])[None, :]
            out, self.h, self.c = self.session.run(None, {"input": x, "h": self.h, "c": self.c})
            self.context = win[-CONTEXT:].copy()
            prob = float(np.asarray(out).reshape(-1)[0])
            self.last_prob = prob
            start = self.samples_seen
            self.samples_seen += WINDOW
            db = level_db(win)
            if prob < self.neg_threshold:
                self.noise.append(db)
            hold, onset = self.gates()
            loud = db >= hold
            if not self.in_speech:
                if prob >= self.threshold and loud:
                    self.voiced_run += 1
                    self.run.append((start, db))
                    if (self.voiced_run >= self.min_speech_windows and sum(d >= onset for _, d in self.run)
                            >= min(ONSET_LOUD_WINDOWS, self.min_speech_windows)):
                        self.in_speech = True
                        self.run_start = self.run[0][0]
                        self.utt_voiced = len(self.run)
                        self.utt_levels = [d for _, d in self.run]
                        self.since_loud = 0
                        self.silent_run = 0
                        self.last_voiced_end = self.samples_seen
                        events.append(VadEvent("speech_start", self.run_start))
                else:
                    self.voiced_run = 0
                    self.run.clear()
            else:
                if prob >= self.threshold and loud:
                    self.utt_voiced += 1
                    self.utt_levels.append(db)
                self.since_loud = 0 if (prob >= self.neg_threshold and loud) else self.since_loud + 1
                if prob >= self.neg_threshold and self.since_loud <= HANG_WINDOWS:
                    if self.pause_windows and self.silent_run >= self.pause_windows:
                        events.append(VadEvent("speech_resume", self.samples_seen - WINDOW))
                    self.silent_run = 0
                    self.last_voiced_end = self.samples_seen
                else:
                    self.silent_run += 1
                    if self.pause_windows and self.silent_run == self.pause_windows:
                        events.append(VadEvent("speech_pause", self.last_voiced_end, self.utt_voiced * 32,
                                               self.utt_level()))
                    if self.silent_run >= self.min_silence_windows:
                        self.in_speech = False
                        self.voiced_run = 0
                        self.run.clear()
                        events.append(VadEvent("speech_end", self.last_voiced_end, self.utt_voiced * 32,
                                               self.utt_level()))
        return events
