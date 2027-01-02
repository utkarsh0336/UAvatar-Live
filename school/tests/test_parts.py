"""`python -m school test --part 1/3`: the parts together are all tests, and none of them twice. GitHub runs them side by side (.github/workflows/school.yml)."""
from __future__ import annotations

import re

import pytest

from school import __main__ as command
from school.settings import REPO


@pytest.mark.parametrize("n", [1, 2, 3, 4, 7])
def test_the_parts_are_all_folders_and_none_twice(n):
    parts = [command.part(k, n) for k in range(1, n + 1)]
    assert sorted(f for p in parts for f in p) == sorted(command.test_folders())
    assert all(parts), "a part without a test says green and has tried nothing"


def test_every_file_with_tests_lies_in_a_folder_of_a_part():
    """A file beside these folders would be run by nobody: until 2 January 2027 that were the tests of the package for a server and of the load test."""
    there = {p.relative_to(REPO).as_posix() for top in ("school", "deploy/school") for p in (REPO / top).rglob("test_*.py")}
    assert not {f for f in there if not any(f.startswith(x + "/") for x in command.test_folders())}


def test_github_runs_every_part():
    said = (REPO / ".github/workflows/school.yml").read_text("utf-8")
    for system in ("ubuntu-latest", "windows-latest"):
        parts = re.findall(rf"os: {system}, part: (\d+)/(\d+)", said)
        assert parts and sorted(int(k) for k, _ in parts) == list(range(1, int(parts[0][1]) + 1)) and len({n for _, n in parts}) == 1, system


@pytest.mark.parametrize("wrong", ["0/3", "4/3", "1", ""])
def test_a_part_that_does_not_exist_is_refused(wrong):
    with pytest.raises(SystemExit):
        command.test(["--part", *([wrong] if wrong else [])])


def test_github_shows_the_name_of_a_test_that_failed(tmp_path):
    """Its log opens only for somebody who is signed in; on 2 January 2027 two red parts said nothing but "exit code 1"."""
    at = tmp_path / "result.xml"
    bad = '<testcase classname="a.test_b" name="test_c{}"><failure message="assert 1 == 2, 50%">line one&#10;line two</failure></testcase>'
    at.write_text(f"<testsuites><testsuite><testcase classname='a' name='good'/>{bad.format('')}</testsuite></testsuites>", "utf-8")
    assert command.notes(at) == ["::error title=a.test_b.test_c::assert 1 == 2, 50%25%0Aline one%0Aline two"]
    at.write_text(f"<testsuites><testsuite>{''.join(bad.format(i) for i in range(14))}</testsuite></testsuites>", "utf-8")
    many = command.notes(at)
    assert len(many) == 10 and many[-1].startswith("::error title=5 more::a.test_b.test_c9%0A") and not any("\n" in x for x in many)
    assert "No test ran" in command.notes(tmp_path / "nothing.xml")[0]
