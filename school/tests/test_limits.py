"""The door for bodies (school/limits.py): 200 MB are refused at once, by nobody and by a student, and no file stays behind."""
from __future__ import annotations

import json
import tempfile
import time

import anyio
import pytest
import starlette.formparsers

from school import limits
from school.app import application
from school.problems import Refused

MB = 1024 * 1024
BIG = 200 * MB
BOUNDARY = "----uavatar"


def call(method: str, path: str, *, who: str = "", length: bool = True, kind: str = "application/json", head: bytes = b"", total: int = BIG, query: bytes = b"") -> dict:
    """Sends a body of `total` bytes in pieces of 1 MB, only as fast as the service reads them; tells what came back and how much was read."""
    app, read, out = application(), [0], {}
    pieces = [head] + [b"0" * MB] * ((total - len(head)) // MB)
    headers = [(b"host", b"127.0.0.1"), (b"content-type", kind.encode())]
    headers += [(b"content-length", str(sum(map(len, pieces))).encode())] if length else []
    headers += [(b"x-stand-in", who.encode())] if who else []
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
             "query_string": query, "root_path": "", "headers": headers, "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8907)}

    async def receive():
        if pieces:
            piece = pieces.pop(0)
            read[0] += len(piece)
            return {"type": "http.request", "body": piece, "more_body": bool(pieces)}
        await anyio.sleep_forever()

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] = out.get("body", b"") + message.get("body", b"")

    start = time.perf_counter()
    anyio.run(app, scope, receive, send)
    answer = json.loads(out["body"])
    return {"status": out["status"], "code": answer.get("code") if isinstance(answer, dict) else "", "answer": answer, "read": read[0], "seconds": time.perf_counter() - start}


def form(name: str = "a.pdf") -> tuple[str, bytes]:
    head = f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\nContent-Type: application/pdf\r\n\r\n%PDF-1.7\n'.encode()
    return f"multipart/form-data; boundary={BOUNDARY}", head


@pytest.fixture
def spooled(monkeypatch):
    """Every file that the reading of a form opens: afterwards all of them must be closed (closed means deleted)."""
    opened = []

    class Kept(tempfile.SpooledTemporaryFile):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            opened.append(self)

    monkeypatch.setattr(starlette.formparsers, "SpooledTemporaryFile", Kept)
    return opened


@pytest.mark.parametrize("length", [True, False], ids=["with Content-Length", "streamed"])
def test_nobody_sends_200_mb_of_files(database, spooled, length):
    kind, head = form()
    got = call("POST", "/languages/files", kind=kind, head=head, length=length)
    assert got["status"] in (401, 413) and got["read"] == 0, got
    assert got["status"] == (413 if length else 401), "the size first when it is said, else the sign-in, both before a byte is read"
    assert got["code"] == ("body_too_large" if length else "sign_in") and got["answer"]["say"] != "This cannot be read."
    assert got["seconds"] < 2 and not spooled


def test_a_student_sends_200_mb_of_files(database, spooled):
    kind, head = form()
    said = call("POST", "/languages/files", who="student1@haifa", kind=kind, head=head)
    assert said["status"] == 413 and said["code"] == "body_too_large" and said["read"] == 0 and said["seconds"] < 2, said
    streamed = call("POST", "/languages/files", who="student1@haifa", kind=kind, head=head, length=False)
    assert streamed["status"] == 413 and streamed["code"] == "body_too_large" and "30 MB" in streamed["answer"]["say"], streamed
    assert streamed["read"] <= 32 * MB, "refused as soon as the body grows beyond the 30 MB of the call"
    assert streamed["seconds"] < 10, streamed
    assert spooled and all(f.closed for f in spooled), "no file stays behind"


@pytest.mark.parametrize("who", ["", "student1@haifa"], ids=["nobody", "student"])
def test_200_mb_of_json(database, who):
    said = call("PUT", "/languages/mine", who=who)
    assert said["status"] == 413 and said["read"] == 0 and said["seconds"] < 2, said
    streamed = call("PUT", "/languages/mine", who=who, length=False)
    assert streamed["status"] == 413 and streamed["read"] <= 2 * MB and streamed["seconds"] < 2, streamed


def test_a_small_body_still_goes_through(database):
    got = call("PUT", "/languages/mine", who="student1@haifa", head=b'{"language": "xx"}', total=18)
    assert got["status"] == 422 and got["code"] == "wrong_input", "read and judged by the call itself"
    kind, head = form()
    tail = f"\r\n--{BOUNDARY}--\r\n".encode()
    got = call("POST", "/languages/files", who="student1@haifa", kind=kind, head=head + tail, total=len(head + tail))
    assert got["status"] == 200, got


def test_module_4_answers_itself_up_to_its_limit(database):
    got = call("POST", "/knowledge/admin/books", who="platform@uavatar", kind="application/pdf", total=62 * MB, query=b"title=x")
    assert got["status"] == 413 and got["read"] == 0, got
    got = call("POST", "/knowledge/admin/books", who="platform@uavatar", kind="application/pdf", total=62 * MB, query=b"title=x", length=False)
    assert got["status"] == 413 and got["read"] <= 61 * MB and "60 MB" in got["answer"]["say"], "its own words, before the door's limit"


def test_a_module_may_look_at_every_call_before_anything_else(client):
    """school.limits.LOOKS: also at a call that does not exist, and at one from a strange page. The answer of the look is the answer."""
    from school import limits
    from school.problems import Refused
    seen = []

    async def look(request):
        seen.append(request.url.path)
        return Refused(400, "Not like this.", code="looked") if request.url.query == "stop" else None

    limits.LOOKS.append(look)
    try:
        assert client.get("/health").status_code == 200
        for path in ("/health?stop", "/no/such/call?stop"):
            answer = client.get(path)
            assert answer.status_code == 400 and answer.json()["code"] == "looked"
        assert client.post("/me?stop", headers={"Origin": "http://strange.example"}).json()["code"] == "looked"
        assert seen == ["/health", "/health", "/no/such/call", "/me"]
    finally:
        limits.LOOKS.remove(look)


def test_who_is_turned_away_hears_why_also_with_a_file(database, monkeypatch):
    """A stopped school or a locked account (um/gate.py) answers a call with files like every other call, not with "This cannot be read."."""
    def stopped(request):
        raise Refused(403, "Your school is stopped.", code="school_stopped")

    monkeypatch.setattr(limits, "WAYS", [stopped])
    kind, head = form()
    got = call("POST", "/languages/files", kind=kind, head=head, length=False)
    assert (got["status"], got["code"], got["answer"]["say"], got["read"]) == (403, "school_stopped", "Your school is stopped.", 0), got
