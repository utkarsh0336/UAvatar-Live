"""The first start, an update and the way back (server.py), with a Docker that is only a list of words. What it is told stands in `said`; what goes wrong is switched on by the test."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server as tool  # noqa: E402


class Docker:
    def __init__(self, settings: Path) -> None:
        self.settings, self.said, self.wrong, self.health, self.lessons, self.runs, self.answers = settings, [], "", "healthy", 0, set(), "200 401 401"

    def __call__(self, words, **how):  # noqa: ANN001, ANN204
        line = " ".join(words[1:]).replace(str(self.settings), "S")
        self.said.append(line)
        out = ""
        if self.wrong and self.wrong in line:
            return subprocess.CompletedProcess(words, 1, "", f"it broke at: {self.wrong}")
        if words[1] == "inspect":
            out = self.health
        elif words[1] == "exec":
            out = self.answers
        elif "core.session" in line:
            out = f"{self.lessons}\n"
        elif line.endswith("school backup"):
            out = "2027-01-02T030405Z: 10 rows, 2 files, 1.0 MB, in 1 s"
        elif words[1] == "run":
            (Path(words[words.index("-v") + 1].removesuffix(":/new")) / "keys.env").write_text("SCHOOL_KEY=k\nSCHOOL_FILE_KEY=f\nSCHOOL_BACKUP_KEY=b\nSCHOOL_MARK_KEY=m\n", "ascii")
        elif words[1] == "ps":
            out = "school-blue-1\nschool-database-1\nschool-front-1\n"
        for colour in ("blue", "green"):
            if line.endswith(f"--force-recreate {colour}"):
                self.runs.add(colour)
            if line.endswith(f"rm --stop --force {colour}"):
                self.runs.discard(colour)
        return subprocess.CompletedProcess(words, 0, out, "")


@pytest.fixture
def there(tmp_path, monkeypatch):
    monkeypatch.setattr(tool.os, "chown", lambda *_: None, raising=False)
    monkeypatch.setattr(tool, "AFTER", 0.2)
    monkeypatch.setattr(tool, "SPACE", 0)
    docker = Docker(tmp_path / "etc")
    server = tool.Server(tmp_path / "etc", run=docker, sleep=lambda _: None)
    monkeypatch.setattr(server, "from_outside", lambda version: None)
    (tmp_path / "second").mkdir()
    return server, docker


def first(server) -> int:
    return tool.main(["first", "--host", "school.example.com", "--backup", str(server.settings.parent / "second"), "--version", "a1"], server)


def last(server) -> dict:
    return json.loads(server.record.read_text("utf-8").splitlines()[-1])


def order(docker, *parts: str) -> None:
    """Each of these was said, in this order."""
    at = -1
    for part in parts:
        found = [i for i, line in enumerate(docker.said) if part in line and i > at]
        assert found, f"{part} was not said after {docker.said[at] if at >= 0 else 'the beginning'}"
        at = found[0]


def test_the_first_start(there):
    server, docker = there
    assert first(server) == 0
    order(docker, "build -f", "school keys /new/keys.env", "--wait database", "run --rm tables", "run --rm lay-pages", "--force-recreate blue", "exec school-blue-1", "--wait front keeper")
    assert server.versions() == {"NOW": "blue", "SCHOOL_BLUE": "a1", "SCHOOL_GREEN": "a1", "SCHOOL_NOW": "a1"} and last(server)["result"] == "done"
    service, keeper = ((server.settings / n).read_text("utf-8") for n in ("service.env", "keeper.env"))
    assert "OWNER" not in service and "BACKUP_KEY" not in service and "SCHOOL_DATABASE_OWNER=" in keeper and "SCHOOL_BACKUP_KEY=b" in keeper
    password = (server.settings / "database_password").read_text("utf-8")
    assert len(password) == 64 and password in keeper and password not in service
    assert not (server.settings / "new").exists() and not any(password in line or "password=" in line for line in docker.said), "no password in a command"
    assert first(server) == 1, "a second first start would make new passwords"


def test_a_first_start_that_broke_off_goes_on(there):
    server, docker = there
    docker.wrong = "run --rm tables"
    assert first(server) == 1 and last(server)["step"] == "tables"
    password = (server.settings / "database_password").read_text("utf-8")
    docker.wrong = ""
    assert first(server) == 0 and (server.settings / "database_password").read_text("utf-8") == password, "the database knows this one already"


def test_an_update(there):
    server, docker = there
    first(server)
    docker.said.clear()
    assert tool.main(["update", "--version", "b2"], server) == 0
    order(docker, "core.session", "build -f", "school backup", "run --rm tables", "run --rm lay-pages", "--force-recreate green", "exec school-green-1", "caddy reload", "rm --stop --force blue", "up -d --no-deps keeper")
    assert docker.runs == {"green"} and server.versions() == {"NOW": "green", "SCHOOL_BLUE": "a1", "SCHOOL_GREEN": "b2", "SCHOOL_NOW": "b2"}
    front = (server.settings / "front/now.caddy").read_text("utf-8")
    assert "to school-green-1:8900" in front and "/pages/b2/site" in front and "/pages/a1/site" in front
    done = last(server)
    assert (done["before"], done["version"], done["result"], done["backup"]) == ("a1", "b2", "done", "2027-01-02T030405Z")
    assert tool.main(["update", "--version", "b2"], server) == 1, "it runs already"
    assert tool.main(["update", "--version", "c3"], server) == 0 and docker.runs == {"blue"}


@pytest.mark.parametrize(("wrong", "step"), [("build -f", "build"), ("school backup", "backup"), ("run --rm tables", "tables"), ("--force-recreate green", "start")])
def test_what_fails_before_the_change_over_touches_nobody(there, wrong, step):
    server, docker = there
    first(server)
    before, docker.wrong = (server.settings / "front/now.caddy").read_text("utf-8"), wrong
    docker.said.clear()
    assert tool.main(["update", "--version", "b2"], server) == 1
    assert docker.runs == {"blue"} and server.versions()["SCHOOL_NOW"] == "a1" and (server.settings / "front/now.caddy").read_text("utf-8") == before
    assert not any("caddy reload" in line for line in docker.said) and (last(server)["result"], last(server)["step"]) == ("failed", step)
    if step in ("build", "backup"):
        assert not any("run --rm tables" in line for line in docker.said), "without a copy the tables stay as they are"


@pytest.mark.parametrize(("health", "answers"), [("unhealthy", "200 401 401"), ("healthy", "200 500 500"), ("healthy", "200 401 500")])
def test_a_new_version_that_is_ill_or_answers_wrongly_is_taken_away(there, health, answers):
    server, docker = there
    first(server)
    docker.health, docker.answers = health, answers
    assert tool.main(["update", "--version", "b2"], server) == 1
    assert docker.runs == {"blue"} and last(server)["result"] == "failed" and server.versions()["NOW"] == "blue"


def test_it_goes_back_by_itself(there, monkeypatch):
    """Inside everything was well, but nobody gets through the door."""
    server, docker = there
    first(server)

    def nobody(version):  # noqa: ANN001, ANN202
        raise tool.Stop("the page does not answer")
    monkeypatch.setattr(server, "from_outside", nobody)
    docker.said.clear()
    assert tool.main(["update", "--version", "b2"], server) == 1
    front = (server.settings / "front/now.caddy").read_text("utf-8")
    assert "to school-blue-1:8900" in front and "root /pages/a1/site" in front
    assert sum("caddy reload" in line for line in docker.said) == 2 and docker.runs == {"blue"}
    assert (last(server)["result"], last(server)["step"]) == ("went_back", "look") and server.versions() == {"NOW": "blue", "SCHOOL_BLUE": "a1", "SCHOOL_GREEN": "a1", "SCHOOL_NOW": "a1"}


def test_the_server_in_front_does_not_take_it(there):
    server, docker = there
    first(server)
    before, docker.wrong = (server.settings / "front/now.caddy").read_text("utf-8"), "caddy reload"
    assert tool.main(["update", "--version", "b2"], server) == 1
    assert (server.settings / "front/now.caddy").read_text("utf-8") == before and docker.runs == {"blue"} and last(server)["result"] == "went_back"


def test_when_even_the_way_back_fails_both_go_on(there, monkeypatch):
    server, docker = there
    first(server)

    def nobody(version):  # noqa: ANN001, ANN202
        docker.wrong = "caddy reload"
        raise tool.Stop("the page does not answer")
    monkeypatch.setattr(server, "from_outside", nobody)
    assert tool.main(["update", "--version", "b2"], server) == 1
    assert docker.runs == {"blue", "green"}, "the server in front may still send to the new one, so it is not stopped"
    assert last(server)["result"] == "failed"


def test_back_by_hand(there):
    server, docker = there
    first(server)
    assert tool.main(["back"], server) == 1, "there is no version before the first"
    tool.main(["update", "--version", "b2"], server)
    docker.said.clear()
    assert tool.main(["back"], server) == 0
    assert docker.runs == {"blue"} and server.versions()["SCHOOL_NOW"] == "a1" and not any("tables" in line for line in docker.said)
    assert (last(server)["before"], last(server)["version"]) == ("b2", "a1")


def test_never_in_the_middle_of_a_lesson_and_never_two_at_once(there):
    server, docker = there
    first(server)
    docker.lessons = 3
    docker.said.clear()
    assert tool.main(["update", "--version", "b2"], server) == 1 and len(docker.said) == 1
    assert tool.main(["update", "--version", "b2", "--while-classes-run"], server) == 0
    lock = server.settings.parent / f".{server.settings.name}-update.lock"
    lock.touch()
    docker.said.clear()
    assert tool.main(["update", "--version", "c3"], server) == 1 and tool.main(["mend"], server) == 0 and docker.said == []
    lock.unlink()


def test_what_hangs_is_started_again(there):
    server, docker = there
    first(server)
    docker.said.clear()
    assert server.mend() == ["school-blue-1", "school-front-1"], "never the database: a restart there helps nobody"
    assert "school-blue-1" in (server.settings / "record/mended.log").read_text("utf-8")


@pytest.mark.parametrize("words", [["first", "--host", "x y", "--backup", "."], ["first", "--host", "localhost", "--backup", "/"], ["update", "--version", "a b"], ["update", "--version", "../x"], ["update", "--version", "b2"]])
def test_wrong_words(there, words):
    server, docker = there
    assert tool.main([*words, *([] if "--version" in words else ["--version", "a1"])], server) == 1 and docker.said == []


def test_the_page_of_umaster_reads_the_record(there, monkeypatch):
    sys.path.insert(0, str(tool.HERE.parents[1]))
    from school.modules.machines import api
    server, _ = there
    first(server)
    monkeypatch.setenv("SCHOOL_UPDATES", str(server.record))
    said = api.updates(me=None)
    assert said.there and [(u.version, u.result) for u in said.updates] == [("a1", "done")]
