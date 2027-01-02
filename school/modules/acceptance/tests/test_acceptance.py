"""Module 16: the page "What is done" reads the private table as it is, invents nothing, and only the right people see it; the guides are there
in three languages and name only pages that exist. The table here is invented: the real one and the wording of the requirements never come into git."""
from __future__ import annotations

import json
import re

import pytest

from school import app
from school.modules.acceptance import api, guide, table
from school.people import Person
from school.settings import REPO

INVENTED = """# The lines (invented for the test)

Some words before the table | with a bar.

| No | PDF | What is wanted | 26 Dec | Tasks | Line | Now | Evidence |
|---|---|---|---|---|---|---|---|
| 3 | 2.1 | A sample wish about classes | Open | 2.2 2.5 4.6 | 3 (02) | first version | branch abc, three rounds |
| 1 | 1.9 | Another invented wish | Partly | 1.8 7.9 | 6 | Works. | tried by hand \\| with a picture |

| 2 | A7 | A wish with a letter | Open | 9.8 16.8 | 12 (11) | open | |
Words of the lead between two rows.
| 4 | 9.8 | Practice only | Open | 3.9 | 4 (07) | practice | stand-in |
| 5 | 21 | Something odd | Document | 11.9 | 13 (12) | waits for a lawyer | |
| 6 | 14.2 | Not yet | Open | 14.2 | 2nd | works not yet | |
| x | 9 | not a number | Open | | | open | |
| 2 | A7 | the same number twice | Open | | | works | |

| No | After the table |
|---|---|
| 99 | is not a line: this table has no column Now |
"""


@pytest.fixture
def private(tmp_path, monkeypatch):
    folder = tmp_path / "UAvatar-school"
    folder.mkdir()
    monkeypatch.setattr(api, "private", lambda: folder)
    return folder


def test_the_table_is_read_as_the_lead_wrote_it(client, as_, private):
    (private / "lines.md").write_text(INVENTED, encoding="utf-8")
    got = client.get("/acceptance/lines", headers=as_("platform@uavatar"))
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["there"] and body["fault"] is None and body["folder"] == "UAvatar-school" and body["file"] == "lines.md"
    assert [line["no"] for line in body["lines"]] == [1, 2, 3, 4, 5, 6], "by number, across a blank line and words; a table without Now is no list"
    assert body["total"] == 6 and body["expected"] == 83 and body["skipped"] == 2, "a row without a number and a number twice are left out and counted"
    assert body["counts"] == {"works": 1, "first": 1, "practice": 1, "open": 1, "unknown": 2}
    first, third, fifth, sixth = body["lines"][0], body["lines"][2], body["lines"][4], body["lines"][5]
    assert first["state"] == "works" and first["evidence"] == "tried by hand | with a picture" and first["before"] == "Partly"
    assert third["tasks"] == ["2.2", "2.5", "4.6"] and third["modules"] == [2, 4] and third["plan"] == "3 (02)" and third["said"] == "first version"
    assert fifth["state"] == "unknown" and fifth["said"] == "waits for a lawyer", "a word that is no state is shown as it is, never counted as done"
    assert sixth["state"] == "unknown" and sixth["said"] == "works not yet", "only the exact words count: works not yet is never green"
    assert body["changed_at"]
    assert body["missing"] == list(range(7, 84)) and body["strange"] == []


def test_the_right_number_of_lines_can_still_be_the_wrong_lines(private):
    """One line missing and one too many make 83 again: the page says which."""
    rows = "\n".join(f"| {n} | 1.1 | a wish | open |" for n in [*range(1, 7), *range(8, 85)])
    (private / "lines.md").write_text("| No | PDF | What is wanted | Now |\n|---|---|---|---|\n" + rows, encoding="utf-8")
    body = table.read(private)
    assert body["total"] == body["expected"] == 83 and body["missing"] == [7] and body["strange"] == [84]


def test_without_the_private_folder_the_page_says_so(client, as_, private):
    body = client.get("/acceptance/lines", headers=as_("platform@uavatar")).json()
    assert body["there"] is False and body["fault"] == "missing" and body["lines"] == [] and body["total"] == 0
    (private / "lines.md").write_text("Only words, no table.", encoding="utf-8")
    assert client.get("/acceptance/lines", headers=as_("platform@uavatar")).json()["fault"] == "no_table"
    (private / "lines.md").write_bytes(b"\xff\xfe| \x00 broken")
    assert client.get("/acceptance/lines", headers=as_("platform@uavatar")).json()["fault"] == "unreadable"


def test_columns_are_found_by_their_titles():
    text = "| line | own words | PDF section | state in the list | first-version tasks | which module lines | state today | evidence |\n|-|-|-|-|-|-|-|-|\n| 7 | a wish | 4.2 | Open | 4.1 | 1 (04) | Works | seen |\n"
    (line,), skipped = table.parse(text)
    assert skipped == 0 and line["no"] == 7 and line["wanted"] == "a wish" and line["section"] == "4.2" and line["before"] == "Open"
    assert line["tasks"] == ["4.1"] and line["plan"] == "1 (04)" and line["state"] == "works" and line["evidence"] == "seen"


def test_only_our_admin_sees_the_table(client, as_, private):
    """The owner's decision of 27 December 2026: the table is his private list. Nobody of a school sees it, on a PC neither."""
    (private / "lines.md").write_text(INVENTED, encoding="utf-8")
    for who in ("teacher@haifa", "admin@haifa", "principal@haifa", "teacher@bergen", "student1@haifa", "parent@haifa", "trustee@haifa"):
        got = client.get("/acceptance/lines", headers=as_(who))
        assert got.status_code == 403 and got.json()["code"] == "no_right", who
    assert client.get("/acceptance/lines").status_code == 401
    office = Person("1", "U1", "Office", frozenset({"school_admin"}), "s")
    ours = Person("3", "U3", "Admin", frozenset({"platform_admin"}))
    assert not api.may_read_lines(office) and api.may_read_lines(ours)


GUIDES = REPO / "docs/school/papers/guides"
WHO, CODES = ("teacher", "office", "admin", "student", "parents"), ("en", "he", "ar")
LINK = re.compile(r"\[([^\]]+)\]\(#(/[^)]*)\)")
PAGE = re.compile(r'\{ path: "([^"]+)", title: "([^"]+)", (.*)')


def _guide(who: str, code: str) -> str:
    return (GUIDES / f"{who}.{code}.md").read_text(encoding="utf-8")


def _marks(text: str) -> list[tuple[str, str | None]]:
    return [(m[1], m[2]) for line in text.splitlines() if (m := guide.MARK.search(line))]


def _pages() -> dict[str, tuple[str, str]]:
    """Every page of this app: its address, the key of its title, and the rest of its line in pages.tsx (the four roles list theirs in main, care and shared)."""
    found = {}
    for file in (f for name in ("pages", "main", "care", "shared") for f in (REPO / "frontend/src/school/modules").glob(f"*/{name}.tsx")):
        found |= {m[1]: (m[2], m[3]) for m in PAGE.finditer(file.read_text(encoding="utf-8"))}
    return found


def _texts(code: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for file in (REPO / "frontend/src/school").glob(f"**/texts/{code}.json"):
        found |= json.loads(file.read_text(encoding="utf-8"))
    return found


@pytest.mark.parametrize("who", WHO)
def test_each_guide_is_there_in_three_languages_with_the_same_steps(who):
    def shape(text: str) -> list[tuple]:
        """For each heading, step and point: what it is, its mark, and the pages it names."""
        return [(line.split(" ")[0], *[(m[1], bool(m[2])) for m in [guide.MARK.search(line)] if m], *[path for _, path in LINK.findall(line)], line.count('"'))
                for line in text.splitlines() if line.startswith(("#", "- ")) or re.match(r"\d+\. ", line)]

    english = shape(_guide(who, "en"))
    for code in CODES:
        text = _guide(who, code)
        assert text.startswith("# ") and "{" not in text and "[[" not in text, f"{who}.{code}"
        for mine, theirs in zip(shape(text), english):
            assert mine == theirs, f"{who}.{code}.md has another step, mark, page or number of quoted words than the English one"
        assert len(shape(text)) == len(english), f"{who}.{code}.md"


MENUS = {"um": "admin", "sm": "office", "te": "teacher", "st": "student", "fa": "parents"}


def _menus() -> dict[str, list[tuple[str, str]]]:
    """The menu of every role, as (key of its word, address): kit/menu.ts."""
    menu = (REPO / "frontend/src/school/kit/menu.ts").read_text(encoding="utf-8")
    return {mod: re.findall(r'key: "([^"]+)".*?path: "([^"]+)"', re.search(rf"^  {mod}: \[\n(.*?)^  \],", menu, re.S | re.M)[1]) for mod in MENUS}


@pytest.mark.parametrize("code", CODES)
def test_a_guide_names_only_pages_that_are_there_and_by_their_name_in_the_menu(code):
    pages, texts, menu = _pages(), _texts(code), {(MENUS[mod], path): f"kit.tab.{mod}.{key}" for mod, tabs in _menus().items() for key, path in tabs}
    for who in WHO:
        for name, path in LINK.findall(guide.cut(_guide(who, code), guide.modules())):
            assert path in pages, f"{who}.{code}.md names {path}, which is no page of this app: does its line carry the mark of its module?"
            said = texts[menu.get((who, path)) or pages[path][0]]
            assert name == said, f"{who}.{code}.md calls {path} \"{name}\", the menu says \"{said}\""


def test_every_page_of_the_menu_stands_in_a_guide():
    """What a person finds in the menu (kit/menu.ts) has a line in the guide of this role."""
    for mod, tabs in _menus().items():
        who, tabs = MENUS[mod], [path for _, path in tabs]
        named = {path for _, path in LINK.findall(_guide(who, "en"))}
        assert len(tabs) > 3 and not set(tabs) - named, f"in the menu, but not in {who}.en.md: {sorted(set(tabs) - named)}"


@pytest.mark.parametrize("code", CODES)
@pytest.mark.parametrize("who", WHO)
def test_what_is_not_in_the_app_stands_under_not_there_yet(who, code):
    """Each module of a guide taken away alone, and all of them together."""
    text = _guide(who, code)
    marks = _marks(text)
    every = {name for name, _ in marks}
    heading = [line for line in text.splitlines() if line.startswith("## ")][-1]
    whole = guide.cut(text, every)
    assert "<!--" not in whole and "-->" not in whole
    last = lambda t: t.split(heading + "\n", 1)[1]
    assert every and not guide.MARK.search(heading) and "\n" not in heading
    for away in [*[{m} for m in sorted(every)], every]:
        left = guide.cut(text, every - away)
        assert "<!--" not in left
        for name in away:
            assert f"(#/{name}" not in left, f"{who}.{code}.md still names a page of {name}, which is not there"
            said = {words for n, words in marks if n == name and words}
            assert said, f"{who}.{code}.md: {name} has no words for \"Not there yet\""
            for words in said:
                assert f"- {words}\n" in last(left), f"{who}.{code}.md: {words}"
                assert words not in whole, "what is there does not stand under not there yet"
        assert last(left).startswith(last(whole).rstrip("\n")), "what is never there stays"


def test_a_part_ends_where_the_next_begins():
    text = "# A\n\n## One <!-- box: Later one. -->\n\n1. Gone <!-- links: Never said, its part is gone. -->\n### Small\n- gone\n\n## Two\n\n- stays\n- away <!-- links: Later two. -->\n- away without a word <!-- links -->\n\n## Not there yet\n\n- A thing.\n"
    assert guide.cut(text, set()) == "# A\n\n## Two\n\n- stays\n\n## Not there yet\n\n- A thing.\n- Later one.\n- Later two.\n"
    assert guide.cut(text, {"box", "links"}).count("\n- ") == 5 and "<!--" not in guide.cut(text, {"box", "links"})


def test_the_guide_knows_the_modules_as_the_service_does():
    assert set(app.names()) == guide.modules() and "acceptance" in guide.modules()


def test_the_page_gets_the_guide_of_this_app(client, as_, monkeypatch):
    ask = lambda: client.get("/acceptance/guides/office?language=en", headers=as_("admin@haifa")).json()["text"]
    monkeypatch.setattr(guide, "modules", lambda: {"camera"})
    here = ask()
    monkeypatch.setattr(guide, "modules", lambda: set())
    gone = ask()
    assert "(#/camera)" in here and "(#/camera)" not in gone and gone.rstrip().count("\n- ") and "raised hands" in gone.split("## Not there yet")[1]


def test_the_guide_comes_in_the_language_asked(client, as_):
    got = client.get("/acceptance/guides/teacher?language=he", headers=as_("teacher@haifa"))
    assert got.status_code == 200 and got.json()["language"] == "he" and got.json()["text"].startswith("# מדריך")
    own = client.get("/acceptance/guides/office", headers=as_("admin@haifa")).json()
    assert own["who"] == "office" and own["language"] == own["asked"]
    assert client.get("/acceptance/guides/admin?language=ar", headers=as_("platform@uavatar")).json()["text"].startswith("# دليل")


def test_a_missing_language_falls_back_to_english_and_says_so(client, as_, tmp_path, monkeypatch):
    (tmp_path / "teacher.en.md").write_text("# Guide\n", encoding="utf-8")
    monkeypatch.setattr(api, "GUIDES", tmp_path)
    body = client.get("/acceptance/guides/teacher?language=ar", headers=as_("teacher@haifa")).json()
    assert body["asked"] == "ar" and body["language"] == "en"
    gone = client.get("/acceptance/guides/office", headers=as_("teacher@haifa"))
    assert gone.status_code == 404 and gone.json()["code"] == "no_guide"


def test_students_and_parents_read_their_own_guide_and_staff_read_all(client, as_):
    """Who works for the school hands the guides of students and parents out on paper; nobody else needs the guide of another role."""
    may = {"student1@haifa": {"student"}, "parent@haifa": {"parents"}, "teacher@haifa": set(WHO), "admin@haifa": set(WHO), "platform@uavatar": set(WHO)}
    for person, guides in may.items():
        for who in WHO:
            got = client.get(f"/acceptance/guides/{who}?language=en", headers=as_(person))
            assert got.status_code == (200 if who in guides else 403), (person, who)
            assert got.status_code == 403 or got.json()["text"].startswith("# Guide for"), who
    assert client.get("/acceptance/guides/student").status_code == 401
    assert client.get("/acceptance/guides/trustee", headers=as_("teacher@haifa")).status_code == 422
    assert client.get("/acceptance/guides/teacher?language=de", headers=as_("teacher@haifa")).status_code == 422
    assert client.get("/acceptance/guides/..%2F..%2Fsettings", headers=as_("teacher@haifa")).status_code in (404, 422)


def _labels(code: str) -> list[re.Pattern]:
    """The words of the app. Not those that are almost only a place for something: "{a} {b}" fits every quote of two words, so nineteen words that no page has passed here."""
    says = lambda v: "{" not in v or len(re.sub(r"\{\w+\}|[\W\d_]", "", v)) >= (3 if v.count("{") == 1 else 8)  # noqa: E731 - letters that stand there whatever is put in
    return [re.compile("^" + re.sub(r"\\\{\w+\\\}", ".+", re.escape(v)) + "$") for v in (re.sub(r'"([^"]*)"', r"«\1»", v) for v in _texts(code).values() if says(v))]  # quotes inside a word of the app are «» in a guide


def test_a_word_that_no_page_has_is_found():
    for code in CODES:
        assert not [l.pattern for l in _labels(code) if l.match("Zzyzx qwrtp")], code


@pytest.mark.parametrize("code", CODES)
def test_every_quoted_word_of_a_guide_is_a_word_of_the_app(code):
    """What a guide puts in quotes is what the person sees on a button, a tab or a field, in the same language ({name} stands for any name)."""
    labels = _labels(code)
    for who in WHO:
        for quoted in re.findall(r'"([^"]+)"', re.sub(r"`[^`]+`", "", guide.cut(_guide(who, code), guide.modules()))):
            assert any(l.match(quoted) for l in labels), f"{who}.{code}.md: \"{quoted}\" is no word of the app"
