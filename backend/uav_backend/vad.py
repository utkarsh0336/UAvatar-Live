"""Streaming voice-activity detection with the Silero VAD v6 model bundled in faster-whisper.

Feed 16 kHz float32 audio in any block size; get speech start/end events back.
"""
from __future__ import annotations

import os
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



class StreamingVAD:
    def __init__(self, threshold: float = 0.5, neg_threshold: float = 0.35,
                 min_speech_ms: int = 96, min_silence_ms: int = 600, model_path: str | None = None,
                 pause_ms: int = 0):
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

    def set_min_speech_ms(self, ms: int) -> None:
        self.min_speech_windows = max(1, round(ms / 32))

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
            if not self.in_speech:
                if prob >= self.threshold:
                    if self.voiced_run == 0:
                        self.run_start = start
                    self.voiced_run += 1
                    if self.voiced_run >= self.min_speech_windows:
                        self.in_speech = True
                        self.utt_voiced = self.voiced_run
                        self.silent_run = 0
                        self.last_voiced_end = self.samples_seen
                        events.append(VadEvent("speech_start", self.run_start))
                else:
                    self.voiced_run = 0
            else:
                if prob >= self.threshold:
                    self.utt_voiced += 1
                if prob >= self.neg_threshold:
                    if self.pause_windows and self.silent_run >= self.pause_windows:
                        events.append(VadEvent("speech_resume", self.samples_seen - WINDOW))
                    self.silent_run = 0
                    self.last_voiced_end = self.samples_seen
                else:
                    self.silent_run += 1
                    if self.pause_windows and self.silent_run == self.pause_windows:
                        events.append(VadEvent("speech_pause", self.last_voiced_end, self.utt_voiced * 32))
                    if self.silent_run >= self.min_silence_windows:
                        self.in_speech = False
                        self.voiced_run = 0
                        events.append(VadEvent("speech_end", self.last_voiced_end, self.utt_voiced * 32))
        return events
