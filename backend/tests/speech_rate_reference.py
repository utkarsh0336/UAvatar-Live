"""Speaking-rate reference: the dataset's sales-call recordings vs Nancy's own TTS track, measured the same way.

Method: local faster-whisper (small.en, CPU) with word timestamps. Words are grouped into speech runs (a gap over
0.5 s ends a run); the rate of a run is words / (last word end - first word start), for runs of 5+ words.
Pauses between runs never count, so a sparse track (Nancy's replies with silence between turns) is comparable
to a dense call. The calls mix rep and buyer, so their figure is a two-person conversational pace, not one
rep's rate. Local only; writes a private JSON.

    python -m tests.speech_rate_reference <dataset.zip> <nancy_track_16k.wav> <out.json>
"""
from __future__ import annotations

import json
import statistics
import subprocess
import sys
import wave
import zipfile
from pathlib import Path

import numpy as np

CALLS = ("03_Audio/DS03_Liva/", "03_Audio/Purchased/")


def runs(words, gap: float = 0.5, min_words: int = 5) -> list[float]:
    out, cur = [], []
    for w in list(words) + [None]:
        if w is None or (cur and w.start - cur[-1].end > gap):
            if len(cur) >= min_words and cur[-1].end > cur[0].start:
                out.append(len(cur) / (cur[-1].end - cur[0].start))
            cur = []
        if w is not None:
            cur.append(w)
    return out


def word_runs(model, audio: np.ndarray) -> list[float]:
    segs, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=True, word_timestamps=True,
                               condition_on_previous_text=False)
    return runs(w for s in segs for w in (s.words or []))


def decode(data: bytes) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le",
                        "pipe:1"], input=data, capture_output=True, timeout=600)
    if r.returncode or not r.stdout:
        raise ValueError("no decodable audio")
    return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768.0


def summary(rates: list[float]) -> dict:
    if not rates:
        return {"runs": 0}
    q = statistics.quantiles(rates, n=4) if len(rates) > 1 else [rates[0]] * 3
    return {"runs": len(rates), "median_wps": round(statistics.median(rates), 2),
            "p25_wps": round(q[0], 2), "p75_wps": round(q[2], 2), "median_wpm": round(60 * statistics.median(rates))}


def main() -> int:
    archive, nancy_wav, out = map(Path, sys.argv[1:4])
    from faster_whisper import WhisperModel
    model = WhisperModel(str(Path.home() / ".cache" / "uavatar-live" / "models" / "whisper" / "small.en"),
                         device="cpu", compute_type="int8")
    per_call, pooled = {}, []
    with zipfile.ZipFile(archive) as z:
        for name in sorted(n for n in z.namelist() if n.startswith(CALLS) and n.lower().endswith((".wav", ".flac"))):
            r = word_runs(model, decode(z.read(name)))
            per_call[name] = summary(r)
            pooled += r
            print(name, per_call[name], flush=True)
    with wave.open(str(nancy_wav)) as w:  # the installed PyAV rejects faster-whisper's own decoder call
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2
        audio = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0
    result = {"method": __doc__.split("\n\n")[1].replace("\n", " "), "calls": summary(pooled),
              "nancy": summary(word_runs(model, audio)), "per_call": per_call}
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("calls", "nancy")}, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
