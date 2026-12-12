"""Shared helpers for CPU-only tests.

Everything produced here is a SYNTHETIC TEST FIXTURE: hand-written timestamps
and silent WAV files. None of it is benchmark data, a generated voice, or part
of the benchmark corpus.
"""

import copy
import json
import sys
import wave
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH_DIR))

from uavbench.events import make_event  # noqa: E402

EXAMPLE_CONFIG = BENCH_DIR / "config.example.json"
CORPUS = BENCH_DIR / "corpus.json"


def load_example_config() -> dict:
    return json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))


def complete_config(tmp: Path) -> dict:
    """A fully filled SYNTHETIC config whose input files exist in tmp."""
    cfg = copy.deepcopy(load_example_config())
    (tmp / "asset_manifest.json").write_text("{}", encoding="utf-8")
    (tmp / "audio_manifest.json").write_text("{}", encoding="utf-8")
    cfg["run_id"] = "synthetic-test-run"
    cfg["authorization"].update(paid_execution_authorized=True, authorized_by="test-fixture",
                                authorized_at_utc="2026-01-01T00:00:00Z",
                                authorization_reference="synthetic-fixture-not-real")
    cfg["budget"].update(max_worker_runtime_hours=1.0, max_cost_usd=5.0, complete_worker_hourly_rate_usd=2.0)
    cfg["model"].update(candidate="fixture-model", variant="none", repository_url="https://example.invalid/repo",
                        repository_commit="0" * 40, weights_source="fixture", weights_revision="fixture",
                        code_licence="fixture", weight_licence="fixture",
                        licence_review_status="evaluation_supported")
    cfg["environment"].update(provider="fixture-provider", gpu_type="fixture-gpu", gpu_count=1)
    cfg["inputs"].update(avatar_asset_manifest_file="asset_manifest.json", avatar_consent_record_id="fixture-consent",
                         audio_manifest_file="audio_manifest.json", corpus_file=str(CORPUS))
    cfg["generation"].update(target_video_fps=25, precision="bf16", audio_sample_rate_hz=16000)
    cfg["procedure"].update(warmup_runs=1, measured_runs=3, cases=["A01-en-short"])
    return cfg


def write_silent_wav(path: Path, seconds: float = 0.5, rate: int = 16000, channels: int = 1) -> None:
    """Write a SYNTHETIC silent 16-bit PCM WAV (test fixture only)."""
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * channels * int(seconds * rate))


def ev(event, t_ms, clock="client", session="s1", turn="t1", run="synthetic-run", **meta):
    """Build a SYNTHETIC event with a hand-chosen monotonic time in milliseconds."""
    meta.setdefault("synthetic", True)
    return make_event(run, event, clock, t_mono_ns=int(t_ms * 1_000_000), session_id=session,
                      turn_id=turn, meta=meta, with_utc=False)
