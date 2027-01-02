"""Module 12: plans, licences, seats, limits, invoices (12.1) and the page of all schools with use and switches (12.2).

Done when 12.1: an expired licence closes new classes, never old data. Done when 12.2: two test schools run side by side.
Every test begins and ends without any licence: the practice schools of the other modules' tests have none, and so they keep working.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest

from school import db, demo
from school.modules.licences import offers, rules
from school.people import by_email

ADMIN = "platform@uavatar"


def clean() -> None:
    with db.pool().connection() as c:
        c.execute("delete from licences.invoice; delete from licences.switch; delete from licences.licence; delete from licences.plan; delete from licences.counter")


@pytest.fixture(autouse=True)
def nothing_left():
    clean()
    yield
    clean()


def school_id(name: str) -> str:
    return by_email(f"admin@{name}.example").school_id


def day(name: str) -> date:
    """The day of the school, in its own time zone: the licence counts by it."""
    with db.school_by_id(school_id(name)) as c:
        return rules.today(c, school_id(name))


def office_day() -> date:
    """UAvatar's own day (the database): the day of an invoice and of its payment."""
    with db.platform() as c:
        return c.execute("select current_date as d").fetchone()["d"]


@pytest.fixture
def zone():
    """zone("bergen", "Pacific/Kiritimati"): another time zone for a practice school, put back afterwards."""
    was: dict[str, str] = {}

    def put(name: str, to: str) -> None:
        with db.pool().connection() as c:
            was.setdefault(name, c.execute("select time_zone from core.school where id = %s", (school_id(name),)).fetchone()["time_zone"])
            c.execute("update core.school set time_zone = %s where id = %s", (to, school_id(name)))
    yield put
    with db.pool().connection() as c:
        for name, to in was.items():
            c.execute("update core.school set time_zone = %s where id = %s", (to, school_id(name)))


def at_once(n: int, send) -> list:
    """n requests in the same moment, as a double click or two admins."""
    start = threading.Barrier(n)

    def one(_):
        start.wait()
        return send()
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(one, range(n)))


def plan(client, as_, code="T1", functions=("quizzes", "reports", "camera"), hours=None, price="0") -> dict:
    made = client.post("/licences/plans", headers=as_(ADMIN), json={"code": code, "name": f"Test {code}", "price": price, "currency": "XTS", "functions": list(functions), "hours_month": hours})
    assert made.status_code == 201, made.text
    return made.json()


def licence(client, as_, school: str, plan_id: str, starts_on: date, ends_on: date, seats=30) -> dict:
    made = client.post("/licences/licences", headers=as_(ADMIN), json={"school_id": school_id(school), "plan_id": plan_id, "starts_on": str(starts_on), "ends_on": str(ends_on), "seats": seats})
    assert made.status_code == 201, made.text
    return made.json()


def allows(school: str, what: str) -> bool:
    with db.school_by_id(school_id(school)) as c:
        return offers.allows(c, school_id(school), what)


def new_lesson(client, as_, who="teacher@bergen"):
    today = client.get("/classroom/today", headers=as_(who)).json()
    group = next(k for k in today["classes"] if k["name"] == "8A")
    return client.post("/classroom/sessions", headers=as_(who), json={"class_id": group["id"], "lesson_id": today["lessons"][0]["id"]})


# ---- 12.1

def test_an_expired_licence_closes_new_classes_never_old_data(client, as_):
    """Done when of 12.1."""
    p = plan(client, as_)
    TODAY = day("bergen")
    old = licence(client, as_, "bergen", p["id"], TODAY - timedelta(days=365), TODAY - timedelta(days=1))
    assert old["state"] == "ended" and date.fromisoformat(old["open_until"]) > TODAY

    refused = new_lesson(client, as_)
    assert refused.status_code == 403 and refused.json()["code"] == "no_licence", refused.text
    assert not allows("bergen", "session") and not allows("bergen", "student") and not allows("bergen", "quizzes")

    # old data stays open: the lesson of yesterday with its 42 answers, the notices, the own licence and its invoices
    with db.school(by_email("teacher@bergen.example")) as c:
        given = c.execute("select id from core.session where state = 'ended' limit 1").fetchone()["id"]
        assert c.execute("select count(*) as n from core.event where kind = 'answer.given'").fetchone()["n"] >= 42, "the answers of the practice lesson, and of other tests"
    assert given and client.get("/classroom/today", headers=as_("teacher@bergen")).status_code == 200
    assert client.get("/pattern/notices", headers=as_("teacher@bergen")).status_code == 200
    mine = client.get("/licences/mine", headers=as_("admin@bergen")).json()
    assert mine["licence"]["state"] == "ended" and mine["students"] == 12

    # Haifa, side by side, is not touched by it
    assert allows("haifa", "session")

    # a longer licence opens new lessons again
    again = client.patch(f"/licences/licences/{old['id']}", headers=as_(ADMIN), json={"ends_on": str(TODAY + timedelta(days=30))})
    assert again.status_code == 200 and again.json()["state"] in ("active", "ending")
    assert allows("bergen", "session")
    # and ended today by hand, it closes them at once from tomorrow; today it still runs
    ended = client.patch(f"/licences/licences/{old['id']}", headers=as_(ADMIN), json={"end_today": True}).json()
    assert ended["ended_on"] == str(TODAY) and allows("bergen", "session")


def test_a_licence_that_has_not_begun_allows_nothing(client, as_):
    p = plan(client, as_)
    TODAY = day("haifa")
    later = licence(client, as_, "haifa", p["id"], TODAY + timedelta(days=5), TODAY + timedelta(days=100))
    assert later["state"] == "future" and not allows("haifa", "session")


def test_seats_and_hours_are_limits(client, as_):
    p = plan(client, as_, hours=1)
    TODAY = day("haifa")
    made = licence(client, as_, "haifa", p["id"], TODAY - timedelta(days=10), TODAY + timedelta(days=100), seats=12)
    assert not allows("haifa", "student"), "12 students on 12 seats: no thirteenth"
    client.patch(f"/licences/licences/{made['id']}", headers=as_(ADMIN), json={"seats": 13})
    assert allows("haifa", "student")
    haifa = by_email("teacher@haifa.example")
    with pytest.raises(ZeroDivisionError), db.school(haifa) as c:  # a lesson of 70 minutes this month, put back afterwards
        old = c.execute("select class_id, subject_id from core.session limit 1").fetchone()
        assert rules.allows(c, haifa.school_id, "session") or rules.minutes_this_month(c, haifa.school_id) >= 60
        c.execute("insert into core.session (school_id, class_id, subject_id, state, started_at, ended_at) values (%s, %s, %s, 'ended', now(), now() + interval '70 minutes')",
                  (haifa.school_id, old["class_id"], old["subject_id"]))
        assert rules.minutes_this_month(c, haifa.school_id) >= 70
        assert not rules.allows(c, haifa.school_id, "session"), "the hours of the plan are used up"
        raise ZeroDivisionError


def test_licences_of_one_school_never_overlap(client, as_):
    p = plan(client, as_)
    TODAY = day("haifa")
    licence(client, as_, "haifa", p["id"], TODAY - timedelta(days=10), TODAY + timedelta(days=100))
    twice = client.post("/licences/licences", headers=as_(ADMIN), json={"school_id": school_id("haifa"), "plan_id": p["id"], "starts_on": str(TODAY + timedelta(days=50)),
                                                                         "ends_on": str(TODAY + timedelta(days=400)), "seats": 30})
    assert twice.status_code == 409 and twice.json()["code"] == "overlap"
    backwards = client.post("/licences/licences", headers=as_(ADMIN), json={"school_id": school_id("bergen"), "plan_id": p["id"], "starts_on": str(TODAY), "ends_on": str(TODAY - timedelta(days=1)), "seats": 3})
    assert backwards.status_code == 422
    licence(client, as_, "bergen", p["id"], TODAY - timedelta(days=10), TODAY + timedelta(days=100))  # the other school, the same time: no overlap


def test_plans(client, as_):
    p = plan(client, as_, "T2", ("quizzes",), 10)
    assert p["price"] == "0.00" and p["currency"] == "XTS" and p["schools"] == 0
    same = client.post("/licences/plans", headers=as_(ADMIN), json={"code": "T2", "name": "x", "price": "0"})
    assert same.status_code == 409 and same.json()["code"] == "plan_exists"
    for wrong in ({"code": "t3", "name": "x", "price": "0"}, {"code": "T3", "name": "", "price": "0"}, {"code": "T3", "name": "x", "price": "-1"},
                  {"code": "T3", "name": "x", "price": "0", "functions": ["flying"]}, {"code": "T3", "name": "x", "price": "0", "currency": "dollars"}):
        assert client.post("/licences/plans", headers=as_(ADMIN), json=wrong).status_code == 422, wrong
    changed = client.put(f"/licences/plans/{p['id']}", headers=as_(ADMIN), json={"code": "T2", "name": "Test two", "price": "0", "functions": ["quizzes", "api"], "hours_month": None})
    assert changed.status_code == 200 and changed.json()["functions"] == ["api", "quizzes"] and changed.json()["hours_month"] is None


def test_invoice_numbers_follow_without_a_gap(client, as_):
    p = plan(client, as_, price="2.50")
    TODAY = office_day()
    made = licence(client, as_, "haifa", p["id"], TODAY - timedelta(days=10), TODAY + timedelta(days=300), seats=30)
    send = lambda **more: client.post("/licences/invoices", headers=as_(ADMIN), json={"licence_id": made["id"], "period_from": "2027-01-01", "period_to": "2027-03-31"} | more)
    first = send(extra=[{"text": "Practice amount, not a price", "amount": "100.00"}])
    assert first.status_code == 201, first.text
    one = first.json()
    assert one["total"] == "325.00", "30 seats x 3 months x 2.50, and 100.00 by hand"
    assert one["lines"][0]["kind"] == "plan" and one["lines"][0]["months"] == 3 and one["practice"] and one["state"] == "open"
    assert send(period_to="2026-12-01").status_code == 422, "a refused invoice takes no number"
    assert client.post("/licences/invoices", headers=as_(ADMIN), json={"licence_id": str(p["id"]), "period_from": "2027-01-01", "period_to": "2027-01-31"}).status_code == 404
    two = send(period_from="2027-04-01", period_to="2027-06-30").json()
    year, n = one["number"].split("-")
    assert two["number"] == f"{year}-{int(n) + 1:04d}"

    payment = client.post(f"/licences/invoices/{one['id']}/paid", headers=as_(ADMIN), json={"paid_on": str(TODAY), "note": "by bank, by hand"})
    assert payment.status_code == 200 and payment.json()["state"] == "paid"
    assert client.post(f"/licences/invoices/{one['id']}/paid", headers=as_(ADMIN), json={"paid_on": str(TODAY)}).json()["code"] == "paid_already"

    assert client.get(f"/licences/invoices/{one['id']}", headers=as_("admin@haifa")).status_code == 200, "the own school reads it"
    assert client.get(f"/licences/invoices/{one['id']}", headers=as_("admin@bergen")).status_code == 404, "another school: as if it did not exist"
    assert client.get(f"/licences/invoices/{one['id']}", headers=as_("teacher@haifa")).status_code == 403
    assert [i["number"] for i in client.get("/licences/mine", headers=as_("admin@haifa")).json()["invoices"]] == [two["number"], one["number"]]
    assert client.get("/licences/mine", headers=as_("admin@bergen")).json()["invoices"] == []
    for change in ("delete from licences.invoice", "update licences.invoice set total = 0"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
            c.execute(change)


# ---- 12.2

def test_two_schools_run_side_by_side(client, as_):
    """Done when of 12.2: each school with its own licence, use and switches; a change for one never reaches the other."""
    a, b = plan(client, as_, "T1", ("quizzes", "camera")), plan(client, as_, "T2", ("quizzes",))
    TODAY = day("haifa")
    licence(client, as_, "haifa", a["id"], TODAY - timedelta(days=30), TODAY + timedelta(days=300), seats=40)
    licence(client, as_, "bergen", b["id"], TODAY - timedelta(days=30), TODAY + timedelta(days=10), seats=20)
    assert not allows("haifa", "camera") and not allows("haifa", "quizzes"), "everything is off until somebody switches it on"

    on = client.put(f"/licences/schools/{school_id('haifa')}/switches/camera", headers=as_(ADMIN), json={"on": True})
    assert on.status_code == 200 and next(s for s in on.json() if s["key"] == "camera")["on"]
    assert allows("haifa", "camera") and not allows("bergen", "camera")
    not_in_plan = client.put(f"/licences/schools/{school_id('bergen')}/switches/camera", headers=as_(ADMIN), json={"on": True})
    assert not_in_plan.status_code == 409 and not_in_plan.json()["code"] == "not_in_plan"
    client.put(f"/licences/schools/{school_id('bergen')}/switches/quizzes", headers=as_(ADMIN), json={"on": True})
    assert allows("bergen", "quizzes") and not allows("haifa", "quizzes")

    seen = client.get("/licences/overview", headers=as_(ADMIN))
    assert seen.status_code == 200
    schools = {s["name"]: s for s in seen.json()["schools"]}
    haifa, bergen = schools["Haifa Practice School"], schools["Bergen Practice School"]
    assert haifa["licence"]["seats"] == 40 and haifa["licence"]["state"] == "active" and haifa["switches_on"] == 1
    assert bergen["licence"]["seats"] == 20 and bergen["licence"]["state"] == "ending" and bergen["switches_on"] == 1
    assert haifa["usage"]["students"] == bergen["usage"]["students"] == 12 and haifa["usage"]["teachers"] == 2 and haifa["usage"]["classes"] == 2
    assert haifa["health"] in ("good", "warning", "bad", "unknown"), "the words of machines.health (module 15); unknown while nobody has looked"
    for name in demo.STUDENTS + ["Dana Levi", "Miriam Peretz"]:
        assert name not in seen.text, "UAvatar's page shows counts, never a name of a person"

    one = client.get(f"/licences/schools/{school_id('bergen')}", headers=as_(ADMIN)).json()
    assert one["school"]["name"] == "Bergen Practice School" and len(one["months"]) == 6 and len(one["switches"]) == len(rules.SWITCHES)
    assert {s["key"]: s["allowed_by_plan"] for s in one["switches"]}["camera"] is False
    assert sum(m["sessions"] for m in one["months"]) >= 1, "the given lesson of yesterday is counted"
    owner = client.put(f"/licences/schools/{school_id('haifa')}/switches/knowledge_office", headers=as_(ADMIN), json={"on": True})
    assert owner.status_code == 409 and owner.json()["code"] == "owner_decides", "only the owner gives this right to the school office, later"
    assert not allows("haifa", "knowledge_office")

    log = client.get("/licences/log", headers=as_(ADMIN)).json()
    assert {"plan.made", "licence.made", "switch.on"} <= {e["what"] for e in log}
    assert any(e["target"] == "Haifa Practice School" and e["detail"].get("key") == "camera" for e in log)


def test_nobody_else_gets_in(client, as_):
    p = plan(client, as_)
    TODAY = day("haifa")
    calls = [("GET", "/licences/overview", None), ("GET", "/licences/plans", None), ("GET", "/licences/invoices", None), ("GET", "/licences/log", None),
             ("GET", f"/licences/schools/{school_id('haifa')}", None), ("POST", "/licences/plans", {"code": "X", "name": "x", "price": "0"}),
             ("PUT", f"/licences/plans/{p['id']}", {"code": "X", "name": "x", "price": "0"}),
             ("POST", "/licences/licences", {"school_id": school_id("haifa"), "plan_id": p["id"], "starts_on": str(TODAY), "ends_on": str(TODAY), "seats": 1}),
             ("PUT", f"/licences/schools/{school_id('haifa')}/switches/camera", {"on": True})]
    for who in ("admin@haifa", "principal@haifa", "teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "admin@bergen"):
        for method, path, body in calls:
            answer = client.request(method, path, headers=as_(who), json=body)
            assert answer.status_code == 403 and answer.json()["code"] == "no_right", (who, method, path, answer.text)
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", ADMIN):
        assert client.get("/licences/mine", headers=as_(who)).status_code == 403, who
    assert allows("haifa", "session"), "nothing was made by them"
    # the service of a school cannot write the tables of UAvatar, not even for itself
    haifa = by_email("admin@haifa.example")
    for change in ("insert into licences.switch (school_id, key, is_on) values (%s, 'camera', true)", "update licences.licence set seats = 999 where school_id = %s",
                   "insert into licences.plan (code, name) values ('Z' || %s::text, 'z')"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
            c.execute(change, (haifa.school_id,))


def test_a_school_reads_only_its_own(client, as_):
    a, b = plan(client, as_, "T1"), plan(client, as_, "T2")
    TODAY = day("haifa")
    licence(client, as_, "haifa", a["id"], TODAY - timedelta(days=1), TODAY + timedelta(days=9))
    licence(client, as_, "bergen", b["id"], TODAY - timedelta(days=1), TODAY + timedelta(days=9))
    with db.school(by_email("admin@haifa.example")) as c:
        assert [r["code"] for r in c.execute("select code from licences.plan").fetchall()] == ["T1"], "only the plan of its own licence"
        assert c.execute("select count(*) as n from licences.licence").fetchone()["n"] == 1
    mine = client.get("/licences/mine", headers=as_("admin@haifa")).json()
    assert mine["licence"]["plan_code"] == "T1" and mine["school"] == "Haifa Practice School"


def test_practice_without_a_licence(monkeypatch):
    """The practice schools of the other tests have no licence: they work, except for what stays off until it is switched on. A server refuses them."""
    assert allows("haifa", "session") and allows("haifa", "student") and allows("haifa", "quizzes")
    assert not allows("haifa", "camera") and not allows("haifa", "knowledge_office") and not allows("haifa", "api")
    with db.school_by_id(school_id("haifa")) as c:
        assert offers.state(c, school_id("haifa"))["state"] == "none"
        with pytest.raises(ValueError):
            offers.allows(c, school_id("haifa"), "flying")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert not allows("haifa", "session")


def test_the_practice_data(client, as_):
    from school.modules.licences import practice
    made = practice.build()
    assert set(made) >= {"Haifa Practice School", "Bergen Practice School"}
    assert practice.build() == [], "a second time changes nothing"
    schools = {s["name"]: s for s in client.get("/licences/overview", headers=as_(ADMIN)).json()["schools"]}
    assert schools["Haifa Practice School"]["licence"]["plan_code"] == "B" and schools["Bergen Practice School"]["licence"]["state"] == "ending"
    plans = client.get("/licences/plans", headers=as_(ADMIN)).json()
    assert [(p["code"], p["price"]) for p in plans] == [("A", "0.00"), ("B", "0.00"), ("C", "0.00")], "the owner names plans and prices: until then A, B, C with 0"
    bills = client.get("/licences/invoices", headers=as_(ADMIN)).json()
    assert len(bills) == 3 and all(b["practice"] and b["currency"] == "XTS" and b["lines"][-1]["text"] == practice.PRACTICE_LINE for b in bills)
    assert allows("haifa", "camera") and not allows("bergen", "camera") and not allows("haifa", "knowledge_office")


# ---- review round 1

def test_two_licences_in_the_same_moment_make_one(client, as_):
    """A double click on "Save", or two admins: one licence, the others are refused. Also when somebody writes the table directly."""
    p = plan(client, as_)
    TODAY = day("haifa")
    body = {"school_id": school_id("haifa"), "plan_id": p["id"], "starts_on": str(TODAY), "ends_on": str(TODAY + timedelta(days=90)), "seats": 30}
    answers = at_once(4, lambda: client.post("/licences/licences", headers=as_(ADMIN), json=body))
    assert sorted(a.status_code for a in answers) == [201, 409, 409, 409], [a.text for a in answers]
    assert {a.json()["code"] for a in answers if a.status_code == 409} == {"overlap"}

    def second() -> str:
        try:
            with db.platform() as two:
                two.execute("insert into licences.licence (school_id, plan_id, starts_on, ends_on, seats) values (%s, %s, %s, %s, 5)", (school_id("bergen"), p["id"], TODAY, TODAY + timedelta(days=9)))
            return "saved"
        except psycopg.errors.ExclusionViolation:
            return "refused"
    pool = ThreadPoolExecutor(1)
    with db.platform() as one:
        one.execute("insert into licences.licence (school_id, plan_id, starts_on, ends_on, seats) values (%s, %s, %s, %s, 5)", (school_id("bergen"), p["id"], TODAY - timedelta(days=5), TODAY + timedelta(days=5)))
        later = pool.submit(second)
        time.sleep(0.5)
        assert not later.done(), "the second waits for the first"
    assert later.result(timeout=20) == "refused"
    pool.shutdown()
    with db.platform() as c:
        assert c.execute("select count(*) as n from licences.licence").fetchone()["n"] == 2


def test_the_day_of_a_licence_is_the_day_of_the_school(client, as_, zone):
    """Kiritimati (UTC+14) and Pago Pago (UTC-11) never have the same date, wherever the database is."""
    p = plan(client, as_)
    zone("bergen", "Pacific/Pago_Pago")
    last = day("bergen")
    old = licence(client, as_, "bergen", p["id"], last - timedelta(days=30), last)
    assert old["state"] == "ending" and allows("bergen", "session"), "its last day, by its own clock"
    zone("bergen", "Pacific/Kiritimati")
    later = day("bergen")
    assert later > last and not allows("bergen", "session")
    assert client.get("/licences/mine", headers=as_("admin@bergen")).json()["licence"]["state"] == "ended"
    new = licence(client, as_, "bergen", p["id"], later, later + timedelta(days=100))
    assert new["state"] == "active" and allows("bergen", "session"), "begun today in Kiritimati"
    ended = client.patch(f"/licences/licences/{new['id']}", headers=as_(ADMIN), json={"end_today": True}).json()
    assert ended["ended_on"] == str(later), "the end today is today of the school"


def test_other_seats_never_open_a_licence_that_was_ended_by_hand(client, as_):
    a, b = plan(client, as_, "T1"), plan(client, as_, "T2")
    TODAY = day("bergen")
    before = max([e["n"] for e in client.get("/licences/log", headers=as_(ADMIN)).json()] or [0])
    made = licence(client, as_, "bergen", a["id"], TODAY - timedelta(days=30), TODAY + timedelta(days=60))
    change = lambda **body: client.patch(f"/licences/licences/{made['id']}", headers=as_(ADMIN), json=body)
    assert change(end_today=True).json()["ended_on"] == str(TODAY)
    for body in ({"seats": 20}, {"seats": 21, "plan_id": b["id"]}, {"seats": 22, "ends_on": str(TODAY)}):
        after = change(**body)
        assert after.status_code == 200 and after.json()["ended_on"] == str(TODAY) and after.json()["ends_on"] == str(TODAY + timedelta(days=60)), (body, after.text)
    assert change(end_today=True, ends_on=str(TODAY + timedelta(days=5))).status_code == 422
    reopened = change(ends_on=str(TODAY + timedelta(days=90))).json()
    assert reopened["ended_on"] is None and reopened["state"] == "active"
    log = [e for e in client.get("/licences/log", headers=as_(ADMIN)).json() if e["what"].startswith("licence.") and e["n"] > before]
    ends = [(e["what"], e["detail"].get("end_was"), e["detail"]["end"]) for e in log if "end_was" in e["detail"]]
    assert ends == [("licence.changed", str(TODAY), str(TODAY + timedelta(days=90))), ("licence.ended", str(TODAY + timedelta(days=60)), str(TODAY))], "every change of the end"
    assert next(e for e in log if e["detail"].get("seats_was") == 20)["detail"]["plan_was"] == "T1"


def test_one_invoice_per_licence_and_time(client, as_):
    p = plan(client, as_, price="1.00")
    TODAY = day("haifa")
    made = licence(client, as_, "haifa", p["id"], TODAY - timedelta(days=200), TODAY - timedelta(days=1), seats=10)  # ended: it can still be invoiced
    body = {"licence_id": made["id"], "period_from": "2026-01-01", "period_to": "2026-03-31"}
    answers = at_once(3, lambda: client.post("/licences/invoices", headers=as_(ADMIN), json=body))
    assert sorted(a.status_code for a in answers) == [201, 409, 409], [a.text for a in answers]
    assert {a.json()["code"] for a in answers if a.status_code == 409} == {"invoice_exists"}
    first = next(a.json() for a in answers if a.status_code == 201)
    year, n = first["number"].split("-")
    nxt = client.post("/licences/invoices", headers=as_(ADMIN), json=body | {"period_from": "2026-04-01", "period_to": "2026-04-30"}).json()
    assert nxt["number"] == f"{year}-{int(n) + 1:04d}", "the refused ones took no number"

    big = plan(client, as_, "T9", price="9999999999.99")
    huge = licence(client, as_, "bergen", big["id"], TODAY, TODAY + timedelta(days=30), seats=1000)
    too = client.post("/licences/invoices", headers=as_(ADMIN), json={"licence_id": huge["id"], "period_from": str(TODAY), "period_to": str(TODAY)})
    assert too.status_code == 422 and too.json()["code"] == "too_large"


def test_paid_is_paid_and_its_day_can_be_corrected(client, as_):
    p = plan(client, as_)
    TODAY, office = day("haifa"), max(office_day(), day("haifa"))
    made = licence(client, as_, "haifa", p["id"], TODAY - timedelta(days=10), TODAY + timedelta(days=100))
    bill = client.post("/licences/invoices", headers=as_(ADMIN), json={"licence_id": made["id"], "period_from": str(TODAY), "period_to": str(TODAY)}).json()
    url = f"/licences/invoices/{bill['id']}/paid"
    for wrong in (office + timedelta(days=1), date(1999, 1, 1)):
        refused = client.post(url, headers=as_(ADMIN), json={"paid_on": str(wrong)})
        assert refused.status_code == 422 and refused.json()["code"] == "wrong_paid_on", wrong
    assert client.put(url, headers=as_(ADMIN), json={"paid_on": str(office)}).json()["code"] == "not_paid"
    assert client.post(url, headers=as_(ADMIN), json={"paid_on": str(office)}).status_code == 200
    assert client.post(url, headers=as_(ADMIN), json={"paid_on": str(office)}).json()["code"] == "paid_already"
    corrected = client.put(url, headers=as_(ADMIN), json={"paid_on": str(office), "note": "corrected"})
    assert corrected.status_code == 200 and corrected.json()["paid_note"] == "corrected"
    assert any(e["what"] == "invoice.paid_corrected" for e in client.get("/licences/log", headers=as_(ADMIN)).json())
    with pytest.raises(psycopg.errors.CheckViolation), db.platform() as c:
        c.execute("update licences.invoice set paid_on = null where id = %s", (bill["id"],))


def test_the_office_switch_stays_off_in_the_database_too():
    with pytest.raises(psycopg.errors.CheckViolation), db.platform() as c:
        c.execute("insert into licences.switch (school_id, key, is_on) values (%s, 'knowledge_office', true)", (school_id("haifa"),))
    assert not allows("haifa", "knowledge_office")


def test_a_lesson_planned_before_the_end_cannot_start_after_it(client, as_, monkeypatch, tmp_path):
    """The licence is asked again before each start (module 2), not only when the lesson was planned."""
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    p = plan(client, as_)
    TODAY = day("bergen")
    made = licence(client, as_, "bergen", p["id"], TODAY - timedelta(days=30), TODAY + timedelta(days=30))
    planned = new_lesson(client, as_)
    assert planned.status_code == 201, planned.text
    try:
        client.patch(f"/licences/licences/{made['id']}", headers=as_(ADMIN), json={"ends_on": str(TODAY - timedelta(days=1))})
        started = client.post(f"/classroom/sessions/{planned.json()['id']}/do", headers=as_("teacher@bergen"), json={"what": "start"})
        assert started.status_code == 403 and started.json()["code"] == "no_licence", started.text
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (planned.json()["id"],))


def test_the_pages_say_that_the_days_of_old_data_are_a_stand_in(client, as_):
    assert client.get("/licences/overview", headers=as_(ADMIN)).json()["keep_days_decided"] is False, "module 14's number is a proposal: the owner and a lawyer decide"
    assert client.get("/licences/overview", headers=as_(ADMIN)).json()["switches"] == len(rules.SWITCHES)


# ---- one common way to ask, seats for everybody, and the end in time

def _forget():
    from school.modules.um import gate
    gate._kept.clear()


def test_a_function_that_is_not_in_the_plan_is_closed_in_one_place(client, as_):
    p = plan(client, as_, "T7", ("quizzes",))
    today = day("bergen")
    made = licence(client, as_, "bergen", p["id"], today - timedelta(days=30), today + timedelta(days=100))
    _forget()
    for path in ("/reports/school", "/reports/day"):
        no = client.get(path, headers=as_("admin@bergen"))
        assert no.status_code == 403 and no.json()["code"] == "not_in_plan", no.text
    assert client.get("/reports/mine", headers=as_("student1@bergen")).json()["code"] == "not_in_plan"
    assert client.get("/reports/school", headers=as_("admin@haifa")).status_code == 200, "another school is not touched"
    assert client.get("/reports/excel/school", headers=as_("admin@bergen")).status_code == 200, "the school's own data goes out whatever the plan says"
    assert client.post("/box/boxes", headers=as_("admin@bergen"), json={"name": "x"}).json()["code"] == "not_in_plan"
    tabs = client.get("/um/tabs", headers=as_("teacher@bergen")).json()["te"]
    assert "reports" not in tabs and "tips" not in tabs and "classes" in tabs

    client.patch(f"/licences/licences/{made['id']}", headers=as_(ADMIN), json={"end_today": True})
    with db.pool().connection() as c:
        c.execute("update licences.licence set ends_on = %s, ended_on = null where id = %s", (today - timedelta(days=1), made["id"]))
    _forget()
    assert client.get("/reports/school", headers=as_("admin@bergen")).status_code == 200, "an ended licence closes nothing that is there already"
    assert client.post("/box/boxes", headers=as_("admin@bergen"), json={"name": "x"}).json()["code"] == "licence_over"
    _forget()


def test_the_list_of_the_door_is_the_list_of_the_rules():
    import inspect

    from school.modules.um import gate
    source = inspect.getsource(gate.in_plan)
    assert all(f'["{address.split("/")[1]}"]' in source for address, key, _ in rules.CALLS if key), "um/gate.py looks only at these modules"
    assert {k for _, k, _ in rules.CALLS if k} | {"quizzes", "camera", "api", "assistant"} | {"knowledge_office"} == set(rules.SWITCHES), "every switch is asked by somebody, or named here as not asked yet"


def test_the_answers_of_the_ai_teacher_are_on_until_uavatar_takes_them_away(client, as_):
    """Until 1 January 2027 nobody asked this switch, and every school had its answers: so they stay, and only a word of UAvatar takes them away."""
    def put(on: bool):
        return client.put(f"/licences/schools/{school_id('bergen')}/switches/assistant", headers=as_(ADMIN), json={"on": on})
    assert allows("bergen", "assistant"), "a practice school without a licence"
    assert put(False).status_code == 200 and not allows("bergen", "assistant"), "switched off by hand counts without a licence too"
    assert allows("haifa", "assistant"), "another school is not touched"
    assert put(True).status_code == 200 and allows("bergen", "assistant")
    p = plan(client, as_, "T9", ("quizzes", "assistant"))
    today = day("bergen")
    licence(client, as_, "bergen", p["id"], today - timedelta(days=30), today + timedelta(days=100))
    assert allows("bergen", "assistant")
    put(False)
    assert not allows("bergen", "assistant")
    put(True)
    assert client.put(f"/licences/plans/{p['id']}", headers=as_(ADMIN), json={"code": "T9", "name": "Test T9", "price": "0", "currency": "XTS", "functions": ["quizzes"], "hours_month": None}).status_code == 200
    assert not allows("bergen", "assistant"), "not in the plan"


def test_every_plan_and_school_of_before_has_the_answers_and_an_off_stays_an_off(client, as_):
    """The migration of 2 January 2027, on a school of before: no row, and a plan that did not name it, because nobody asked."""
    p = plan(client, as_, "T10", ("quizzes",))
    today = day("bergen")
    for school in ("bergen", "haifa"):
        licence(client, as_, school, p["id"], today - timedelta(days=30), today + timedelta(days=100))
    client.put(f"/licences/schools/{school_id('haifa')}/switches/assistant", headers=as_(ADMIN), json={"on": False})
    sql = next((Path(rules.__file__).parent / "migrations").glob("*_assistant.sql*")).read_text("utf-8")
    with db.pool().connection() as c:
        c.execute(sql)
        c.execute(sql)  # twice is once
        assert c.execute("select functions from licences.plan where id = %s", (p["id"],)).fetchone()["functions"] == ["quizzes", "assistant"]
    assert allows("bergen", "assistant") and not allows("haifa", "assistant")


def test_the_practice_data_has_them_like_a_school_of_before():
    from school.modules.licences import practice as data
    assert all("assistant" in functions for _, _, functions, _ in data.PLANS) and all("assistant" in on for _, _, on in data.SCHOOLS.values())


def test_every_new_student_needs_a_place(client, as_):
    p = plan(client, as_, "T8", ("quizzes",))
    today = day("bergen")
    made = licence(client, as_, "bergen", p["id"], today - timedelta(days=30), today + timedelta(days=100), seats=13)
    new, ids = {"given_name": "Seat", "family_name": "Test"}, []
    try:
        ids.append(client.post("/masters/people/students", headers=as_("admin@bergen"), json=new).json()["id"])
        full = client.post("/masters/people/students", headers=as_("admin@bergen"), json=new | {"given_name": "Seat2"})
        assert full.status_code == 409 and full.json()["code"] == "no_seats"
        assert client.post(f"/masters/people/{ids[0]}/left", headers=as_("admin@bergen"), json={"on": str(today)}).status_code == 200
        ids.append(client.post("/masters/people/students", headers=as_("admin@bergen"), json=new | {"given_name": "Seat3"}).json()["id"])
        assert client.post(f"/masters/people/{ids[0]}/left", headers=as_("admin@bergen"), json={"on": None}).json()["code"] == "no_seats", "who comes back needs a place too"
        assert client.patch(f"/masters/people/students/{ids[1]}", headers=as_("admin@bergen"), json=new | {"given_name": "Seat4"}).status_code == 200, "who is there already can be changed"
        with db.pool().connection() as c:
            c.execute("update licences.licence set ends_on = %s where id = %s", (today - timedelta(days=1), made["id"]))
        assert client.post("/masters/people/students", headers=as_("admin@bergen"), json=new).json()["code"] == "licence_over"
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.role where person_id = any(%s::uuid[])", (ids,))
            c.execute("delete from core.person where id = any(%s::uuid[])", (ids,))


def test_the_office_sees_in_time_that_the_plan_ends(client, as_):
    p = plan(client, as_, "T9", ("quizzes",))
    today = day("bergen")
    made = licence(client, as_, "bergen", p["id"], today - timedelta(days=30), today + timedelta(days=9))

    def steps(who="admin@bergen"):
        return {s["key"]: s["n"] for s in client.get("/home/start", headers=as_(who)).json()["steps"]}
    assert steps()["licence_ends"] == 1 and "licence_ends" not in steps("teacher@bergen")
    with db.pool().connection() as c:
        c.execute("update licences.licence set ends_on = %s where id = %s", (today + timedelta(days=40), made["id"]))
    assert not {"licence_ends", "licence_over"} & set(steps())
    with db.pool().connection() as c:
        c.execute("update licences.licence set ends_on = %s where id = %s", (today - timedelta(days=1), made["id"]))
    assert steps()["licence_over"] == 1
