"""The headers of a server and the list of what it lacks (docs/school/security/SERVER.md)."""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest

from school import __main__ as command
from school import db, settings

KEY = base64.b64encode(b"k" * 32).decode()


@pytest.fixture
def server(monkeypatch, tmp_path):
    """Everything that a server needs, with keys that are none."""
    for name, value in {"SCHOOL_LIVE": "1", "SCHOOL_HOST": "school.example.com", "SCHOOL_PROXY": "10.0.0.2", "UAVATAR_SCHOOL_DATA": str(tmp_path), "SCHOOL_BACKUP": str(tmp_path / "second"),
                        "SCHOOL_DATABASE": "postgresql://school_service@127.0.0.1/postgres", "SCHOOL_FILE_KEY": KEY, "SCHOOL_BACKUP_KEY": KEY, "SCHOOL_MARK_KEY": KEY, "SCHOOL_KEY": KEY}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("SCHOOL_DATABASE_OWNER", raising=False)
    tmp_path.chmod(0o700)
    return monkeypatch


def test_the_pages_get_a_policy_that_lets_nothing_strange_in(monkeypatch):
    monkeypatch.delenv("SCHOOL_LIVE", raising=False)
    heads = settings.page_headers()
    policy = {p.split()[0]: p.split()[1:] for p in heads["Content-Security-Policy"].split("; ")}
    assert policy["default-src"] == ["'self'"] and policy["object-src"] == policy["base-uri"] == policy["frame-ancestors"] == ["'none'"]
    assert "'unsafe-inline'" not in policy["script-src"] and "'unsafe-eval'" not in policy["script-src"]
    assert not any("//" in word or word == "*" for words in policy.values() for word in words), "no address of anybody else"
    line = "performance.setResourceTimingBufferSize?.(3000);"  # the only script that stands in the page itself
    page = (settings.REPO / "frontend/school.html").read_text("utf-8")
    assert f"<script>{line}</script>" in page and page.count("<script>") == 1
    assert f"'sha256-{base64.b64encode(hashlib.sha256(line.encode()).digest()).decode()}'" in policy["script-src"]
    assert "Strict-Transport-Security" not in heads, "a PC has no https"
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert settings.page_headers()["Strict-Transport-Security"] == settings.call_headers()["Strict-Transport-Security"] == "max-age=31536000"


def test_every_answer_has_its_headers(client, as_):
    for path, who in (("/health", ""), ("/me", "teacher@haifa"), ("/nothing/here", ""), ("/me", "")):
        answer = client.get(path, headers=as_(who) if who else {})
        assert answer.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'" and answer.headers["cache-control"] == "no-store", path
        assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["cross-origin-resource-policy"] == "same-origin"
    assert "content-security-policy" not in client.get("/docs").headers, "the list of the calls on a PC takes its look from elsewhere"


def test_a_server_answers_only_under_its_own_name(client, monkeypatch):
    monkeypatch.setenv("SCHOOL_HOST", "school.example.com")
    assert client.get("/me", headers={"host": "evil.example"}).status_code == 401, "a PC takes every name"
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    strange = client.get("/me", headers={"host": "evil.example"})
    assert (strange.status_code, strange.json()["code"]) == (421, "wrong_address")
    assert client.get("/me", headers={"host": "School.Example.com"}).status_code == 401
    assert client.get("/health", headers={"host": "127.0.0.1:8900"}).status_code == 200, "the watchman of the machine itself"


def test_what_a_server_lacks(server, tmp_path, capsys):
    assert settings.missing() == [] and command._server([]) == 0
    assert "Content-Security-Policy" in capsys.readouterr().out
    for name in ("SCHOOL_LIVE", "SCHOOL_HOST", "SCHOOL_PROXY", "UAVATAR_SCHOOL_DATA", "SCHOOL_BACKUP", "SCHOOL_DATABASE", "SCHOOL_FILE_KEY", "SCHOOL_MARK_KEY", "SCHOOL_KEY"):
        with server.context() as m:
            m.setenv(name, "")
            assert any(line.startswith(name) or f" {name}" in line for line in settings.missing()), name
    server.delenv("SCHOOL_BACKUP_KEY")
    assert settings.missing() == [], "the service does not need the key of the copies, so it does not get it"
    server.setenv("SCHOOL_FILE_KEY", "short-and-secret")
    assert command._server([]) == 1
    said = capsys.readouterr().out
    assert "SCHOOL_FILE_KEY" in said and "short-and-secret" not in said and KEY not in said, "it never shows a key"


def test_a_database_elsewhere_is_only_reached_sealed(server):
    for address, good in (("postgresql://school_service@db.example.com/school", False), ("postgresql://school_service@db.example.com/school?sslmode=require", False),
                          ("postgresql://school_service@db.example.com/school?sslmode=verify-full", True)):
        server.setenv("SCHOOL_DATABASE", address)
        assert (settings.missing() == []) is good, address
    server.setenv("SCHOOL_DATABASE_OWNER", "postgresql://postgres@127.0.0.1/postgres")
    assert any("SCHOOL_DATABASE_OWNER" in line for line in settings.missing()), "the service never knows the owner"


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the rights of a folder in another way")
def test_the_folder_is_closed_to_others(server, tmp_path):
    tmp_path.chmod(0o755)
    assert any("chmod 700" in line for line in settings.missing())


def test_a_server_starts_only_when_nothing_is_missing(server, database, tmp_path):
    """The real program, as a server starts it: with the login that owns nothing. No practice person gets in, and no other name is answered."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server.delenv("SCHOOL_DATABASE")  # the address of the tests' own database, not the invented one
    server.setenv("SCHOOL_DATABASE", db.address())
    server.setenv("SCHOOL_PORT", str(port))
    said = tmp_path / "said.txt"  # a file: a pipe that nobody empties would stop the service

    def start(**more: str) -> subprocess.Popen:
        with said.open("w") as out:
            return subprocess.Popen([sys.executable, "-X", "utf8", "-m", "school", "serve"], cwd=settings.REPO, env=os.environ | more, stdout=out, stderr=subprocess.STDOUT)

    refused = start(SCHOOL_BACKUP="")
    assert refused.wait(60) == 1 and "missing: SCHOOL_BACKUP" in said.read_text("utf-8")
    service = start()
    try:
        ask = lambda path, **heads: httpx.get(f"http://127.0.0.1:{port}{path}", headers={"Host": "school.example.com"} | heads, timeout=10)
        for _ in range(120):
            try:
                assert ask("/health").status_code == 200
                break
            except httpx.TransportError:
                assert service.poll() is None, said.read_text("utf-8")[-800:]
                time.sleep(0.5)
        else:
            raise AssertionError("it does not answer: " + said.read_text("utf-8")[-800:])
        assert ask("/me", **{"X-Stand-In": "admin@haifa"}).status_code == 401 and ask("/me", Host="127.0.0.1").status_code == 421
        assert ask("/people/ways").status_code == 200 and "haifa" not in ask("/people/ways").text
        assert ask("/health").headers["strict-transport-security"] and ask("/docs").status_code == 404
    finally:
        service.kill()
        service.wait()
