"""The cuts of the line (task 2.7): what a student did while no answer came is kept and sent until the service has it, and the count at the end finds what is lost or there twice."""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from school.load import __main__ as load
from school.load import cuts
from school.settings import REPO


@pytest.mark.parametrize("words", [["--cuts", "5", "--students", "60"], ["--cuts", "5", "--minutes", "0.5"], ["--cuts", "0", "--cuts", "-1"], ["--cuts", "5", "--copies", "2"]])
def test_wrong_words(words, capsys):
    with pytest.raises(SystemExit):
        load.wanted(words)
    assert "--cuts" in capsys.readouterr().err


class Line:
    """Answers as it is told: GONE (the answer is lost), None (refused), or what the service says."""
    off = False

    def __init__(self, *answers) -> None:
        self.answers, self.sent = list(answers), []

    async def call(self, what, method, path, body=None, fine=(), lost=None):
        self.sent.append((path, body))
        said = self.answers.pop(0)
        return lost if said is cuts.GONE else said


def device(*answers):
    me = SimpleNamespace(line=Line(*answers), uid="u-1", group=SimpleNamespace(session="s-1"), login="a", role="student")
    return cuts.Cuts(1, 1).device(me), me.line


def test_what_got_no_answer_is_kept_and_sent_until_the_service_has_it(monkeypatch):
    monkeypatch.setattr(cuts, "ROUND", 0.01)

    async def run():
        kept, line = device(cuts.GONE, None, cuts.GONE, {"saved": [], "had": [], "later": [], "refused": []})
        assert await kept.does("question", {"way": "text", "text": "What is 1 plus 2?"}, "/ask") and not await kept.does("hand", {"up": True}, "/hand")
        assert (kept.questions, kept.hands, len(kept.waits)) == (["What is 1 plus 2?"], 0, 1), "a word of no is no loss; no answer is kept"
        work, id = asyncio.create_task(kept.send()), kept.waits[0]["id"]
        line.answers.append({"saved": [], "had": [id], "later": [], "refused": []})
        while kept.waits:
            await asyncio.sleep(0.01)
        work.cancel()
        assert [b["items"][0]["id"] for p, b in line.sent if p == "/box/answers"] == [id] * 3, "the same id each time"
        kept, line = device(cuts.GONE, cuts.GONE, {"ok": True})
        await kept.answers_quiz("/quiz", {"id": "x"})
        assert kept.answers == ["x"] and len(line.sent) == 3
    asyncio.run(asyncio.wait_for(run(), 10))


def test_the_clock_of_a_screen():
    seen = cuts.Seen(None, "student", clock={"t": 10, "playing": True, "wait": 2, "rate": 0.5}, at=cuts.time.monotonic() - 6)
    assert abs(seen.reckons() - 12) < 0.1
    seen.clock["playing"] = False
    assert seen.reckons() == 10


WELL = {"cuts": 20, "messages_lost": 0, "messages_twice": 0, "done_lost": 0, "done_twice": 0, "not_back": 0, "back_most": 3.0, "clock_wrong_by": 0.2, "ended": True}


@pytest.mark.parametrize("more", [{"cuts": 19}, {"messages_lost": 1}, {"messages_twice": 1}, {"done_lost": 1}, {"done_twice": 1}, {"not_back": 1}, {"back_most": 31.0}, {"clock_wrong_by": 1.5}, {"ended": False}])
def test_one_fault_is_enough(more):
    assert cuts.good(WELL, 20) and not cuts.good(WELL | more, 20)


class Database:
    """Gives what `judged` asks for, by a word of the question."""
    def __init__(self, **rows) -> None:
        self.rows = rows

    def pool(self):
        return self

    connection = pool

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def execute(self, sql, *_):
        name = next(n for n in ("message", "event", "question", "answer", "person", "session") if f".{n} " in sql + " ")
        return SimpleNamespace(fetchall=lambda: self.rows[name])


def test_the_count_finds_what_is_lost_and_what_is_there_twice():
    kept, _ = device()
    all_ = kept.cuts
    kept.hands, kept.questions, kept.answers = 2, ["A", "B"], ["x", "y"]
    all_.cuts = [cuts.Cut("one", 1, 0.5, 2.0, 0.3)]
    all_.seen["a"] = cuts.Seen(kept.me, "student", first=1, numbers=[2, 2, 4])
    rows = {"message": [{"n": n, "to_whom": to} for n, to in ((1, "all"), (2, "all"), (3, "students"), (4, "p-1"), (5, "teacher"))], "event": [{"person_id": "p-1", "n": 3}],
            "question": [{"person_id": "p-1", "text": "A"}] * 2, "answer": [{"id": "x"}], "person": [{"id": "p-1", "uid": "u-1"}], "session": [{"state": "ended"}]}
    said = all_.judged(Database(**rows))
    assert (said["messages_lost"], said["messages_twice"]) == (1, 1), "3 never came, 2 came twice; 5 is for the teacher"
    assert (said["done_lost"], said["done_twice"]) == (2, 2), "the question B and the answer y are lost; the question A and a hand are there twice"
    assert not said["good"]


def test_a_line_that_does_not_come_back_is_told(monkeypatch):
    monkeypatch.setattr(cuts, "WITHIN", 0.1)
    monkeypatch.setattr(cuts, "LONG", (0.05, 0.05))

    async def run(comes: bool):
        line = SimpleNamespace(until=0.0)
        line.cut = lambda s: setattr(line, "until", cuts.time.monotonic() + s)
        one, c = SimpleNamespace(line=line, screen=None, line_at=0.0), cuts.Cuts(1, 1)
        work = asyncio.create_task(c._cut("one", [one], cuts.time.monotonic()))
        await asyncio.sleep(0.1)
        one.line_at = cuts.time.monotonic() if comes else 0.0
        await work
        return c.cuts[0].back
    assert 0 < asyncio.run(run(True)) < 0.2 and asyncio.run(run(False)) < 0


def test_for_real_and_short(tmp_path):
    """A class of five, one minute, eight cuts, counted in its own database."""
    done = subprocess.run([sys.executable, "-X", "utf8", "-m", "school.load", "--students", "5", "--minutes", "1", "--arrive", "4", "--cuts", "8", "--seed", "7", "--write", str(tmp_path / "n.json")],
                          cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=400)
    assert (tmp_path / "n.json").exists(), done.stdout[-2000:] + done.stderr[-3000:]
    said = json.loads((tmp_path / "n.json").read_text("utf-8"))["cuts"]
    assert said["good"] and said["cuts"] == 8 and said["messages"] > 100 and said["did"]["hands"] > 0, cuts.line(said)
    assert done.returncode == 0, done.stdout[-3000:]
