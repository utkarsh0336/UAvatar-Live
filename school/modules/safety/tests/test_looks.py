"""Who looked at a student's data stands in the log (task 14.4, PDF 9.5), for every module, without a line of code in it."""
from __future__ import annotations

import pytest

from school import db
from school.modules.safety import attack, looks
from school.people import by_email


@pytest.fixture(autouse=True)
def nothing_noted():
    looks._noted.clear()


def noted(who="admin@haifa.example"):
    me = by_email(who)
    with db.school(me) as c:
        return [(r["target"], r["detail"]["kind"]) for r in c.execute("select target, detail from core.audit where what = 'safety.seen' and person_id = %s order by n desc limit 20", (me.id,)).fetchall()]


def test_a_look_is_noted_once_an_hour(client, as_, monkeypatch):
    before = len(noted())
    for _ in range(3):
        assert client.get("/masters/people/students", headers=as_("admin@haifa")).status_code == 200
    assert noted()[0] == ("", "students") and len(noted()) == before + 1
    client.get("/masters/people/staff", headers=as_("admin@haifa"))
    assert len(noted()) == before + 1, "a list of the staff names no student"
    monkeypatch.setattr(looks, "AGAIN", 0.0)
    client.get("/masters/people/students", headers=as_("admin@haifa"))
    assert len(noted()) == before + 2


def test_a_look_at_one_student_names_him_by_his_id_and_a_refused_one_not_at_all(client, as_, haifa):
    with db.school(haifa) as c:
        class_id = c.execute("select id::text as id from core.class where name = '8A'").fetchone()["id"]
        student = c.execute("select x.person_id::text as id, p.uid from core.class_student x join core.person p on p.id = x.person_id where class_id = %s limit 1", (class_id,)).fetchone()
    assert client.get(f"/masters/classes/{class_id}", headers=as_("admin@haifa")).status_code == 200
    assert noted()[0] == (class_id, "class")
    assert client.get(f"/reports/student/{student['id']}/note", headers=as_("teacher@haifa")).status_code == 200
    assert noted("teacher@haifa.example")[0] == (student["uid"], "student")
    had = len(noted("teacher@bergen.example"))
    assert client.get(f"/reports/student/{student['id']}/note", headers=as_("teacher@bergen")).status_code in (403, 404)
    assert client.get(f"/masters/classes/{class_id}", headers=as_("teacher@haifa")).status_code == 403
    assert len(noted("teacher@bergen.example")) == had


def test_a_fault_of_the_log_never_takes_the_page_away(client, as_, monkeypatch):
    monkeypatch.setattr(looks.events, "audit", lambda *a, **k: 1 / 0)
    assert client.get("/people/accounts", headers=as_("admin@haifa")).status_code == 200


def test_every_call_that_shows_a_student_is_in_the_list(client, as_):
    """Everything that reads, as a teacher and as the office, with the ids of the own school: whatever held a student's id or U Avatar ID has to stand in a looks.json."""
    lists, missing, held = looks.load(), {}, set()
    with db.pool().connection() as c:
        school = c.execute("select id::text as id, name from core.school where name like 'Haifa%'").fetchone()
        marks = {v for r in c.execute("select id::text as id, uid from core.person where kind = 'student' and school_id = %s", (school["id"],)).fetchall() for v in (r["id"], r["uid"])}
    spec = client.get("/openapi.json").json()
    with attack.alone():
        found, _, _ = attack.calls(client)
        for who in ("teacher@haifa", "admin@haifa"):
            own = attack.for_whom(attack.other_school(school["name"]), who)
            for call in found:
                if call.method != "GET" or call.roles and "program" in call.roles:
                    continue
                for pick in range(3 if "{" in call.path else 1):
                    r = attack.Builder(spec, own, "pool", "plain", pick).request(call)
                    sent = r.pop("path")
                    a = client.get(sent, headers=as_(who), params={k: v for k, v in r["params"].items() if v not in ("Practice text", 1)})
                    if a.status_code == 200 and any(m in a.text for m in marks if m not in sent):
                        held.add(call.path)
                        if call.path not in lists["seen"] and call.path not in lists["not_seen"]:
                            missing[call.path] = who
    assert not missing, f"These calls show a student to the staff. Write them into school/modules/<your module>/looks.json, under seen or not_seen: {missing}"
    assert {"/masters/classes/{id}", "/people/accounts"} <= held, "the test sees what it has to see"
    real = {c.path for c in found if c.method == "GET"}
    assert not (gone := [c for s in lists.values() for c in s if c not in real]), f"These calls are not there any more: {gone}"
