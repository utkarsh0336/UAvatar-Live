"""Task 16.1: points.json names for each finished requirement, by its number only, the tests that prove it: {"12": ["file::test", ...]}. The wording is private and never here.

Nothing is run here: these tests run in their own folders. This one only sees to it that no named test has gone and that the table stays clean. A number that is missing in
the table is not finished, or nothing proves it yet.
"""
from __future__ import annotations

import ast
import json
import re
from functools import cache
from pathlib import Path

import pytest

from school.settings import REPO

TABLE = Path(__file__).with_name("points.json")
POINTS = 492  # so many requirements has the private list


def read(text: str) -> dict[str, list[str]]:
    def once(pairs: list[tuple[str, list[str]]]) -> dict[str, list[str]]:
        twice = {k for k, _ in pairs if [x for x, _ in pairs].count(k) > 1}
        assert not twice, f"stands twice: {sorted(twice)}"
        return dict(pairs)
    return json.loads(text, object_pairs_hook=once)


@cache
def names(file: str) -> set[str]:
    """The tests of a file: of Python by its tree, of a page by the title in quotes."""
    text = (REPO / file).read_text("utf-8")
    if not file.endswith(".py"):
        return {m[2] for m in re.finditer(r"^\s*(?:test|it)\(([\"'`])(.*?)(?<!\\)\1", text, re.M)}
    out = set()
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            out.add(node.name)
        elif isinstance(node, ast.ClassDef):
            out |= {f"{node.name}::{x.name}" for x in node.body if isinstance(x, ast.FunctionDef | ast.AsyncFunctionDef)}
    return {n for n in out if n.rsplit("::", 1)[-1].startswith("test_")}


def missing(test: str) -> str:
    """"" when the test exists. A walk through the pages (frontend/scripts/school/*.mjs) is one file and one proof."""
    file, _, name = test.partition("::")
    if ".." in file or not (REPO / file).is_file():
        return f"no file: {test}"
    if file.startswith("frontend/scripts/school/") and file.endswith(".mjs"):
        return f"a walk has no name of a test: {test}" if name else ""
    return "" if name in names(file) else f"no test: {test}"


def test_every_named_test_exists():
    assert not [said for tests in read(TABLE.read_text("utf-8")).values() for t in tests if (said := missing(t))]


def test_each_number_stands_once_and_has_a_test():
    table = read(TABLE.read_text("utf-8"))
    assert all(re.fullmatch(r"[1-9]\d{0,2}", n) and int(n) <= POINTS for n in table), "a number of the list and nothing else: the wording is private"
    assert [int(n) for n in table] == sorted(int(n) for n in table)
    assert all(tests and len(set(tests)) == len(tests) for tests in table.values())


def test_it_notices_what_is_wrong():
    with pytest.raises(AssertionError, match="stands twice"):
        read('{"1": ["a"], "2": ["b"], "1": ["c"]}')
    here = "school/tests/acceptance/test_points.py"
    assert missing(f"{here}::test_it_notices_what_is_wrong") == ""
    assert missing(f"{here}::read").startswith("no test") and missing(f"{here}::test_gone").startswith("no test") and missing("school/gone.py::test_x").startswith("no file")
    page = "frontend/src/school/modules/camera/counting.test.ts"
    assert missing(f"{page}::a hand is up when a wrist is above the nose and above its elbow") == "" and missing(f"{page}::a hand is up").startswith("no test")
