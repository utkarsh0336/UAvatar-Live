"""What stops a release, and the search for keys in the history of git (task 14.3, round 3)."""
from __future__ import annotations

import secrets as dice
import string
import subprocess

import pytest

from school.modules.safety import release, secrets

HEAD = "| | Fault | Where | Danger | State |\n|---|---|---|---|---|\n"


def test_an_open_serious_fault_stops_a_release(tmp_path):
    file = tmp_path / "faults.md"
    for line, good in (("| F7 | Something | [core] | low | open |", True), ("| F7 | Something | [core] | medium | open, known |", False), ("| F7 | Something | [core] | high | open |", False),
                       ("| F7 | Something | [core] | high | closed 1 Jan: with a test |", True), ("| F7 | Something | [core] | medium | accepted 1 Jan by the owner, until the server |", True),
                       ("| F7 | Something, its danger was forgotten | [core] |", False)):
        file.write_text(f"# Faults\n\n{HEAD}{line}\n", "utf-8")
        said = release.lines(file, server=False)
        assert said[0][0] is good, line
    assert "are open: F7." in said[0][1]


def test_the_list_as_it_stands_can_be_read():
    found = release.faults(release.FAULTS.read_text("utf-8"))
    assert {"F1", "F2"} <= {n for n, _, _ in found} and len({n for n, _, _ in found}) == len(found), "each fault once"


def test_a_server_has_more_to_show(monkeypatch, tmp_path):
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path))
    said = release.lines(server=True)
    assert [good for good, _ in said[-2:]] == [False, False] and "No copy was ever brought back" in said[-1][1]


def _password(n: int) -> str:
    """As a program makes one: many different signs and a digit. Thrown freely, one of forty had no digit and was passed over like a word, which is right (secrets.BARE)."""
    return "".join(dice.SystemRandom().sample(string.ascii_letters, n - 1)) + dice.choice(string.digits)


def _planted() -> dict[str, str]:
    """Keys that open nothing, thrown with dice for this run: none of them ever stands in the repository."""
    some = lambda n, signs=string.ascii_letters + string.digits: "".join(dice.choice(signs) for _ in range(n))
    return {"key of Amazon": "AKIA" + some(16, string.ascii_uppercase + "234567"), "key of GitHub": "ghp_" + some(36), "key of Hugging Face": "hf_" + some(34), "key of Modal": "as-" + some(22),
            "key of a language model": "sk-" + some(48), "login in an address": "postgresql://owner:" + _password(20) + "@db.example.com/school"}


def test_no_key_slips_through_because_of_its_dice():
    """Until 2 January 2027 a key had to have a digit and many different signs, as a password has: every eighth key of Amazon and every fiftieth of Modal was passed over."""
    for _ in range(300):
        for kind, key in _planted().items():
            assert kind in {f.kind for f in secrets.look(f'x = "{key}"'.encode(), "a.py")}, kind
    for shown in ("AKIA" + "X" * 16, "AKIA" + "ABCDEFGHIJKLMNOP", "ghp_" + "x" * 36, "hf_" + "abcdefghijklmnopqrstuvwxyz01234567", "as-" + "0" * 22):
        assert not secrets.look(f'x = "{shown}"'.encode(), "a.py"), "the form of a key is no key"


def _git(folder, *words):
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=test", "-c", "user.email=test@example.com", *words], check=True, capture_output=True).stdout


@pytest.fixture
def repository(tmp_path):
    _git(tmp_path, "init", "-q")
    return tmp_path


def test_a_key_that_was_taken_out_again_is_found_and_never_shown(repository, monkeypatch, capsys):
    planted = _planted()
    words = planted | {"password or key with its name": _password(30)}
    (repository / "settings.py").write_text("import os\n\n" + "\n".join(f'x{i} = "{v}"' for i, v in enumerate(planted.values())) + f'\npassword = "{words["password or key with its name"]}"\n', "utf-8")
    (repository / ".env").write_text("A=1\n", "utf-8")
    _git(repository, "add", "-f", ".")
    _git(repository, "commit", "-qm", "one")
    (repository / "settings.py").write_text("import os\n", "utf-8")
    _git(repository, "rm", "-q", "--cached", ".env")
    _git(repository, "commit", "-qam", "two")
    n, found = secrets.history(repository)
    assert n == 3 and {f.kind for f in found} >= {*words, "file for secrets"}, {f.kind for f in found}
    assert {(f.path, f.line) for f in found if f.kind == "key of Amazon"} == {("settings.py", 3)}
    assert secrets.history(repository, here=True) == (1, []), "the newest version is clean"
    monkeypatch.setattr(secrets, "ROOT", repository)
    assert secrets.command() == 1
    said = capsys.readouterr().out
    assert "settings.py:3" in said and "only on this computer" in said and not any(v in said for v in words.values())


def test_what_only_looks_like_a_key_is_left_alone():
    for text in ("ak-abcdefghijklmnopqrstuv", 'token = "the-name-of-the-token"', "postgresql://school_service:{password}@localhost/school", 'password = "correct horse battery"', "sk-" + "a" * 40):
        assert secrets.look(text.encode(), "docs/x.md") == [], text
    assert secrets.look(b"A=1", ".env.example") == []


def test_no_key_lies_in_this_version():
    n, found = secrets.history(here=True)
    assert n > 500 and not found, [(f.kind, f.path, f.line) for f in found]
