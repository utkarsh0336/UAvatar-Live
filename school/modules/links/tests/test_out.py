"""The one door to other programs (out.py): no address inside our own network, no redirect, no endless answer, nothing of a question in the log."""
from __future__ import annotations

import logging
import socket
import time

import pytest

from school.modules.links import out
from school.modules.links.stands import Said, as_json, serve


class Plays:
    """Another program that behaves as the test wants."""
    def __init__(self, *said: Said) -> None:
        self.said, self.asked = list(said), []

    def answer(self, method, path, query, headers, body) -> Said:
        self.asked.append((method, path, query, headers, body))
        return self.said.pop(0) if len(self.said) > 1 else self.said[0]


def no(code: str, *args, **kwargs) -> out.NoAnswer:
    with pytest.raises(out.NoAnswer) as e:
        out.ask(*args, **kwargs)
    assert e.value.code == code, (e.value.code, args)
    return e.value


def test_an_answer_comes_back():
    with serve(stand := Plays(as_json({"a": "ש"}))) as at:
        assert out.ask("POST", f"{at}/x?y=1", token="t", body={"b": 2}).json() == {"a": "ש"}
    method, path, query, headers, body = stand.asked[0]
    assert (method, path, query, body) == ("POST", "/x", {"y": "1"}, b'{"b": 2}') and headers["authorization"] == "Bearer t"


INSIDE = ["127.0.0.1", "127.8.8.8", "0.0.0.0", "10.1.2.3", "172.16.0.9", "172.31.255.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "224.0.0.1", "240.0.0.1", "255.255.255.255", "192.0.2.5", "198.18.0.1",
          "::1", "::", "fe80::1", "fe80::1%eth0", "fc00::1", "fd12:3456::1", "ff02::1", "2001:db8::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1", "::127.0.0.1", "2002:7f00:1::", "2002:a00:1::1", "64:ff9b::7f00:1", "64:ff9b::a9fe:a9fe",
          "64:ff9b:1::1", "not a number", ""]


def test_which_numbers_everybody_can_reach():
    for number in INSIDE:
        assert not out.open_to_all(number), number
    for number in ("93.184.215.14", "8.8.8.8", "2606:4700::1111", "::ffff:8.8.8.8", "64:ff9b::808:808"):
        assert out.open_to_all(number), number


@pytest.mark.parametrize("address, code", [
    ("http://sis.example.org/x", "no_https"), ("ftp://sis.example.org/x", "no_https"), ("file:///etc/passwd", "no_https"), ("//sis.example.org", "no_https"), ("sis.example.org", "no_https"), ("https://", "bad_address"),
    ("https://10.0.0.1/", "bad_address"), ("https://2130706433/", "bad_address"), ("https://0x7f.1/", "bad_address"), ("https://[::1]/", "bad_address"), ("https://intranet/", "bad_address"), ("https://user:pw@sis.example.org/", "bad_address"),
    ("https://sis.example.org:22/", "bad_address"), ("https://sis.example.org:99999/", "bad_address"), ("https://sis.example.org/a b", "bad_address"), ("https://sis.example.org\\@127.0.0.1/", "bad_address"),
    ("https://sis.example.org/\r\nHost: x", "bad_address"), ("https://sïs.example.org/", "bad_address"), ("https://sis.example.org/#x", "bad_address"), ("https://" + "a" * 2000 + ".org", "bad_address"),
    ("http://127.0.0.2/", "no_https"), ("http://127.0.0.1.example.org/", "no_https")])
def test_strange_addresses(address, code):
    no(code, "GET", address)


def test_a_name_that_leads_inside(monkeypatch):
    """Whatever a name looks like, where it leads counts; and if only one of its numbers is inside, none is asked."""
    asked = []
    monkeypatch.setattr(socket, "create_connection", lambda where, *a, **k: asked.append(where) or (_ for _ in ()).throw(OSError("no line in a test")))
    for numbers in (["127.0.0.1"], ["10.0.0.5"], ["169.254.169.254"], ["93.184.215.14", "192.168.0.1"], ["::1"], []):
        monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **k: [(socket.AF_INET, 1, 6, "", (n, port)) for n in numbers])
        no("inside", "GET", "https://sis.example.org/lists")
    assert asked == []
    # a name that leads outside is asked at exactly the number that was looked at, never by its name a second time
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **k: [(socket.AF_INET, 1, 6, "", ("93.184.215.14", port))])
    no("no_line", "GET", "https://sis.example.org/lists")
    assert asked == [("93.184.215.14", 443)]


def test_a_server_never_asks_itself(monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with serve(Plays(as_json({}))) as at:
        no("no_https", "GET", at)
        no("bad_address", "GET", at.replace("http:", "https:"))
        no("bad_address", "GET", "https://localhost/")


def test_no_redirect_is_followed():
    with serve(inner := Plays(as_json({"secret": 1}))) as inside, serve(Plays(Said(302, b"", {"Location": inside}), Said(307, b"", {"Location": "http://169.254.169.254/"}))) as at:
        no("redirect", "GET", at)
        no("redirect", "POST", at, body={})
    assert inner.asked == []


def test_an_answer_has_an_end():
    with serve(Plays(Said(200, b"x" * 5000))) as at:
        no("too_large", "GET", at, most=4999)
        assert len(out.ask("GET", at, most=5000).body) == 5000
    with serve(Plays(Said(200, b"x" * 50, {"Content-Length": str(10 ** 12)}))) as at:
        no("too_large", "GET", at)
    with serve(Plays(Said(200, b"\x1f\x8b", {"Content-Encoding": "gzip"}))) as at:
        no("strange", "GET", at)


def test_a_slow_answer_ends_too():
    """One byte in a while: each of them comes in time, and yet the whole has an end."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)

        def drip() -> None:
            line, _ = s.accept()
            try:
                line.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
                for _ in range(100):
                    line.sendall(b"x")
                    time.sleep(0.1)
            except OSError:
                pass

        import threading
        threading.Thread(target=drip, daemon=True).start()
        began = time.monotonic()
        no("too_slow", "GET", f"http://127.0.0.1:{s.getsockname()[1]}/", seconds=0.8)
        assert time.monotonic() - began < 3


def test_what_no_answer_says_and_what_stands_in_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    with serve(Plays(Said(401, b"the secret is hunter2"), Said(500, b"hunter2"), Said(200, b"<html>hunter2"))) as at:
        for code, call in (("not_let_in", {"token": "hunter2"}), ("said_no", {"form": {"client_secret": "hunter2"}})):
            e = no(code, "POST", f"{at}/people/Noa?token=hunter2", **call)
            assert "hunter2" not in f"{e!r} {e}" and "Noa" not in str(e)
        answer = out.ask("GET", f"{at}/?token=hunter2")
        assert "hunter2" not in repr(answer)
        with pytest.raises(out.NoAnswer):
            answer.json()
    assert caplog.text and "hunter2" not in caplog.text and "Noa" not in caplog.text


def test_pages_stay_at_the_first_server():
    pages = {"https://a.example.org/1": ([1], "https://a.example.org/2"), "https://a.example.org/2": ([2], "")}
    assert out.many("https://a.example.org/1", pages.__getitem__, 10) == [1, 2]
    for strange in ("https://b.example.org/2", "http://a.example.org/2", "https://a.example.org:8443/2", "https://a.example.org/1"):
        with pytest.raises(out.NoAnswer):
            out.many("https://a.example.org/1", {"https://a.example.org/1": ([1], strange)}.__getitem__, 10)
    with pytest.raises(out.NoAnswer) as e:
        out.many("https://a.example.org/1", lambda a: ([1] * 6, a + "0"), 10)
    assert e.value.code == "too_many"
