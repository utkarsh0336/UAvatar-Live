"""The watchman (watcher.py) against a website of the test with a certificate of its own, folders with copies, and a mail server that is only a socket."""
from __future__ import annotations

import http.server
import json
import shutil
import socketserver
import ssl
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import watcher  # noqa: E402

NOW = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)


class Website:
    def __init__(self, folder: Path, days: int = 90) -> None:
        self.status, self.page, self.sends_away = 200, b'<div id="root"></div>', True
        key, cert = folder / "key.pem", folder / "cert.pem"
        subprocess.run([shutil.which("openssl"), "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", str(key), "-out", str(cert), "-days", str(days),
                        "-subj", "//CN=localhost" if sys.platform == "win32" else "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
        outer = self

        class Safe(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: ANN202, N802
                self.send_response(outer.status)
                self.end_headers()
                self.wfile.write(b'{"ok": true}' if "health" in self.path else outer.page)

            def log_message(self, *_): ...

        class Plain(Safe):
            def do_GET(self):  # noqa: ANN202, N802
                self.send_response(308 if outer.sends_away else 200)
                if outer.sends_away:
                    self.send_header("Location", "https://localhost/")
                self.end_headers()

        self.servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), Safe), http.server.ThreadingHTTPServer(("127.0.0.1", 0), Plain)]
        its = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        its.load_cert_chain(cert, key)
        self.servers[0].socket = its.wrap_socket(self.servers[0].socket, server_side=True)
        for s in self.servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()
        self.ports = tuple(s.server_address[1] for s in self.servers)
        self.trusts = ssl.create_default_context(cafile=str(cert))

    def close(self) -> None:
        for s in self.servers:
            s.shutdown()
            s.server_close()


@pytest.fixture
def website(tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("openssl is not here")
    made = Website(tmp_path)
    yield made
    made.close()


@pytest.fixture
def post():
    """A mail server that takes everything and knows no encryption."""
    came = []

    class One(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            say = lambda text: self.wfile.write(text.encode() + b"\r\n")
            say("220 here")
            while line := self.rfile.readline().decode().strip():
                word = line.split()[0].upper()
                if word == "DATA":
                    say("354 go on")
                    text = b""
                    while (part := self.rfile.readline()) != b".\r\n":
                        text += part
                    came.append(text.decode())
                say("221 bye" if word == "QUIT" else "250 ok")
                if word == "QUIT":
                    return
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), One)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], came
    server.shutdown()
    server.server_close()


def wrong(state: dict) -> set[str]:
    return {n for n, t in state["things"].items() if t["wrong"]}


def test_well_then_ill_then_well(website):
    look = lambda before, at=NOW: watcher.look({"host": "localhost"}, before, at, tls=website.trusts, ports=website.ports)
    state, changes = look({})
    assert changes == [] and set(state["things"]) == {"service", "pages", "certificate", "only https"} and wrong(state) == set()
    website.status = 502
    for n in range(1, watcher.LOOKS + 1):
        state, changes = look(state)
        assert bool(changes) == (n == watcher.LOOKS), "one lost answer wakes nobody up"
    assert wrong(state) == {"service", "pages"} and state["things"]["service"]["urgent"] and "502" in changes[0]
    website.status = 200
    state, changes = look(state, NOW + timedelta(minutes=5))
    assert wrong(state) == set() and len(changes) == 2 and "wrong since 2027-01-02 12:00" in changes[0]


def test_http_certificate_and_a_foreign_page(website):
    website.sends_away, website.page = False, b"<h1>Parked</h1>"
    found = watcher.website("localhost", website.trusts, website.ports)
    assert "is not sent to https" in found["only https"] and found["pages"] == "answers with something else" and found["service"] == ""
    assert "is not valid" in watcher.website("localhost", ssl.create_default_context(), website.ports)["certificate"], "a certificate that nobody knows"
    website.close()
    assert "does not answer" in watcher.website("localhost", website.trusts, website.ports)["service"]


def test_the_days_of_the_certificate(tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("openssl is not here")
    for days, now in ((15, False), (3, True)):
        site = Website(tmp_path, days)
        state, changes = watcher.look({"host": "localhost"}, {}, NOW, tls=site.trusts, ports=site.ports)
        site.close()
        assert changes and changes[0].startswith("certificate: ends in") and state["things"]["certificate"]["urgent"] is now


def test_the_disk_and_the_copies(tmp_path, monkeypatch):
    monkeypatch.setattr(watcher.shutil, "disk_usage", lambda path: shutil._ntuple_diskusage(100 * 2**30, 90 * 2**30, 10 * 2**30))
    settings = {"disks": ["/", ], "copies": str(tmp_path)}
    state, changes = watcher.look(settings, {}, NOW)
    assert wrong(state) == {"disk /", "last copy", "proof of a copy"} and "only 10.0 GB are free (10%)" in changes[0]
    assert not state["things"]["disk /"]["urgent"] and state["things"]["last copy"]["urgent"]
    (tmp_path / "copies/2027-01-02T0200Z").mkdir(parents=True)
    (tmp_path / "copies/2027-01-02T0200Z/copy.json").write_text(json.dumps({"made_at": (NOW - timedelta(hours=10)).isoformat()}), "utf-8")
    (tmp_path / "copies/half").mkdir()  # not finished: it has no such file, and does not count
    (tmp_path / "proof.json").write_text(json.dumps({"proven_at": (NOW - timedelta(days=12)).isoformat()}), "utf-8")
    state, _ = watcher.look(settings, state, NOW)
    assert wrong(state) == {"disk /", "proof of a copy"} and "288 hours old" in state["things"]["proof of a copy"]["text"]
    state, _ = watcher.look(settings, state, NOW + timedelta(hours=20))
    assert "last copy" in wrong(state)


def test_it_tells_through_files_and_by_mail_only_when_asked(tmp_path, post):
    port, came = post
    settings = {"copies": str(tmp_path / "none"), "tell": str(tmp_path / "tell")}
    assert watcher.once(settings) is False and came == []
    assert json.loads((tmp_path / "tell/state.json").read_text("utf-8"))["things"]["last copy"]["wrong"] and "last copy" in (tmp_path / "tell/changes.log").read_text("utf-8")
    shutil.rmtree(tmp_path / "tell")
    with_mail = settings | {"mail": {"to": ["somebody@example.com"], "server": "127.0.0.1", "port": port}}
    watcher.once(with_mail)
    assert len(came) == 1 and "please look now" in came[0] and "last copy: was never made" in came[0]
    watcher.once(with_mail)
    assert len(came) == 1, "the same again is no news"
    state = json.loads((tmp_path / "tell/state.json").read_text("utf-8"))
    state["told_at"] = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    (tmp_path / "tell/state.json").write_text(json.dumps(state), "utf-8")
    watcher.once(with_mail)
    assert len(came) == 2, "but once a day it is said again"


def test_a_mail_that_cannot_go_waits_and_no_password_goes_without_encryption(tmp_path, post):
    port, came = post
    (tmp_path / "word").write_text("practice", "utf-8")
    settings = {"copies": str(tmp_path / "none"), "tell": str(tmp_path / "tell"), "mail": {"to": ["somebody@example.com"], "server": "127.0.0.1", "port": port, "user": "u", "password_file": str(tmp_path / "word")}}
    watcher.once(settings)
    state = json.loads((tmp_path / "tell/state.json").read_text("utf-8"))
    assert came == [] and len(state["not_told"]) == 2 and "could not be sent" in state["mail"]
    del settings["mail"]["password_file"]
    watcher.once(settings)
    assert len(came) == 1 and "proof of a copy" in came[0]
