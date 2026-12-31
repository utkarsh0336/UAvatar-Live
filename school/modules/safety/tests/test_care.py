"""What the AI may do, what parents ask for with two people before anything is deleted, and incidents."""
from __future__ import annotations

import psycopg
import pytest

from school import db
from school.modules.classroom.tests.test_classroom import choices
from school.offers import ask
from school.people import by_email

OFFICE, UAVATAR = "admin@haifa", "platform@uavatar"


@pytest.fixture(autouse=True)
def clean(haifa):
    yield
    with db.school(haifa) as c:
        c.execute("delete from safety.request")
        c.execute("delete from safety.may")
        c.execute("delete from core.person where family_name = 'Forget'")
    with db.pool().connection() as c:
        c.execute("delete from safety.incident")


# ---- what the AI may do

def test_a_switch_counts_at_once(client, as_, haifa):
    assert client.get("/safety/may", headers=as_(OFFICE)).json()["on"] == {"teach": True, "listen": True, "marks": True, "parents": True}
    now = client.put("/safety/may/teach", headers=as_(OFFICE), json={"on": False}).json()
    assert now["on"]["teach"] is False and now["by_name"]
    data, group = choices(client, as_)
    new = {"class_id": group["id"], "lesson_id": data["lessons"][0]["id"]}
    assert client.post("/classroom/sessions", headers=as_("teacher@haifa"), json=new).json()["code"] == "school_off"
    with db.school(haifa) as c:
        assert not ask("safety.may", c, "teach", stand_in=True) and ask("safety.may", c, "listen", stand_in=False)
    with db.school(by_email("teacher@bergen.example")) as c:
        assert ask("safety.may", c, "teach", stand_in=False), "another school has its own switches"


def test_parents_see_no_report_when_the_school_does_not_want_it(client, as_):
    child = client.get("/reports/mine", headers=as_("parent@haifa")).json()
    id = by_email("student1@haifa.example").id
    assert id in str(child) and client.get(f"/reports/student/{id}", headers=as_("parent@haifa")).status_code == 200
    client.put("/safety/may/parents", headers=as_(OFFICE), json={"on": False})
    assert client.get(f"/reports/student/{id}", headers=as_("parent@haifa")).json()["code"] == "school_off"
    assert client.get(f"/reports/student/{id}", headers=as_("teacher@haifa")).status_code == 200, "the teacher still sees it"


def test_only_the_office_switches(client, as_):
    for who in ("teacher@haifa", "parent@haifa", "student1@haifa", UAVATAR):
        assert client.put("/safety/may/teach", headers=as_(who), json={"on": False}).status_code == 403
    assert client.put("/safety/may/dance", headers=as_(OFFICE), json={"on": False}).status_code == 422


# ---- what parents ask for

def asked(client, as_, student: str, kind: str) -> dict:
    rows = client.post("/safety/requests", headers=as_(OFFICE), json={"student_id": student, "kind": kind})
    assert rows.status_code == 201, rows.text
    return next(r for r in rows.json() if r["kind"] == kind and r["state"] == "open")


def test_a_copy_holds_what_every_part_keeps(client, as_, haifa):
    r = asked(client, as_, by_email("student1@haifa.example").id, "copy")
    assert client.post("/safety/requests", headers=as_(OFFICE), json={"student_id": by_email("student1@haifa.example").id, "kind": "copy"}).json()["code"] == "request_there"
    page = client.get(f"/safety/requests/{r['id']}/file", headers=as_(OFFICE))
    assert page.status_code == 200 and by_email("student1@haifa.example").uid in page.text and "<table>" in page.text
    assert client.get(f"/safety/requests/{r['id']}/file", headers=as_("admin@bergen")).status_code == 404
    done = client.post(f"/safety/requests/{r['id']}/done", headers=as_(OFFICE), json={}).json()
    assert next(x for x in done if x["id"] == r["id"])["state"] == "done"
    assert client.post(f"/safety/requests/{r['id']}/done", headers=as_(OFFICE), json={}).json()["code"] == "request_closed"


def test_uavatar_sees_no_name(client, as_):
    r = asked(client, as_, by_email("student1@haifa.example").id, "correct")
    row = next(x for x in client.get("/safety/requests", headers=as_(UAVATAR)).json() if x["id"] == r["id"])
    assert r["who"] and row["who"] == row["class_name"] == "" and row["school"] == "Haifa Practice School"
    assert client.get(f"/safety/requests/{r['id']}/file", headers=as_(UAVATAR)).status_code == 403


def test_the_start_page_counts_what_the_school_has_not_answered(client, as_, haifa, left):
    def n(who=haifa) -> int:
        with db.school(who) as c:
            return ask("safety.asked", c, stand_in=None)
    assert n() == 0
    copy, delete = asked(client, as_, by_email("student1@haifa.example").id, "copy"), asked(client, as_, left["id"], "delete")
    assert n() == 2 and n(by_email("teacher@bergen.example")) == 0, "each school counts its own"
    step = lambda: next((s for s in client.get("/home/start", headers=as_(OFFICE)).json()["steps"] if s["key"] == "asked"), None)
    assert (step()["n"], step()["path"]) == (2, "/sm/privacy")
    client.post(f"/safety/requests/{delete['id']}/yes", headers=as_(OFFICE), json={})
    assert n() == 1, "now it waits for UAvatar"
    client.post(f"/safety/requests/{copy['id']}/done", headers=as_(OFFICE), json={})
    assert n() == 0 and step() is None


@pytest.fixture
def left(haifa):
    """A student of this test alone, with an answer in the log of the lessons and a question."""
    from school import events
    with db.school(haifa) as c:
        who = c.execute("insert into core.person (school_id, kind, given_name, family_name, shown_name, left_on) values (%s, 'student', 'Ada', 'Forget', 'Ada', current_date) returning id::text as id, uid",
                        (haifa.school_id,)).fetchone()
        c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'student')", (who["id"], haifa.school_id))
        events.record(c, haifa, "student.joined", person=who["id"], data={"way": "qr"})
    return who


def test_two_people_before_anything_is_deleted(client, as_, haifa, left):
    r = asked(client, as_, left["id"], "delete")
    word = {"school_id": haifa.school_id, "word": "DELETE"}
    erase = lambda who, json=word: client.post(f"/safety/requests/{r['id']}/erase", headers=as_(who), json=json)
    there = lambda: _count(haifa, left["id"])
    assert erase(UAVATAR).json()["code"] == "not_agreed" and there() == (1, 1), "UAvatar alone deletes nobody"
    assert erase(OFFICE).status_code == 403 and client.post(f"/safety/requests/{r['id']}/done", headers=as_(OFFICE), json={}).json()["code"] == "request_answer", "nor the school alone"
    assert client.post(f"/safety/requests/{r['id']}/yes", headers=as_(UAVATAR), json={"school_id": haifa.school_id}).status_code == 403, "the first yes is the school's"
    rows = client.post(f"/safety/requests/{r['id']}/yes", headers=as_(OFFICE), json={}).json()
    assert next(x for x in rows if x["id"] == r["id"])["state"] == "agreed" and there() == (1, 1)
    assert erase(UAVATAR, word | {"word": "yes"}).json()["code"] == "erase_word" and there() == (1, 1)
    assert erase(UAVATAR).status_code == 200 and there() == (0, 0)
    with db.school(haifa) as c:
        assert c.execute("select uid, person_id, state from safety.request where id = %s", (r["id"],)).fetchone() == {"uid": left["uid"], "person_id": None, "state": "done"}
        assert c.execute("select 1 from core.audit where what = 'safety.person_erased' and target = %s", (left["uid"],)).fetchone()
    assert next(x for x in client.get("/safety/requests", headers=as_(OFFICE)).json() if x["id"] == r["id"])["who"] == ""


def _count(haifa, person: str) -> tuple[int, int]:
    with db.school(haifa) as c:
        n = lambda t, col: c.execute(f"select count(*) as n from {t} where {col} = %s", (person,)).fetchone()["n"]
        return n("core.person", "id"), n("core.event", "person_id")


def test_uavatar_can_say_no(client, as_, haifa, left):
    r = asked(client, as_, left["id"], "delete")
    no = lambda: client.post(f"/safety/requests/{r['id']}/no", headers=as_(UAVATAR), json={"school_id": haifa.school_id})
    assert no().status_code == 403, "before the school has said yes it is the school's business alone"
    client.post(f"/safety/requests/{r['id']}/yes", headers=as_(OFFICE), json={})
    assert next(x for x in no().json() if x["id"] == r["id"])["state"] == "refused" and _count(haifa, left["id"])[0] == 1


# ---- incidents

@pytest.mark.parametrize("what", ["select * from safety.incident", "insert into safety.incident (kind, words) values ('other', 'x')", "update safety.incident set words = 'x'", "delete from safety.incident"])
def test_no_school_touches_the_incidents_of_uavatar(haifa, what):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute(what)


def test_an_incident_is_closed_only_when_everything_is_done(client, as_, haifa):
    go = lambda id, **what: client.post(f"/safety/incidents/{id}/step", headers=as_(UAVATAR), json=what)
    made = client.post("/safety/incidents", headers=as_(UAVATAR), json={"kind": "lost", "school_id": haifa.school_id, "words": "A laptop is gone."})
    assert made.status_code == 201 and made.json()[0]["school"] == "Haifa Practice School"
    id = made.json()[0]["id"]
    assert go(id, step="closed", lesson="Locks").json()["code"] == "step_order"
    assert go(id, step="stopped").json()[0]["stopped_at"] and go(id, step="stopped").json()["code"] == "step_done"
    assert go(id, step="told").json()[0]["told_at"] and go(id, step="closed").status_code == 422
    assert go(id, step="closed", lesson="Locks").json()[0]["closed_at"]
    assert client.get("/safety/incidents", headers=as_(OFFICE)).status_code == 403
