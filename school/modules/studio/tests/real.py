"""The whole way with the REAL service of module 1 in practice mode, not its stand-in: about two minutes. Not a test of `python -m school test`, because it needs that service.

    python -m trainer                     (or its service alone, with TRAINER_PORT of your own)
    STUDIO_TRAINER=http://127.0.0.1:8788 python -m school.modules.studio.tests.real

It uses this session's own practice database and deletes everything it made at the end.
"""
from __future__ import annotations

import os
import sys
import time

from fastapi.testclient import TestClient

from school import db, demo
from school.app import application


def main() -> int:
    if not os.environ.get("STUDIO_TRAINER", "").startswith("http"):
        sys.exit("Set STUDIO_TRAINER to the address of module 1's service, for example http://127.0.0.1:8788")
    db.migrate()
    demo.build()
    client, me = TestClient(application(), raise_server_exceptions=True), {"X-Stand-In": "teacher@haifa"}
    said = lambda what, answer: print(f"{what:<34} {answer.status_code}  {round(time.time() - began, 1)} s", flush=True) or answer
    began = time.time()
    a = said("new avatar", client.post("/studio/avatars", headers=me, data={"name": "Real Probe", "language": "he", "person": "ai", "adult": "true", "look": "woman", "speed": "0.9"})).json()
    try:
        came = said("eight practice photos", client.post(f"/studio/avatars/{a['id']}/practice-photos", headers=me)).json()
        assert all(u["ok"] for u in came), came
        said("check: pictures and four voices", client.post(f"/studio/avatars/{a['id']}/check", headers=me))
        a = wait(client, me, a["id"], "checking")
        assert a["state"] == "first_yes" and len(a["voices"]) == 4, a["state"]
        a = said("choose the voice: first yes", client.post(f"/studio/avatars/{a['id']}/voice", headers=me, json={"voice": a["voices"][0]["id"]})).json()
        sound = said("hear it", client.get(f"/studio/avatars/{a['id']}/files/{a['sound']}", headers=me))
        assert sound.content[:4] == b"RIFF", sound.headers
        said("train in practice", client.post(f"/studio/avatars/{a['id']}/train", headers=me))
        a = wait(client, me, a["id"], "training")
        assert a["state"] == "second_yes" and a["clips"], a["state"]
        clip = said("a piece of a clip", client.get(f"/studio/avatars/{a['id']}/files/{a['clips'][0]['file']}", headers=me | {"Range": "bytes=0-99"}))
        assert clip.status_code == 206 and len(clip.content) == 100
        a = said("finish: ready", client.post(f"/studio/avatars/{a['id']}/finish", headers=me)).json()
        assert a["state"] == "ready", a["state"]
        print(f"ready: {len(a['pictures'])} pictures, {len(a['voices'])} voices, {len(a['poses'])} poses, {len(a['clips'])} clips shown, lessons {a['lessons']}")
    finally:
        gone = said("delete with all files", client.request("DELETE", f"/studio/avatars/{a['id']}", headers=me, json={"name": "Real Probe"}))
        assert gone.status_code == 204, gone.text
    print("Everything of it is gone in module 1 too." if all(x["name"] != "Real Probe" for x in __import__("httpx").get(os.environ["STUDIO_TRAINER"] + "/avatars").json()) else "MODULE 1 STILL HAS IT")
    return 0


def wait(client: TestClient, me: dict, id: str, while_: str) -> dict:
    for _ in range(600):
        a = client.get(f"/studio/avatars/{id}", headers=me).json()
        if a["state"] != while_:
            return a
        time.sleep(1)
    raise TimeoutError(while_)


if __name__ == "__main__":
    sys.exit(main())
