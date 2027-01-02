"""Module 17: the start pages with real numbers, the page of all modules, the show, the AI teacher from module 1, and the third practice school.
`client` and `as_` come from school/tests/conftest.py; this database has only Haifa and Bergen."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from school import db
from school.modules.home import api
from school.problems import Refused
from school.settings import REPO, home

PEOPLE = {"admin@haifa": "office", "principal@haifa": "principal", "teacher@haifa": "teacher", "teacher2@haifa": "teacher", "student1@haifa": "student",
          "parent@haifa": "parent", "trustee@haifa": "trustee", "platform@uavatar": "platform"}


def start(client, as_, who: str) -> dict:
    answer = client.get("/home/start", headers=as_(who))
    assert answer.status_code == 200, answer.text
    return answer.json()


def numbers(page: dict) -> dict:
    return {n["key"]: n for n in page["numbers"]}


def test_each_person_gets_an_own_start_page(client, as_):
    for who, kind in PEOPLE.items():
        page = start(client, as_, who)
        assert page["who"] == kind, who
        assert page["numbers"] and page["steps"], who
        assert all(s["path"].startswith("/") for s in page["steps"]), who
    assert client.get("/home/start").status_code == 401


def test_the_numbers_are_real_and_add_up(client, as_):
    """Haifa has one lesson of yesterday in 8A with 7 of 8 students and 42 answers (school/demo.py)."""
    principal = start(client, as_, "principal@haifa")
    n, classes = numbers(principal), principal["tables"][0]["rows"]
    assert n["students"]["n"] == 12 and n["classes"]["n"] == 2 and n["teachers"]["n"] == 2
    assert n["lessons_3w"]["n"] == 1 == sum(r["sessions"] for r in classes)
    assert sum(r["students"] for r in classes) == 12
    eight_a = next(r for r in classes if r["name"] == "8A")
    assert (eight_a["came"], eight_a["expected"], eight_a["marked"]) == (7, 8, 42)
    assert n["attendance"]["n"] == round(100 * 7 / 8) and n["right"]["of"] == 42
    office, trustee = numbers(start(client, as_, "admin@haifa")), numbers(start(client, as_, "trustee@haifa"))
    assert {k: office[k] for k in ("today_lessons", "devices_seen")} == {k: n[k] for k in ("today_lessons", "devices_seen")}, "one start page for both, so one number"
    assert office["students"]["n"] == trustee["students"]["n"] == 12
    assert trustee["lessons_3w"]["n"] == n["lessons_3w"]["n"], "a lesson of yesterday: its day is over"
    assert trustee["right"]["of"] == trustee["attendance"]["of"] == 0, "8 students in that lesson: under ten, the trustee sees none of its answers (module 6)"


def test_a_teacher_sees_only_the_own_classes(client, as_):
    mine = {r["name"] for r in start(client, as_, "teacher@haifa")["tables"][0]["rows"]}
    other = {r["name"] for r in start(client, as_, "teacher2@haifa")["tables"][0]["rows"]}
    assert mine == {"8A", "8B"} and other == {"8B"}, "teacher leads both classes in demo.py, teacher2 only teaches 8B"
    bergen = {r["id"] for r in start(client, as_, "teacher@bergen")["tables"][0]["rows"]}
    haifa = {r["id"] for r in start(client, as_, "teacher@haifa")["tables"][0]["rows"]}
    assert bergen and not bergen & haifa, "another school"


def test_parent_and_student_see_only_their_own(client, as_):
    parent = start(client, as_, "parent@haifa")
    assert [r["name"] for r in parent["tables"][0]["rows"]] == ["Noam"]
    assert numbers(parent)["children"]["n"] == 1
    student = start(client, as_, "student1@haifa")
    assert numbers(student)["came"]["n"] == 1 and numbers(student)["came"]["of"] == 1
    assert student["may_use"] is True  # grade 8 in Israel
    absent = start(client, as_, "student8@haifa")  # the one who was not there yesterday
    assert numbers(absent)["came"]["n"] == 0


def test_the_switch_for_parents_counts_on_their_first_page_too(client, as_):
    client.put("/safety/may/parents", headers=as_("admin@haifa"), json={"on": False})
    try:
        page = start(client, as_, "parent@haifa")
        assert [n["key"] for n in page["numbers"]] == ["children"] and not page["tables"] and "child_reports" not in {s["key"] for s in page["steps"]}
    finally:
        client.put("/safety/may/parents", headers=as_("admin@haifa"), json={"on": True})
    assert start(client, as_, "parent@haifa")["tables"]


def test_the_trustee_and_the_platform_see_totals_only(client, as_):
    trustee = json.dumps(start(client, as_, "trustee@haifa"))
    for name in ("Noam", "Dana Levi", "Karim Mansour", "8A", "Tamar"):
        assert name not in trustee, name
    platform = start(client, as_, "platform@uavatar")
    rows = platform["tables"][0]["rows"]
    made = [r for r in rows if r["name"] in ("Haifa Practice School", "Bergen Practice School")]  # other modules' tests may have made schools of their own
    assert len(made) == 2 and sum(r["students"] for r in made) == 24
    assert numbers(platform)["schools"]["n"] == len(rows) and numbers(platform)["students"]["n"] == sum(r["students"] for r in rows)
    assert "Noam" not in json.dumps(platform) and "Dana Levi" not in json.dumps(platform)


@pytest.fixture
def twice():
    """For one test: Noam (student1) also sits in 8B."""
    from school import db
    with db.pool().connection() as c:
        school = c.execute("select id from core.school where name = 'Haifa Practice School'").fetchone()["id"]
        b = c.execute("select id from core.class where school_id = %s and name = '8B'", (school,)).fetchone()["id"]
        noam = c.execute("select id from core.person where lower(email) = 'student1@haifa.example'").fetchone()["id"]
        c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (b, noam, school))
    yield
    with db.pool().connection() as c:
        c.execute("delete from core.class_student where class_id = %s and person_id = %s", (b, noam))


def test_people_in_two_classes_are_counted_once(client, as_, twice):
    parent = start(client, as_, "parent@haifa")
    assert numbers(parent)["children"]["n"] == 1 and [r["name"] for r in parent["tables"][0]["rows"]] == ["Noam"]
    assert numbers(parent)["came"]["n"] == 1, "the one lesson of 8A, counted once"
    assert parent["tables"][0]["rows"][0]["class_name"] == "8A, 8B"
    assert numbers(start(client, as_, "teacher@haifa"))["my_students"]["n"] == 12, "12 different students, though Noam sits in two classes"
    trustee = start(client, as_, "trustee@haifa")
    assert numbers(trustee)["students"]["n"] == 12 and trustee["tables"][0]["rows"][0]["students"] == 12 and trustee["hidden"] == 0


@pytest.fixture
def nour():
    """For one test: student12 (Nour) leaves 8B for a class 9S of grade 9, alone, with one ended lesson where she joined and gave 4 answers, 3 of them right."""
    from school import db
    with db.pool().connection() as c:
        school = c.execute("select id from core.school where name = 'Haifa Practice School'").fetchone()["id"]
        b = c.execute("select id, year_id from core.class where school_id = %s and name = '8B'", (school,)).fetchone()
        her = c.execute("select id from core.person where lower(email) = 'student12@haifa.example'").fetchone()["id"]
        subject = c.execute("select id from core.subject where school_id = %s limit 1", (school,)).fetchone()["id"]
        small = c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, 9, '9S') returning id", (school, b["year_id"])).fetchone()["id"]
        c.execute("delete from core.class_student where class_id = %s and person_id = %s", (b["id"], her))
        c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (small, her, school))
        lesson = c.execute("""insert into core.session (school_id, class_id, subject_id, state, planned_at, started_at, ended_at)
                              values (%s, %s, %s, 'ended', now() - interval '2 days', now() - interval '2 days', now() - interval '2 days' + interval '40 minutes') returning id""",
                           (school, small, subject)).fetchone()["id"]
        c.execute("insert into core.event (school_id, kind, session_id, person_id) values (%s, 'student.joined', %s, %s)", (school, lesson, her))
        for right in (True, True, True, False):
            c.execute("insert into core.event (school_id, kind, session_id, person_id, data) values (%s, 'answer.given', %s, %s, %s)",
                      (school, lesson, her, json.dumps({"right": right})))
    yield
    with db.pool().connection() as c:
        c.execute("delete from core.class where id = %s", (small,))
        c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (b["id"], her, school))


def test_a_trustee_sees_totals_of_the_shown_grades_only(client, as_, nour):
    trustee = start(client, as_, "trustee@haifa")
    rows, got = trustee["tables"][0]["rows"], numbers(trustee)
    assert [g["grade"] for g in rows] == [8] and trustee["hidden"] == 1, "grade 9 has one student: she is counted nowhere, the page says only that one is left out"
    shown = {k: sum(g[k] for g in rows) for k in ("students", "classes", "sessions", "came", "expected", "right_n", "marked")}
    assert shown["students"] == 11 and shown["sessions"] >= 1
    assert got["students"]["n"] == shown["students"] and got["classes"]["n"] == shown["classes"] and got["lessons_3w"]["n"] == shown["sessions"]
    assert got["attendance"]["of"] == shown["expected"] and got["attendance"]["n"] == (api._percent(shown["came"], shown["expected"]) or 0)
    assert got["right"]["of"] == shown["marked"] and got["right"]["n"] == (api._percent(shown["right_n"], shown["marked"]) or 0)
    assert "9S" not in json.dumps(trustee) and "Nour" not in json.dumps(trustee)


@pytest.fixture
def ten():
    """For one test: a class 8T of ten of the students of Haifa with one ended lesson three days ago: all ten came, each gave two answers, one of them right."""
    from school import db
    with db.pool().connection() as c:
        school = c.execute("select id from core.school where name = 'Haifa Practice School'").fetchone()["id"]
        year = c.execute("select year_id from core.class where school_id = %s and name = '8A'", (school,)).fetchone()["year_id"]
        students = [r["id"] for r in c.execute("select id from core.person where school_id = %s and kind = 'student' and left_on is null order by id limit 10", (school,)).fetchall()]
        subject = c.execute("select id from core.subject where school_id = %s limit 1", (school,)).fetchone()["id"]
        klass = c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, 8, '8T') returning id", (school, year)).fetchone()["id"]
        lesson = c.execute("""insert into core.session (school_id, class_id, subject_id, state, planned_at, started_at, ended_at)
                              values (%s, %s, %s, 'ended', now() - interval '3 days', now() - interval '3 days', now() - interval '3 days' + interval '40 minutes') returning id""",
                           (school, klass, subject)).fetchone()["id"]
        for n, p in enumerate(students):
            c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (klass, p, school))
            c.execute("insert into core.event (school_id, kind, session_id, person_id) values (%s, 'student.joined', %s, %s)", (school, lesson, p))
            for q in range(2):
                c.execute("insert into core.event (school_id, kind, session_id, person_id, data) values (%s, 'answer.given', %s, %s, %s)",
                          (school, lesson, p, json.dumps({"question": f"ten-{q}", "right": q == 0})))
    yield {"school": school, "lesson": lesson, "student": students[0]}
    with db.pool().connection() as c:
        c.execute("delete from core.class where id = %s", (klass,))


def test_a_late_answer_moves_the_principals_page_but_not_the_trustees(client, as_, ten):
    """Review of module 6: the trustee's numbers come from module 6's kept days. One answer that a classroom box sends later for a lesson of three days ago
    reaches the principal; the trustee's page stays as he first saw it, so the difference of two readings is never one child's answer."""
    from school import db
    trustee, principal = start(client, as_, "trustee@haifa"), start(client, as_, "principal@haifa")
    assert numbers(trustee)["right"]["of"] == 20 and numbers(trustee)["attendance"]["of"] == 10, "the lesson of ten is a block of its own"
    with db.pool().connection() as c:
        c.execute("insert into core.event (school_id, kind, session_id, person_id, data) values (%s, 'answer.given', %s, %s, %s)",
                  (ten["school"], ten["lesson"], ten["student"], json.dumps({"question": "ten-late", "right": True})))
    after, now = start(client, as_, "trustee@haifa"), start(client, as_, "principal@haifa")
    assert numbers(now)["right"]["of"] == numbers(principal)["right"]["of"] + 1, "the principal sees the late answer"
    assert (after["numbers"], after["tables"], after["hidden"]) == (trustee["numbers"], trustee["tables"], trustee["hidden"]), "the trustee's page does not move"


def test_a_trustee_of_a_tiny_school_sees_no_percentages(client, as_, monkeypatch):
    monkeypatch.setattr(api, "SMALLEST", 100)
    trustee = start(client, as_, "trustee@haifa")
    assert numbers(trustee)["attendance"]["of"] == 0 and numbers(trustee)["right"]["of"] == 0 and trustee["tables"][0]["rows"] == [] and trustee["hidden"] == 12
    assert numbers(trustee)["students"]["n"] == 0 and numbers(trustee)["lessons_3w"]["n"] == 0


def test_steps_lead_to_real_pages_or_say_which_module_brings_them(client, as_):
    office = {s["key"]: s for s in start(client, as_, "admin@haifa")["steps"]}
    assert office["people"]["path"] == "/people/accounts", "the sign-in of the people of the school, not my own"
    parent = {s["key"]: s for s in start(client, as_, "parent@haifa")["steps"]}
    assert "agree" not in parent and parent["child_reports"]["path"] == "/reports", "a parent is only sent to pages that are there"


def test_what_waits_for_the_office_carries_its_number(client, as_):
    """A classroom that was on yesterday and is silent today is off; one that was never on waits for its code, that is no fault."""
    with db.pool().connection() as c:
        c.execute("update core.device set last_seen = now() - interval '2 days' where id = (select d.id from core.device d join core.school s on s.id = d.school_id where s.name like 'Haifa%' and d.kind = 'classroom' limit 1)")
        there = c.execute("select count(*) as n from core.device d join core.school s on s.id = d.school_id where s.name like 'Haifa%' and d.kind = 'classroom' and d.last_seen <= now() - interval '1 day'").fetchone()["n"]
    try:
        for who in ("admin@haifa", "principal@haifa"):
            off = [s for s in start(client, as_, who)["steps"] if s["key"] == "rooms_off"]
            assert there and (off[0]["n"], off[0]["path"]) == (there, "/sm/rooms")
    finally:
        with db.pool().connection() as c:
            c.execute("update core.device set last_seen = null where last_seen <= now() - interval '1 day' and school_id = (select id from core.school where name like 'Haifa%')")


def test_a_lesson_that_runs_shows_its_title_and_that_it_is_live(client, as_):
    with db.pool().connection() as c:
        mine = c.execute("""select x.id, x.state, x.started_at, l.title, k.name from core.session x join core.lesson l on l.id = x.lesson_id join core.class k on k.id = x.class_id
                            join core.school s on s.id = x.school_id where s.name like 'Haifa%' limit 1""").fetchone()
        c.execute("update core.session set state = 'running', started_at = now() where id = %s", (mine["id"],))
    try:
        for who in ("admin@haifa", "principal@haifa"):
            around = start(client, as_, who)["around"]
            assert [(x["title"], x["class_name"], x["live"], x["now"]) for x in around] == [(mine["title"], mine["name"], True, "now")]
        assert start(client, as_, "teacher@haifa")["around"] == [], "only for the office and the principal"
    finally:
        with db.pool().connection() as c:
            c.execute("update core.session set state = %s, started_at = %s where id = %s", (mine["state"], mine["started_at"], mine["id"]))


def test_the_status_words():
    assert api.read_status("Now: not started\n\n## Tasks\n\n- [ ] 5.1 a\n- [ ] 5.2 b\n\n## Waits for\n\nNothing.\n") == ("building", 0, 2)
    assert api.read_status("## Tasks\n\n- [x] 5.1 a\n- [ ] 5.2 b\n\n## Waits for\n\nNothing.\n\n## For the owner\n\nA.\n") == ("works", 1, 2)
    assert api.read_status("## Tasks\n\n- [x] 5.1 a\n\n## Waits for\n\n- M04 knowledge.search: the stand-in []\n") == ("practice", 1, 1)
    assert api.read_status("- [x] 5.1 a\nCard: being built\n") == ("building", 1, 1)
    assert api.read_status("- [ ] 5.1 a\nCard: practice data\n") == ("practice", 0, 1)


def test_sixteen_cards_with_the_word_of_their_status(client, as_):
    cards = client.get("/home/modules", headers=as_("student1@haifa")).json()
    assert [c["number"] for c in cards] == list(range(1, 17))
    parts = {c["number"]: [p["number"] for p in c["parts"]] for c in cards}
    assert parts[1] == [19, 20] and parts[3] == [18] and parts[4] == [21]
    for card in [c for c in cards if c["number"] != 1] + [p for c in cards for p in c["parts"] if p["number"] != 20]:
        file = REPO / f"docs/school/status/M{card['number']:02d}.md"
        state, done, total = api.read_status(file.read_text("utf-8"))
        assert (card["done"], card["total"]) == (done, total)
        assert card["state"] == (state if card["there"] else "building"), card["number"]
    assert cards[0]["total"] == 18
    assert cards[0]["state"] == ("works" if cards[0]["done"] == 18 else "practice" if cards[0]["done"] else "building"), "module 1 by the same rule as all others"


def test_the_show_has_ten_steps_and_only_in_practice(client, as_, monkeypatch):
    steps = client.get("/home/show", headers=as_("principal@haifa")).json()
    assert [s["n"] for s in steps] == list(range(1, 11))
    assert all(link["person"].endswith(("@cedar", "@uavatar")) for s in steps for link in s["links"])
    assert any(link["path"] == "/home/modules" for link in steps[-1]["links"])
    join = next(s for s in steps if s["key"] == "join")["links"]
    assert {link["path"] for link in join if link["person"].startswith("student")} == {"/classroom/lessons"}, "a student opens the student's classroom"
    assert [link["module"] for link in next(s for s in steps if s["key"] == "class")["links"]] == [18], "module 3 adds neither a class nor a student"
    monkeypatch.setenv("SCHOOL_LIVE", "1")  # on a server nobody can stand in for another person, so there is no show
    with pytest.raises(Refused):
        api.show(me=None)


# ---------------------------------------------------------------- the AI teacher
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
AVATAR = {"id": "eitan", "name": "Eitan", "about": "AI-made, not a real person.", "face": "photos/head_front.png", "voice": "calm",
          "pictures": [{"id": "head_front", "name": "Front", "file": "photos/head_front.png"}],
          "movements": [{"id": "talk_open", "name": "Talking", "file": "clips/talk_open/try-01/clip.mp4", "preview": "clips/talk_open/try-01/clip.webp", "seconds": 3.2,
                         "state": "done", "word": "good"},
                        {"id": "practice", "name": "Drawn", "file": "clips/x/clip.mp4", "practice": True, "state": "done", "word": "good"},
                        {"id": "to_board_1", "name": "Turning", "file": "clips/to_board_1/try-04/clip.mp4", "state": "done", "word": ""},
                        {"id": "point_2", "name": "Pointing", "file": "clips/point_2/try-06/clip.mp4", "state": "done", "word": "good", "refused": 1}],
          "voices": [{"id": "calm", "name": "Calm", "file": "voices/calm/voice.wav", "says": "Hello, class."}],
          "consent": {"file": "consent/form-1.pdf"}}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    home = tmp_path / "avatars/eitan"
    for name in ("photos/head_front.png", "clips/talk_open/try-01/clip.mp4", "voices/calm/voice.wav", "consent/form-1.pdf"):
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_bytes(PNG)
    (home / "avatar.json").write_text(json.dumps(AVATAR), "utf-8")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    monkeypatch.setenv("TRAINER_ADDRESS", "http://127.0.0.1:9")  # nobody listens there
    api._kept.clear()
    yield home
    api._kept.clear()


def test_the_teacher_comes_from_the_folder_when_the_service_is_away(client, as_, folder):
    t = client.get("/home/teacher", headers=as_("student1@haifa")).json()
    assert (t["name"], t["source"], t["trainer_id"]) == ("Eitan", "folder", "eitan")
    assert [c["id"] for c in t["clips"]] == ["talk_open"], "a practice clip, one the owner has not taken and one refused are never shown"
    assert t["voice"]["file"] == "voices/calm/voice.wav" and t["says"] == "Hello, class."
    got = client.get("/home/teacher/file", params={"path": "photos/head_front.png"}, headers=as_("parent@haifa"))
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    part = client.get("/home/teacher/file", params={"path": "photos/head_front.png"}, headers=as_("teacher@haifa") | {"Range": "bytes=0-7"})
    assert part.status_code == 206 and part.content == PNG[:8]


def test_no_file_outside_the_list(client, as_, folder):
    for path in ("consent/form-1.pdf", "avatar.json", "../eitan/avatar.json", "photos/../avatar.json", "photos/other.png",
                 "clips/to_board_1/try-04/clip.mp4", "clips/point_2/try-06/clip.mp4"):
        assert client.get("/home/teacher/file", params={"path": path}, headers=as_("teacher@haifa")).status_code == 404, path
    assert client.get("/home/teacher/file", params={"path": "photos/head_front.png"}).status_code == 401


def test_the_teacher_comes_through_the_service_of_module_1(client, as_, folder, monkeypatch):
    asked = []

    class Trainer(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            if self.path == "/avatars/eitan":
                body, kind = json.dumps(AVATAR | {"name": "Eitan from the service"}).encode(), "application/json"
            elif self.path == "/avatars/eitan/files/photos/head_front.png":
                body, kind = PNG, "image/png"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Trainer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("TRAINER_ADDRESS", f"http://127.0.0.1:{server.server_address[1]}")
    try:
        t = client.get("/home/teacher", headers=as_("teacher@haifa")).json()
        assert (t["name"], t["source"]) == ("Eitan from the service", "service")
        got = client.get("/home/teacher/file", params={"path": "photos/head_front.png"}, headers=as_("teacher@haifa"))
        assert got.status_code == 200 and got.content == PNG
        assert "/avatars/eitan/files/photos/head_front.png" in asked
    finally:
        server.shutdown()


# ---------------------------------------------------------------- the third practice school
def test_a_new_database_gets_cedar_hill_by_itself_and_its_numbers_add_up():
    # Not in pytest's own temporary folder: on GitHub's Windows runner initdb runs with a restricted token and cannot walk into it ("File exists").
    folder = home() / f"cedar-check-{os.getpid()}"
    shutil.rmtree(folder, ignore_errors=True)
    env = os.environ | {"UAVATAR_SCHOOL_DATA": str(folder), "PYTHONIOENCODING": "utf-8"}
    try:
        run = subprocess.run([sys.executable, "-m", "school.modules.home.tests.cedar_check"], cwd=REPO, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    line = next((x for x in run.stdout.splitlines() if x.startswith("CEDAR ")), None)
    assert line, run.stdout[-2000:] + run.stderr[-4000:]
    found = json.loads(line[6:])
    made = found["made"]
    assert (made["classes"], made["students"], made["teachers"], made["parents"]) == (8, 160, 12, 160)
    assert made["sessions"] == 120 and made["quizzes"] == 24, "three weeks of five school days, one lesson with the AI teacher a day in each class"
    assert found["schools"] == found["schools_after_second_start"] == 3, "Haifa, Bergen and Cedar Hill, once"
    assert found["ready"] == 3, "a quiz in the lesson runs once: three are ready, so that the lesson can be shown again"
    principal, office, trustee = (numbers(found[w]) for w in ("principal", "admin", "trustee"))
    classes = found["principal"]["tables"][0]["rows"]
    assert principal["students"]["n"] == office["students"]["n"] == trustee["students"]["n"] == sum(r["students"] for r in classes) == 160
    assert principal["classes"]["n"] == office["classes"]["n"] == trustee["classes"]["n"] == len(classes) == 8
    assert principal["teachers"]["n"] == office["teachers"]["n"] == trustee["teachers"]["n"] == 12
    assert office["parents"]["n"] == 160
    assert principal["lessons_3w"]["n"] == trustee["lessons_3w"]["n"] == sum(r["sessions"] for r in classes) == 120
    assert sum(g["students"] for g in found["trustee"]["tables"][0]["rows"]) == 160
    assert principal["attendance"]["n"] == trustee["attendance"]["n"] and principal["right"]["n"] == trustee["right"]["n"]
    assert 80 <= principal["attendance"]["n"] <= 99 and 40 <= principal["right"]["n"] <= 95
    teacher = found["teacher"]
    assert sorted(r["name"] for r in teacher["tables"][0]["rows"]) == ["8A", "8B"]
    assert numbers(teacher)["to_mark"]["n"] == 0, "the paper quiz of 8A waits for its marks, but module 5 has no page to mark it on: the page names no work that cannot be done"
    assert numbers(found["teacher4"])["to_mark"]["n"] == 0, "the science teacher does not mark a maths quiz"
    assert not any(s["key"] == "mark" for s in teacher["steps"])
    assert numbers(found["parent"])["children"]["n"] == 1 and numbers(found["student1"])["came"]["of"] == 15
    platform = found["platform"]
    cedar = next(r for r in platform["tables"][0]["rows"] if r["name"] == "Cedar Hill")
    assert cedar["students"] == 160 and cedar["built_here"] and numbers(platform)["schools"]["n"] == 3
    assert numbers(found["haifa_principal"])["students"]["n"] == 12, "Haifa stays as it is"
    assert {"principal@cedar", "admin@cedar", "teacher@cedar", "student1@cedar", "parent@cedar", "trustee@cedar"} <= set(found["sign_in"]), "on the sign-in page"


def test_the_three_weeks_are_whole_days_of_the_school():
    """The window starts at midnight of the school, 21 days before today: a number never changes with the hour of the day, and Cedar Hill's 15 days are inside."""
    from school import db
    with db.pool().connection() as c:
        school = c.execute("select id from core.school where name = 'Haifa Practice School'").fetchone()["id"]
    with db.school_by_id(school) as c:
        row = c.execute(f"""select (({api.SINCE}) at time zone 'Asia/Jerusalem')::time as clock,
                                   (now() at time zone 'Asia/Jerusalem')::date - (({api.SINCE}) at time zone 'Asia/Jerusalem')::date as days""").fetchone()
    assert str(row["clock"]) == "00:00:00" and row["days"] == 21
