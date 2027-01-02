"""Is the avatar's service there? A yes holds for 20 seconds, a no only for a moment, and one order is sent once: on a busy PC an answer comes late, and that is not a no."""
from __future__ import annotations

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from school import db
from school.modules.classroom import api, teacher, voice

from .test_classroom import lesson, practice  # noqa: F401 - the fixtures
from .test_voice import service  # noqa: F401

URL = "http://127.0.0.1:9"  # nobody listens there, and nobody is asked: see `port`


class Port:
    """The port of the service. `open_`: somebody listens. `gate`: a look takes until this is set."""

    def __init__(self) -> None:
        self.open_, self.looks, self.gate = True, 0, threading.Event()
        self.gate.set()

    def connect(self, *_args, **_more) -> socket.socket:
        self.looks += 1
        was = self.open_
        assert self.gate.wait(10)
        if not was:
            raise TimeoutError
        return socket.socket()


@pytest.fixture
def port(practice, monkeypatch) -> Port:  # noqa: F811
    made = Port()
    monkeypatch.setenv("TRAINER_URL", URL)
    monkeypatch.setattr(teacher.socket, "create_connection", made.connect)
    teacher._alive.clear()
    yield made
    made.gate.set()
    teacher._alive.clear()


def later(seconds: float, url: str = URL) -> None:
    """So much time has gone by since the last look."""
    when, was = teacher._alive[url]
    teacher._alive[url] = (when - seconds, was)


def test_a_no_holds_for_a_moment_and_a_yes_for_twenty_seconds(port):
    port.open_ = False
    assert not teacher.alive() and not teacher.alive() and port.looks == 1, "on Windows such a look takes a third of a second: not with every call"
    port.open_ = True
    later(2.5)
    assert teacher.alive() and port.looks == 2, "it has started meanwhile, and nobody waits 20 seconds for it"
    later(15)
    assert teacher.alive() and port.looks == 2
    later(6)
    assert teacher.alive() and port.looks == 3


@pytest.mark.parametrize("known", [None, True, False])
def test_with_many_calls_at_once_only_one_looks(port, known):
    if known is not None:
        teacher._alive[URL] = (time.monotonic() - 60, known)
    port.open_ = not known
    port.gate.clear()
    with ThreadPoolExecutor(20) as pool:
        calls = [pool.submit(teacher.alive) for _ in range(20)]
        if known is not None:  # the others do not wait for it: they get what was known last
            end = time.monotonic() + 10
            while sum(c.done() for c in calls) < 19 and time.monotonic() < end:
                time.sleep(0.01)
            assert [c.result() for c in calls if c.done()] == [known] * 19
        port.gate.set()
        said = [c.result(10) for c in calls]
    assert port.looks == 1 and teacher.alive() is (not known) and port.looks == 1
    assert known is not None or said == [True] * 20, "nobody knew anything yet: all of them get the answer of the one that looks"


def test_a_slow_no_never_takes_the_place_of_a_newer_yes(port):
    """So a class was without his voice for half a minute: a look that began before the service was there ended after the yes, and its no held for 20 seconds."""
    port.open_ = False
    port.gate.clear()
    slow = threading.Thread(target=teacher.alive)
    slow.start()
    while not port.looks:
        time.sleep(0.01)
    teacher._alive[URL] = (time.monotonic(), True)
    port.gate.set()
    slow.join(10)
    assert teacher.alive() is True


def test_he_speaks_and_hears_as_soon_as_his_service_is_there(service, monkeypatch):  # noqa: F811
    there = teacher.Module1("eitan")
    url = service.url
    monkeypatch.setenv("TRAINER_URL", URL)
    teacher._alive[URL] = (time.monotonic(), False)
    assert there.can() == {}
    monkeypatch.setenv("TRAINER_URL", url)
    assert there.can()["speaks"] == ["en"], "a no of a moment ago is not kept for him either"


def test_a_slow_answer_does_not_make_a_practice_teacher_for_the_whole_lesson(service):  # noqa: F811
    service.busy = 0.9
    assert teacher.chosen("eitan").kind == "module1"


# --- one order -----------------------------------------------------------------------------------------------------------------------------------------------------

BODY = {"id": "l", "language": "en", "steps": [{"id": "s1", "event": "lesson.start", "say": "Hello, class.", "audio": "", "seconds": 1}]}


def orders(service, name: str) -> int:  # noqa: F811
    return len([o for o in service.orders if o["of"] == name])


def looked(service, name: str, times: int, seconds: float = 30) -> None:  # noqa: F811
    """Somebody has asked so many times more how far this lesson is."""
    start, end = len(service.looks), time.monotonic() + seconds
    while sum(p.endswith(f"/lessons/{name}") for p in service.looks[start:]) < times:
        assert time.monotonic() < end, service.looks
        time.sleep(0.02)


def heard(name: str) -> tuple[list, threading.Event]:
    told, ready = [], threading.Event()
    voice.follow("eitan", name, BODY, 1.0, lambda state: (told.append(state["folder"]), ready.set()))
    return told, ready


def test_a_look_that_gets_no_answer_in_time_is_no_reason_to_order_again(service):  # noqa: F811
    service.gate.clear()
    service.busy = 0.9  # more than a look waits
    told, ready = heard("busy")
    while not orders(service, "busy"):
        time.sleep(0.02)
    looked(service, "busy", 5)
    assert orders(service, "busy") == 1
    service.busy = 0
    service.gate.set()
    assert ready.wait(20) and len(told) == 1 and orders(service, "busy") == 1


def test_an_order_whose_answer_got_lost_is_looked_for_and_not_sent_again(service, monkeypatch):  # noqa: F811
    monkeypatch.setattr(voice, "ORDER", 0.3)
    service.late = 1.0  # it has taken the order, and says so too late
    _, ready = heard("lost")
    assert ready.wait(20) and orders(service, "lost") == 1


def test_who_orders_waits_for_the_look_as_long_as_for_the_order_itself(service):  # noqa: F811
    """On a full PC the short look came back empty, "it does not know this lesson" was taken from that, and the lesson was ordered a second time."""
    service.gate.clear()
    first = voice.order("eitan", "slow", BODY, 1.0)
    service.busy = voice.LOOK + 0.6
    again = voice.order("eitan", "slow", BODY, 1.0)
    assert again["folder"] == first["folder"] and orders(service, "slow") == 1


def test_who_orders_beforehand_and_a_class_that_waits_send_one_order(service):  # noqa: F811
    service.gate.clear()
    service.late = 0.5
    told, ready = heard("both")
    for _ in range(3):
        assert voice.beforehand("eitan", "both", BODY, 1.0)
    looked(service, "both", 6)
    assert voice.beforehand("eitan", "both", BODY, 1.0), "and later, while he still speaks it"
    looked(service, "both", 4)
    assert orders(service, "both") == 1
    service.gate.set()
    assert ready.wait(20) and len(told) == 1


def test_a_service_that_was_started_again_and_knows_nothing_gets_the_order_again(service):  # noqa: F811
    service.gate.clear()
    told, ready = heard("again")
    end = time.monotonic() + 20
    while not service.states and time.monotonic() < end:
        time.sleep(0.02)
    first = service.states.pop(("eitan", "again"))
    while ("eitan", "again") not in service.states and time.monotonic() < end:
        time.sleep(0.02)
    assert orders(service, "again") == 2 and service.states["eitan", "again"]["folder"] != first["folder"]
    service.gate.set()
    assert ready.wait(20)


def test_a_folder_that_could_not_be_read_once_is_read_again_soon(service, client, as_, lesson, monkeypatch):  # noqa: F811
    """A script is kept for a minute. One without his sounds, although he has spoken the lesson, is not: else the class would be silent for that minute."""
    from .test_voice import script, spoken
    spoken(client, as_, lesson)
    api._scripts.clear()
    real = teacher.Media.read_json
    monkeypatch.setattr(teacher.Media, "read_json", lambda self, path: None if path.endswith("lesson.json") else real(self, path))
    assert script(client, as_, lesson)["voice"] == ""
    monkeypatch.setattr(teacher.Media, "read_json", real)
    assert spoken(client, as_, lesson, 10)["voice"] == "practice"


def test_a_class_that_could_not_be_told_once_is_told_again(service):  # noqa: F811
    """The lesson was spoken, and the one write that gives it to the class failed (the database was busy or started again): it was never tried again, and the class had only the words."""
    told, ready, other = [], threading.Event(), threading.Event()

    def once_not(state) -> None:
        told.append(state["folder"])
        if len(told) == 1:
            raise RuntimeError("the database did not answer")
        ready.set()
    voice.follow("eitan", "told", BODY, 1.0, once_not)
    voice.follow("eitan", "told", BODY, 1.0, lambda state: other.set())
    assert ready.wait(20) and other.wait(20) and len(told) == 2 and len(set(told)) == 1 and orders(service, "told") == 1


def test_the_clock_of_the_database_and_ours_are_not_the_same(client, as_, lesson):  # noqa: F811
    """The database notes when he goes on, and this service reads it with its own clock, which on Windows is a few ms behind. So a lesson seemed to begin in the future: he "did not
    explain", and a reminder in that moment was not said (4 of 1,500 tries)."""
    with db.pool().connection() as c:
        c.execute("update classroom.run set position = 3, since = clock_timestamp() where session_id = %s", (lesson["id"],))
        row = c.execute(f"{api.READ} where s.id = %s", (lesson["id"],)).fetchone() | {"state": "running"}
    soon, later = api.clock(row, row["since"] - timedelta(milliseconds=15)), api.clock(row, row["since"] - timedelta(seconds=2))
    assert (soon.playing, soon.wait, soon.t) == (True, 0.0, 3.0)
    assert (later.playing, later.wait, later.t) == (True, 2.0, 3.0), "a real wait stays: he answers, and goes on afterwards"


def test_start_in_the_moment_in_which_his_voice_is_ready_is_no_mistake(client, as_, lesson):  # noqa: F811
    """Both write the row of his talk and the row of the running class. In another order each waited for the other, the database ended one of them, and the teacher's click was an error."""
    from school import db
    from school.modules.classroom import live
    wrong: list[Exception] = []

    def start() -> None:
        try:
            with db.pool().connection() as c:
                api.talk(c, lesson, spoken=f"school/{lesson['lesson_id']}/try-01/")
                live.send(c, lesson["id"], "script", {"voice": True})
        except Exception as e:  # noqa: BLE001 - what the teacher would have seen
            wrong.append(e)
    click = threading.Thread(target=start)
    with db.pool().connection() as c, db.pool().connection() as watch:
        c.execute("select 1 from classroom.run where session_id = %s for update", (lesson["id"],))  # so begins spoken_now
        click.start()
        end, me = time.monotonic() + 15, c.info.backend_pid
        while not watch.execute("select 1 from pg_stat_activity where %s = any(pg_blocking_pids(pid))", (me,)).fetchone():
            assert time.monotonic() < end and not wrong, wrong
            watch.commit()  # who waits for whom is kept for as long as a transaction lasts
            time.sleep(0.02)
        api.talk(c, lesson, spoken=f"school/{lesson['lesson_id']}/try-02/")
        live.send(c, lesson["id"], "script", {"voice": True})
    click.join(20)
    assert not wrong and not click.is_alive()
