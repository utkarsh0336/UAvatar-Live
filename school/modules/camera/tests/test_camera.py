"""Module 10: the classroom camera. Off until the office switches it on for a class (10.2, PDF 6.3); two numbers for the running lesson and nothing else (10.1, PDF 6.1, 9.2)."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from school import db
from school.modules.camera import api, attention, models, offers
from school.modules.licences.tests.test_licences import ADMIN, clean, day, licence, plan, school_id
from school.people import by_email

T, OFFICE = "teacher@haifa", "admin@haifa"


@pytest.fixture(autouse=True)
def nothing_left(monkeypatch, tmp_path):
    """Begins and ends with the camera off everywhere, without a licence and without a lesson. The models of this PC are not needed: GitHub has none."""
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    monkeypatch.setattr(models, "ready", lambda: True)

    def empty():
        clean()
        api.NOW.clear()
        attention.NOW.clear()
        with db.pool().connection() as c:
            c.execute("delete from core.session where id in (select session_id from camera.run); delete from camera.run; delete from camera.class_yes; delete from camera.attention_yes")
    empty()
    yield
    empty()


@pytest.fixture
def group(client, as_) -> str:
    return next(g["id"] for g in state(client, as_)["classes"] if g["name"] == "8A")


@pytest.fixture
def licensed(client, as_):
    """UAvatar has switched the camera on for Haifa."""
    today = day("haifa")
    licence(client, as_, "haifa", plan(client, as_)["id"], today, today + timedelta(days=30))
    assert client.put(f"/licences/schools/{school_id('haifa')}/switches/camera", headers=as_(ADMIN), json={"on": True}).status_code == 200


@pytest.fixture
def lesson(client, as_, group):
    data = client.get("/classroom/today", headers=as_(T)).json()
    made = client.post("/classroom/sessions", headers=as_(T), json={"class_id": group, "lesson_id": data["lessons"][0]["id"]}).json()
    assert client.post(f"/classroom/sessions/{made['id']}/do", headers=as_(T), json={"what": "start"}).json()["state"] == "running"
    yield made["id"]
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = %s", (made["id"],))


def state(client, as_, who=T) -> dict:
    answer = client.get("/camera/state", headers=as_(who))
    assert answer.status_code == 200, answer.text
    return answer.json()


def switch(client, as_, group, on=True, why="Maths with raised hands", who=OFFICE):
    return client.put(f"/camera/classes/{group}", headers=as_(who), json={"on": on, "why": why})


def start(client, as_, group, who=T):
    return client.post(f"/camera/classes/{group}/start", headers=as_(who))


def count(client, as_, group, run, who=T, **numbers):
    return client.put(f"/camera/classes/{group}/count", headers=as_(who), json={"run": run, **numbers})


def seen(client, as_, lesson, who=T) -> dict:
    answer = client.get(f"/camera/sessions/{lesson}", headers=as_(who))
    assert answer.status_code == 200, answer.text
    return answer.json()


def said(answer) -> tuple[int, str]:
    return answer.status_code, answer.json()["code"]


# --- off, and who switches it on (10.2) ------------------------------------------------------------------------------------------------------------------------

def test_off_by_default_and_every_yes_is_needed(client, as_, group):
    at_first = state(client, as_)
    assert not at_first["uavatar_on"] and not any(g["on"] for g in at_first["classes"]) and "Ruth Halevi" in at_first["office"], "the teacher sees who can switch it on"
    assert said(start(client, as_, group)) == (409, "camera_uavatar_off")
    assert said(switch(client, as_, group)) == (409, "camera_uavatar_off"), "the office cannot go past UAvatar"
    today = day("haifa")
    licence(client, as_, "haifa", plan(client, as_)["id"], today, today + timedelta(days=30))
    assert said(start(client, as_, group)) == (409, "camera_uavatar_off"), "in the plan is not yet switched on"
    client.put(f"/licences/schools/{school_id('haifa')}/switches/camera", headers=as_(ADMIN), json={"on": True})
    assert said(start(client, as_, group)) == (409, "camera_school_off")
    assert switch(client, as_, group).status_code == 200
    assert said(start(client, as_, group)) == (409, "camera_no_lesson"), "the last thing that is missing is a lesson"


def test_the_school_switches_with_a_reason_and_the_log_says_who_when_and_why(client, as_, licensed, group):
    for no in ("", "  ", "ab"):
        assert said(switch(client, as_, group, why=no)) == (422, "camera_why")
    assert not state(client, as_)["classes"][0]["on"]
    now = switch(client, as_, group).json()
    mine = next(g for g in now["classes"] if g["id"] == group)
    assert mine["on"] and mine["who"] == "Ruth Halevi" and mine["why"] == "Maths with raised hands" and mine["at"]
    assert not next(g for g in now["classes"] if g["name"] == "8B")["on"], "one class, not the school"
    for _ in range(2):
        assert switch(client, as_, group, on=False, why="").status_code == 200, "off needs no reason, and off twice is off once"
    log = client.get("/camera/log", headers=as_("principal@haifa")).json()
    assert [(e["what"], e["who"], e["class_name"], e["why"]) for e in log[:2]] == [("off", "Ruth Halevi", "8A", ""), ("on", "Ruth Halevi", "8A", "Maths with raised hands")]
    assert all(e["at"] for e in log)
    assert [e["what"] for e in client.get("/camera/log", headers=as_("admin@bergen")).json()] == [], "another school sees nothing of it"


def test_only_the_office_switches_and_only_the_teacher_of_the_class_starts(client, as_, licensed, group):
    for who in (T, "student1@haifa", "parent@haifa", "trustee@haifa", ADMIN):
        assert said(switch(client, as_, group, who=who)) == (403, "no_right"), who
        assert said(client.get("/camera/log", headers=as_(who))) == (403, "no_right"), who
    assert said(switch(client, as_, group, who="admin@bergen"))[0] in (404, 409)
    assert switch(client, as_, group).status_code == 200
    for who in (OFFICE, "student1@haifa", "parent@haifa", ADMIN):
        assert said(start(client, as_, group, who)) == (403, "no_right"), who
    for who in ("teacher2@haifa", "teacher@bergen"):
        assert said(start(client, as_, group, who)) == (404, "no_class"), who
    assert said(start(client, as_, str(uuid4()))) == (404, "no_class")
    for who in ("student1@haifa", "parent@haifa", ADMIN):
        assert said(client.get("/camera/state", headers=as_(who))) == (403, "no_right"), who
    for who in ("parent@haifa", ADMIN):  # a student's own device may need the small networks (attention.py); they are open files and know nothing
        assert said(client.get("/camera/models/people", headers=as_(who))) == (403, "no_right"), who


def test_a_student_without_a_yes_keeps_it_off(client, as_, licensed, group, lesson, monkeypatch):
    """The yes of module 3 (task 3.5) is not there yet: this is how the camera takes it when it comes."""
    no = by_email("student3@haifa.example").id
    asked = api.ask
    monkeypatch.setattr(api, "ask", lambda what, *a, **k: str(a[1]) != str(no) if what == "people.agreed" else asked(what, *a, **k))
    switch(client, as_, group)
    assert next(g for g in state(client, as_)["classes"] if g["id"] == group)["without_yes"] == 1
    assert said(start(client, as_, group)) == (409, "camera_no_yes")
    monkeypatch.setattr(api, "ask", asked)
    run = start(client, as_, group).json()["run"]
    monkeypatch.setattr(api, "ask", lambda what, *a, **k: str(a[1]) != str(no) if what == "people.agreed" else asked(what, *a, **k))
    assert said(count(client, as_, group, run)) == (409, "camera_no_yes"), "a yes that is taken back ends the count"
    assert client.get("/camera/log", headers=as_(OFFICE)).json()[0]["why"] == "no_yes"


def test_who_has_left_the_school_is_not_asked_for_a_yes(client, as_, licensed, group, monkeypatch):
    gone, asked = by_email("student3@haifa.example").id, api.ask
    monkeypatch.setattr(api, "ask", lambda what, *a, **k: str(a[1]) != str(gone) if what == "people.agreed" else asked(what, *a, **k))
    here = lambda: next(g for g in state(client, as_)["classes"] if g["id"] == group)["without_yes"]
    assert here() == 1
    with db.school(by_email("admin@haifa.example")) as c:
        c.execute("update core.person set left_on = current_date where id = %s", (gone,))
    try:
        assert here() == 0
    finally:
        with db.school(by_email("admin@haifa.example")) as c:
            c.execute("update core.person set left_on = null where id = %s", (gone,))


def test_without_the_models_it_does_not_start(client, as_, licensed, group, monkeypatch):
    switch(client, as_, group)
    monkeypatch.setattr(models, "ready", lambda: False)
    assert not state(client, as_)["models_ready"]
    assert said(start(client, as_, group)) == (409, "camera_no_models")


# --- the count of a lesson (10.1) --------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def counting(client, as_, licensed, group, lesson) -> str:
    assert switch(client, as_, group).status_code == 200
    begun = start(client, as_, group)
    assert begun.status_code == 200 and begun.json()["lesson"]["id"] == lesson, begun.text
    return begun.json()["run"]


def test_the_teacher_sees_three_hands_and_everybody_sees_the_sign(client, as_, counting, group, lesson):
    assert seen(client, as_, lesson) == {"on": True, "people": None, "hands": None, "heads": False}
    assert count(client, as_, group, counting, people=12, hands=3).status_code == 200
    assert seen(client, as_, lesson) == {"on": True, "people": 12, "hands": 3, "heads": False}
    for who in ("student1@haifa", OFFICE):
        assert seen(client, as_, lesson, who) == {"on": True, "people": None, "hands": None, "heads": False}, f"{who} sees that it counts, not what"
    for who in ("student9@haifa", "teacher2@haifa", "teacher@bergen"):
        assert said(client.get(f"/camera/sessions/{lesson}", headers=as_(who))) == (404, "no_session"), who
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.on(c, lesson)
    assert client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": counting}).status_code == 204
    assert seen(client, as_, lesson) == {"on": False, "people": None, "hands": None, "heads": False} and not api.NOW
    assert said(count(client, as_, group, counting, people=1, hands=0)) == (409, "camera_ended")
    log = client.get("/camera/log", headers=as_(OFFICE)).json()
    assert [(e["what"], e["who"], e["why"]) for e in log[:2]] == [("stopped", "Dana Levi", "teacher"), ("started", "Dana Levi", "")]


@pytest.mark.parametrize("more", [{"picture": "data:image/png;base64,iVBORw0KGgo="}, {"image": "x"}, {"name": "Noam"}, {"names": ["Noam"]}, {"person_id": str(uuid4())}, {"faces": 3}])
def test_a_picture_or_a_name_is_refused(client, as_, counting, group, lesson, more):
    assert said(count(client, as_, group, counting, people=2, hands=1, **more)) == (422, "wrong_input")
    assert seen(client, as_, lesson)["people"] is None and not api.NOW


@pytest.mark.parametrize("numbers", [{"people": 2}, {"hands": 1}, {"people": 1, "hands": 2}, {"people": -1, "hands": 0}, {"people": 500, "hands": 0}, {"people": True, "hands": False},
                                     {"people": 2.5, "hands": 1}, {"people": "2", "hands": "1"}, {"people": [1, 2], "hands": 0}])
def test_only_two_whole_numbers_that_can_be_true(client, as_, counting, group, numbers):
    assert said(count(client, as_, group, counting, **numbers)) == (422, "wrong_input")


def test_no_file_can_be_sent(client, as_, counting, group):
    for send in ({"files": {"picture": ("a.png", b"\x89PNG", "image/png")}}, {"content": b"\x89PNG\r\n"}):
        assert client.put(f"/camera/classes/{group}/count", headers=as_(T), **send).status_code == 422
        assert client.post(f"/camera/classes/{group}/stop", headers=as_(T), **send).status_code == 422


def test_the_numbers_are_in_no_table_and_go_after_twenty_seconds(client, as_, counting, group, lesson, monkeypatch):
    assert count(client, as_, group, counting, people=147, hands=113).status_code == 200
    with db.pool().connection() as c:
        c.execute("set role none")
        tables = c.execute("select format('%I.%I', schemaname, tablename) as t from pg_tables where schemaname in ('camera', 'classroom', 'core')").fetchall()
        for t in tables:
            for row in c.execute(f"select to_jsonb(x) as r from {t['t']} x where to_jsonb(x)::text ~ '\\m(147|113)\\M'").fetchall():
                kept = {k: v for k, v in row["r"].items() if k != "n"}  # the log counts its own rows: in a long run one of them is the 113th
                assert not {147, 113} & set(leaves(kept)), f"{t['t']} keeps a number of the camera"
    monkeypatch.setattr(api, "FORGET", 1)
    monkeypatch.setattr(api, "GONE", 1)
    until = time.monotonic() + 6
    while api.NOW and time.monotonic() < until:
        time.sleep(0.1)
    assert not api.NOW, "forgotten by itself, without a call"
    assert seen(client, as_, lesson) == {"on": False, "people": None, "hands": None, "heads": False}, "a browser that is gone counts nothing: the sign goes too"


def leaves(x) -> list:
    return [v for y in (x.values() if isinstance(x, dict) else x) for v in leaves(y)] if isinstance(x, dict | list) else [x]


def test_the_office_or_uavatar_stops_a_running_count_at_once(client, as_, counting, group, lesson):
    count(client, as_, group, counting, people=3, hands=1)
    assert switch(client, as_, group, on=False, why="").status_code == 200
    assert seen(client, as_, lesson)["on"] is False and not api.NOW
    assert said(count(client, as_, group, counting, people=3, hands=1)) == (409, "camera_school_off"), "the page hears why, and closes the camera"
    switch(client, as_, group)
    again = start(client, as_, group).json()["run"]
    client.put(f"/licences/schools/{school_id('haifa')}/switches/camera", headers=as_(ADMIN), json={"on": False})
    assert said(count(client, as_, group, again, people=3, hands=1)) == (409, "camera_uavatar_off")
    assert client.get("/camera/log", headers=as_(OFFICE)).json()[0]["why"] == "uavatar"


def test_the_sign_stays_longer_than_the_page_keeps_the_camera_open(client, as_, counting, group, lesson):
    """The page closes the camera 12 seconds after the last sign of life that was answered (run.ts). Then the sign must still be there."""
    here = (Path(api.__file__).parents[3] / "frontend/src/school/modules/camera/run.ts").read_text("utf-8")
    patience, beat = (int(re.search(rf"export const {name} = ([\d_]+);", here)[1]) / 1000 for name in ("PATIENCE", "BEAT"))
    assert beat <= 5 and 2 * beat <= patience and patience + 15 <= api.GONE
    with db.pool().connection() as c:
        c.execute("update camera.run set seen_at = seen_at - make_interval(secs => %s) where id = %s", (patience + 13, counting))
    assert seen(client, as_, lesson)["on"]


def test_it_ends_with_the_lesson(client, as_, counting, group, lesson):
    count(client, as_, group, counting, people=3, hands=1)
    client.post(f"/classroom/sessions/{lesson}/do", headers=as_(T), json={"what": "end"})
    assert seen(client, as_, lesson) == {"on": False, "people": None, "hands": None, "heads": False}
    assert said(count(client, as_, group, counting, people=3, hands=1)) == (409, "camera_lesson_over")
    assert said(count(client, as_, group, counting)) == (409, "camera_ended")


def in_lesson(client, as_, lesson, run, who=T, **numbers):
    return client.put(f"/camera/sessions/{lesson}/count", headers=as_(who), json={"run": run, **numbers})


def test_the_numbers_name_their_lesson_so_that_the_right_copy_of_the_service_gets_them(client, as_, counting, group, lesson):
    """The numbers live in the memory of one copy. The server in front sends a call to the copy of its lesson when the lesson stands in the address: then whoever asks for them finds them."""
    assert in_lesson(client, as_, lesson, counting, people=12, hands=3).status_code == 200
    assert seen(client, as_, lesson)["people"] == 12 and list(api.NOW) == [counting]
    front = (Path(api.__file__).parents[3] / "deploy/school/Caddyfile").read_text("utf-8")
    of_lesson = re.search(r"path_regexp lesson (\S+)", front)[1]
    for path in (f"/camera/sessions/{lesson}/count", f"/camera/sessions/{lesson}", f"/camera/attention/{lesson}"):
        assert re.match(of_lesson, path)[1] == lesson, path
    assert not re.match(of_lesson, f"/camera/classes/{group}/count"), "why the class in the address was not enough"


def test_a_count_only_goes_into_its_own_lesson(client, as_, counting, group, lesson):
    assert said(in_lesson(client, as_, str(uuid4()), counting, people=1, hands=0)) == (404, "no_session")
    for who, code in (("teacher2@haifa", 404), ("teacher@bergen", 404), ("student1@haifa", 403), (OFFICE, 403)):
        assert in_lesson(client, as_, lesson, counting, who, people=1, hands=0).status_code == code, who
    other = planned(client, as_, group)
    try:
        assert said(in_lesson(client, as_, other, counting, people=9, hands=9)) == (409, "camera_other_place"), "the run belongs to another lesson of the same class"
        assert seen(client, as_, lesson)["people"] is None and seen(client, as_, other) == {"on": False, "people": None, "hands": None, "heads": False}
        assert said(in_lesson(client, as_, lesson, counting, people=2, hands=1, picture="x")) == (422, "wrong_input")
    finally:
        forget(other)


@pytest.mark.parametrize("old", [True, False])
def test_when_the_next_lesson_of_the_class_has_begun_the_camera_of_the_last_one_goes_off(client, as_, counting, group, lesson, old):
    """The teacher forgot to end the first lesson. The screens now show the second one, and there no sign says that a camera counts: so it must not go on."""
    assert count(client, as_, group, counting, people=3, hands=1).status_code == 200
    second = planned(client, as_, group)
    try:
        assert client.post(f"/classroom/sessions/{second}/do", headers=as_(T), json={"what": "start"}).json()["state"] == "running"
        sent = count(client, as_, group, counting, people=20, hands=7) if old else in_lesson(client, as_, lesson, counting, people=20, hands=7)
        assert said(sent) == (409, "camera_lesson_over") and "next lesson" in sent.json()["say"]
        for id in (lesson, second):
            assert seen(client, as_, id) == {"on": False, "people": None, "hands": None, "heads": False}
        assert log(client, as_)[0] == ("stopped", "Dana Levi", "lesson_over") and not api.NOW
        again = start(client, as_, group).json()
        assert again["lesson"]["id"] == second and in_lesson(client, as_, second, again["run"], people=4, hands=0).status_code == 200
        assert seen(client, as_, second)["people"] == 4 and seen(client, as_, lesson)["people"] is None
    finally:
        forget(second)


def planned(client, as_, group) -> str:
    data = client.get("/classroom/today", headers=as_(T)).json()
    return client.post("/classroom/sessions", headers=as_(T), json={"class_id": group, "lesson_id": data["lessons"][0]["id"]}).json()["id"]


def forget(session: str) -> None:
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = %s", (session,))


def log(client, as_) -> list[tuple]:
    return [(e["what"], e["who"], e["why"]) for e in client.get("/camera/log", headers=as_(OFFICE)).json()]


def test_no_camera_without_a_lesson(client, as_, licensed, group, request):
    """The office allows it "in a lesson", and the sign can only stand on the screens of a lesson."""
    switch(client, as_, group)
    before = log(client, as_)
    assert said(start(client, as_, group)) == (409, "camera_no_lesson")
    assert log(client, as_) == before and not next(g for g in state(client, as_)["classes"] if g["id"] == group)["counting"]
    lesson = request.getfixturevalue("lesson")
    assert start(client, as_, group).json()["lesson"]["id"] == lesson
    assert seen(client, as_, lesson)["on"]


def test_the_log_says_that_it_began_only_when_it_did(client, as_, counting, group):
    before = log(client, as_)
    assert before[0][0] == "on", "the click alone is not yet a count"
    client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": counting, "opened": False})
    assert log(client, as_)[:2] == [("not_opened", "Dana Levi", ""), before[0]]
    run = start(client, as_, group).json()["run"]
    count(client, as_, group, run)
    assert log(client, as_)[0][0] == "not_opened"
    for _ in range(2):
        count(client, as_, group, run, people=2, hands=1)
    assert log(client, as_)[:2] == [("started", "Dana Levi", ""), ("not_opened", "Dana Levi", "")], "with the first number, once"
    client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": run, "opened": False})
    assert log(client, as_)[0] == ("stopped", "Dana Levi", "teacher"), "it did count, whatever the page says"
    run = start(client, as_, group).json()["run"]
    client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": run, "opened": True})
    assert [e[0] for e in log(client, as_)[:2]] == ["stopped", "started"], "a camera was open, although no number came"


@pytest.mark.parametrize("who, path", [(T, "/camera/state"), (OFFICE, "/camera/state"), (OFFICE, "/camera/log"), (T, "/camera/sessions/{}"), ("student1@haifa", "/camera/sessions/{}")])
def test_whoever_looks_closes_a_count_that_is_silent(client, as_, counting, group, lesson, who, path):
    """The browser was gone without a word: the log says when the count ended, with the time of the last sign of life, and that it was the count of the teacher."""
    count(client, as_, group, counting, people=2, hands=1)
    with db.pool().connection() as c:
        last = c.execute("update camera.run set seen_at = seen_at - interval '40 seconds' where id = %s returning seen_at", (counting,)).fetchone()["seen_at"]
    assert client.get(path.format(lesson), headers=as_(who)).status_code == 200
    with db.pool().connection() as c:
        assert not c.execute("select 1 from camera.run where id = %s", (counting,)).fetchone()
        assert c.execute("select data from classroom.message where session_id = %s and kind = 'camera' order by n desc limit 1", (lesson,)).fetchone()["data"] == {"on": False}
    first = client.get("/camera/log", headers=as_(OFFICE)).json()[0]
    assert (first["what"], first["who"], first["why"]) == ("stopped", "Dana Levi", "gone") and datetime.fromisoformat(first["at"]) == last
    assert said(count(client, as_, group, counting, people=2, hands=1)) == (409, "camera_ended"), "a browser that comes back later does not count without a new click"


def test_the_pages_know_whether_the_yes_of_the_students_is_asked_or_only_assumed(client, as_, licensed, group, lesson, monkeypatch):
    switch(client, as_, group)
    monkeypatch.setattr(api, "there", lambda what: False)
    assert state(client, as_)["yes"] == state(client, as_, OFFICE)["yes"] == "assumed"
    monkeypatch.setattr(api, "practice", lambda: False)  # a server: nobody is assumed, and the page says why it cannot start
    now = state(client, as_, OFFICE)
    assert now["yes"] == "missing" and all(g["without_yes"] == g["students"] for g in now["classes"])
    assert said(start(client, as_, group)) == (409, "camera_no_question")
    monkeypatch.setattr(api, "there", lambda what: True)
    assert state(client, as_)["yes"] == "asked"


def test_a_second_window_takes_over(client, as_, counting, group, lesson):
    second = start(client, as_, group).json()["run"]
    assert second != counting
    assert said(count(client, as_, group, counting, people=1, hands=0)) == (409, "camera_other_place")
    assert client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": counting}).status_code == 204
    assert count(client, as_, group, second, people=5, hands=1).status_code == 200, "the first page closes and does not end the second"
    assert seen(client, as_, lesson)["people"] == 5


def test_the_screens_hear_that_it_began_and_ended_and_never_a_number(client, as_, counting, group, lesson):
    count(client, as_, group, counting, people=6, hands=2)
    client.post(f"/camera/classes/{group}/stop", headers=as_(T), json={"run": counting})
    with db.pool().connection() as c:
        kinds = c.execute("select kind, data from classroom.message where session_id = %s and kind = 'camera' order by n", (lesson,)).fetchall()
    assert [k["data"] for k in kinds] == [{"on": True}, {"on": False}]


# --- the models and the sheet ---------------------------------------------------------------------------------------------------------------------------------------

def test_only_the_expected_models_are_given_out(client, as_, monkeypatch, tmp_path):
    monkeypatch.undo()  # the real ready()
    monkeypatch.setenv("UAVATAR_CAMERA_MODELS", str(tmp_path))
    models._checked.clear()
    assert not models.ready() and said(client.get("/camera/models/people", headers=as_(T))) == (404, "camera_no_models")
    first = models.MODELS["people"]
    monkeypatch.setitem(models.MODELS, "people", type(first)(**{**first.__dict__, "sha256": hashlib.sha256(b"right").hexdigest()}))
    models.path("people").write_bytes(b"wrong")
    assert not models.good("people")
    models._checked.clear()
    models.path("people").write_bytes(b"right")
    answer = client.get("/camera/models/people", headers=as_(T))
    assert answer.status_code == 200 and answer.content == b"right"
    for no in ("faces", "mesh", "prints"):  # what could read an expression or know somebody is not given to a school
        assert client.get(f"/camera/models/{no}", headers=as_(T)).status_code == 422
    models._checked.clear()


def test_everybody_may_read_the_sheet(client, as_):
    for who in (T, OFFICE, "student1@haifa", "parent@haifa", "trustee@haifa", ADMIN):
        sheet = client.get("/camera/sheet", headers=as_(who))
        assert sheet.status_code == 200 and {m["licence"] for m in sheet.json()["models"]} <= {"Apache-2.0", "MIT"}, who
    names = json.dumps(client.get("/camera/sheet", headers=as_(T)).json()).lower()
    assert not any(w in names for w in ("recognition", "sface", "mesh", "landmark", "expression", "emotion")), "it finds a face and where it is turned to; it knows nobody and reads no expression"


def test_nothing_about_a_student_is_kept(client, as_, counting, group):
    count(client, as_, group, counting, people=2, hands=1)
    with db.school(by_email("admin@haifa.example")) as c:
        assert offers.export_person(c, by_email("student1@haifa.example").id) == {}
        assert offers.export_person(c, by_email("admin@haifa.example").id)["camera_switched"][0]["class"] == "8A"
