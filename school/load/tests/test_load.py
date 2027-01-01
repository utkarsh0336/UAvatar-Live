"""The load program itself: does it count rightly, does it never touch another computer, and does it do what the real pages do. The load is no test; it is run by hand."""
from __future__ import annotations

import asyncio
import json
import re

import pytest

from school.load import __main__ as load
from school.load import people, wire
from school.load.numbers import Book, at, table
from school.settings import REPO


def test_the_numbers():
    values = [float(n) for n in range(1, 101)]
    assert (at(values, 0.5), at(values, 0.95), at(values, 1.0), at([7.0], 0.95), at([], 0.5)) == (50.0, 95.0, 100.0, 7.0, 0.0)
    book = Book()
    for n in range(1, 101):
        book.note("a call", n / 1000, size=1024)
    book.note("a call", 0.001, "500")
    book.note("a line", 9)
    row = next(r for r in book.rows() if r["what"] == "a call")
    assert row == {"what": "a call", "n": 101, "middle": 50.0, "p95": 95.0, "most": 100.0, "wrong": {"500": 1}, "kilobytes": 100.0}, "a quick no is not a quick answer"
    assert book.all("a line") == {"n": 101, "middle": 50.0, "p95": 95.0, "most": 100.0, "wrong": 1}
    assert "| a call | 101 | 50 | 95 | 100 | 1× 500 |" in table(book.rows())


@pytest.mark.parametrize("words", [["--to", "https://school.example.com", "--people", "x"], ["--to", "https://school.example.com", "--people", "x", "--other-computer", "other.example.com"],
                                   ["--to", "ftp://127.0.0.1", "--people", "x"], ["--to", "http://127.0.0.1:9"], ["--students", "0"], ["--students", "99999"], ["--minutes", "0"]])
def test_no_other_computer_without_its_name_once_more(words, capsys):
    with pytest.raises(SystemExit):
        load.wanted(words)
    capsys.readouterr()


def test_what_may_be_loaded():
    assert load.wanted([]).students == 30
    assert load.wanted(["--to", "http://127.0.0.1:9401", "--people", "x"]).to
    assert load.wanted(["--to", "https://school.example.com", "--people", "x", "--other-computer", "school.example.com"]).to


def test_it_does_not_begin_without_memory(monkeypatch, capsys):
    monkeypatch.setattr(load, "free", lambda: 2.9)
    monkeypatch.setattr(load, "own", lambda o: pytest.fail("it began"))
    monkeypatch.setattr("school.prepare.ready", lambda: False)
    assert load.main(["--students", "300"]) == 3 and "2.9 GB" in capsys.readouterr().out


def test_a_browser_keeps_its_line_and_its_cookies_and_opens_a_new_line_when_the_old_one_was_closed():
    came = []

    async def answers(reader, writer) -> None:  # noqa: ANN001
        for n in range(2):  # after two answers it closes, as a server does with a quiet line
            try:
                head = (await reader.readuntil(b"\r\n\r\n")).decode()
            except EOFError:
                break
            length = re.search(r"Content-Length: (\d+)", head)
            came.append((head.split()[1], re.findall(r"Cookie: (.+)\r", head), (await reader.readexactly(int(length[1]))).decode() if length else ""))
            if n == 0:
                writer.write(b'HTTP/1.1 200 OK\r\nset-cookie: who=me; Path=/; HttpOnly\r\ntransfer-encoding: chunked\r\n\r\n4\r\n{"a"\r\n4\r\n: 1}\r\n0\r\n\r\n')
            else:
                writer.write(b"HTTP/1.1 409 Conflict\r\ncontent-length: 2\r\n\r\n{}")
        writer.close()

    async def day() -> None:
        server = await asyncio.start_server(answers, "127.0.0.1", 0)
        book, place = Book(), wire.Place("127.0.0.1", (server.sockets[0].getsockname()[1],))
        one = wire.Browser(place, book, 0)
        assert await one.call("first", "GET", "/a") == {"a": 1}
        assert await one.call("second", "POST", "/b", {"x": 2}, fine=(409,)) is None
        await asyncio.sleep(0.05)
        assert await one.call("third", "GET", "/c") == {"a": 1}
        assert await one.call("fourth", "GET", "/d") is None
        one.close()
        server.close()
        assert [c[0] for c in came] == ["/a", "/b", "/c", "/d"] and came[0][1] == [] and came[1][1] == ["who=me"] and json.loads(came[1][2]) == {"x": 2}
        assert {r["what"]: r["wrong"] for r in book.rows()} == {"first": {}, "second": {}, "third": {}, "fourth": {"409": 1}}
    asyncio.run(day())


def test_a_browser_asks_six_things_at_once_and_no_more():
    now, most = 0, 0

    async def answers(reader, writer) -> None:  # noqa: ANN001
        nonlocal now, most
        while head := await reader.readuntil(b"\r\n\r\n") if not reader.at_eof() else b"":
            assert head.startswith(b"GET ")
            now += 1
            most = max(most, now)
            await asyncio.sleep(0.02)
            now -= 1
            writer.write(b"HTTP/1.1 200 OK\r\ncontent-length: 2\r\n\r\n{}")

    async def day() -> None:
        server = await asyncio.start_server(answers, "127.0.0.1", 0)
        one = wire.Browser(wire.Place("127.0.0.1", (server.sockets[0].getsockname()[1],)), Book(), 0)
        assert await asyncio.gather(*(one.call("x", "GET", "/") for _ in range(20))) == [{}] * 20
        one.close()
        server.close()
    asyncio.run(day())
    assert most == 6


def test_everything_of_one_lesson_goes_to_the_same_copy():
    place, sid = wire.Place("127.0.0.1", (1, 2, 3)), "0190b7a2-0000-7000-8000-00000000000"
    for n in range(8):
        assert len({place.port(f"/classroom/{w}/{sid}{n}{rest}", i) for i, (w, rest) in enumerate([("sessions", ""), ("live", "?ticket=x"), ("sessions", "/do")])}) == 1
    assert {place.port("/people/sign-in", i) for i in range(3)} == {1, 2, 3}


def test_the_code_of_the_phone_app():
    from school.modules.people import guard
    key = guard.new_key() if hasattr(guard, "new_key") else "JBSWY3DPEHPK3PXP"
    assert re.fullmatch(r"\d{6}", people.code(key))


def test_the_clocks_are_those_of_the_pages():
    """When a page measures its line more often or less often, the load program has to follow, or its numbers are about another program."""
    read = lambda path: (REPO / "frontend/src/school/modules" / path).read_text("utf-8")
    line = read("box/line.ts")
    assert str(int(people.PROBE * 1000)) in line.replace("_", "") and str(int(people.HERE * 1000)) in line.replace("_", "") and str(people.LARGE) in line.replace("_", "")
    assert "60_000" in read("camera/offers.tsx") or "60000" in read("camera/offers.tsx")
    for path in ("/box/ping", "/box/here"):
        assert path in line or path in read("box/talk.ts")
