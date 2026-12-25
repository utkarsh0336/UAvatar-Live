"""python -m trainer practice: one practice run in this window, at its real speed and with the files of the kit: from the upload to "ready", in about a minute.

It asks the service through its calls, as the pages do. It shows a bad photo, a clip that fails its check, a machine that drops out and a stop at my limit.
It works in a folder of its own, which is deleted at the end; with a path behind the command the folder is kept there.
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image

from ..files import gone
from ..names import UPLOAD
from ..settings import big, data
from .web import HOST, Running


def main(keep: str = "") -> None:
    kit = data() / "avatars/eitan"
    if not (kit / "photos").is_dir():
        sys.exit(f"The files of the kit are missing: {kit}")
    home = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="trainer-practice-"))
    for part in ("avatars/eitan", "practice"):
        shutil.copytree(data() / part, home / part)
    os.environ |= {"UAVATAR_TRAINER_BIG": str(big("")), "UAVATAR_TRAINER_DATA": str(home)}  # the models stay where they are
    try:
        with Running(0) as running, httpx.Client(base_url=f"http://{HOST}:{running.port}", timeout=60, verify=False) as page:
            _run(page, lambda id, last: running.service.store.events(id, last), kit / "photos")
    finally:
        if not keep:
            gone(home)


def _run(page: httpx.Client, events, photos: Path) -> None:
    began, last = time.monotonic(), 0

    def say(text: str) -> None:
        print(f"{time.monotonic() - began:5.1f} s  {text}", flush=True)

    def ask(call: str, **more) -> dict:
        answer = page.request(*call.split(), **more)
        if answer.status_code >= 400:
            sys.exit(answer.json()["say"])
        return answer.json()

    def follow() -> dict:
        """Until this run is over: everything that the service says, and the progress."""
        nonlocal last
        shown = 0
        while True:
            a = ask(f"GET /avatars/{id}")
            for event in events(id, last):
                last = event.id
                if event.say:
                    say(event.say)
            if a["state"] not in ("checking", "training"):
                return a
            if a["percent"] >= shown + 20:
                shown = a["percent"] // 20 * 20
                say(f"{a['percent']} %, example cost ₹{a['costs'][-1]['inr']:,.0f}, now: {', '.join(a['progress']['now'])}")
            time.sleep(0.1)

    id = ask("POST /avatars", data={"name": "Practice", "voice_words": "calm, about 35"})["id"]
    dark = io.BytesIO()
    Image.new("RGB", (1100, 1100), (30, 30, 30)).save(dark, "PNG")  # big enough to be taken in, too dark to pass
    came = ask(f"POST /avatars/{id}/photos", files=[("files", (f"{p}.png", (photos / f"{p}.png").read_bytes() if p != "head_45_right" else dark.getvalue(), "image/png")) for p in UPLOAD])
    bad, = [u for u in came if u["problem"]]
    say(f"{len(came)} photos are uploaded. The check found: {bad['file']}, {bad['problem']}. It is replaced.")
    ask(f"DELETE /avatars/{id}/photos/{bad['photo']['id']}")
    ask(f"POST /avatars/{id}/photos", files=[("files", ("head_45_right.png", (photos / "head_45_right.png").read_bytes(), "image/png"))])
    ask(f"POST /avatars/{id}/check", json={})
    follow()
    ask(f"POST /avatars/{id}/approve", json={"which": "first", "voice": "calm"})
    ask(f"POST /avatars/{id}/train", json={"place": "practice", "gpus": 6, "limit_inr": 1000})
    a = follow()
    ask(f"POST /avatars/{id}/go-on", json={"limit_inr": 2500})
    a = follow()
    for part in a["parts"]:
        if part["at"] == "second":
            ask(f"POST /avatars/{id}/verdict", json={"part": part["id"], "word": "good"})
    ask(f"POST /avatars/{id}/approve", json={"which": "second"})
    a = follow()
    say(f"{len(a['movements'])} movements, {len(a['expressions'])} expressions, all of them stand-ins. Example cost ₹{sum(c['inr'] for c in a['costs']):,.0f}, really charged ₹0.")


if __name__ == "__main__":
    main(*sys.argv[1:2])
