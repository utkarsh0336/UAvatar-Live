"""Talks to a service in the way the pages do, and compares every answer with the contract."""
from __future__ import annotations

import http.client
import io
import json
import time
from pathlib import Path

from PIL import Image

from ..lists import load
from ..names import UPLOAD
from ..service import first_contract as contract

CALLS = {c["call"]: c for c in contract.CONTRACT["calls"]}


class Refused(Exception):
    def __init__(self, status: int, say: str) -> None:
        super().__init__(f"{status}: {say}")
        self.status, self.say = status, say


class Client:
    used: set[str] = set()  # all calls that any test has made

    def __init__(self, port: int) -> None:
        self.port = port

    def ask(self, call: str, body=None, id: str = "", path: str = "", headers: dict | None = None):
        """`call` as in the contract, for example "POST /avatars/{id}/train". Bytes for files, None for an empty answer."""
        self.used.add(call)
        verb, address = call.split(" ")
        address = address.replace("{id}", id).replace("{path}", path)
        kind = {}
        if isinstance(body, dict):
            contract.check(CALLS[call]["send"], body)
            body, kind = json.dumps(body).encode(), {"Content-Type": "application/json"}
        elif body:
            body, kind = body
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            c.request("GET" if verb == "WS" else verb, address + (f"?avatar={id}" if id and "{id}" not in call else ""), body, kind | (headers or {}))
            answer = c.getresponse()
            data = answer.read()
        finally:
            c.close()
        if answer.headers["Content-Type"] != "application/json" or "/files/" in call and answer.status < 400:
            return data or None
        value = json.loads(data)
        if answer.status >= 400:
            contract.check("error", value)
            raise Refused(answer.status, value["error"])
        contract.check(CALLS[call]["answer"], value)
        return value

    def photos(self, id: str, files: dict[str, bytes]):
        return self.ask("POST /avatars/{id}/photos", form(files), id)

    def until(self, id: str, *states: str, seconds: float = 20) -> dict:
        """Waits until the avatar is in one of these states."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            view = self.ask("GET /avatars/{id}", id=id)
            if view["state"] in states:
                return view
            time.sleep(0.05)
        raise AssertionError(f"{id} is still {view['state']} ({view['percent']} %) after {seconds} s: {view['reason']} {view['notes'][-3:]}")

    def approved(self, photos: dict[str, bytes], name: str = "Noor") -> str:
        """A new avatar up to the first yes."""
        id = self.ask("POST /avatars", {"name": name, "look": "woman"})["id"]
        self.photos(id, photos)
        self.ask("POST /avatars/{id}/check", {}, id)
        self.until(id, "first_yes")
        self.ask("POST /avatars/{id}/approve", {"which": "first", "voice": "calm"}, id)
        return id


def form(files: dict[str, bytes], fields: dict[str, str] | None = None) -> tuple[bytes, dict]:
    border = "----a-border-that-is-in-no-file"
    out = b"".join(f'--{border}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (fields or {}).items())
    for name, data in files.items():
        out += f'--{border}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + data + b"\r\n"
    return out + f"--{border}--\r\n".encode(), {"Content-Type": f"multipart/form-data; boundary={border}"}


def private_folder(data: Path) -> Path:
    """What the start of the service looks for in the private folder, as small files: on GitHub there is no kit."""
    from ..contract import Lesson
    for sound in Lesson(**load("sample_lesson")).sounds():
        (data / "practice" / sound).parent.mkdir(parents=True, exist_ok=True)
        (data / "practice" / sound).write_bytes(b"a sound")
    return data


def drawn(size=(1100, 1100), light=170, kind="JPEG", **save) -> bytes:
    """A plain picture. It has no face: on a device with the face finder only photos from the kit pass that check."""
    out = io.BytesIO()
    Image.new("RGB", size, (light, light, light)).save(out, kind, **save)
    return out.getvalue()
