"""One list of languages for the service (trainer/data/languages.json, read by trainer/languages.py and school/languages.py) and one for the pages (kit/texts-core.ts).

This test finds every other fixed list, such as ("en", "he", "ar") or "he" | "ar". Those that are still there stand in LEFT with their number: a new one fails, and one that is gone has to
leave LEFT too, so the number only goes down. The migrations that have run keep their own lists; a new language gets a migration of its own."""
from __future__ import annotations

import json
import re

from school.languages import ALL, CODES, Language, direction
from school.settings import REPO

LIST = re.compile(r"""["']he["']\s*[,|]\s*["']ar["']""")
LEFT = {
    "school/modules/masters/practice.py": 1,  # which invented student speaks what
    # the avatar: which languages have tables of their own for numbers (not which languages there are)
    "trainer/checks/tongues.py": 1,
}


def test_nobody_keeps_a_second_list():
    files = [*(REPO / "school").rglob("*.py"), *(REPO / "trainer").rglob("*.py"), *(REPO / "frontend/src/school").rglob("*.ts"), *(REPO / "frontend/src/school").rglob("*.tsx")]
    found = {}
    for f in files:
        name = f.relative_to(REPO).as_posix()
        if "/tests/" in name or "/sample/" in name or ".test." in name:
            continue
        if n := len(LIST.findall(f.read_text("utf-8"))):
            found[name] = n
    new = {k: n for k, n in found.items() if n > LEFT.get(k, 0)}
    gone = {k: n for k, n in LEFT.items() if found.get(k, 0) < n}
    assert not new, f"take it from school/languages.py or kit/texts-core.ts: {new}"
    assert not gone, f"these are gone: take them out of LEFT too: {gone}"


def test_the_list_of_the_service_and_that_of_the_pages_are_the_same():
    pages = re.findall(r'\{ code: "(\w+)", name: "([^"]+)", dir: "(\w+)" \}', (REPO / "frontend/src/school/kit/texts-core.ts").read_text("utf-8"))
    assert pages == [(t.code, t.name, t.dir) for t in ALL]
    assert Language.__args__ == CODES and direction("he") == "rtl" and direction("en") == "ltr"


def test_every_language_has_every_file_of_texts():
    for folder in {f.parent for f in (REPO / "frontend/src/school").glob("**/texts/*.json")}:
        assert {f.stem for f in folder.glob("*.json")} == set(CODES), folder
    for name in ("aloud_examples", "test_sentences"):
        assert set(json.loads((REPO / f"trainer/data/{name}.json").read_text("utf-8"))["read_by"]) <= set(CODES), name
