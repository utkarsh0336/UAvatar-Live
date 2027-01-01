"""Lessons: from a chapter to a lesson, checked, changed, approved; the ten Class 8 lessons; and the walls around them."""
from __future__ import annotations

import json
import re
import time

import psycopg
import pytest

from school import db
from school.people import by_email
from school.modules.knowledge.tests import files as knowledge_files
from school.modules.lessons import book, checks, maker, offers, sources, teacher
from school.modules.lessons.sample import class8
from trainer.contract import Lesson

# A small chapter in the form of the book, written for this test, not taken from the book: module 4 reads its last two pages as a PDF.
PAGES = ["Front page"] * 8 + [
    "1.1 Add Numbers\nLearning Objectives\nBy the end of this section, you will be able to:\nAdd whole numbers\nCheck a sum\nBe Prepared!\n"
    "A sum is the result of adding two numbers. We call the numbers that we add the addends.\nTRY IT : : 1.1 Add whole numbers: 7 + 8\n",
    "To check a sum, we add the addends again in the other order. The result is called the sum.\nTRY IT : : 1.2 Check a sum: 9 + 6 = 15\n",
]
STAFF = ["teacher@haifa", "teacher2@haifa", "admin@haifa", "principal@haifa"]
NOBODY = ["student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"]
ADMIN = {"X-Stand-In": "platform@uavatar"}


@pytest.fixture(autouse=True)
def no_trainer(monkeypatch):
    monkeypatch.setenv("TRAINER_ADDRESS", "http://127.0.0.1:9")  # nobody answers there: the board is shown without him
    teacher._kept.clear()


def eitan(who: str = "teacher@haifa") -> str:
    me = by_email(f"{who}.example")
    with db.school(me) as c:
        return str(c.execute("select id from core.avatar where trainer_id = 'eitan'").fetchone()["id"])


def _give(client, title: str, licence: str, allowed_by: str = "UAvatar") -> dict:
    """UAvatar's knowledge admin (module 4, through its own calls) approves a small book with its licence, puts it into a set and attaches the
    set to Eitan."""
    made = client.post("/knowledge/admin/books", headers=ADMIN, content=knowledge_files.pdf(PAGES[8:]),
                       params={"title": title, "subject": "maths", "grade": 8, "language": "en", "name": "numbers.pdf"})
    assert made.status_code == 201, made.text
    id = made.json()["id"]
    for _ in range(200):
        if client.get(f"/knowledge/admin/books/{id}", headers=ADMIN).json()["state"] != "reading":
            break
        time.sleep(0.05)
    assert client.post(f"/knowledge/admin/books/{id}/check", headers=ADMIN).status_code == 200
    ok = client.post(f"/knowledge/admin/books/{id}/approve", headers=ADMIN, json={"licence": licence, "allowed_by": allowed_by, "sure": True})
    assert ok.status_code == 200, ok.text
    s = client.post("/knowledge/admin/sets", headers=ADMIN, json={"name": f"Maths class 8 ({title})", "subject": "maths", "grade": 8, "language": "en", "version": 1}).json()
    assert client.post(f"/knowledge/admin/sets/{s['id']}/books", headers=ADMIN, json={"book_id": id}).status_code == 200
    assert client.post("/knowledge/admin/avatars/eitan/sets", headers=ADMIN, json={"set_id": s["id"]}).status_code == 200
    return {"set_id": s["id"], "book_id": id}


def _take_away(given: dict) -> None:
    with db.pool().connection() as c:
        c.execute("delete from knowledge.attached where set_id = %s", (given["set_id"],))
        c.execute("delete from knowledge.set_book where set_id = %s", (given["set_id"],))
        c.execute("delete from knowledge.kset where id = %s", (given["set_id"],))
        c.execute("delete from knowledge.passage where book_id = %s", (given["book_id"],))
        c.execute("delete from knowledge.book where id = %s", (given["book_id"],))


@pytest.fixture
def attached(client):
    """A small book in a set of Eitan; afterwards all of it is taken away again."""
    given = _give(client, "Numbers (written for the test)", "Invented for the tests")
    yield given
    _take_away(given)


@pytest.fixture
def made(client, as_, attached):
    new = {"avatar_id": eitan(), "set_id": attached["set_id"], "book_id": attached["book_id"], "first_page": 1, "last_page": 2, "title": "Add Numbers"}
    answer = client.post("/lessons", headers=as_("teacher@haifa"), json=new)
    assert answer.status_code == 201, answer.text
    yield answer.json() | {"set_id": attached["set_id"]}
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        c.execute("delete from core.lesson where id = %s", (answer.json()["id"],))


# --- the ten lessons ---
@pytest.mark.parametrize("plan", class8.plans(), ids=lambda p: p["id"])
def test_each_of_the_ten_passes_every_check(plan):
    body, links = maker.build(plan)
    found = {c["name"]: c for c in checks.run(body, plan["facts"], links)}
    assert list(found) == list(checks.NAMES)
    for name, c in found.items():
        if name == "facts" and not book.there():
            assert c["ok"] is None and "not on this PC" in c["say"]
        elif name == "words":
            assert c["ok"] is False and "a teacher of the subject must look" in c["say"], "an AI wrote them: they wait for a teacher"
        else:
            assert c["ok"] is True, f"{name}: {c['say']}"
    seen = {x[1] for x in checks.said(body)}
    assert {c["name"]: c["ok"] for c in checks.run(body, plan["facts"], links, seen=seen)}["words"] is True, "after his yes"
    assert body["steps"][0]["say"] == "Hello, class. I'm Eitan, your AI teacher."
    assert Lesson.model_validate(body).sounds() == [], "no voice yet: module 1 speaks it"
    assert "CC BY 4.0" in plan["source"] and "openstax.org/details/books/prealgebra" in plan["source"]


def test_the_ten_are_for_the_whole_world():
    text = str(class8.LESSONS).lower()
    for word in ("ncert", "india", "rupee", "dollar", "cbse", "israel", "america", "miles?", "pounds?", "inch(es)?", "feet"):
        assert not re.search(rf"\b{word}\b", text), word
    assert "$" not in text
    assert len(class8.LESSONS) == 10 and len({p["topic"] for p in class8.LESSONS}) == 10


def test_every_fact_names_a_step_and_a_page():
    for plan in class8.plans():
        body, links = maker.build(plan)
        assert sorted(set(links.values())) == list(range(len(plan["facts"]))), plan["id"]
        assert all(9 <= page <= 1146 for page, _ in plan["facts"])


# --- the checks themselves ---
def test_a_wrong_sum_is_found():
    plan = class8.plans()[0]
    wrong = {**plan, "steps": [json.loads(json.dumps(s, ensure_ascii=False).replace("−8", "−2").replace("minus eight", "minus two")) for s in plan["steps"]]}
    body, links = maker.build(wrong)
    sums = next(c for c in checks.run(body, plan["facts"], links) if c["name"] == "sums")
    assert sums["ok"] is False and "−3 + (−5) = −2" in sums["say"]


def test_the_reader_of_sums():
    ok = lambda text: all(a is not None and b is not None for chain in checks._read(text) for a, b in zip(chain, chain[1:]))
    assert ok("3(x + 4) = 3 · x + 3 · 4 = 3x + 12") and ok("36% = 36/100 = 9/25") and ok("a² + b² = c²")
    assert checks._read("180 km") == [] and checks._read("LCD = 6")[0][1][0] == 6


def test_the_board_cannot_write_everything():
    body, links = maker.build({"id": "t", "title": "t", "steps": [["start", "Hello."], ["write", [["x is less than five", "x < 5"]]], ["ask", "Clear?"], ["end", "Bye."]]})
    board = next(c for c in checks.run(body) if c["name"] == "board")
    assert board["ok"] is False and "<" in board["say"]


def test_a_teacher_cannot_break_the_form():
    with pytest.raises(ValueError):
        maker.build({"id": "t", "title": "t", "steps": [["dance", "now"]]})
    body, _ = maker.build({"id": "t", "title": "t", "steps": [["start", "Hello."], ["end", "Bye."]]})
    assert next(c for c in checks.run({**body, "mood": "angry"}) if c["name"] == "form")["ok"] is False


# --- the calls ---
def test_staff_see_the_ten_waiting_and_nobody_else(client, as_):
    for who in STAFF:
        rows = client.get("/lessons", headers=as_(who)).json()
        practice = [r for r in rows if r["practice"] and r["book"] == book.BOOK["title"]]
        assert len(practice) == 10 and all(r["reviewed"] == "waits" and r["state"] in ("checked", "draft") for r in practice), who
    for who in NOBODY:
        assert client.get("/lessons", headers=as_(who)).status_code == 403, who
    assert client.get("/lessons").status_code == 401
    haifa = {r["id"] for r in client.get("/lessons", headers=as_("teacher@haifa")).json()}
    bergen = {r["id"] for r in client.get("/lessons", headers=as_("teacher@bergen")).json()}
    assert haifa and bergen and not haifa & bergen
    other = next(iter(bergen))
    assert client.get(f"/lessons/{other}", headers=as_("teacher@haifa")).status_code == 404, "another school"


def test_sources_are_only_the_attached_sets(client, as_, attached):
    found = client.get("/lessons/sources", headers=as_("teacher@haifa")).json()
    assert [s["name"] for s in found] == ["Eitan"] and [s["id"] for s in found[0]["sets"]] == [attached["set_id"]]
    assert found[0]["sets"][0]["books"][0]["id"] == attached["book_id"]
    assert client.get("/lessons/sources", headers=as_("student1@haifa")).status_code == 403


def test_a_lesson_from_a_chapter(client, as_, made):
    assert made["title"] == "Add Numbers" and made["version"] == 1 and made["state"] in ("checked", "draft")
    names = {c["name"]: c["ok"] for c in made["checks"]}
    assert names["form"] and names["timeline"] and names["movements"] and names["facts"], made["checks"]
    assert made["facts"] and all(f["page"] in (1, 2) for f in made["facts"]), "the printed page of the book"
    assert made["body"]["steps"][0]["event"] == "lesson.start"


def test_only_from_an_attached_set(client, as_, attached):
    new = {"avatar_id": eitan(), "set_id": "a-set-of-my-own", "book_id": attached["book_id"], "first_page": 1, "last_page": 2}
    refused = client.post("/lessons", headers=as_("teacher@haifa"), json=new)
    assert refused.status_code == 403 and refused.json()["code"] == "not_in_set"
    theirs = new | {"set_id": attached["set_id"], "avatar_id": eitan("teacher@bergen")}
    assert client.post("/lessons", headers=as_("teacher@haifa"), json=theirs).status_code == 404, "the avatar of another school"
    assert client.post("/lessons", headers=as_("student1@haifa"), json=new).status_code == 403
    assert client.post("/lessons", headers=as_("admin@haifa"), json=new).status_code == 403, "a teacher makes lessons"
    wide = new | {"set_id": attached["set_id"], "last_page": 90}
    assert client.post("/lessons", headers=as_("teacher@haifa"), json=wide).json()["code"] == "too_many_pages"


def test_change_approve_and_the_door(client, as_, made, attached):
    id, steps = made["id"], made["body"]["steps"]
    assert made["state"] == "checked" and made["words_ok"], made["checks"]
    steps[1]["say"] = "Today we add whole numbers, step by step."
    changed = client.put(f"/lessons/{id}", headers=as_("teacher2@haifa"), json={"title": "Adding whole numbers", "steps": steps})
    assert changed.status_code == 200, changed.text
    assert changed.json()["version"] == 2 and changed.json()["body"]["steps"][1]["say"].startswith("Today we add whole")
    assert changed.json()["state"] == "draft" and not changed.json()["words_ok"], "a sentence that is not in the book"
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        assert offers.for_door(c, f"lesson:{id}", "0.5", "en", [made["set_id"]]) is None, "not approved: not taught"
    refused = client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa"))
    assert refused.status_code == 409 and refused.json()["code"] == "needs_maths_teacher"
    looked = client.post(f"/lessons/{id}/review", headers=as_("teacher@haifa"), json={"verdict": "yes", "looked": ["right", "sums"]})
    assert looked.status_code == 201 and looked.json()["state"] == "checked" and looked.json()["reviewed"] == "yes"
    approved = client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa"))
    assert approved.status_code == 200 and approved.json()["state"] == "approved" and approved.json()["approved_by"] == "Dana Levi"
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        assert offers.for_door(c, f"lesson:{id}", "0.5", "en", [made["set_id"]])["title"] == "Adding whole numbers"
        assert offers.for_door(c, f"lesson:{id}", "0.5", "en", ["another-set"]) is None
    for who in ("student1@haifa", "admin@haifa", "teacher@bergen"):
        assert client.post(f"/lessons/{id}/approve", headers=as_(who)).status_code in (403, 404), who
    again = client.put(f"/lessons/{id}", headers=as_("teacher@haifa"), json={"title": "Adding whole numbers", "steps": steps})
    assert again.json()["state"] == "checked", "the same sentences: the maths teacher saw them"
    assert again.json()["reviewed"] == "waits", "every change waits for the maths teacher again"
    versions = client.get(f"/lessons/{id}", headers=as_("teacher@haifa")).json()["versions"]
    assert [v["n"] for v in versions] == [3, 2, 1]
    # A fact-linked sentence that the teacher changes is no longer the book's, and his yes did not see it.
    fact = next(s for s in steps if s["id"] in {x for f in made["facts"] for x in f["steps"]})
    fact["say"] = "A sum is what is left when we take one number away from another."
    wrong = client.put(f"/lessons/{id}", headers=as_("teacher@haifa"), json={"title": "Adding whole numbers", "steps": steps}).json()
    assert wrong["state"] == "draft" and not wrong["words_ok"]
    assert client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa")).json()["code"] == "needs_maths_teacher"


def test_a_book_taken_away_is_never_taught(client, as_, made, attached):
    id = made["id"]
    assert client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa")).status_code == 200
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        assert offers.for_door(c, f"lesson:{id}", "0.5", "en", [made["set_id"]]) is not None
    assert client.delete(f"/knowledge/admin/sets/{attached['set_id']}/books/{attached['book_id']}", headers=ADMIN).status_code == 200
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        assert offers.for_door(c, f"lesson:{id}", "0.5", "en", [made["set_id"]]) is None, "the knowledge admin took the book away"
    shown = client.get(f"/lessons/{id}", headers=as_("teacher@haifa")).json()
    assert shown["book_here"] is False
    assert client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa")).json()["code"] == "book_gone"
    assert client.put(f"/lessons/{id}", headers=as_("teacher@haifa"), json={"title": "x", "steps": made["body"]["steps"]}).json()["code"] == "book_gone"


def test_the_ten_are_not_taught_without_their_book_in_a_set(client, as_):
    rows = client.get("/lessons", headers=as_("teacher@haifa")).json()
    ten = next(r for r in rows if r["topic"] == "integers.add")
    assert ten["book_here"] is False and ten["maker_kind"] == "written"
    refused = client.post(f"/lessons/{ten['id']}/approve", headers=as_("teacher@haifa"))
    assert refused.status_code == 409 and refused.json()["code"] == "book_gone"
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        c.execute("update core.lesson set state = 'approved', approved_at = now() where id = %s", (ten["id"],))
        sets = [r["set_id"] for r in c.execute("select distinct set_id from lessons.made").fetchall()]
        assert offers.for_door(c, "integers.add", "0.5", "en", sets) is None, "never from a book that is in no attached set"
        c.rollback()


def test_the_service_takes_only_what_the_page_allows(client, as_, made):
    id, steps = made["id"], made["body"]["steps"]
    ask = next(s for s in steps if s["event"] == "ask.class")
    ask["wait"] = 100000
    assert client.put(f"/lessons/{id}", headers=as_("teacher@haifa"), json={"title": "x", "steps": steps}).status_code == 422
    assert client.post(f"/lessons/{id}/review", headers=as_("teacher@haifa"), json={"verdict": "no", "remark": " "}).json()["code"] == "remark_needed"
    assert client.post(f"/lessons/{id}/review", headers=as_("teacher@haifa"), json={"verdict": "yes", "looked": ["x" * 50000]}).status_code == 422


def test_a_wrong_sum_stops_the_approval(client, as_, made):
    steps = made["body"]["steps"]
    steps.insert(-2, {"id": "x", "event": "board.write", "parts": [{"say": "Two plus two is five.", "write": "2 + 2 = 5"}], "seconds": 1})
    steps.insert(-2, {"id": "y", "event": "ask.class", "say": "Is that right?", "seconds": 1, "wait": 3})
    changed = client.put(f"/lessons/{made['id']}", headers=as_("teacher@haifa"), json={"title": made["title"], "steps": steps}).json()
    assert changed["state"] == "draft" and not changed["passed"]
    refused = client.post(f"/lessons/{made['id']}/approve", headers=as_("teacher@haifa"))
    assert refused.status_code == 409 and refused.json()["code"] == "not_checked" and "sums" in refused.json()["say"]


def test_no_class_runs_with_a_lesson_that_is_not_approved(made):
    me = by_email("teacher@haifa.example")
    with db.school(me) as c:
        place = c.execute("select k.id as class, s.id as subject from core.class k, core.subject s where k.name = '8A' and s.code = 'maths'").fetchone()
        with pytest.raises(psycopg.errors.CheckViolation):
            with c.transaction():
                c.execute("insert into core.session (school_id, class_id, subject_id, lesson_id, state) values (%s, %s, %s, %s, 'running')",
                          (me.school_id, place["class"], place["subject"], made["id"]))
        c.execute("update core.lesson set state = 'approved', approved_at = now() where id = %s", (made["id"],))
        c.execute("insert into core.session (school_id, class_id, subject_id, lesson_id, state) values (%s, %s, %s, %s, 'running')",
                  (me.school_id, place["class"], place["subject"], made["id"]))
        c.rollback()


def test_the_maths_teacher_says_yes_or_no(client, as_, made):
    id = made["id"]
    assert client.post(f"/lessons/{id}/review", headers=as_("admin@haifa"), json={"verdict": "yes"}).status_code == 403
    assert client.post(f"/lessons/{id}/review", headers=as_("teacher@bergen"), json={"verdict": "yes"}).status_code == 404
    on_his_page = lambda: {p["id"]: p["reviewed"] for p in client.get("/lessons/review", headers=as_("teacher@haifa")).json()}  # noqa: E731
    assert made["words_ok"] and client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa")).json()["state"] == "approved", "every sentence is in the book: approved without him"
    assert on_his_page().get(id) == "waits", "but his page counts the new lesson too, not only the ten"
    said = client.post(f"/lessons/{id}/review", headers=as_("teacher@haifa"), json={"verdict": "no", "remark": "Step 3 is too fast.", "looked": ["sums", "facts"]})
    assert said.status_code == 201 and said.json()["reviewed"] == "no"
    refused = client.post(f"/lessons/{id}/approve", headers=as_("teacher@haifa"))
    assert refused.status_code == 409 and refused.json()["code"] == "said_no"
    page = client.get("/lessons/review", headers=as_("teacher@haifa")).json()
    assert len(page) >= 10 and all(p["review"] is None for p in page if p["id"] != id and p["topic"])
    assert client.get("/lessons/review", headers=as_("student1@haifa")).status_code == 403


def test_the_board_without_the_service_of_module_one(client, as_, made):
    shown = client.get(f"/lessons/{made['id']}/board", headers=as_("teacher@haifa")).json()
    assert shown["cues"] and shown["length"] > 10 and shown["teacher"] is None and "module 1" in shown["why"]
    assert client.get(f"/lessons/board/{eitan()}/ready", headers=as_("teacher@haifa")).status_code == 404
    assert client.get(f"/lessons/board/{eitan()}/..%2Fsecret", headers=as_("teacher@haifa")).status_code == 404
    assert client.get(f"/lessons/{made['id']}/board", headers=as_("student1@haifa")).status_code == 403


def test_what_it_holds_about_a_person(made):
    me = by_email("teacher@haifa.example")
    with db.school(me) as c:
        held = offers.export_person(c, me.id)
    assert any(str(m["lesson_id"]) == made["id"] for m in held["lessons_made"])


def test_the_licence_of_the_book_is_checked():
    assert book.BOOK["licence"] == "CC BY 4.0" and re.search(r"sha256", "sha256") and len(book.BOOK["sha256"]) == 64
    assert book.printed(245) == 237


def test_a_withdrawn_lesson_does_not_start_a_class(client, as_, made, attached):
    """Module 2's start answers 409 (not 500) when the lesson was withdrawn after the class was planned: the wall of this module holds."""
    teacher = as_("teacher@haifa")
    assert client.post(f"/lessons/{made['id']}/approve", headers=teacher).status_code == 200
    today = client.get("/classroom/today", headers=teacher).json()
    planned = client.post("/classroom/sessions", headers=teacher, json={"class_id": today["classes"][0]["id"], "lesson_id": made["id"]})
    assert planned.status_code == 201, planned.text
    assert client.post(f"/lessons/{made['id']}/withdraw", headers=teacher).status_code == 200
    started = client.post(f"/classroom/sessions/{planned.json()['id']}/do", headers=teacher, json={"what": "start"})
    assert started.status_code == 409 and started.json()["code"] == "lesson_not_approved", started.text
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        c.execute("delete from core.session where id = %s", (planned.json()["id"],))


def test_a_lesson_carries_the_licence_of_its_book(client, as_):
    """A book under CC BY-NC-SA (as Prealgebra 2e in module 4's practice set): the lesson shows that licence, live from module 4, and its source line."""
    given = _give(client, "Numbers under a licence without business use", "CC BY-NC-SA 4.0 (OpenStax, Prealgebra 2e)", "OpenStax, by its licence")
    try:
        new = {"avatar_id": eitan(), "set_id": given["set_id"], "book_id": given["book_id"], "first_page": 1, "last_page": 2, "title": ""}
        made = client.post("/lessons", headers=as_("teacher@haifa"), json=new)
        assert made.status_code == 201, made.text
        shown = client.get(f"/lessons/{made.json()['id']}", headers=as_("teacher@haifa")).json()
        assert shown["licence"] == "CC BY-NC-SA 4.0 (OpenStax, Prealgebra 2e)" and shown["allowed_by"] == "OpenStax, by its licence"
        assert shown["source"] == "From “Numbers under a licence without business use”, pages 1–2. Licence: CC BY-NC-SA 4.0 (OpenStax, Prealgebra 2e). Use allowed by: OpenStax, by its licence."
        board = client.get(f"/lessons/{made.json()['id']}/board", headers=as_("teacher@haifa")).json()
        assert board["licence"].startswith("CC BY-NC-SA 4.0")
    finally:
        with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
            c.execute("delete from core.lesson where id in (select lesson_id from lessons.made where book_id = %s)", (given["book_id"],))
        _take_away(given)


def test_a_short_chapter_of_a_teacher_comes_onto_the_board():
    """A teacher's own page with "Example: ..." and "Exercise: ...": he writes the example line by line, gives the exercise to the class, and never asks the same thing twice."""
    from school.modules.lessons.maker import Outline

    text = ("An equation with two operations is solved in two steps. First we undo the addition or subtraction, then we undo the multiplication or division.\n"
            "Example: 2x + 3 = 11. We subtract 3 from both sides and get 2x = 8. We divide both sides by 2 and get x = 4.\n"
            "Exercise: 5x - 2 = 18. We add 2 to both sides and get 5x = 20. We divide both sides by 5 and get x = 4.\n")
    steps = Outline().plan([{"text": text, "book": "b", "page": 1, "paragraph": 1}], "Two-step equations", "en", "short")["steps"]
    assert [s[1][0][1] for s in steps if s[0] == "write"] == ["2x + 3 = 11", "2x = 8", "x = 4"]
    asked = [s[1] for s in steps if s[0] == "ask"]
    assert "Try this in your notebook: 5x − 2 = 18." in asked and len(set(asked)) == len(asked)
