"""Turn timing events into metric summaries.

Rules enforced here:
- A duration is computed only from two events in the SAME clock domain
  (identical clock_id). Cross-clock pairs are reported unavailable, never
  subtracted.
- Missing start/end events make a metric unavailable for that group, with a reason.
- Cold-start, warm-inference, conversation and interruption metrics are kept
  in separate categories and never pooled.
- Cost is computed only from a supplied hourly rate and a supplied billable
  worker duration. Inference time is not billable time.

Percentiles use linear interpolation between closest ranks (the "inclusive"
method: h = (n-1)*p, same as numpy's default and Excel PERCENTILE.INC).
P95 is withheld below 20 samples and labelled exploratory below 50.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable

P95_MIN_N = 20
P95_REPORTED_N = 50


@dataclass(frozen=True)
class PairMetric:
    name: str
    category: str          # cold_startup | warm_inference | conversation | interruption
    start: str
    end: str
    group_by: str          # session | turn | chunk | component
    unit: str              # "s" or "ms"
    description: str
    phase: str | None = None   # if set, end event meta.phase must equal this


PAIR_METRICS: list[PairMetric] = [
    PairMetric("worker_start_to_ready_s", "cold_startup", "worker_process_start", "worker_ready", "session", "s",
               "Worker process start to ready (process-side only; excludes provider provisioning)"),
    PairMetric("model_load_s", "cold_startup", "model_load_start", "model_load_end", "session", "s",
               "Weight load into memory"),
    PairMetric("warmup_s", "cold_startup", "warmup_start", "warmup_end", "session", "s",
               "Compile / warmup inference"),
    PairMetric("warm_audio_to_first_frame_ms", "warm_inference", "audio_chunk_received", "first_frame_generated",
               "turn", "ms", "Worker: first audio chunk received to first generated frame (warm turns only)",
               phase="warm"),
    PairMetric("inference_chunk_ms", "warm_inference", "inference_start", "inference_end", "chunk", "ms",
               "Worker: inference time per chunk (pairs by meta.chunk_id)"),
    PairMetric("eos_to_first_audio_ms", "conversation", "user_speech_end", "client_first_audio_played", "turn", "ms",
               "T1: end of user speech to first avatar audio played (client clock)"),
    PairMetric("eos_to_first_video_ms", "conversation", "user_speech_end", "client_first_video_shown", "turn", "ms",
               "End of user speech to first avatar video frame shown (client clock)"),
    PairMetric("interrupt_to_playback_stop_ms", "interruption", "interruption_detected", "client_playback_stopped",
               "turn", "ms", "T2: interruption detected to client playback stopped (client clock)"),
    PairMetric("backend_cancel_ms", "interruption", "interrupt_received", "cancellation_acknowledged", "component",
               "ms", "Per component: interrupt received to cancellation acknowledged (pairs by meta.component)"),
]


def percentile(values: list[float], p: float) -> float:
    """Inclusive linear-interpolation percentile, p in [0, 1]."""
    if not values:
        raise ValueError("percentile of empty list")
    if not 0.0 <= p <= 1.0:
        raise ValueError("p must be within [0, 1]")
    xs = sorted(values)
    h = (len(xs) - 1) * p
    lo = math.floor(h)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])


def describe(values: list[float]) -> dict[str, Any]:
    n = len(values)
    if n == 0:
        return {"n": 0}
    out: dict[str, Any] = {
        "n": n,
        "min": min(values),
        "p50": percentile(values, 0.5),
        "max": max(values),
        "mean": sum(values) / n,
        "values": list(values),
    }
    if n < P95_MIN_N:
        out["p95"] = None
        out["p95_status"] = f"insufficient_samples (n={n} < {P95_MIN_N})"
    else:
        out["p95"] = percentile(values, 0.95)
        out["p95_status"] = ("exploratory" if n < P95_REPORTED_N else "reported") + f" (n={n})"
    return out


def _group_key(ev: dict[str, Any], group_by: str) -> tuple | None:
    base = (ev["run_id"], ev.get("session_id"))
    if group_by == "session":
        return base
    if group_by == "step":
        step = ev.get("meta", {}).get("step")
        return None if step is None else base + (f"step={step}",)
    if ev.get("turn_id") is None:
        return None
    turn = base + (ev["turn_id"],)
    if group_by == "turn":
        return turn
    if group_by == "chunk":
        cid = ev.get("meta", {}).get("chunk_id")
        return None if cid is None else turn + (f"chunk={cid}",)
    if group_by == "component":
        comp = ev.get("meta", {}).get("component")
        return None if comp is None else turn + (f"component={comp}",)
    raise ValueError(group_by)


def _fmt_group(key: tuple) -> str:
    return "/".join("-" if k is None else str(k) for k in key)


def pair_durations(events: list[dict[str, Any]], metric: PairMetric) -> tuple[list[float], list[dict[str, str]]]:
    """Return (durations in metric units, unavailable entries with reasons)."""
    paired, unavailable = _pair(events, metric)
    return [v for _, v, _ in paired], unavailable


def _pair(events: list[dict[str, Any]], metric: PairMetric
          ) -> tuple[list[tuple[str, float, dict[str, Any]]], list[dict[str, str]]]:
    """Pair start/end events per group. Returns ([(group, value, end_event)], unavailable)."""
    starts: dict[tuple, list] = defaultdict(list)
    ends: dict[tuple, list] = defaultdict(list)
    for ev in events:
        if ev["event"] not in (metric.start, metric.end):
            continue
        key = _group_key(ev, metric.group_by)
        if key is None:
            continue
        (starts if ev["event"] == metric.start else ends)[key].append(ev)

    scale = 1e-9 if metric.unit == "s" else 1e-6
    values: list[tuple[str, float, dict[str, Any]]] = []
    unavailable: list[dict[str, str]] = []
    for key in sorted(set(starts) | set(ends), key=_fmt_group):
        g = _fmt_group(key)
        s_list, e_list = starts.get(key, []), ends.get(key, [])
        if not s_list:
            unavailable.append({"group": g, "reason": f"missing start event '{metric.start}'"})
            continue
        if not e_list:
            unavailable.append({"group": g, "reason": f"missing end event '{metric.end}'"})
            continue
        if len({e["clock_id"] for e in s_list}) > 1:
            unavailable.append({"group": g, "reason": "start events come from multiple clocks; ambiguous"})
            continue
        start = min(s_list, key=lambda e: e["t_mono_ns"])
        same_clock = [e for e in e_list if e["clock_id"] == start["clock_id"]]
        if not same_clock:
            other = sorted({e["clock_id"] for e in e_list})
            unavailable.append({"group": g, "reason": (
                f"cross-clock pair refused: start on '{start['clock_id']}', end on {other}; "
                "timestamps from different clocks are never subtracted")})
            continue
        if metric.phase is not None:
            phases = {e.get("meta", {}).get("phase") for e in same_clock}
            if metric.phase not in phases:
                label = "unlabelled" if phases == {None} else ",".join(sorted(str(p) for p in phases))
                unavailable.append({"group": g, "reason": f"phase is {label}; metric requires phase='{metric.phase}'"})
                continue
            same_clock = [e for e in same_clock if e.get("meta", {}).get("phase") == metric.phase]
        after = [e for e in same_clock if e["t_mono_ns"] >= start["t_mono_ns"]]
        if not after:
            unavailable.append({"group": g, "reason": "end event precedes start event"})
            continue
        end = min(after, key=lambda e: e["t_mono_ns"])
        values.append((g, (end["t_mono_ns"] - start["t_mono_ns"]) * scale, end))
    return values, unavailable


STEP_METRIC = PairMetric("step_s", "setup_steps", "step_start", "step_end", "step", "s",
                         "Duration of each named worker step (meta.step)")


def step_durations(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-step durations, reported individually (not pooled), same-clock only."""
    paired, unavailable = _pair(events, STEP_METRIC)
    steps = []
    for group, value, end in paired:
        m = end.get("meta", {})
        steps.append({"group": group, "step": m.get("step"), "duration_s": value,
                      "exit_code": m.get("exit_code"), "timed_out": m.get("timed_out")})
    return {"unit": "s", "description": STEP_METRIC.description, "steps": steps,
            "total_s": sum(s["duration_s"] for s in steps),
            "status": "measured" if steps else ("unavailable" if unavailable else "not measured: no step events"),
            "unavailable": unavailable}


def upstream_chunks(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Chunk timings as reported in upstream model logs, split by phase.

    These are the model code's own numbers (its clock, its definition of a chunk),
    kept apart from our measurements and labelled as such.
    """
    by_phase: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        if ev["event"] != "upstream_chunk_reported":
            continue
        m = ev.get("meta", {})
        by_phase[str(m.get("phase") or "unlabelled")].append(m)
    out: dict[str, Any] = {"label": "upstream-reported (FlashHead log), not measured by our clock", "phases": {}}
    for phase, items in sorted(by_phase.items()):
        costs = [float(m["upstream_cost_s"]) for m in items
                 if isinstance(m.get("upstream_cost_s"), (int, float)) and m["upstream_cost_s"] > 0]
        fps = [m["frames"] / float(m["upstream_cost_s"]) for m in items
               if isinstance(m.get("frames"), (int, float)) and isinstance(m.get("upstream_cost_s"), (int, float))
               and m["upstream_cost_s"] > 0]
        out["phases"][phase] = {"chunk_cost_s": describe(costs), "chunk_generation_fps": describe(fps)}
    out["status"] = "reported" if by_phase else "not reported: no upstream_chunk_reported events"
    return out


def gpu_samples(csv_text: str) -> dict[str, Any]:
    """Parse `nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total,utilization.gpu
    --format=csv,noheader,nounits` samples into peak/mean figures."""
    used, util, names, total = [], [], set(), None
    bad = 0
    for line in csv_text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            if line.strip():
                bad += 1
            continue
        try:
            used.append(float(parts[2]))
            total = float(parts[3])
            util.append(float(parts[4]))
            names.add(parts[1])
        except ValueError:
            bad += 1
    if not used:
        return {"status": "not measured: no valid nvidia-smi samples", "malformed_lines": bad}
    return {"status": "measured", "samples": len(used), "gpu_names": sorted(names),
            "peak_memory_used_mib": max(used), "memory_total_mib": total,
            "peak_utilization_pct": max(util), "mean_utilization_pct": sum(util) / len(util),
            "malformed_lines": bad}


def delivered_fps(events: list[dict[str, Any]]) -> tuple[list[float], int, list[str]]:
    fps, dropped, problems = [], 0, []
    for ev in events:
        if ev["event"] != "client_video_stats":
            continue
        m = ev.get("meta", {})
        shown, window = m.get("frames_displayed"), m.get("window_ms")
        if not isinstance(shown, (int, float)) or not isinstance(window, (int, float)) or window <= 0:
            problems.append("client_video_stats missing frames_displayed/window_ms")
            continue
        fps.append(shown / (window / 1000.0))
        d = m.get("frames_dropped")
        if isinstance(d, (int, float)):
            dropped += int(d)
    return fps, dropped, problems


def compute_cost(hourly_rate_usd: float | None, billable_hours: float | None,
                 storage_usd: float | None = None, provider_billed_usd: float | None = None) -> dict[str, Any]:
    """Estimated compute cost = billable worker hours x complete worker hourly rate.

    billable_hours must be measured from provider billing start/stop or explicitly
    supplied; it is not inference time or process lifetime.
    """
    out: dict[str, Any] = {
        "complete_worker_hourly_rate_usd": hourly_rate_usd,
        "billable_worker_hours": billable_hours,
        "estimated_compute_cost_usd": None,
        "storage_cost_usd": storage_usd,
        "estimated_total_usd": None,
        "provider_reported_cost_usd": provider_billed_usd,
        "provider_reported_status": "supplied" if provider_billed_usd is not None else "not available",
    }

    def bad(v: Any, allow_zero: bool) -> bool:
        return (not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v)
                or v < 0 or (v == 0 and not allow_zero))

    if hourly_rate_usd is None or billable_hours is None:
        out["status"] = "unavailable: requires both a supplied hourly rate and billable worker hours"
        return out
    if bad(hourly_rate_usd, allow_zero=False):
        raise ValueError("hourly rate must be a finite number > 0")
    if bad(billable_hours, allow_zero=True):
        raise ValueError("billable hours must be a finite number >= 0")
    if storage_usd is not None and bad(storage_usd, allow_zero=True):
        raise ValueError("storage cost must be a finite number >= 0")
    if provider_billed_usd is not None and bad(provider_billed_usd, allow_zero=True):
        raise ValueError("provider-reported cost must be a finite number >= 0")
    compute = hourly_rate_usd * billable_hours
    out["estimated_compute_cost_usd"] = round(compute, 4)
    out["estimated_total_usd"] = round(compute + (storage_usd or 0.0), 4)
    out["status"] = "estimated from supplied rate and billable hours (not a provider charge)"
    return out


def summarize(events: list[dict[str, Any]], cost: dict[str, Any] | None = None,
              source_files: list[str] | None = None, gpu_csv_text: str | None = None,
              test_label: str | None = None) -> dict[str, Any]:
    synthetic = any(ev.get("meta", {}).get("synthetic") is True for ev in events)
    runs = sorted({ev["run_id"] for ev in events})
    categories: dict[str, dict[str, Any]] = defaultdict(dict)
    for m in PAIR_METRICS:
        values, unavailable = pair_durations(events, m)
        entry = {"unit": m.unit, "description": m.description, **describe(values)}
        if not values and not unavailable:
            entry["status"] = f"not measured: no '{m.start}' or '{m.end}' events"
        elif not values:
            entry["status"] = "unavailable"
        else:
            entry["status"] = "measured"
        entry["unavailable"] = unavailable
        categories[m.category][m.name] = entry

    counts: dict[str, int] = defaultdict(int)
    for ev in events:
        if ev["event"] in ("stale_chunk_rejected", "stale_chunk_played"):
            counts[ev["event"]] += 1
    categories["interruption"]["stale_chunks"] = {
        "unit": "count", "rejected": counts["stale_chunk_rejected"], "played": counts["stale_chunk_played"]}

    fps, dropped, problems = delivered_fps(events)
    categories["delivery"]["delivered_fps"] = {
        "unit": "fps", **describe(fps), "frames_dropped_total": dropped,
        "status": "measured" if fps else "not measured: no valid client_video_stats events",
        "problems": problems,
    }

    categories["setup_steps"]["steps"] = step_durations(events)

    return {
        "summary_schema": "uav.summary/1",
        "label": ("SYNTHETIC TEST DATA - not a benchmark result" if synthetic
                  else "derived from supplied events; not verified beyond these logs"),
        "test_label": test_label,
        "run_ids": runs,
        "source_files": source_files or [],
        "event_count": len(events),
        "percentile_method": "inclusive linear interpolation, h=(n-1)p",
        "p95_policy": f"withheld for n<{P95_MIN_N}; exploratory for n<{P95_REPORTED_N}",
        "metrics": dict(categories),
        "upstream_reported": upstream_chunks(events),
        "gpu": gpu_samples(gpu_csv_text) if gpu_csv_text is not None else {"status": "not supplied"},
        "cost": cost if cost is not None else compute_cost(None, None),
    }


def render_text(summary: dict[str, Any]) -> str:
    lines = ([f"## {summary['test_label']}"] if summary.get("test_label") else []) + [f"# {summary['label']}", f"runs: {', '.join(summary['run_ids']) or '-'}  events: {summary['event_count']}",
             f"percentiles: {summary['percentile_method']}; P95 {summary['p95_policy']}"]
    for cat, metrics in summary["metrics"].items():
        lines.append(f"\n[{cat}]")
        for name, m in metrics.items():
            if name == "stale_chunks":
                lines.append(f"  {name}: rejected={m['rejected']} played={m['played']}")
                continue
            if cat == "setup_steps":
                for s in m["steps"]:
                    flag = " TIMED OUT" if s.get("timed_out") else ""
                    lines.append(f"  {s['step']}: {s['duration_s']:.1f} s (exit {s.get('exit_code')}){flag}")
                if not m["steps"]:
                    lines.append(f"  {m['status']}")
                for u in m.get("unavailable", [])[:5]:
                    lines.append(f"      unavailable {u['group']}: {u['reason']}")
                continue
            if m.get("n"):
                p95 = f"{m['p95']:.1f}" if m.get("p95") is not None else "n/a"
                lines.append(f"  {name}: n={m['n']} p50={m['p50']:.1f} p95={p95} [{m['p95_status']}] "
                             f"min={m['min']:.1f} max={m['max']:.1f} {m['unit']}")
            else:
                lines.append(f"  {name}: {m['status']}")
            for u in m.get("unavailable", [])[:5]:
                lines.append(f"      unavailable {u['group']}: {u['reason']}")
            if len(m.get("unavailable", [])) > 5:
                lines.append(f"      ... {len(m['unavailable']) - 5} more unavailable")
    up = summary.get("upstream_reported", {})
    lines.append(f"\n[upstream_reported] {up.get('label', '')}")
    for phase, d in up.get("phases", {}).items():
        f = d["chunk_generation_fps"]
        if f.get("n"):
            lines.append(f"  {phase}: chunks={f['n']} chunk_fps p50={f['p50']:.1f} min={f['min']:.1f} max={f['max']:.1f}")
    if not up.get("phases"):
        lines.append(f"  {up.get('status', 'not reported')}")
    g = summary.get("gpu", {})
    lines.append("\n[gpu]")
    if g.get("status") == "measured":
        lines.append(f"  {', '.join(g['gpu_names'])}: peak memory {g['peak_memory_used_mib']:.0f} MiB "
                     f"of {g['memory_total_mib']:.0f}; peak util {g['peak_utilization_pct']:.0f}% ({g['samples']} samples)")
    else:
        lines.append(f"  {g.get('status')}")
    c = summary["cost"]
    lines.append("\n[cost]")
    lines.append(f"  {c['status']}")
    if c.get("estimated_compute_cost_usd") is not None:
        lines.append(f"  estimated compute: ${c['estimated_compute_cost_usd']:.2f} "
                     f"({c['billable_worker_hours']} h x ${c['complete_worker_hourly_rate_usd']}/h)")
    lines.append(f"  provider-reported: {c['provider_reported_cost_usd'] if c['provider_reported_cost_usd'] is not None else 'not available'}")
    return "\n".join(lines)
