"""The door to module 1, the Avatar Trainer (trainer/contract/openapi.json). The browser never talks to it: only this file does, after the school has asked who it is.

    door().avatar("eitan")

STUDIO_TRAINER is the address of its service, by default the one of `python -m trainer` on this PC. "stand-in" gives a small copy of its calls without pictures,
models or a GPU: for the tests, and labelled as practice wherever it is shown.
"""
from __future__ import annotations

import io
import os
import re
import secrets
import struct
import threading
import wave
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, BinaryIO, Protocol

import httpx

from school.problems import Refused

type Upload = tuple[str, BinaryIO, str]  # name of the file, its content, its type

# Module 1's own sentences that the pages can show in the language of the user (problem.<code>). Every other sentence comes through as module 1 says it, in English.
KNOWN = [
    (r"not the name of the avatar", "wrong_name"),
    (r"consent form|signed form", "no_consent"),
    (r"photo from the front", "no_front"),
    (r"choose one|listen to the four voices", "no_voice"),
    (r"too large|at most \d+ MB", "too_large"),
    (r"not a photo|cannot be read|PDF or a picture", "no_picture"),
    (r"photos at most|send at most|too much at once", "too_many_pictures"),
    (r"enter a name", "no_name"),
    (r"there already", "photo_twice"),
    (r"stand-ins from practice mode", "practice_only"),
    (r"Take another photo or leave it out", "photo_bad"),
    (r"trained with the photos|your own photos?\b", "photos_fixed"),
    (r"rented machines", "not_rented"),
    (r"file of this avatar open", "file_open"),
    (r"does not exist", "no_file"),
]
"""Module 1's sentences are for its own English pages. Each one becomes a code, so the studio's pages say it in the person's language (problem.<code>);
what has no code of its own gets one by its status, and its English never reaches a page."""
BY_STATUS = {404: "no_file", 409: "trainer_state", 413: "too_large"}


class Trainer(Protocol):
    practice: bool

    def avatars(self) -> list[dict]: ...
    def avatar(self, id: str) -> dict: ...
    def create(self, name: str, person: str, look: str, voice_words: str, rented: bool, consent: Upload | None) -> dict: ...
    def change(self, id: str, **fields: str) -> dict: ...
    def delete(self, id: str, name: str) -> None: ...
    def photos(self, id: str, files: list[Upload]) -> list[dict]: ...
    def delete_photo(self, id: str, photo: str) -> dict: ...
    def move_photo(self, id: str, photo: str, place: str) -> dict: ...
    def run(self, id: str, what: str, body: dict) -> dict: ...
    def file(self, id: str, path: str, range: str = "") -> tuple[int, dict[str, str], Iterator[bytes]]: ...


def door() -> Trainer:
    where = os.environ.get("STUDIO_TRAINER") or f"http://127.0.0.1:{os.environ.get('TRAINER_PORT') or 8788}"
    return StandIn.one() if where == "stand-in" else Http(where)


def away(no: Refused) -> bool:
    """Module 1 does not run (503), or its service made a mistake (502): nothing about the avatar. A page that only opens then says so and shows what the school knows."""
    return no.status >= 500


def said(status: int, problem: dict) -> Refused:
    say = str(problem.get("say") or f"The avatar trainer answers {status}.")
    code = "too_large" if status == 413 else next((c for pattern, c in KNOWN if re.search(pattern, say, re.I)), BY_STATUS.get(status, "trainer_refused"))
    return Refused(status if 400 <= status < 500 else 502, say, code=code)


def _nobody() -> Refused:
    return Refused(503, "The avatar trainer (module 1) does not answer.", "Start it with python -m trainer. Then try again.", code="no_trainer")


class Http:
    """The service of module 1 on this PC. It listens only on 127.0.0.1 and takes calls without an Origin, as a program sends them."""

    practice = False

    def __init__(self, where: str) -> None:
        self.where = where
        # On the same PC a service that runs takes the line at once. Windows tries a port where nobody listens for two seconds: a page would wait that long to say so.
        self.patience = httpx.Timeout(60, connect=0.5 if httpx.URL(where).host in ("127.0.0.1", "localhost", "::1") else 3)

    def _call(self, method: str, path: str, **send: Any) -> Any:
        try:
            with httpx.Client(base_url=self.where, timeout=self.patience) as c:
                answer = c.request(method, path, **send)
        except httpx.HTTPError:
            raise _nobody() from None
        if answer.status_code >= 400:
            try:
                raise said(answer.status_code, answer.json())
            except ValueError:
                raise said(answer.status_code, {}) from None
        try:
            return None if answer.status_code == 204 else answer.json()
        except ValueError:  # another program has the port: it is not module 1
            raise _nobody() from None

    def avatars(self) -> list[dict]:
        return self._call("GET", "/avatars")

    def avatar(self, id: str) -> dict:
        return self._call("GET", f"/avatars/{id}")

    def create(self, name: str, person: str, look: str, voice_words: str, rented: bool, consent: Upload | None) -> dict:
        form = {"name": name, "person": person, "look": look, "voice_words": voice_words, "rented": str(rented).lower()}
        return self._call("POST", "/avatars", data=form, files={"consent": consent} if consent else None)

    def change(self, id: str, **fields: str) -> dict:
        return self._call("PATCH", f"/avatars/{id}", data=fields)

    def delete(self, id: str, name: str) -> None:
        self._call("DELETE", f"/avatars/{id}", json={"name": name})

    def photos(self, id: str, files: list[Upload]) -> list[dict]:
        return self._call("POST", f"/avatars/{id}/photos", data={"place": ""}, files=[("files", f) for f in files])

    def delete_photo(self, id: str, photo: str) -> dict:
        return self._call("DELETE", f"/avatars/{id}/photos/{photo}")

    def move_photo(self, id: str, photo: str, place: str) -> dict:
        return self._call("PATCH", f"/avatars/{id}/photos/{photo}", json={"place": place})

    def run(self, id: str, what: str, body: dict) -> dict:
        return self._call("POST", f"/avatars/{id}/{what}", json=body)

    def file(self, id: str, path: str, range: str = "") -> tuple[int, dict[str, str], Iterator[bytes]]:
        client = httpx.Client(base_url=self.where, timeout=self.patience)
        try:
            answer = client.send(client.build_request("GET", f"/avatars/{id}/files/{path}", headers={"Range": range} if range else {}), stream=True)
        except httpx.HTTPError:
            client.close()
            raise _nobody() from None
        if answer.status_code >= 400:
            answer.read()
            client.close()
            raise Refused(404, "This file does not exist.", code="no_file")
        kept = {k: v for k, v in answer.headers.items() if k.lower() in ("content-type", "content-length", "content-range", "accept-ranges")}

        def pieces() -> Iterator[bytes]:
            try:
                yield from answer.iter_bytes(65536)
            finally:
                answer.close()
                client.close()

        return answer.status_code, kept, pieces()


# --- the stand-in: only what the studio uses, in the form of the contract ---
PARTS = [("pictures", "first"), ("voices", "first"), ("look", "second"), ("movements", "second"), ("expressions", "second"), ("voice", "second"), ("writing", "second"), ("questions", "second")]
VOICES = {"calm": "A calm, warm voice", "british": "A British voice", "lively": "A lively voice", "soft": "A soft voice"}
PLACES = ["head_front", "head_45_left", "head_45_right", "head_90_left", "head_90_right", "head_back", "body_front", "body_back"]


def _sound() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", 0) for _ in range(800)))
    return out.getvalue()


def _png() -> bytes:
    return bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000" "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


class StandIn:
    """Module 1 without pictures, models and GPU. Everything it makes is labelled practice. One for the whole program, so that the tests see the same."""

    practice = True
    _one: StandIn | None = None
    _lock = threading.Lock()

    @classmethod
    def one(cls) -> StandIn:
        with cls._lock:
            cls._one = cls._one or cls()
            return cls._one

    def __init__(self) -> None:
        self.kept: dict[str, dict] = {}
        self.files: dict[tuple[str, str], bytes] = {}
        self.consent: dict[str, bytes] = {}
        self.sample()

    def sample(self) -> None:
        a = self._new("eitan", "Eitan", "ai", "man", "", False)
        a["example"] = True
        for place in PLACES:
            self.files[("eitan", f"photos/{place}.png")] = _png()
            a["photos"].append({"id": place, "place": place, "by_me": True, "file": f"photos/{place}.png", "size": [1024, 1024], "checks": [], "problem": ""})

    def _new(self, id: str, name: str, person: str, look: str, voice_words: str, rented: bool) -> dict:
        now = datetime.now(UTC).isoformat()
        a = {"id": id, "name": name, "state": "draft", "percent": 0, "face": "", "changed": now, "practice": True, "example": False, "person": person, "look": look,
             "voice_words": voice_words, "voice": "", "consent": None, "yes": {"first": None, "second": None}, "problem": None, "progress": None, "created": now,
             "parts": [{"id": p, "name": p.title(), "at": at, "state": "waiting", "word": ""} for p, at in PARTS], "photos": [], "pictures": [], "voices": [],
             "poses": [], "movements": [], "expressions": [], "others": [], "costs": [], "steps": []}
        self.kept[id] = a
        return a

    def _get(self, id: str) -> dict:
        if id not in self.kept:
            raise Refused(404, "This avatar does not exist.")
        return self.kept[id]

    def avatars(self) -> list[dict]:
        return [{k: a[k] for k in ("id", "name", "state", "percent", "face", "changed", "practice", "example")} for a in self.kept.values()]

    def avatar(self, id: str) -> dict:
        return self._get(id)

    def create(self, name: str, person: str, look: str, voice_words: str, rented: bool, consent: Upload | None) -> dict:
        id = f"{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:30] or 'avatar'}-{secrets.token_hex(2)}"
        a = self._new(id, name, person, look, voice_words, rented)
        if consent:
            self.consent[id] = consent[1].read()
            a["consent"] = {"file": "consent/form.pdf", "at": a["created"], "rented": rented}
        return a

    def change(self, id: str, **fields: str) -> dict:
        a = self._get(id)
        a.update({k: v for k, v in fields.items() if k in ("name", "voice_words")})
        return a

    def delete(self, id: str, name: str) -> None:
        if self._get(id)["name"] != name:
            raise Refused(409, "This is not the name of the avatar. Type it exactly, then everything of it is deleted.", code="wrong_name")
        del self.kept[id]
        self.consent.pop(id, None)
        for key in [k for k in self.files if k[0] == id]:
            del self.files[key]

    def photos(self, id: str, files: list[Upload]) -> list[dict]:
        a, came = self._get(id), []
        if a["person"] == "real" and not a["consent"]:
            raise Refused(409, "First add the signed consent form. Without it no photo of a real person is stored.", code="no_consent")
        for name, content, _ in files:
            data, place = content.read(), next((p for p in PLACES if p in name), "")
            if not data.startswith(b"\x89PNG") and not data.startswith(b"\xff\xd8"):
                came.append({"file": name, "photo": None, "problem": "This is not a photo."})
                continue
            photo = {"id": secrets.token_hex(4), "place": place, "by_me": True, "file": f"photos/{secrets.token_hex(4)}.png", "size": [1024, 1024], "checks": [{"name": "size", "ok": True}], "problem": ""}
            self.files[(id, photo["file"])] = data
            a["photos"].append(photo)
            came.append({"file": name, "photo": photo, "problem": ""})
        a["face"] = next((p["file"] for p in a["photos"] if p["place"] == "head_front"), a["face"])
        return came

    def delete_photo(self, id: str, photo: str) -> dict:
        a = self._get(id)
        a["photos"] = [p for p in a["photos"] if p["id"] != photo]
        return a

    def move_photo(self, id: str, photo: str, place: str) -> dict:
        a = self._get(id)
        for p in a["photos"]:
            if p["id"] == photo:
                p["place"], p["by_me"] = place, True
        a["face"] = next((p["file"] for p in a["photos"] if p["place"] == "head_front"), a["face"])
        return a

    def run(self, id: str, what: str, body: dict) -> dict:
        """Practice makes everything at once, so the tests do not wait."""
        a = self._get(id)
        if what == "check":
            if not any(p["place"] == "head_front" for p in a["photos"]):
                raise Refused(409, "A photo from the front is needed.", code="no_front")
            a["pictures"] = [{"id": p, "name": p, "state": "done", "file": f"pictures/{p}.png", "practice": True, "by_me": False} for p in PLACES]
            a["voices"] = [{"id": v, "name": v.title(), "about": about, "says": "Hello, class.", "state": "done", "file": f"voices/{v}/voice.wav", "practice": True} for v, about in VOICES.items()]
            for f in [*a["pictures"], *a["voices"]]:
                self.files[(id, f["file"])] = _sound() if f["file"].endswith(".wav") else _png()
            a["state"], a["percent"] = "first_yes", 100
        elif what == "approve" and body["which"] == "first":
            if body.get("voice") not in VOICES:
                raise Refused(409, "First listen to the four voices and choose one.", code="no_voice")
            a["voice"], a["yes"]["first"] = body["voice"], datetime.now(UTC).isoformat()
        elif what == "train":
            a["poses"] = [{"id": "ready", "name": "Ready", "state": "done", "file": "poses/ready.png", "practice": True}]
            a["movements"] = [{"id": "talk_open", "name": "Talking", "group": "Talking", "seconds": 5, "state": "done", "file": "clips/talk_open.mp4", "preview": "clips/talk_open.webp", "practice": True}]
            a["others"] = [{"id": "voice_test", "name": "Voice test", "state": "done", "file": "voice/test/voice.wav", "practice": True}]
            for f in ("poses/ready.png", "clips/talk_open.mp4", "clips/talk_open.webp", "voice/test/voice.wav"):
                self.files[(id, f)] = _sound() if f.endswith(".wav") else _png()
            a["state"] = "second_yes"
        elif what == "verdict":
            part = next(p for p in a["parts"] if p["id"] == body["part"])
            part["word"] = body["word"]
            if body["word"] == "again" and body.get("start", True):
                part["word"], a["state"] = "", "second_yes"
        elif what == "approve" and body["which"] == "second":
            if any(p["word"] != "good" for p in a["parts"] if p["at"] == "second"):
                raise Refused(409, "First judge all six parts.")
            a["state"], a["yes"]["second"] = "ready", datetime.now(UTC).isoformat()
        elif what in ("stop", "go-on"):
            pass
        else:
            raise Refused(404, "There is no such call.")
        a["changed"] = datetime.now(UTC).isoformat()
        return a

    def file(self, id: str, path: str, range: str = "") -> tuple[int, dict[str, str], Iterator[bytes]]:
        data = self.files.get((id, path))
        if data is None or path.lower().startswith("consent/"):
            raise Refused(404, "This file does not exist.", code="no_file")
        kind = "audio/wav" if path.endswith(".wav") else "video/mp4" if path.endswith(".mp4") else "image/png"
        return 200, {"content-type": kind, "content-length": str(len(data))}, iter([data])
