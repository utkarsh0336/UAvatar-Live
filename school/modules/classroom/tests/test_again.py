"""The class goes on when this service was started again in its middle, codes cannot be guessed, and his pictures also go to the line of module "online" (plan 1.10)."""
from __future__ import annotations

import time

import pytest

from school import db
from school.modules.classroom import bridge
from school.modules.online import calm
from school.modules.online import offers as online

from .test_classroom import do, lesson, practice, running, screen, until  # noqa: F401 - the fixtures
from .test_talking import FakeLine, eventually
from .test_voice import service, spoken, wav  # noqa: F401


@pytest.fixture
def face(service, client, as_, lesson, monkeypatch):  # noqa: F811
    """A running class with his live face; what the other line hears is written down."""
    from school.modules.machines import offers as machines
    FakeLine.lines, heard = [], []
    monkeypatch.setattr(bridge, "Line", FakeLine)
    monkeypatch.setattr(machines, "face", lambda c, session: {"state": "ready", "address": "10.0.0.5:8790", "wait": 0})
    monkeypatch.setattr(online, "picture", lambda *of: heard.append(("picture", *of)))
    monkeypatch.setattr(online, "over", lambda session: heard.append(("over", session)))
    spoken(client, as_, lesson)
    running(client, as_, lesson)
    eventually(lambda: FakeLine.lines and FakeLine.lines[0].words("clock"))
    yield heard
    bridge.over(lesson["id"])


def restart() -> None:
    """What a new start of this service leaves of his faces: nothing. The class itself stands in the database."""
    for line in list(bridge._lines.values()):
        line.close()
    bridge._lines.clear()
    time.sleep(0.7)
    FakeLine.lines.clear()


def second(client, as_, lesson) -> float:  # noqa: F811
    return client.get(f"/classroom/sessions/{lesson['id']}", headers=as_("teacher@haifa")).json()["clock"]["t"]


def test_his_face_comes_back_after_a_new_start_of_this_service(face, client, as_, lesson):  # noqa: F811
    before, began = second(client, as_, lesson), time.monotonic()
    restart()
    with screen(client, as_, lesson) as board, screen(client, as_, lesson, "console") as console:
        until(board, "hello"), until(console, "hello")
        line = eventually(lambda: FakeLine.lines and FakeLine.lines[0].words("clock") and FakeLine.lines[0])
        gone = time.monotonic() - began
        assert line.words("hello")[0]["face"] == "10.0.0.5:8790" and line.words("clock")[0]["playing"]
        assert abs(second(client, as_, lesson) - before - gone) < 1, "at the same stroke"
        time.sleep(0.5)
        assert len(FakeLine.lines) == 1, "two screens of the teacher are one face"
        board.send_json({"face": "full"})
        time.sleep(0.3)
        line.on({"type": "face", "sound": "s01", "at": 0.04}, b"large")
        assert until(board, "face")["data"]["sound"] == "s01" and board.receive_bytes() == b"large"


def test_not_for_a_lesson_that_is_over_and_not_by_a_student(face, client, as_, lesson):  # noqa: F811
    restart()
    with screen(client, as_, lesson, "student", "student1@haifa") as phone:
        until(phone, "hello")
        time.sleep(0.6)
        assert not FakeLine.lines, "the place of a card is asked for by the class of the teacher"
    do(client, as_, lesson, "end")
    with screen(client, as_, lesson) as board:
        until(board, "hello")
        time.sleep(0.6)
        assert not FakeLine.lines


def test_his_pictures_and_the_end_reach_the_other_line(face, client, as_, lesson):  # noqa: F811
    FakeLine.lines[0].on({"type": "face", "sound": "s01", "at": 0.04}, b"large")
    assert face == [("picture", lesson["id"], {"type": "face", "sound": "s01", "at": 0.04}, b"large")]
    do(client, as_, lesson, "end")
    assert face[-1] == ("over", lesson["id"])


def test_guessed_codes_become_slow_and_nobody_else_waits(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    calm.forget()
    try:
        join = lambda who, code: client.post("/classroom/join", headers=as_(who), json={"code": code, "way": "code"})
        said = [join("student3@haifa", f"ZZZZ{n:02}").status_code for n in range(calm.TRIES + 1)]
        assert said == [404] * calm.TRIES + [429]
        late = join("student3@haifa", lesson["code"])
        assert late.status_code == 429 and late.json()["code"] == "slow_down" and late.json()["wait"] > 0, "the right code opens nothing either, until the time is over"
        assert join("student4@haifa", lesson["code"]).status_code == 200
        with db.pool().connection() as c:
            assert c.execute("select count(*) as n from classroom.participant where session_id = %s", (lesson["id"],)).fetchone()["n"] == 1
    finally:
        calm.forget()
