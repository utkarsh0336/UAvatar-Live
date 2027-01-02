"""The accidents of a load run (plan 1.10): does it say GOOD only when it was good, does its stand-in of the avatar behave like the real service, and once, short, all of it for real on this PC."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
import time
from collections import Counter
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from school.load import __main__ as load
from school.load import accidents, data, face, people
from school.load.numbers import Book
from school.settings import REPO


@pytest.mark.parametrize("words", [["--accidents"], ["--face", "--accidents", "fire"], ["--face", "--accidents", "--minutes", "1"], ["--face", "--copies", "2"], ["--face", "--like-a-server"], ["--then", "-1"],
                                   ["--face", "--to", "http://127.0.0.1:9401", "--people", "x"]])
def test_wrong_words(words, capsys):
    with pytest.raises(SystemExit):
        load.wanted(words)
    capsys.readouterr()


def test_all_accidents_by_one_word():
    assert load.wanted(["--face", "--accidents", "--minutes", "20", "--then", "30"]).accidents == accidents.ALL
    assert load.wanted(["--face", "--accidents", "line", "card"]).accidents == ("line", "card")
    assert load.wanted([]).accidents == ()


def test_the_lesson_is_longer_than_the_class():
    once = json.loads((REPO / "trainer/data/sample_lesson.json").read_text("utf-8"))
    assert data.longer(once, 0) == once
    long = data.longer(once, 20)["steps"]
    assert len(long) == 11 * len(once["steps"]) and len({s["id"] for s in long}) == len(long)


def test_the_stand_in_of_the_avatar_takes_a_class_and_loses_its_card():
    with TestClient(face.service()) as client, client.websocket_connect("/avatars/eitan/class") as line:
        line.send_json({"type": "hello", "face": "practice", "small": True})
        sizes = []
        for _ in range(6):
            words = line.receive_json()
            assert words["type"] == "face" and words["label"] == "Practice face"
            sizes.append((words.get("small", False), len(line.receive_bytes())))
        assert sizes.count((True, face.SMALL)) == 2 and sizes.count((False, face.LARGE)) == 4, "every second picture also small, as trainer/live/school.py"
        client.post("/die")
        while (words := line.receive_json())["type"] == "face":
            line.receive_bytes()
        assert words["type"] == "away"
        client.post("/live")
        assert line.receive_json()["type"] == "face"


class Made:
    """A made-up class: three screens, a service, a clock. What breaks comes back after `after` seconds, or never."""

    def __init__(self, after: float | None, jump: float = 0.0, stops: bool = False) -> None:
        self.began, self.after, self.jump, self.stops, self.gone = time.monotonic(), after, jump, stops, None
        self.people = [SimpleNamespace(role=r, wants=w, line_at=0.0, face_at=0.0, screen=SimpleNamespace(cut=lambda n=n: self.breaks([n]))) for n, (r, w) in enumerate([("student", "half"), ("board", "full"), ("teacher", "none")])]
        nothing = lambda *_: None
        self.crew = accidents.Crew(nothing, self.back, lambda on: self.back() if on else None, lambda on: self.back() if on else None, nothing, lambda: self.breaks([0, 1, 2]))

    def breaks(self, which: list[int]) -> None:
        self.gone = time.monotonic()
        if self.after is not None:
            for n in which:
                threading.Timer(self.after, lambda p: vars(p).update(line_at=time.monotonic(), face_at=time.monotonic() + 0.01), [self.people[n]]).start()

    def back(self) -> None:
        self.breaks([0, 1])

    rate = 1.0

    async def second(self) -> float:
        return time.monotonic() - self.began + (self.jump if self.gone else 0) - (time.monotonic() - self.began if self.stops and self.gone else 0)

    def happens(self, what: str) -> accidents.Told:
        return asyncio.run(accidents.happen(what, self.crew, self, self.people, self.began))


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(accidents, "OFF", 0.1)
    monkeypatch.setattr(accidents, "GIVES_UP", 1.5)


@pytest.mark.parametrize("what", ["line", "card", "avatar", "service"])
def test_it_is_good_when_everything_comes_back(what):
    told = Made(0.2).happens(what)
    assert told.good and told.faces >= 0.1 and abs(told.stroke) < 0.2 and "GOOD" in accidents.line(told) and "NOT" not in accidents.line(told)


@pytest.mark.parametrize("what", ["line", "card", "avatar", "limit", "service"])
def test_it_is_not_good_when_something_stays_away(what):
    told = Made(None).happens(what)
    assert not told.good and "NOT GOOD" in accidents.line(told) and told.lost


def test_it_is_not_good_when_the_lesson_jumped_or_it_took_too_long(monkeypatch):
    assert not Made(0.2, jump=5).happens("service").good
    assert not Made(1.2, stops=True).happens("line").good
    monkeypatch.setattr(accidents, "WITHIN", 0.5)
    assert not Made(1.0).happens("line").good


def test_a_lesson_does_not_end_in_the_middle_of_an_accident():
    async def day() -> float:
        one = people.Day(None, Book(), 1, 1, still=True)
        began = time.monotonic()
        asyncio.get_running_loop().call_later(0.5, setattr, one, "still", False)
        await one.measured()
        return time.monotonic() - began
    assert 0.4 < asyncio.run(day()) < 3


def report(book, *words):
    """What a run says about itself, without a run."""
    return load.as_text(load.told(load.wanted([*words]), book, None, {}, "now"))


def test_a_run_that_was_stopped_tells_only_what_happened():
    """It was stopped in the first lesson, after 8 of 20 minutes: no second class came, and a rate is over the time that really passed."""
    words = ("--students", "30", "--minutes", "20", "--face", "--then", "30", "--accidents", "line", "card")
    book = Book()
    book.lasted = 480.0
    book.pictures.update({"half": 1000, "half bytes": 60_000_000})
    for _ in range(960):
        book.note("hand", 0.01)
    text = report(book, *words)
    assert "The second class of 30 students did not come" in text and "came afterwards" not in text
    assert " 1.0 megabits a second" in text and " 2.0 a second" in text, text
    book.before, book.second = Counter(book.pictures), True
    book.pictures["half"] += 50
    assert "came afterwards and got 50 small ones" in report(book, *words)


def test_the_accidents_that_happened_stay_in_the_report_of_a_stopped_run(monkeypatch):
    """Each is written down when it is over, not all of them at the end."""
    out: list = []

    async def one_and_then_the_stop(what, *_) -> accidents.Told:
        if out:
            await asyncio.sleep(60)
        return accidents.Told(what, 0.1)
    monkeypatch.setattr(accidents, "happen", one_and_then_the_stop)

    async def runs() -> None:
        pass

    async def run() -> None:
        day = SimpleNamespace(seconds=0.03, began=time.monotonic(), arrive=0, still=False)
        work = asyncio.create_task(accidents.go(("line", "card"), None, day, SimpleNamespace(runs=runs), lambda: [], out))
        await asyncio.sleep(0.3)
        work.cancel()
        await asyncio.gather(work, return_exceptions=True)
    asyncio.run(run())
    assert [t.what for t in out] == ["line"]


def test_for_real_and_short(tmp_path):
    """A class of four with his stand-in face: the line of one student breaks, the service of the school is killed and started again, and another class comes after them."""
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "school.load", "--students", "4", "--minutes", "0.7", "--arrive", "4", "--face", "--accidents", "line", "service", "--then", "3", "--write", str(tmp_path / "n.json")],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=400)
    assert (tmp_path / "n.json").exists(), done.stdout[-2000:] + done.stderr[-3000:]
    told = json.loads((tmp_path / "n.json").read_text("utf-8"))
    assert [a["what"] for a in told["accidents"]] == ["line", "service"]
    assert all(a["good"] for a in told["accidents"]), "\n".join(x for x in done.stdout.splitlines() if x.startswith("Minute"))
    assert told["face"]["large"] > 100 and told["face"]["small"] > 100 and told["face"]["small_of_the_second_class"] > 50
    assert done.returncode == 0, done.stdout[-3000:]
