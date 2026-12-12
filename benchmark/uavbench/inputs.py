"""Format checks for private smoke-test inputs (standard library only).

Reads only the files it is given. Never copies, uploads or prints their content;
results contain format facts (sample rate, duration, image size) only.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from .manifest import ManifestError, wav_info

# FlashHead loads audio with librosa at 16 kHz mono; we freeze exactly that format
# so no resampling happens on the worker.
AUDIO_RULES = {"channels": 1, "sample_rate_hz": 16000, "sample_width_bytes": 2}
AUDIO_MIN_S, AUDIO_MAX_S = 5.0, 60.0
IMAGE_MIN_SIDE = 512          # FlashHead Pro renders 512x512
IMAGE_MAX_ASPECT = 1.25       # face crop is off, so a near-square photo is expected


def check_audio(path: str | Path) -> tuple[dict[str, Any], list[str], list[str]]:
    """Return (info, errors, warnings) for a frozen-audio WAV."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        info = wav_info(path)
    except ManifestError as exc:
        return {}, [str(exc)], []
    except OSError as exc:
        return {}, [f"{Path(path).name}: {exc.strerror or exc}"], []
    for key, want in AUDIO_RULES.items():
        if info[key] != want:
            errors.append(f"{key} is {info[key]}, expected {want}")
    d = info["duration_s"] or 0
    if d < AUDIO_MIN_S:
        errors.append(f"duration {d:.2f}s is shorter than {AUDIO_MIN_S}s (too few 1.12 s chunks for the smoke test)")
    elif d > AUDIO_MAX_S:
        warnings.append(f"duration {d:.2f}s is longer than {AUDIO_MAX_S}s; generation time and cost grow with length")
    return info, errors, warnings


def _png_size(head: bytes) -> tuple[int, int] | None:
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


def _jpeg_size(path: Path) -> tuple[int, int] | None:
    with open(path, "rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            return None
        while True:
            b = fh.read(1)
            while b and b != b"\xff":
                b = fh.read(1)
            while b == b"\xff":
                b = fh.read(1)
            if not b:
                return None
            marker = b[0]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                continue
            seg = fh.read(2)
            if len(seg) < 2:
                return None
            length = struct.unpack(">H", seg)[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                data = fh.read(5)
                if len(data) < 5:
                    return None
                h, w = struct.unpack(">HH", data[1:5])
                return w, h
            fh.seek(length - 2, 1)


def check_image(path: str | Path) -> tuple[dict[str, Any], list[str], list[str]]:
    """Return (info, errors, warnings) for the reference photo."""
    p = Path(path)
    errors: list[str] = []
    warnings: list[str] = []
    try:
        with open(p, "rb") as fh:
            head = fh.read(32)
    except OSError as exc:
        return {}, [f"{p.name}: {exc}"], []
    size = _png_size(head)
    fmt = "png" if size else None
    if size is None:
        try:
            size = _jpeg_size(p)
        except OSError as exc:
            return {}, [f"{p.name}: {exc}"], []
        fmt = "jpeg" if size else None
    if size is None:
        return {}, [f"{p.name}: not a PNG or JPEG (by file signature)"], []
    w, h = size
    info = {"format": fmt, "width": w, "height": h}
    if min(w, h) < IMAGE_MIN_SIDE:
        warnings.append(f"shorter side {min(w, h)} px is below {IMAGE_MIN_SIDE} px; it will be upscaled")
    if max(w, h) / max(1, min(w, h)) > IMAGE_MAX_ASPECT:
        warnings.append(f"aspect ratio {w}x{h} is not near-square; face crop is off, so the face may be cut or small")
    if fmt == "jpeg":
        warnings.append("JPEG EXIF orientation is not checked; confirm the photo is upright when viewed")
    return info, errors, warnings
