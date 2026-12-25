"""One practice run in this window, at its real speed and with the files of the kit: from the upload to "ready", in about a minute.

It shows a bad photo, a clip that fails its check, a GPU that drops out and a stop at my limit. It works in a folder of its own, which is deleted
at the end; with a path behind the command the folder is kept there.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

from ..names import UPLOAD
from ..settings import big, data as private
from .client import Client, drawn


def main(keep: str = "") -> None:
    kit = private() / "avatars/eitan"
    if not kit.is_dir():
        sys.exit(f"The files of the kit are missing: {kit}")
    data = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="trainer-practice-"))
    shutil.copytree(kit, data / "avatars/eitan")
    os.environ |= {"UAVATAR_TRAINER_BIG": str(big("")), "UAVATAR_TRAINER_DATA": str(data)}  # the models stay where they are
    from ..service.web import Server  # only now: it opens the folder

    server, began = Server(0), time.monotonic()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    c = Client(server.server_port)
    say = lambda text: print(f"{time.monotonic() - began:5.1f} s  {text}", flush=True)

    def follow(id: str, *states: str) -> dict:
        last = 0
        while (view := c.ask("GET /avatars/{id}", id=id))["state"] not in states:
            if view["percent"] >= last + 20:
                last = view["percent"]
                say(f"{last} %, example cost ₹{view['run']['inr']:,.0f}, " + ", ".join(f"{s['name']} {s['done']} of {s['total']}" for s in view["steps"][1:7] if s["total"]))
            time.sleep(0.1)
        return view

    try:
        id = c.ask("POST /avatars", {"name": "Practice", "voice_words": "calm, about 35"})["id"]
        photos = {p: (kit / f"photos/{p}.png").read_bytes() for p in UPLOAD}
        view = c.photos(id, photos | {"head_45_right": drawn((900, 900), 30)})
        say("Eight photos are uploaded. Real checks found: " + "; ".join(f"{p['text']}: {p['problem']}" for p in view["pictures"] if p["problem"]))
        c.photos(id, {"head_45_right": photos["head_45_right"]})
        c.ask("POST /avatars/{id}/check", {"place": "practice"}, id)
        view = follow(id, "first_yes", "failed")
        say(f"{view['notes'][-1]['say']} Made by the module: {sum(p['from'] == 'module' for p in view['pictures'])} pictures, {len(view['voices'])} voices.")
        c.ask("POST /avatars/{id}/approve", {"which": "first", "voice": "calm"}, id)
        say("First yes, with the voice “Calm”. Training on 6 practice GPUs with a limit of ₹1,000.")
        c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 1000}, id)
        view = follow(id, "stopped", "second_yes", "failed")
        say(f"{view['reason']} Example cost ₹{view['run']['inr']:,.0f}. A new limit: ₹2,000.")
        c.ask("POST /avatars/{id}/train", {"place": "practice", "gpus": 6, "limit_inr": 2000}, id)
        view = follow(id, "stopped", "second_yes", "failed")
        c.ask("POST /avatars/{id}/approve", {"which": "second"}, id)
        say(f"Second yes. The avatar is {c.ask('GET /avatars/{id}', id=id)['state']}: {len(view['movements'])} movements, {len(view['expressions'])} expressions. Really charged: ₹{view['inr']:.0f}.")
    finally:
        server.close()
        if not keep:
            shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main(*sys.argv[1:2])
