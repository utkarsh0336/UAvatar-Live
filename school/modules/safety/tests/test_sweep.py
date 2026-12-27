"""When data goes (14.1): the dry run counts what is older than the map allows, and the deletion at night takes exactly that, with a line in the audit log."""
from __future__ import annotations

import pytest

from school import db
from school.modules.safety import sweep
from school.people import by_email


@pytest.fixture
def old_notice(haifa):
    """A practice notice of 40 days ago (pattern.notice: 30 days) and one of today."""
    with db.school(haifa) as c:
        group = c.execute("select id from core.class limit 1").fetchone()["id"]
        made = [c.execute("insert into pattern.notice (school_id, class_id, person_id, text, at) values (%s, %s, %s, %s, now() - make_interval(days => %s)) returning id",
                          (haifa.school_id, group, haifa.id, text, days)).fetchone()["id"] for text, days in (("old", 40), ("new", 0))]
    yield made
    with db.school(haifa) as c:
        c.execute("delete from pattern.notice where id = any(%s)", (made,))


def test_the_dry_run_counts_and_deletes_nothing(client, as_, old_notice):
    answer = client.get("/safety/due", headers=as_("admin@haifa"))
    assert answer.status_code == 200, answer.text
    school = answer.json()["schools"]
    assert len(school) == 1 and school[0]["school"] == "Haifa Practice School"
    notice = next(r for r in school[0]["rows"] if r["table"] == "pattern.notice")
    assert notice["rows"] == 1 and notice["days"] == 30 and notice["deletes"]
    audit = next(r for r in school[0]["rows"] if r["table"] == "core.audit")
    assert not audit["deletes"], "the audit log is never deleted at night"
    with db.school(by_email("admin@haifa.example")) as c:
        assert c.execute("select count(*) as n from pattern.notice where id = any(%s)", (old_notice,)).fetchone()["n"] == 2


def test_a_check_is_noted(client, as_, old_notice):
    answer = client.post("/safety/due", headers=as_("admin@haifa"))
    assert answer.status_code == 200
    checks = answer.json()["schools"][0]["checks"]
    assert checks and checks[0]["dry"] and checks[0]["total"] >= 1 and checks[0]["by_uid"].startswith("T-")
    with db.school(by_email("admin@haifa.example")) as c:
        assert c.execute("select what from core.audit order by n desc limit 1").fetchone()["what"] == "safety.checked"


def test_uavatar_sees_every_school_and_what_belongs_to_none(client, as_):
    answer = client.get("/safety/due", headers=as_("platform@uavatar")).json()
    assert {s["school"] for s in answer["schools"]} == {"Haifa Practice School", "Bergen Practice School"}
    assert {r["table"] for r in answer["platform"]} >= {"people.attempt", "people.session", "core.platform_audit"}


def test_nobody_else(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
        assert client.get("/safety/due", headers=as_(who)).status_code == 403, who
        assert client.post("/safety/due", headers=as_(who)).status_code == 403, who
    assert client.get("/safety/due").status_code == 401


def test_the_deletion_at_night_takes_exactly_the_old_rows(haifa, old_notice):
    with db.school_by_id(haifa.school_id) as c:
        done = {d.table: d.rows for d in sweep.delete_school(c, haifa.school_id)}
        assert done.get("pattern.notice") == 1
        left = {r["text"] for r in c.execute("select text from pattern.notice where id = any(%s)", (old_notice,)).fetchall()}
        assert left == {"new"}
        line = c.execute("select what, detail from core.audit order by n desc limit 1").fetchone()
        assert line["what"] == "safety.data_deleted" and line["detail"]["rows"]["pattern.notice"] == 1
        assert c.execute("select count(*) as n from core.audit").fetchone()["n"] > 0, "the audit log stays"
