"""For the show on a PC: the teacher of the practice school Cedar Hill (teacher@cedar, module 17) finds one own avatar that is finished in practice.

When the service starts on a PC, a thread waits, as long as it takes, until Cedar Hill, module 1 and the service itself answer, and then makes that avatar once, through the studio's own
calls, as a teacher would with the mouse: an adult made by AI, the example pictures of module 1, the check, a voice, the practice training and the yes. Everything in
it is a practice stand-in, and the pages say so. STUDIO_SHOW_AVATAR=0 leaves it out; the tests never start it. A mistake here never stops the service.
"""
from __future__ import annotations

import logging
import math
import os
import sys
import threading
import time
from contextlib import asynccontextmanager

import httpx

from school.settings import port, practice

log = logging.getLogger("school.studio")
WHO, NAME = "teacher@cedar", "Mr Daniel"  # a man's name: the example pictures of module 1 show a man


@asynccontextmanager
async def start(_):
    if practice() and os.environ.get("STUDIO_SHOW_AVATAR", "1") != "0" and "pytest" not in sys.modules and os.environ.get("STUDIO_TRAINER") != "stand-in":
        threading.Thread(target=_once, name="studio-show-avatar", daemon=True).start()
    yield


def _once() -> None:
    try:
        if made := make():
            log.warning("studio: the practice avatar %s of %s is ready (%s)", NAME, WHO, made)
    except Exception:
        log.exception("studio: the practice avatar for the show could not be made")


def make(where: str = "", wait: float = math.inf) -> str:
    """The id of the avatar that was made, or "" when the teacher has one already. `wait`: at most so many seconds; without it, until module 1 is there, however late
    somebody starts it (it asks every 10 seconds, after ten minutes every 30)."""
    s = httpx.Client(base_url=where or f"http://127.0.0.1:{port()}/studio", timeout=120, headers={"X-Stand-In": WHO})
    began = time.monotonic()
    while True:  # the service, module 1 and Cedar Hill come up one after the other
        try:
            shelf = s.get("/avatars")
            if shelf.status_code == 200 and shelf.json().get("trainer"):
                break
        except httpx.HTTPError:
            pass
        waited = time.monotonic() - began
        if waited > wait:
            return ""
        time.sleep(10 if waited < 600 else 30)
    if shelf.json()["avatars"]:
        return ""
    r = s.post("/avatars", data={"name": NAME, "language": "he", "look": "man", "voice_words": "", "person": "ai", "speed": "1", "adult": "true", "rented": "false"})
    r.raise_for_status()
    id = r.json()["id"]
    s.post(f"/avatars/{id}/practice-photos").raise_for_status()
    s.post(f"/avatars/{id}/check").raise_for_status()
    a = _until(s, id)
    s.post(f"/avatars/{id}/voice", json={"voice": a["voices"][0]["id"]}).raise_for_status()
    s.post(f"/avatars/{id}/train").raise_for_status()
    _until(s, id)
    s.post(f"/avatars/{id}/finish").raise_for_status()
    return id


def _until(s: httpx.Client, id: str, seconds: float = 600) -> dict:
    end = time.monotonic() + seconds
    while (a := s.get(f"/avatars/{id}").json())["state"] in ("checking", "training"):
        if time.monotonic() > end:
            raise TimeoutError(f"{a['state']} {a['percent']} %")
        time.sleep(3)
    return a
