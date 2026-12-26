"""Eitan at the board: his real pictures and the stage, from the service of module 1 (trainer/, `python -m trainer`), never a drawing.

The service of module 1 answers on this PC at TRAINER_ADDRESS, or http://127.0.0.1:TRAINER_PORT (8788 if not set). What it gives is what the
page #teacher uses: the avatar, the stage and the poses beside its sample lesson (timeline.json), and the pictures of the poses. The timeline of
our own lesson is worked out here, with the trainer's own code. If the service does not answer, the board is shown without him and the page says why.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

SECONDS = 3
_kept: dict[str, tuple[float, dict | None, str]] = {}


def address() -> str:
    return (os.environ.get("TRAINER_ADDRESS") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}").rstrip("/")


def _get(path: str, seconds: float = SECONDS) -> bytes:
    with urllib.request.urlopen(f"{address()}{path}", timeout=seconds) as answer:  # noqa: S310 - only the service of module 1 on this PC
        return answer.read()


def stage(trainer_id: str) -> tuple[dict | None, str]:
    """({"stage", "poses", "ways", "practice"}, "") or (None, why). Kept for a minute: the pictures of an avatar do not change during a lesson."""
    kept = _kept.get(trainer_id)
    if kept and time.monotonic() - kept[0] < (60 if kept[1] else 5):  # a service that did not answer is asked again soon
        return kept[1], kept[2]
    try:
        avatar = json.loads(_get(f"/avatars/{urllib.parse.quote(trainer_id)}"))
        lesson = next((r for r in avatar.get("others", []) if r.get("id") == "lesson" and r.get("file")), None)
        if not lesson:
            found, why = None, "Eitan has no finished sample lesson in the service of module 1 yet, so his place at the board is not known."
        else:
            folder = lesson["file"].rsplit("/", 1)[0]
            made = json.loads(_get(f"/avatars/{urllib.parse.quote(trainer_id)}/files/{folder}/timeline.json", 20))  # worked out on the first call
            practice = [p["id"] for p in avatar.get("poses", []) if p.get("practice")]
            found, why = {"stage": made["stage"], "poses": made["poses"], "ways": made["ways"], "practice": practice}, ""
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        found, why = None, "The service of module 1 does not answer on this PC, so Eitan is not shown. Start it with: python -m trainer"
    _kept[trainer_id] = (time.monotonic(), found, why)
    return found, why


def picture(trainer_id: str, pose: str) -> bytes | None:
    """The picture of one pose, as the service of module 1 gives it."""
    found, _ = stage(trainer_id)
    file = ((found or {}).get("poses", {}).get(pose) or {}).get("file")
    if not file:
        return None
    try:
        return _get(f"/avatars/{urllib.parse.quote(trainer_id)}/files/{urllib.parse.quote(file)}")
    except (OSError, urllib.error.URLError):
        return None
