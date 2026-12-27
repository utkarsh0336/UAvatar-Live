"""Module 1 writes English sentences for its own pages. The studio's pages speak the person's language: here each sentence of module 1 becomes a code
and a number, and the pages say it in English, Hebrew or Arabic (problem.<code>). A sentence of module 1 never reaches a page."""
from __future__ import annotations

import re

CORE = {"size", "light", "one person", "sharp"}  # without these a photo is not "good": it was not checked
UPLOADS = [
    (r"too many pixels", "too_many_pixels"),
    (r"too large", "too_large"),
    (r"not a (picture|photo)|cannot be read", "no_picture"),
    (r"there already", "photo_twice"),
    (r"\d+ photos at most", "too_many_pictures"),
    (r"too small", "photo_small"),
    (r"consent form", "no_consent"),
]


def _number(value: object) -> int | None:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def photo(checks: list[dict]) -> tuple[str, int | None]:
    """The first check that failed, as a code and its number. ("", None): nothing failed."""
    for k in checks:
        if k.get("ok") is not False:
            continue
        name, value, say = k.get("name", ""), _number(k.get("value")), str(k.get("say", "")).lower()
        if name == "size":
            return "photo_small", value
        if name == "light":
            return ("photo_dark" if "dark" in say else "photo_bright"), None
        if name == "one person":
            return ("photo_people", value) if value and value > 1 else ("photo_nobody", None)
        if name == "hands":
            return "photo_hands", value
        if name in ("same face", "same face from the side"):
            return "photo_other_face", None
        if name == "right side":
            return "photo_side", None
        if name == "sharp":
            return "photo_blurred", None
        return "photo_problem", None
    return "", None


def checked(checks: list[dict]) -> bool:
    """Did the checks that make a photo good really run? Not on a device without the face finder, and not in the stand-in of module 1."""
    ran = {k.get("name") for k in checks if k.get("ok") is not None}
    return CORE <= ran


def upload(say: str, checks: list[dict] | None = None) -> tuple[str, int | None]:
    """Why a file was not taken, or what is wrong with a photo that was taken."""
    if checks and (found := photo(checks))[0]:
        return found
    for pattern, code in UPLOADS:
        if re.search(pattern, say or "", re.I):
            numbers = [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", say or "")]
            return code, numbers[0] if code == "photo_small" and numbers else None
    return ("photo_problem", None) if say else ("", None)


STOPPED = [
    (r"^You stopped it", "me"),
    (r"limit of .* is reached", "limit"),
    (r"did not succeed", "failed"),
    (r"What this place can make is made", "place"),
    (r"broke off", "broke"),
    (r"Everything is made", "done"),
    (r"pictures and voices are ready", "ready"),
]


def stopped(say: str) -> dict | None:
    """Module 1's sentence when a run ends, as a code and "8 of 31 parts"."""
    if not say:
        return None
    code = next((c for pattern, c in STOPPED if re.search(pattern, say, re.I)), "unknown")
    parts = re.search(r"(\d+) of (\d+) parts", say)
    return {"code": code, "done": int(parts[1]) if parts else None, "of": int(parts[2]) if parts else None}
