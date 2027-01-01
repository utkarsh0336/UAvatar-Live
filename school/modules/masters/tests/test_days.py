"""The timetable on real dates: one date changes and the week stays; who stands in has the class for these days and not a second longer; holidays and terms are known everywhere."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from school import db, rights
from school.modules.masters import offers
from school.people import by_email
from school.problems import Refused

OFFICE = "admin@haifa"


@pytest.fixture
def ask(client, as_):
    def call(method: str, path: str, caller: str = OFFICE, **body):
        return client.request(method, path if path.startswith("/home") else f"/masters{path}", headers=as_(caller), **({"json": body} if body else {}))

    return call


@pytest.fixture
def week(ask, undo):
    """The first Monday after today, and the lessons of 8A (Dana) and 8B (Karim) on it: both at 9 o'clock, and both on Wednesday at 10."""
    today = date.fromisoformat(ask("GET", f"/days?since={date.today()}&until={date.today()}").json()["today"])
    monday = today + timedelta(days=7 - today.weekday())
    slots = {(s["class_name"], s["weekday"]): s for s in ask("GET", "/slots").json()}
    return {"today": today, "monday": monday, "a": slots["8A", 1], "b": slots["8B", 1], "a3": slots["8A", 3]}


def on(ask, day: date, until: date | None = None) -> dict:
    return {(x["class_name"], x["day"], x["at"]): x for x in ask("GET", f"/days?since={day}&until={until or day}").json()["lessons"]}


def id_of(email: str) -> str:
    return by_email(f"{email}.example").id


def test_one_date_is_cancelled_and_the_week_stays(ask, week):
    day, slot = week["monday"], week["a"]
    assert on(ask, day)["8A", str(day), "09:00"]["state"] == "usual"
    assert ask("PUT", f"/slots/{slot['id']}/days/{day}", what="cancel").status_code == 204
    assert on(ask, day)["8A", str(day), "09:00"]["state"] == "cancelled" and on(ask, day)["8B", str(day), "09:00"]["state"] == "usual"
    later = day + timedelta(days=7)
    assert on(ask, later)["8A", str(later), "09:00"]["state"] == "usual", "the next week is as always"
    with db.school(by_email("teacher@haifa.example")) as c:
        assert [x["day"] for x in offers.planned(c, day, later, class_id=slot["class_id"]) if x["day"].weekday() == 0] == [later]
        assert offers.next_lesson(c, slot["class_id"], slot["subject_id"], day - timedelta(days=1)) == day + timedelta(days=2)
    assert [x["state"] for x in ask("GET", "/changes", "teacher@haifa").json()] == ["cancelled"] and ask("GET", "/changes", "teacher2@haifa").json() == []
    assert ask("PUT", f"/slots/{slot['id']}/days/{day}", what="usual").status_code == 204
    assert on(ask, day)["8A", str(day), "09:00"]["state"] == "usual"


def test_one_date_is_moved(ask, week):
    day, slot = week["monday"], week["a"]
    put = lambda **b: ask("PUT", f"/slots/{slot['id']}/days/{day}", what="move", **b)  # noqa: E731
    assert put(to_day=str(day + timedelta(days=2)), starts="10:15").json()["code"] == "clash", "the class has its own lesson then"
    assert put(to_day=str(week["today"] - timedelta(days=1)), starts="10:15").json()["code"] == "wrong_day"
    assert put(to_day=str(day), starts="23:30").json()["code"] == "lesson_past_midnight"
    assert put().json()["code"] == "wrong_day"
    assert on(ask, day)["8A", str(day), "09:00"]["state"] == "usual", "a refusal changes nothing"
    thursday = day + timedelta(days=3)
    assert put(to_day=str(thursday), starts="11:00").status_code == 204
    seen = on(ask, day, thursday)
    gone, here = seen["8A", str(day), "09:00"], seen["8A", str(thursday), "11:00"]
    assert (gone["state"], gone["other_day"], gone["other_at"]) == ("gone", str(thursday), "11:00") and (here["state"], here["other_day"]) == ("moved", str(day))
    # what was moved there is now in the way of others
    b = week["b"]
    assert ask("PUT", f"/slots/{b['id']}/days/{day}", what="move", to_day=str(thursday), starts="11:00").status_code == 204, "another class with another teacher"
    assert ask("PUT", f"/slots/{week['a3']['id']}/days/{day + timedelta(days=2)}", what="move", to_day=str(thursday), starts="11:30").json()["code"] == "clash"


def test_who_stands_in_has_the_class_for_these_days_only(ask, week, client, as_):
    dana, karim, today = id_of("teacher@haifa"), id_of("teacher2@haifa"), week["today"]
    klass, subject = week["a"]["class_id"], week["a"]["subject_id"]
    sees = lambda: client.get("/classroom/today", headers=as_("teacher2@haifa")).json()["classes"]  # noqa: E731
    assert [k["name"] for k in sees()] == ["8B"]
    until = today + timedelta(days=13)
    look = ask("GET", f"/away/look?person_id={dana}&from_on={today}&until_on={until}").json()
    assert [(g["class_name"], g["subject"]) for g in look["groups"]] == [("8A", "Mathematics")] and karim not in look["groups"][0]["able"], "he teaches 8B at the same hours"
    who = {"class_id": klass, "subject_id": subject}
    assert ask("POST", "/away", person_id=dana, from_on=str(today), until_on=str(until), who=[who | {"person_id": karim}]).json()["code"] == "clash"
    for s in ask("GET", f"/slots?person_id={karim}").json():  # his hours lie elsewhere now
        assert ask("PATCH", f"/slots/{s['id']}", class_id=s["class_id"], subject_id=s["subject_id"], person_id=karim, weekday=s["weekday"], starts="13:00", minutes=45).status_code == 200
    try:
        made = ask("POST", "/away", person_id=dana, from_on=str(today), until_on=str(until), who=[who | {"person_id": karim}])
        assert made.status_code == 201, made.text
        assert [k["name"] for k in sees()] == ["8A", "8B"], "he has the class now"
        with db.school(by_email("teacher2@haifa.example")) as c:
            rights.sees_class(c, by_email("teacher2@haifa.example"), klass)
            assert len(rights.students(c, by_email("teacher2@haifa.example"))) == 12
        assert {x["teacher"] for x in on(ask, week["monday"], week["monday"]).values()} == {"Karim Mansour"}
        assert {(x["state"], x["instead_of"]) for x in ask("GET", "/changes", "teacher2@haifa").json()} == {("cover", "Dana Levi")}
        assert {x["state"] for x in ask("GET", "/changes", "teacher@haifa").json()} == {"cover"}, "she sees that somebody stands in"
        assert karim not in {r["person_id"] for r in ask("GET", "/teaching").json() if r["class_id"] == klass}, "the list of who teaches for good does not change"
        assert ask("POST", "/away", person_id=dana, from_on=str(until), until_on=str(until), who=[who | {"person_id": None}]).json()["code"] == "away_twice"
        assert [(a["name"], a["who"]) for a in ask("GET", "/away").json()] == [("Dana Levi", ["Karim Mansour"])]
        # the days are over: nothing has to be taken away, the wall in the database does not show the right any more
        with db.pool().connection() as c:
            now = c.execute("select during from core.teaches where class_id = %s and person_id = %s", (klass, karim)).fetchone()["during"]
            assert now[0].upper.astimezone().date() in (until + timedelta(days=1), until), "until midnight of the last day at the school"
            c.execute("update core.teaches set during = tstzmultirange(tstzrange(now() - interval '2 days', now() - interval '1 second')) where class_id = %s and person_id = %s", (klass, karim))
        assert [k["name"] for k in sees()] == ["8B"]
        with db.school(by_email("teacher2@haifa.example")) as c, pytest.raises(Refused):
            rights.sees_class(c, by_email("teacher2@haifa.example"), klass)
        assert ask("DELETE", f"/away/{made.json()['id']}").status_code == 204 and ask("DELETE", f"/away/{made.json()['id']}").status_code == 404
        with db.pool().connection() as c:
            assert not c.execute("select 1 from core.teaches where class_id = %s and person_id = %s", (klass, karim)).fetchone()
    finally:
        for s in ask("GET", f"/slots?person_id={karim}").json():
            ask("PATCH", f"/slots/{s['id']}", class_id=s["class_id"], subject_id=s["subject_id"], person_id=karim, weekday=s["weekday"], starts={1: "09:00", 3: "10:00"}[s["weekday"]], minutes=45)


def test_a_right_that_begins_later_is_not_there_yet(ask, week, client, as_):
    dana, karim, later = id_of("teacher@haifa"), id_of("teacher2@haifa"), week["monday"] + timedelta(days=1)
    # Tuesday has no lesson of hers: nothing to give
    assert ask("GET", f"/away/look?person_id={dana}&from_on={later}&until_on={later}").json() == {"groups": [], "lessons": 0}
    with db.pool().connection() as c:
        c.execute("insert into masters.cover (school_id, away, instead_of, class_id, subject_id, person_id, from_on, until_on) select school_id, core.uuid7(), %s, class_id, subject_id, %s, %s, %s from core.slot where id = %s",
                  (dana, karim, later, later, week["a"]["id"]))
    assert [k["name"] for k in client.get("/classroom/today", headers=as_("teacher2@haifa")).json()["classes"]] == ["8B"]
    # he teaches there for good from now on: the right with an end makes room, and it comes back when the other one goes
    good = ask("POST", "/teaching", class_id=week["a"]["class_id"], subject_id=week["a"]["subject_id"], person_id=karim)
    assert good.status_code == 201 and len(client.get("/classroom/today", headers=as_("teacher2@haifa")).json()["classes"]) == 2
    assert ask("DELETE", f"/teaching/{good.json()['id']}").status_code == 204
    with db.pool().connection() as c:
        assert c.execute("select during is not null as timed from core.teaches where class_id = %s and person_id = %s", (week["a"]["class_id"], karim)).fetchall() == [{"timed": True}]


def test_nobody_stands_in_and_the_lessons_are_off(ask, week):
    dana, day = id_of("teacher@haifa"), week["monday"]
    who = [{"class_id": week["a"]["class_id"], "subject_id": week["a"]["subject_id"], "person_id": None}]
    assert ask("POST", "/away", person_id=dana, from_on=str(day), until_on=str(day), who=[who[0] | {"subject_id": week["a"]["class_id"]}]).json()["code"] == "changed_meanwhile"
    assert ask("POST", "/away", person_id=dana, from_on=str(day), until_on=str(day), who=who).status_code == 201
    assert on(ask, day)["8A", str(day), "09:00"]["state"] == "away"


def test_holidays_and_terms(ask, week, client, as_):
    day = week["monday"]
    assert ask("POST", "/free", name="Winter", from_on=str(day), until_on=str(day - timedelta(days=1))).status_code == 422
    made = ask("POST", "/free", name="Winter", from_on=str(day), until_on=str(day + timedelta(days=4)))
    assert made.status_code == 201
    got = ask("GET", f"/days?since={day}&until={day + timedelta(days=6)}").json()
    assert {x["state"] for x in got["lessons"]} == {"free"} and [f["name"] for f in got["free"]] == ["Winter"] * 5
    assert ask("PUT", f"/slots/{week['a']['id']}/days/{day + timedelta(days=7)}", what="move", to_day=str(day), starts="12:00").json()["code"] == "no_school_day"
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.no_school(c, day) == "Winter" and offers.no_school(c, day + timedelta(days=7)) is None
        assert offers.next_lesson(c, week["a"]["class_id"], week["a"]["subject_id"], day - timedelta(days=1)) == day + timedelta(days=7), "the holidays are skipped"
    after = ask("GET", "/home/start", "teacher@haifa").json()["next"]
    if week["today"].weekday() not in (0, 2):  # else a lesson of today may still come
        assert after is None or not day <= date.fromisoformat(after["day"]) <= day + timedelta(days=4), "the start page knows the holidays"
    assert ask("DELETE", f"/free/{made.json()['id']}").status_code == 204
    year = ask("GET", "/calendar").json()["years"][0]
    begins, ends = date.fromisoformat(year["starts_on"]), date.fromisoformat(year["ends_on"])
    client_put = lambda rows: client.put(f"/masters/years/{year['id']}/terms", headers=as_(OFFICE), json=rows)  # noqa: E731
    assert client_put([{"name": "First", "starts_on": str(begins), "ends_on": str(ends + timedelta(days=1))}]).json()["code"] == "term_order"
    assert client_put([{"name": "First", "starts_on": str(begins), "ends_on": str(day - timedelta(days=1))}, {"name": "Second", "starts_on": str(day + timedelta(days=7)), "ends_on": str(ends)}]).status_code == 204
    got = ask("GET", f"/days?since={day}&until={day + timedelta(days=7)}").json()
    assert [x["state"] for x in got["lessons"]] == ["free"] * 4 + ["usual"] * 2 and {f["name"] for f in got["free"]} == {""}
    with db.school(by_email("teacher@haifa.example")) as c:
        assert offers.term(c, begins)["name"] == "First" and offers.term(c, day) is None
    assert [t["name"] for t in ask("GET", "/calendar").json()["years"][0]["terms"]] == ["First", "Second"]
    assert client_put([]).status_code == 204


def test_after_the_school_year_there_is_no_lesson(ask, undo):
    ends = date.fromisoformat(ask("GET", "/calendar").json()["years"][0]["ends_on"])
    got = on(ask, ends - timedelta(days=6), ends + timedelta(days=10))
    assert got and max(k[1] for k in got) <= str(ends)


def test_only_the_office_and_only_its_own_school(ask, week):
    day, slot = week["monday"], week["a"]
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"):
        assert ask("GET", f"/days?since={day}&until={day}", who).status_code == 403 == ask("PUT", f"/slots/{slot['id']}/days/{day}", who, what="cancel").status_code
        assert ask("GET", "/away", who).status_code == 403 == ask("POST", "/free", who, name="x", from_on=str(day), until_on=str(day)).status_code
        assert ask("GET", "/calendar", who).status_code == 403
    assert ask("GET", "/changes", "student1@haifa").status_code == 403 == ask("GET", "/changes", OFFICE).status_code
    other = "admin@bergen"
    assert ask("PUT", f"/slots/{slot['id']}/days/{day}", other, what="cancel").status_code == 404
    assert ask("GET", f"/away/look?person_id={id_of('teacher@haifa')}&from_on={day}&until_on={day}", other).status_code == 404
    made = ask("POST", "/free", name="Ours", from_on=str(day), until_on=str(day)).json()["id"]
    assert ask("DELETE", f"/free/{made}", other).status_code == 404 and not ask("GET", "/calendar", other).json()["free"]
    assert {x["state"] for x in on_as(ask, other, day)} == {"usual"}, "the holiday of one school is none of the other"
    assert ask("PUT", f"/slots/{slot['id']}/days/{day + timedelta(days=1)}", what="cancel").status_code == 404, "no lesson of this slot on a Tuesday"
    assert ask("GET", f"/days?since={day}&until={day + timedelta(days=80)}").status_code == 422


def on_as(ask, who: str, day: date) -> list[dict]:
    return ask("GET", f"/days?since={day}&until={day}", who).json()["lessons"]


def test_the_times_follow_the_clock_of_the_school(ask, week):
    """Midnight is the one of the school: Haifa is an hour or two ahead of the computer's UTC."""
    dana, karim, day = id_of("teacher@haifa"), id_of("teacher2@haifa"), week["monday"]
    with db.pool().connection() as c:
        c.execute("insert into masters.cover (school_id, away, instead_of, class_id, subject_id, person_id, from_on, until_on) select school_id, core.uuid7(), %s, class_id, subject_id, %s, %s, %s from core.slot where id = %s",
                  (dana, karim, day, day, week["a"]["id"]))
        span = c.execute("select lower(during) at time zone 'Asia/Jerusalem' as a, upper(during) at time zone 'Asia/Jerusalem' as b from core.teaches where class_id = %s and person_id = %s", (week["a"]["class_id"], karim)).fetchone()
    assert (span["a"], span["b"]) == (datetime.combine(day, datetime.min.time()), datetime.combine(day + timedelta(days=1), datetime.min.time()))
