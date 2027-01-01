"""A new school year: a look first, then every class one grade up with its students, teachers and timetable. The old year stays as it is, and the new one can be taken back until it begins."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from school import db
from school.modules.masters import offers, store, up
from school.people import by_email

OFFICE = "admin@haifa"


@pytest.fixture
def ask(client, as_, undo):
    return lambda method, path, caller=OFFICE, **body: client.request(method, f"/masters{path}", headers=as_(caller), **({"json": body} if body else {}))


def body(look: dict, **change) -> dict:
    return {"name": look["name"], "starts_on": look["starts_on"], "ends_on": look["ends_on"], "classes": [{"id": k["id"], "name": k["new_name"], "leaves": k["leaves"]} for k in look["classes"]]} | change


@pytest.mark.parametrize(("name", "grade", "new"), [("8A", 8, "9A"), ("10B", 10, "11B"), ("8", 8, "9"), ("80", 8, "80"), ("Blue", 7, "Blue"), ("ח1", 8, "ט1"), ("י2", 10, "יא2"), ("יא2", 11, "יב2"), ("0A", 0, "1A")])
def test_the_name_of_the_next_class(name, grade, new):
    assert up.next_name(name, grade) == new


def test_the_name_of_the_next_year():
    assert [up.next_year(x) for x in ("2026-2027", "2026/27", "Year 9", "First")] == ["2027-2028", "2027/28", "Year 10", "First +1"]


def test_every_class_goes_up_and_the_old_year_stays(ask, client, as_):
    look = ask("GET", "/up").json()
    assert [(k["name"], k["new_name"], k["leaves"]) for k in look["classes"]] == [("8A", "9A", False), ("8B", "9B", False)] and not look["twice"] and look["back"] is None
    before = {k["name"]: k for k in ask("GET", "/classes").json()}
    assert ask("GET", "/classes").json() == list(before.values()), "a look saves nothing"
    went = ask("POST", "/up", **body(look))
    assert went.status_code == 201, went.text
    assert went.json()["classes"] == 2 and went.json()["students"] == sum(k["students"] for k in before.values())
    now = {k["name"]: k for k in ask("GET", "/classes").json()}
    assert set(now) == {"8A", "8B", "9A", "9B"} and [now[n]["now"] for n in ("8A", "8B", "9A", "9B")] == [True, True, False, False]
    assert all(now[n][k] == before[n][k] for n in before for k in ("students", "slots", "subjects", "in_charge", "year")), "nothing of the old year changes"
    for old, new in (("8A", "9A"), ("8B", "9B")):
        assert (now[new]["grade"], now[new]["students"], now[new]["slots"], now[new]["subjects"], now[new]["in_charge"]) == (9, before[old]["students"], before[old]["slots"], before[old]["subjects"], before[old]["in_charge"])
    # the timetable of the new year begins with it, and that of the old one ends with the old one
    begins, ends = date.fromisoformat(look["starts_on"]), date.fromisoformat(next(y for y in ask("GET", "/years").json() if y["now"])["ends_on"])
    with db.school(by_email("teacher@haifa.example")) as c:
        names = lambda a, b: {x["class_name"] for x in offers.planned(c, a, b)}  # noqa: E731
        assert names(ends - timedelta(days=13), ends) == {"8A", "8B"} and names(ends + timedelta(days=1), begins - timedelta(days=1)) == set() and names(begins, begins + timedelta(days=13)) == {"9A", "9B"}
    assert ask("POST", "/up", **body(look)).json()["code"] == "up_twice"
    again = ask("GET", "/up").json()
    assert again["twice"] and again["back"] == went.json()["id"]
    assert ask("DELETE", f"/up/{went.json()['id']}").status_code == 204
    assert ask("GET", "/classes").json() == list(before.values()) and len(ask("GET", "/years").json()) == 1


def test_without_the_timetable_and_a_class_that_finishes(ask):
    look = ask("GET", "/up").json()
    wish = body(look, take=False)
    wish["classes"][1]["leaves"] = True
    assert ask("POST", "/up", **wish).json()["classes"] == 1
    new = next(k for k in ask("GET", "/classes").json() if k["name"] == "9A")
    assert new["students"] == look["classes"][0]["students"] > 0 and new["slots"] == 0 and new["subjects"] == [] and not [k for k in ask("GET", "/classes").json() if k["name"] == "9B"]


def test_what_is_refused(ask):
    look = ask("GET", "/up").json()
    assert ask("POST", "/up", **body(look, starts_on="2027-01-02")).json()["code"] == "year_too_soon"
    two = body(look)
    two["classes"][1]["name"] = "9a"
    assert ask("POST", "/up", **two).json()["code"] == "twice"
    assert ask("POST", "/up", **body(look, classes=body(look)["classes"][:1])).json()["code"] == "changed_meanwhile"
    assert ask("DELETE", f"/up/{ask('GET', '/calendar').json()['years'][0]['id']}").json()["code"] == "year_begun", "the year that runs is never taken back"
    assert len(ask("GET", "/classes").json()) == 2


def test_only_the_office_of_this_school(ask):
    look = ask("GET", "/up").json()
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        assert ask("GET", "/up", who).status_code == 403 == ask("POST", "/up", who, **body(look)).status_code
    made = ask("POST", "/up", **body(look)).json()["id"]
    assert ask("DELETE", f"/up/{made}", "admin@bergen").status_code == 404
    assert ask("POST", "/up", "admin@bergen", **body(look)).json()["code"] == "changed_meanwhile", "the classes of another school are no classes here"


def test_a_subject_and_a_topic_need_no_code(ask, client, as_):
    assert store.code_of("מתמטיקה") == "maths" == store.code_of("Mathematics") and store.code_of("Home economics") == "home_economics" and store.code_of("أدب") == "subject"
    assert ask("POST", "/subjects", name="Mathematics").json()["code"] == "twice", "a known subject is there once"
    made = [ask("POST", "/subjects", name=n).json()["id"] for n in ("Art and design", "ספרות", "أدب")]
    codes = {s["id"]: s["code"] for s in ask("GET", "/subjects").json()}
    assert [codes[i] for i in made] == ["art_and_design", "subject", "subject_2"]
    topics = [ask("POST", "/topics", subject_id=made[0], grade=8, name=n).status_code for n in ("Colours", "Colours", "צורות")]
    rows = ask("GET", f"/topics?subject_id={made[0]}").json()
    assert topics == [201] * 3 and [(r["code"], r["place"]) for r in rows] == [("art_and_design.colours", 1), ("art_and_design.colours_2", 2), ("art_and_design.g8_3", 3)]
    assert ask("POST", "/topics", "teacher@haifa", subject_id=made[0], grade=8, name="x").status_code == 403
    assert ask("POST", "/topics", "admin@bergen", subject_id=made[0], grade=8, name="x").status_code == 404
    for r in rows:
        ask("DELETE", f"/topics/{r['id']}")
    for i in made:
        assert ask("DELETE", f"/subjects/{i}").status_code == 204
