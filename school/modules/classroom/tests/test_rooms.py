"""One look into the database for all screens of a class, and a message that is heard in every copy of the service (live.py)."""
from __future__ import annotations

import threading
import time

import psycopg
import pytest

from school import db
from school.modules.classroom import live

from .test_classroom import lesson, practice, screen  # noqa: F401 - the lesson of 8A and the stand-in teacher


def messages(socket, kind: str, seconds: float = 3.0) -> list[dict]:
    """Everything up to the next message of this kind, read in a thread: a test never hangs."""
    came: list[dict] = []

    def read() -> None:
        while not came or came[-1]["kind"] != kind:
            came.append(socket.receive_json())
    t = threading.Thread(target=read, daemon=True)
    t.start()
    t.join(seconds)
    assert came and came[-1]["kind"] == kind, f"no {kind} within {seconds} seconds: {came}"
    return came


def hears() -> None:
    for _ in range(100):
        if live._ear.hears:
            return
        time.sleep(0.05)
    raise AssertionError("no line listens to the database")


def another_copy(session: str, kind: str, to: str = "all") -> None:
    """What another copy of the service does: a line of its own to the database, and no bell in this one."""
    with psycopg.connect(db.owner(), row_factory=psycopg.rows.dict_row) as c:
        live.send(c, session, kind, {"from": "elsewhere"}, to)


def test_a_ticket_opens_the_line_once_in_any_copy(haifa, lesson):
    """It lies in the database, so nothing of it is known only to the service that gave it."""
    plain = live.ticket(haifa, lesson["id"], "console")
    with db.pool().connection() as c:
        kept = c.execute("select token, person from classroom.ticket where session_id = %s", (lesson["id"],)).fetchone()
    assert plain not in str(kept)
    assert live.use(plain, "0190b7a2-0000-7000-8000-000000000001") is None and live.use(plain, lesson["id"]) is None, "a wrong lesson uses it up"
    found = live.use(live.ticket(haifa, lesson["id"], "console"), lesson["id"])
    assert found.person == haifa and found.screen == "console"
    late = live.ticket(haifa, lesson["id"], "console")
    with db.pool().connection() as c:
        c.execute("update classroom.ticket set until = now() - interval '1 second'")
    assert live.use(late, lesson["id"]) is None
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("select person from classroom.ticket")


def test_a_message_of_another_copy_comes_at_once(client, as_, lesson, monkeypatch):
    monkeypatch.setattr(live, "HEARS", 60.0)
    with screen(client, as_, lesson, after=-1) as board:
        messages(board, "hello")
        hears()
        time.sleep(0.7)  # the last look of the time before it heard
        began = time.monotonic()
        another_copy(lesson["id"], "hint")
        assert messages(board, "hint")[-1]["data"] == {"from": "elsewhere"} and time.monotonic() - began < 2


def test_what_is_not_saved_is_not_said(client, as_, lesson):
    with screen(client, as_, lesson, after=-1) as board:
        messages(board, "hello")
        with pytest.raises(ZeroDivisionError), psycopg.connect(db.owner(), row_factory=psycopg.rows.dict_row) as c:
            live.send(c, lesson["id"], "hint", {"n": 1})
            raise ZeroDivisionError
        another_copy(lesson["id"], "hands")
        assert [m["kind"] for m in messages(board, "hands") if m["n"]] == ["hands"]


def test_one_look_for_all_screens_and_each_gets_only_its_own(client, as_, lesson, monkeypatch):
    looks, rows = [], live._rows
    monkeypatch.setattr(live, "_rows", lambda *a: looks.append(1) or rows(*a))
    with screen(client, as_, lesson, after=-1) as board, screen(client, as_, lesson, "console", after=-1) as console, screen(client, as_, lesson, after=-1) as other:
        for one in (board, console, other):
            messages(one, "hello")
        time.sleep(0.7)
        looks.clear()
        another_copy(lesson["id"], "hands", to="teacher")
        another_copy(lesson["id"], "clock")
        assert [m["kind"] for m in messages(console, "clock") if m["n"]] == ["hands", "clock"]
        for one in (board, other):
            assert [m["kind"] for m in messages(one, "clock") if m["n"]] == ["clock"], "what is for the teacher goes to nobody else"
        assert len(looks) <= 4, "three screens, and not three looks for each message"


def test_a_screen_that_comes_back_gets_what_it_missed_once(client, as_, lesson):
    with screen(client, as_, lesson, after=-1) as first:
        messages(first, "hello")
        for kind in ("hint", "clock"):
            another_copy(lesson["id"], kind)
        last = messages(first, "clock")[-1]["n"]
        with screen(client, as_, lesson, after=last - 2) as back:  # the room has handed these out already
            assert [m["kind"] for m in messages(back, "clock") if m["n"]] == ["hint", "clock"]
            another_copy(lesson["id"], "hands")
            assert [m["kind"] for m in messages(back, "hands") if m["n"]] == ["hands"]


def test_without_the_line_that_hears_every_class_looks_by_itself(client, as_, lesson):
    with screen(client, as_, lesson, after=-1) as board:
        messages(board, "hello")
        hears()
        with psycopg.connect(db.owner(), autocommit=True) as c:
            c.execute("select pg_terminate_backend(pid) from pg_stat_activity where query ilike %s", (f"listen {live.CALL}%",))
        another_copy(lesson["id"], "hint")
        assert messages(board, "hint")[-1]["kind"] == "hint"


def test_the_last_screen_closes_the_room(client, as_, lesson):
    with screen(client, as_, lesson, after=-1) as board:
        messages(board, "hello")
        assert live.watched(lesson["id"]) and lesson["id"] in live._rooms
    for _ in range(100):
        if lesson["id"] not in live._rooms:
            break
        time.sleep(0.05)
    assert not live.watched(lesson["id"]) and lesson["id"] not in live._rooms and lesson["id"] not in live._bells
