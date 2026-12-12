"""Input manifests for avatar assets and frozen audio.

Only explicitly named files are read; no directory is scanned. Manifests store
file names (not absolute paths) so they don't leak personal directory layouts.
This is *asset preparation* (hashing and metadata) only. Model-specific
preprocessing (face crop, resize, feature extraction) is recorded separately by
a future model adapter.
"""

from __future__ import annotations

import hashlib
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import IDENT_RE

MANIFEST_SCHEMA = "uav.manifest/1"
KINDS = ("audio", "avatar_asset")
CONSENT_UNKNOWN = "unknown_until_provided"


class ManifestError(Exception):
    pass


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> tuple[str, int]:
    """Return (hex digest, byte size) for a file, reading it in chunks."""
    h = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            h.update(block)
            size += len(block)
    return h.hexdigest(), size


def wav_info(path: str | Path) -> dict[str, Any]:
    """Inspect a PCM WAV with the standard-library `wave` module.

    Non-PCM WAVs (e.g. float) are not supported by `wave`; that is reported
    as an error rather than guessed.
    """
    try:
        with wave.open(str(path), "rb") as w:
            frames = w.getnframes()
            rate = w.getframerate()
            return {
                "channels": w.getnchannels(),
                "sample_rate_hz": rate,
                "sample_width_bytes": w.getsampwidth(),
                "frames": frames,
                "duration_s": round(frames / rate, 6) if rate else None,
            }
    except (wave.Error, EOFError) as exc:
        raise ManifestError(f"{Path(path).name}: not a PCM WAV readable by the stdlib wave module ({exc})") from exc


def build_manifest(kind: str, entries: list[tuple[str, str]], consent_record_id: str | None = None,
                   source_note: str | None = None, corpus_case_ids: set[str] | None = None) -> dict[str, Any]:
    """Build a manifest from explicit (label, path) entries.

    For kind="audio", label is the corpus case id. For kind="avatar_asset",
    label is a role such as "reference_image".
    """
    if kind not in KINDS:
        raise ManifestError(f"kind must be one of {KINDS}")
    if not entries:
        raise ManifestError("at least one --entry LABEL=PATH is required")

    problems = []
    seen = set()
    for label, path in entries:
        if not IDENT_RE.match(label):
            problems.append(f"invalid label {label!r}")
        if label in seen:
            problems.append(f"duplicate label {label!r}")
        seen.add(label)
        if not Path(path).is_file():
            problems.append(f"{label}: file not found: {path}")
        if kind == "audio" and corpus_case_ids is not None and label not in corpus_case_ids:
            problems.append(f"{label}: not a case id in the corpus")
    if problems:
        raise ManifestError("; ".join(problems))

    files = []
    for label, path in entries:
        digest, size = sha256_file(path)
        item: dict[str, Any] = {
            "label": label,
            "file_name": Path(path).name,
            "sha256": digest,
            "size_bytes": size,
        }
        if kind == "audio" or Path(path).suffix.lower() == ".wav":
            item["wav"] = wav_info(path)
        files.append(item)

    return {
        "schema": MANIFEST_SCHEMA,
        "kind": kind,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "consent_record_id": consent_record_id if consent_record_id else None,
        "consent_status": "reference_supplied" if consent_record_id else CONSENT_UNKNOWN,
        "source_note": source_note,
        "preparation": "hash and metadata only; model-specific preprocessing is not part of this manifest",
        "files": files,
    }


def verify_manifest(manifest: dict[str, Any], files_dir: str | Path) -> list[str]:
    """Re-hash files named in a manifest (looked up in files_dir); return mismatch messages."""
    problems = []
    for item in manifest.get("files", []):
        p = Path(files_dir) / item["file_name"]
        if not p.is_file():
            problems.append(f"{item['label']}: missing file {item['file_name']}")
            continue
        digest, size = sha256_file(p)
        if digest != item["sha256"] or size != item["size_bytes"]:
            problems.append(f"{item['label']}: hash/size mismatch for {item['file_name']}")
    return problems
