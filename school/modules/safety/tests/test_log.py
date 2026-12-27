"""The page of the audit log (PDF 9.5): the office of a school sees its own school, UAvatar's admin every school and UAvatar's own log; nobody else.
Filters, pages of 50 lines, and an export for Excel that cannot run a formula and that goes into the log itself."""
from __future__ import annotations

import csv
import io

import pytest

from school import db, events
from school.people import by_email


@pytest.fixture(scope="module")
def lines(database):
    """60 lines in the log of Haifa: more than one page. One of them carries a formula, as somebody could type it as a name."""
    admin = by_email("admin@haifa.example")
    with db.school(admin) as c:
        for i in range(59):
            events.audit(c, admin, "practice.done", f"line {i}", step=i)
        events.audit(c, admin, "practice.named", '=HYPERLINK("http://evil.example","x")', name="+SUM(A1)")
    return admin


def test_the_office_sees_its_school_page_by_page(client, as_, lines):
    first = client.get("/safety/log", headers=as_("admin@haifa")).json()
    assert first["total"] >= 60 and first["pages"] >= 2 and len(first["lines"]) == 50 and first["whole"]
    assert [p["name"] for p in first["places"]] == ["Haifa Practice School"]
    assert first["lines"][0]["what"] == "practice.named" and first["lines"][0]["who"] == "Ruth Halevi"
    second = client.get("/safety/log", headers=as_("admin@haifa"), params={"page": 2}).json()
    assert {l["n"] for l in first["lines"]}.isdisjoint({l["n"] for l in second["lines"]})
    assert "practice.done" in first["whats"]


def test_filters(client, as_, lines):
    ask = lambda **p: client.get("/safety/log", headers=as_("admin@haifa"), params=p).json()
    assert {l["what"] for l in ask(what="practice.named")["lines"]} == {"practice.named"}
    assert {l["what"].split(".")[0] for l in ask(what="practice.")["lines"]} == {"practice"}
    assert ask(text="line 17")["total"] == 1
    assert ask(text="100%_")["total"] == 0, "% and _ are letters, not wildcards"
    assert ask(who="Ruth")["total"] >= 60 and ask(who="nobody at all")["total"] == 0
    assert ask(since="2999-01-01")["total"] == 0 and ask(until="2000-01-01")["total"] == 0


def test_the_export_is_safe_for_excel_and_is_logged(client, as_, lines):
    answer = client.get("/safety/log/export", headers=as_("admin@haifa"), params={"what": "practice.named"})
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/csv")
    assert "attachment" in answer.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert rows[0] == ["n", "at", "who", "who_uid", "what", "target", "detail"] and len(rows) == 2
    assert rows[1][5].startswith("'="), "a formula stays text"
    with db.school(lines) as c:
        last = c.execute("select what, detail from core.audit order by n desc limit 1").fetchone()
    assert last["what"] == "safety.log_exported" and last["detail"]["lines"] == 1


def test_nobody_else_reads_it(client, as_, bergen):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
        assert client.get("/safety/log", headers=as_(who)).status_code == 403, who
        assert client.get("/safety/log/export", headers=as_(who)).status_code == 403, who
    assert client.get("/safety/log").status_code == 401
    other = client.get("/safety/log", headers=as_("admin@haifa"), params={"place": bergen.school_id})
    assert other.status_code == 404 and other.json()["code"] == "no_log"
    for strange in ("uavatar", "x' or 1=1 --", "00000000-0000-0000-0000-000000000000"):
        assert client.get("/safety/log", headers=as_("admin@haifa"), params={"place": strange}).status_code == 404


def test_uavatar_sees_every_school_and_its_own(client, as_, bergen, lines):
    own = client.get("/safety/log", headers=as_("platform@uavatar")).json()
    assert own["place"] == "uavatar" and {p["name"] for p in own["places"]} == {"UAvatar", "Haifa Practice School", "Bergen Practice School"}
    there = client.get("/safety/log", headers=as_("platform@uavatar"), params={"place": lines.school_id}).json()
    assert there["total"] >= 60
    assert client.get("/safety/log", headers=as_("platform@uavatar"), params={"place": "00000000-0000-0000-0000-000000000000"}).status_code == 404
    client.get("/safety/log/export", headers=as_("platform@uavatar"), params={"place": bergen.school_id})
    with db.platform() as c:
        assert c.execute("select what, target from core.platform_audit order by n desc limit 1").fetchone() == {"what": "safety.log_exported", "target": bergen.school_id}
    with db.school(bergen) as c:
        assert c.execute("select what from core.audit order by n desc limit 1").fetchone()["what"] == "safety.log_exported", "the school sees that UAvatar looked"


def test_on_a_server_uavatar_needs_the_second_factor(monkeypatch):
    from school.modules.safety.api import reader
    from school.problems import Refused
    me = by_email("platform@uavatar.example")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with pytest.raises(Refused):
        reader(me)
    assert reader(me.__class__(**{**me.__dict__, "factors": 2})) is not None
