"""Transcribe every audio/video member of the Sales dataset ZIP locally (faster-whisper, CPU) into a private index.

Owner decision 2026-12-22: all dataset sources may be ingested. Under the handoff rule, raw call audio and
transcripts never leave this machine: no hosted API, no Git, no public link. Output goes to the private
folder only:
  <out>/media_transcripts.jsonl   one row per segment (member, start_s, end_s, text)
  <out>/media_transcripts.sqlite  FTS5 index (same schema as index_sales_archive.py; kinds below)

    python -m tests.transcribe_sales_media "<dataset.zip>" "<private out dir>" [--model small.en]
"""
from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
import time
import zipfile
from contextlib import closing
from pathlib import Path

AUDIO = (".wav", ".flac", ".mp3", ".m4a")
VIDEO = (".mp4", ".webm", ".mov")


def kind_for(name: str) -> str:
    low = name.lower()
    if "/purchased/" in low:
        return "purchased_call_transcript"
    if "ds03_liva" in low:
        return "roleplay_call_transcript"
    if low.endswith(VIDEO):
        return "video_audio_transcript"
    return "dataset_audio_transcript"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("archive", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--model", default="small.en")
    args = ap.parse_args()
    import subprocess
    import numpy as np
    from faster_whisper import WhisperModel

    def decode_audio(data: bytes) -> "np.ndarray":  # ffmpeg pipe; the installed PyAV rejects faster-whisper's open() call
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "pipe:1"],
                           input=data, capture_output=True, timeout=600)
        if r.returncode or not r.stdout:
            raise ValueError("no decodable audio")
        return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768.0

    model_dir = Path.home() / ".cache" / "uavatar-live" / "models" / "whisper" / args.model
    model = WhisperModel(str(model_dir), device="cpu", compute_type="int8")
    args.out.mkdir(parents=True, exist_ok=True)
    db_path = args.out / "media_transcripts.sqlite"
    db_path.unlink(missing_ok=True)
    stats = {"members": 0, "transcribed": 0, "no_audio": [], "errors": [], "audio_s": 0.0, "segments": 0}
    t0 = time.time()
    with zipfile.ZipFile(args.archive) as z, closing(sqlite3.connect(db_path)) as db, \
            open(args.out / "media_transcripts.jsonl", "w", encoding="utf-8") as jl:
        db.execute("create virtual table docs using fts5(member UNINDEXED, location UNINDEXED, kind UNINDEXED, "
                   "text, tokenize='unicode61')")
        members = sorted(m.filename for m in z.infolist() if m.filename.lower().endswith(AUDIO + VIDEO))
        stats["members"] = len(members)
        for i, name in enumerate(members, 1):
            try:
                audio = decode_audio(z.read(name))
            except Exception as e:  # no audio stream, unsupported codec
                stats["no_audio"].append({"member": name, "reason": type(e).__name__})
                continue
            if len(audio) < 16000 * 0.5:
                stats["no_audio"].append({"member": name, "reason": "under 0.5 s"})
                continue
            try:
                segs, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=True,
                                           condition_on_previous_text=False)
                kind, n = kind_for(name), 0
                for s in segs:
                    text = s.text.strip()
                    if not text:
                        continue
                    jl.write(json.dumps({"member": name, "kind": kind, "start_s": round(s.start, 2),
                                         "end_s": round(s.end, 2), "text": text}, ensure_ascii=False) + "\n")
                    db.execute("insert into docs values (?,?,?,?)", (name, f"{s.start:.1f}", kind, text))
                    n += 1
                stats["segments"] += n
                stats["transcribed"] += 1
                stats["audio_s"] += len(audio) / 16000
            except Exception as e:
                stats["errors"].append({"member": name, "reason": type(e).__name__})
            if i % 10 == 0 or i == len(members):
                db.commit()
                print(json.dumps({"done": i, "of": len(members), "audio_min": round(stats["audio_s"] / 60, 1),
                                  "elapsed_min": round((time.time() - t0) / 60, 1)}), flush=True)
        db.commit()
    stats["elapsed_min"] = round((time.time() - t0) / 60, 1)
    (args.out / "media_transcripts.stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in stats.items()}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
