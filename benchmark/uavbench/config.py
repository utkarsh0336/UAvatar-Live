"""Run-configuration and corpus validation.

Two modes:
- "prepare": incomplete configs are allowed (unknown values may be null);
  present values must still have valid types and ranges.
- "execute": readiness check for a future paid run; every field needed to run
  and bound spend must be present. A passing readiness result does NOT start
  anything and is NOT cloud authorization.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

IDENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
STAGES = ("smoke", "short_fixed_audio", "repeated_turns", "stability")
LICENCE_STATUSES = ("unreviewed", "evaluation_supported", "evaluation_unclear", "blocked")
PRECISIONS = ("fp32", "fp16", "bf16", "fp8", "int8", "mixed")
# Key names that suggest credentials; such keys are never allowed in configs.
SECRET_KEY_RE = re.compile(r"(passw|secret|token|api[_-]?key|private[_-]?key|ssh|credential)", re.I)

READINESS_DISCLAIMER = (
    "Readiness check only: this did not start a worker, contact a provider, "
    "or grant authorization to spend money."
)


class ConfigError(Exception):
    """Raised when a file cannot be read or parsed as JSON."""


@dataclass
class ValidationResult:
    mode: str
    errors: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and not self.missing


def load_json(path: str | Path) -> Any:
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"file not found: {p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"malformed JSON in {p}: {exc}") from exc


# ---------------------------------------------------------------- checks ---

def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _positive_finite(v: Any) -> str | None:
    if not _is_number(v):
        return "must be a number"
    if not math.isfinite(v):
        return "must be finite"
    if v <= 0:
        return "must be > 0"
    return None


def _nonneg_int(v: Any) -> str | None:
    if not isinstance(v, int) or isinstance(v, bool):
        return "must be an integer"
    return None if v >= 0 else "must be >= 0"


def _positive_int(v: Any) -> str | None:
    if not isinstance(v, int) or isinstance(v, bool):
        return "must be an integer"
    return None if v >= 1 else "must be >= 1"


def _string(v: Any) -> str | None:
    if not isinstance(v, str) or not v.strip():
        return "must be a non-empty string"
    return None


def _ident(v: Any) -> str | None:
    if not isinstance(v, str) or not IDENT_RE.match(v):
        return "must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
    return None


def _sha256(v: Any) -> str | None:
    if not isinstance(v, str) or not SHA256_RE.match(v):
        return "must be a lowercase 64-hex SHA-256 digest"
    return None


def _bool(v: Any) -> str | None:
    return None if isinstance(v, bool) else "must be true or false"


def _enum(options: tuple[str, ...]) -> Callable[[Any], str | None]:
    def check(v: Any) -> str | None:
        return None if v in options else f"must be one of {list(options)}"
    return check


def _iso_utc(v: Any) -> str | None:
    if not isinstance(v, str):
        return "must be an ISO-8601 timestamp string"
    try:
        datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return "must be an ISO-8601 timestamp string"
    return None


def _list(v: Any) -> str | None:
    return None if isinstance(v, list) else "must be a list"


def _nonneg_int_list(v: Any) -> str | None:
    if not isinstance(v, list):
        return "must be a list"
    for item in v:
        if _nonneg_int(item):
            return "must contain only integers >= 0"
    return None


# (dotted path, check, required for execute)
FIELDS: list[tuple[str, Callable[[Any], str | None], bool]] = [
    ("schema_version", _string, True),
    ("run_id", _ident, True),
    ("stage", _enum(STAGES), True),
    ("authorization.paid_execution_authorized", _bool, True),
    ("authorization.authorized_by", _string, True),
    ("authorization.authorized_at_utc", _iso_utc, True),
    ("authorization.authorization_reference", _string, True),
    ("budget.max_worker_runtime_hours", _positive_finite, True),
    ("budget.max_cost_usd", _positive_finite, True),
    ("budget.complete_worker_hourly_rate_usd", _positive_finite, True),
    ("budget.storage_cost_usd_per_month", lambda v: None if _is_number(v) and math.isfinite(v) and v >= 0 else "must be a finite number >= 0", False),
    ("model.candidate", _string, True),
    ("model.variant", _string, True),
    ("model.repository_url", _string, True),
    ("model.repository_commit", _string, True),
    ("model.weights_source", _string, True),
    ("model.weights_revision", _string, True),
    ("model.weights_sha256", _sha256, False),
    ("model.code_licence", _string, True),
    ("model.weight_licence", _string, True),
    ("model.licence_review_status", _enum(LICENCE_STATUSES), True),
    ("environment.provider", _string, True),
    ("environment.gpu_type", _string, True),
    ("environment.gpu_count", _positive_int, True),
    ("environment.gpu_vram_gb", _positive_finite, False),
    ("environment.region", _string, False),
    ("environment.container_image", _string, False),
    ("environment.container_image_digest", _string, False),
    ("environment.cuda_version", _string, False),
    ("environment.driver_version", _string, False),
    ("environment.python_version", _string, False),
    ("environment.torch_version", _string, False),
    ("environment.attention_backend", _string, False),
    ("environment.client_location", _string, False),
    ("environment.client_to_worker_rtt_ms", _positive_finite, False),
    ("environment.this_repo_commit", _string, False),
    ("inputs.avatar_asset_manifest_file", _string, True),
    ("inputs.avatar_consent_record_id", _string, True),
    ("inputs.corpus_file", _string, True),
    ("inputs.corpus_version", _string, True),
    ("inputs.audio_manifest_file", _string, True),
    ("inputs.audio_manifest_sha256", _sha256, False),
    ("generation.output_width", _positive_int, False),
    ("generation.output_height", _positive_int, False),
    ("generation.target_video_fps", _positive_finite, True),
    ("generation.precision", _enum(PRECISIONS), True),
    ("generation.sampling_steps", _positive_int, False),
    ("generation.random_seed", _nonneg_int, False),
    ("generation.seed_supported", _bool, False),
    ("generation.audio_sample_rate_hz", _positive_int, True),
    ("generation.audio_chunk_ms", _positive_finite, False),
    ("generation.audio_lookahead_ms", lambda v: None if _is_number(v) and math.isfinite(v) and v >= 0 else "must be a finite number >= 0", False),
    ("generation.frames_per_chunk", _positive_int, False),
    ("generation.compile_enabled", _bool, False),
    ("procedure.warmup_runs", _nonneg_int, True),
    ("procedure.measured_runs", _positive_int, True),
    ("procedure.concurrent_sessions", _positive_int, True),
    ("procedure.cases", _list, True),
    ("procedure.interrupt_offsets_ms", _nonneg_int_list, False),
    ("procedure.stability_duration_minutes", _positive_finite, False),
]

_MISSING = object()


def _get(cfg: dict, dotted: str) -> Any:
    cur: Any = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def _find_secret_keys(obj: Any, prefix: str = "") -> list[str]:
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            if SECRET_KEY_RE.search(str(k)):
                found.append(path)
            found.extend(_find_secret_keys(v, path))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            found.extend(_find_secret_keys(v, f"{prefix}[{i}]"))
    return found


def validate_config(cfg: Any, mode: str = "prepare", base_dir: str | Path | None = None,
                    corpus_case_ids: set[str] | None = None) -> ValidationResult:
    if mode not in ("prepare", "execute"):
        raise ValueError("mode must be 'prepare' or 'execute'")
    res = ValidationResult(mode=mode)
    if not isinstance(cfg, dict):
        res.errors.append("config root must be a JSON object")
        return res

    for path in _find_secret_keys(cfg):
        res.errors.append(f"{path}: credential-like keys are not allowed in benchmark configs")

    for path, check, required in FIELDS:
        value = _get(cfg, path)
        if value is _MISSING or value is None:
            if mode == "execute" and required:
                res.missing.append(path)
            elif value is _MISSING:
                res.warnings.append(f"{path}: field absent (null expected when unknown)")
            continue
        problem = check(value)
        if problem:
            res.errors.append(f"{path}: {problem}")

    # Cross-field checks that apply whenever values are present.
    rate = _get(cfg, "budget.complete_worker_hourly_rate_usd")
    hours = _get(cfg, "budget.max_worker_runtime_hours")
    usd = _get(cfg, "budget.max_cost_usd")
    if all(_is_number(x) and math.isfinite(x) and x > 0 for x in (rate, hours, usd)):
        implied = rate * hours
        if implied > usd:
            res.warnings.append(
                f"runtime cap x rate = ${implied:.2f} exceeds USD cap ${usd:.2f}; "
                "the USD cap will bind first")

    cases = _get(cfg, "procedure.cases")
    if isinstance(cases, list):
        for c in cases:
            if _ident(c):
                res.errors.append(f"procedure.cases: invalid case id {c!r}")
            elif corpus_case_ids is not None and c not in corpus_case_ids:
                res.errors.append(f"procedure.cases: {c!r} is not a case id in the corpus")

    if mode == "execute":
        auth = _get(cfg, "authorization.paid_execution_authorized")
        if auth is not True and "authorization.paid_execution_authorized" not in res.missing:
            res.errors.append("authorization.paid_execution_authorized must be true for a paid run")
        status = _get(cfg, "model.licence_review_status")
        if status not in (_MISSING, None) and status != "evaluation_supported":
            res.errors.append(
                f"model.licence_review_status is {status!r}; a paid run requires 'evaluation_supported'")
        if isinstance(cases, list) and not cases:
            res.errors.append("procedure.cases must list at least one case for a run")
        base = Path(base_dir) if base_dir is not None else Path.cwd()
        for key in ("inputs.avatar_asset_manifest_file", "inputs.audio_manifest_file", "inputs.corpus_file"):
            v = _get(cfg, key)
            if isinstance(v, str) and v.strip():
                p = Path(v)
                if not p.is_absolute():
                    p = base / p
                if not p.is_file():
                    res.errors.append(f"{key}: file not found: {v}")
    return res


# ---------------------------------------------------------------- corpus ---

def validate_corpus(corpus: Any) -> tuple[ValidationResult, set[str]]:
    res = ValidationResult(mode="corpus")
    ids: set[str] = set()
    if not isinstance(corpus, dict):
        res.errors.append("corpus root must be a JSON object")
        return res, ids
    for key in ("corpus_version", "speaking_instruction"):
        if _string(corpus.get(key)):
            res.errors.append(f"{key}: must be a non-empty string")
    suites = corpus.get("suites")
    if not isinstance(suites, dict) or not suites:
        res.errors.append("suites: must be a non-empty object")
        return res, ids
    for suite_name, suite in suites.items():
        if not isinstance(suite, dict) or not isinstance(suite.get("cases"), list) or not suite["cases"]:
            res.errors.append(f"suites.{suite_name}.cases: must be a non-empty list")
            continue
        text_key = "text" if suite_name.startswith("A") else "user_prompt"
        for i, case in enumerate(suite["cases"]):
            where = f"suites.{suite_name}.cases[{i}]"
            if not isinstance(case, dict):
                res.errors.append(f"{where}: must be an object")
                continue
            cid = case.get("id")
            if _ident(cid):
                res.errors.append(f"{where}.id: invalid identifier {cid!r}")
            elif cid in ids:
                res.errors.append(f"{where}.id: duplicate id {cid!r}")
            else:
                ids.add(cid)
            for k in ("language", "purpose", text_key):
                if _string(case.get(k)):
                    res.errors.append(f"{where}.{k}: must be a non-empty string")
    return res, ids
