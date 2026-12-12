"""Versioned JSONL timing-event format.

One JSON object per line:
  schema      "uav.events/1"
  run_id      identifier of the benchmark run
  session_id  identifier or null (null = run-level event, e.g. model load)
  turn_id     identifier or null (null = session-level event)
  event       one of EVENT_NAMES
  clock_id    identifies the monotonic clock domain (one process/host boot).
              Timestamps are only comparable when clock_id is identical.
  t_mono_ns   integer monotonic timestamp in that clock domain
  t_utc       optional ISO-8601 wall-clock time, for human correlation only;
              never used to compute durations
  meta        object of scalar values (str, int, float, bool, null)
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .config import IDENT_RE

EVENT_SCHEMA = "uav.events/1"

EVENT_NAMES = frozenset({
    # worker lifecycle / cold start (run- or session-level)
    "worker_process_start", "model_load_start", "model_load_end",
    "warmup_start", "warmup_end", "worker_ready",
    # session
    "session_start", "session_end",
    # conversation turn
    "user_speech_end", "audio_chunk_received", "inference_start", "inference_end",
    "first_frame_generated", "client_first_audio_played", "client_first_video_shown",
    # interruption
    "interruption_detected", "interrupt_received", "client_playback_stopped",
    "cancellation_acknowledged", "stale_chunk_rejected", "stale_chunk_played",
    # client delivery statistics over a window (meta: frames_displayed, frames_dropped, window_ms)
    "client_video_stats",
    # setup / batch steps on a worker (meta: step, and on end: exit_code, timed_out)
    "step_start", "step_end",
    # a duration reported by upstream model code in its own log (meta: chunk_id, upstream_cost_s,
    # frames). Recorded as reported; not measured by our clock.
    "upstream_chunk_reported",
})


class EventError(Exception):
    pass


def validate_event(ev: Any) -> list[str]:
    errs = []
    if not isinstance(ev, dict):
        return ["event must be a JSON object"]
    if ev.get("schema") != EVENT_SCHEMA:
        errs.append(f"schema must be {EVENT_SCHEMA!r}")
    if not isinstance(ev.get("run_id"), str) or not IDENT_RE.match(ev["run_id"]):
        errs.append("run_id must be an identifier")
    for k in ("session_id", "turn_id"):
        v = ev.get(k)
        if v is not None and (not isinstance(v, str) or not IDENT_RE.match(v)):
            errs.append(f"{k} must be an identifier or null")
    if ev.get("turn_id") is not None and ev.get("session_id") is None:
        errs.append("turn_id requires session_id")
    if ev.get("event") not in EVENT_NAMES:
        errs.append(f"unknown event name {ev.get('event')!r}")
    if not isinstance(ev.get("clock_id"), str) or not ev["clock_id"]:
        errs.append("clock_id must be a non-empty string")
    t = ev.get("t_mono_ns")
    if not isinstance(t, int) or isinstance(t, bool) or t < 0:
        errs.append("t_mono_ns must be a non-negative integer")
    if ev.get("t_utc") is not None:
        try:
            datetime.fromisoformat(str(ev["t_utc"]).replace("Z", "+00:00"))
        except ValueError:
            errs.append("t_utc must be ISO-8601 or null")
    meta = ev.get("meta", {})
    if not isinstance(meta, dict):
        errs.append("meta must be an object")
    else:
        for k, v in meta.items():
            if not isinstance(v, (str, int, float, bool)) and v is not None:
                errs.append(f"meta.{k} must be a scalar")
    return errs


def make_event(run_id: str, event: str, clock_id: str, t_mono_ns: int | None = None,
               session_id: str | None = None, turn_id: str | None = None,
               meta: dict[str, Any] | None = None, with_utc: bool = True) -> dict[str, Any]:
    ev = {
        "schema": EVENT_SCHEMA,
        "run_id": run_id,
        "session_id": session_id,
        "turn_id": turn_id,
        "event": event,
        "clock_id": clock_id,
        "t_mono_ns": time.monotonic_ns() if t_mono_ns is None else t_mono_ns,
        "t_utc": datetime.now(timezone.utc).isoformat() if with_utc else None,
        "meta": dict(meta or {}),
    }
    errs = validate_event(ev)
    if errs:
        raise EventError("; ".join(errs))
    return ev


class EventWriter:
    """Append-only JSONL writer for one clock domain (one process)."""

    def __init__(self, path: str | Path, run_id: str, clock_id: str):
        self.path = Path(path)
        self.run_id = run_id
        self.clock_id = clock_id
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: str, session_id: str | None = None, turn_id: str | None = None,
             **meta: Any) -> dict[str, Any]:
        ev = make_event(self.run_id, event, self.clock_id, session_id=session_id,
                        turn_id=turn_id, meta=meta)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return ev


def read_events(paths: Iterable[str | Path]) -> tuple[list[dict[str, Any]], list[str]]:
    """Read and validate events from one or more JSONL files (e.g. client + worker logs)."""
    events, errors = [], []
    for path in paths:
        p = Path(path)
        if not p.is_file():
            errors.append(f"{p}: file not found")
            continue
        with open(p, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError as exc:
                    errors.append(f"{p.name}:{lineno}: malformed JSON ({exc.msg})")
                    continue
                errs = validate_event(ev)
                if errs:
                    errors.append(f"{p.name}:{lineno}: " + "; ".join(errs))
                    continue
                events.append(ev)
    return events, errors
