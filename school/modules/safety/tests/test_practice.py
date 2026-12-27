"""The practice entries: once, labelled, on a PC only; and they make the pages worth looking at."""
from __future__ import annotations

from school import db
from school.modules.safety import logbook, practice
from school.people import by_email


def test_never_on_a_server(monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert practice.build() == []


def test_once_for_each_school_and_for_uavatar(client, as_):
    practice.build()  # for Haifa, Bergen and UAvatar, and for the third practice school when another test has built it
    assert practice.build() == [], "a second start of the app adds nothing"
    for who in ("admin@haifa.example", "admin@bergen.example"):
        with db.school(by_email(who)) as c:
            assert c.execute("select count(*) as n from core.audit where what = 'safety.practice_made'").fetchone()["n"] == 1, who
    for who, kinds in (("admin@bergen", {"wrong_sign_ins", "refused", "rights"}), ("platform@uavatar", {"wrong_from_address", "knowledge"})):
        found = client.get("/safety/log/unusual", headers=as_(who)).json()
        assert kinds <= {u["kind"] for u in found} and any(u["practice"] for u in found), who
        lines = client.get("/safety/log", headers=as_(who)).json()["lines"]
        assert any(l["practice"] for l in lines) and client.get("/safety/log/check", headers=as_(who)).json()["whole"]
        look = client.get("/safety/clean-up", headers=as_(who)).json()
        assert look["total"] > 0 and look["mark"], who
    with db.platform() as c:
        assert c.execute("select count(*) as n from safety.platform_refused where practice").fetchone()["n"] == 0, "nothing invented stands under the name of the person who shows the app"
    going = {g["what"]["en"] for g in client.get("/safety/clean-up", headers=as_("admin@bergen")).json()["going"]}
    assert {"People", "Lessons held", "What happened in a lesson"} <= going
    with db.platform() as c:
        assert logbook.whole(c, True)
