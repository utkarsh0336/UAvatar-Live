"""UAvatar looks closer only where the school said yes, only at that, only so long, and the school can read it (task 14.5)."""
from __future__ import annotations

import pytest

from school import db


@pytest.fixture
def asked(client, as_, haifa):
    """asked(["names"]) asks the school in Haifa, which says yes; gives the id."""
    made = []

    def ask(what, yes=True, hours=1):
        for a in client.get(f"/um/schools/{haifa.school_id}/asks", headers=as_("platform@uavatar")).json():
            if a["answer"] is None:
                client.delete(f"/um/asks/{a['id']}", headers=as_("platform@uavatar"))
        row = client.post(f"/um/schools/{haifa.school_id}/asks", json={"what": what, "why": "A report looks wrong", "hours": hours}, headers=as_("platform@uavatar")).json()
        made.append(row["id"])
        if yes is not None:
            assert client.post(f"/um/questions/{row['id']}", json={"yes": yes}, headers=as_("admin@haifa")).status_code == 200
        return row["id"]
    yield ask
    with db.pool().connection() as c:
        c.execute("delete from safety.look where id = any(%s)", (made,))
        c.execute("delete from um.asked where id = any(%s)", (made,))


def names(haifa):
    with db.pool().connection() as c:
        return [r["family_name"] for r in c.execute("select distinct family_name from core.person where school_id = %s and family_name <> ''", (haifa.school_id,)).fetchall()]


def test_no_yes_no_look(client, as_, asked):
    me = as_("platform@uavatar")
    for yes in (None, False):
        id = asked(["names", "marks"], yes)
        assert client.get(f"/safety/looks/{id}", headers=me).json()["code"] == "no_yes"
        assert id not in [x["id"] for x in client.get("/safety/looks", headers=me).json()]


def test_marks_without_names(client, as_, asked, haifa):
    me, id = as_("platform@uavatar"), asked(["marks"])
    found = client.get(f"/safety/looks/{id}", headers=me).json()
    assert found["classes"] and not found["lessons"]
    one = found["classes"][0]["id"]
    said = client.get(f"/safety/looks/{id}/class/{one}", headers=me)
    assert said.status_code == 200 and said.json()["people"] and not said.json()["named"]
    assert not any(n in said.text for n in names(haifa)) and [p["who"] for p in said.json()["people"]] == [str(i + 1) for i in range(len(said.json()["people"]))]
    assert client.get(f"/safety/looks/{id}/class/{found['classes'][1]['id']}", headers=me).json()["code"] == "another_one"
    assert client.get(f"/safety/looks/{id}/lesson/{one}", headers=me).json()["code"] == "no_yes"
    (mine,) = [x for x in client.get("/safety/look", headers=as_("admin@haifa")).json() if x["id"] == id]
    assert mine["seen"] == 1 and mine["about"] == found["classes"][0]["name"]
    client.get(f"/safety/looks/{id}/class/{one}", headers=me)
    with db.pool().connection() as c:
        lines = c.execute("select detail from core.audit where what = 'safety.looked' and target = %s and school_id = %s", (id, haifa.school_id)).fetchall()
    assert len(lines) == 2 and lines[0]["detail"]["kinds"] == ["marks"] and lines[0]["detail"]["by"] == "uavatar"


def test_names_and_no_marks(client, as_, asked, haifa):
    me, id = as_("platform@uavatar"), asked(["names"])
    one = client.get(f"/safety/looks/{id}", headers=me).json()["classes"][0]["id"]
    people = client.get(f"/safety/looks/{id}/class/{one}", headers=me).json()["people"]
    assert all(p["right"] is None and p["of"] is None for p in people) and any(n in people[0]["who"] for n in names(haifa))


def test_one_lesson(client, as_, asked, haifa):
    with db.pool().connection() as c:
        s = c.execute("""insert into core.session (school_id, class_id, subject_id, state, started_at) select k.school_id, k.id, b.id, 'ended', now() from core.class k, core.subject b
                         where k.school_id = %(s)s and b.school_id = %(s)s limit 1 returning id""", {"s": haifa.school_id}).fetchone()["id"]
        who = c.execute("select id from core.person where school_id = %s and kind = 'student' limit 1", (haifa.school_id,)).fetchone()["id"]
        c.execute("insert into classroom.question (school_id, session_id, person_id, way, text, state) values (%s, %s, %s, 'text', 'Why is it green?', 'answered')", (haifa.school_id, s, who))
    try:
        me, id = as_("platform@uavatar"), asked(["lesson"])
        found = client.get(f"/safety/looks/{id}", headers=me).json()
        assert not found["classes"] and str(s) in [x["id"] for x in found["lessons"]]
        said = client.get(f"/safety/looks/{id}/lesson/{s}", headers=me)
        assert said.json()["questions"] == [{"text": "Why is it green?", "state": "answered"}] and not any(n in said.text for n in names(haifa)) and str(who) not in said.text
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.session where id = %s", (s,))


def test_the_time_ends_and_the_school_ends_it(client, as_, asked):
    me, id = as_("platform@uavatar"), asked(["names"])
    one = client.get(f"/safety/looks/{id}", headers=me).json()["classes"][0]["id"]
    with db.pool().connection() as c:
        c.execute("update um.asked set answered_at = answered_at - interval '61 minutes' where id = %s", (id,))
    assert client.get(f"/safety/looks/{id}/class/{one}", headers=me).json()["code"] == "no_yes"
    id = asked(["names"], hours=24)
    assert client.get(f"/safety/looks/{id}/class/{one}", headers=me).status_code == 200
    assert client.post(f"/safety/look/{id}/end", headers=as_("admin@bergen")).status_code == 404
    assert client.post(f"/safety/look/{id}/end", headers=me).status_code == 403
    assert id not in [x["id"] for x in client.post(f"/safety/look/{id}/end", headers=as_("admin@haifa")).json()]
    assert client.get(f"/safety/looks/{id}/class/{one}", headers=me).json()["code"] == "no_yes"


def test_a_class_of_another_school(client, as_, asked, bergen):
    id = asked(["names", "marks", "lesson"])
    with db.pool().connection() as c:
        other = c.execute("select id from core.class where school_id = %s limit 1", (bergen.school_id,)).fetchone()["id"]
    for kind in ("class", "lesson"):
        assert client.get(f"/safety/looks/{id}/{kind}/{other}", headers=as_("platform@uavatar")).json()["code"] == "no_yes"
    for who in ("admin@haifa", "teacher@haifa"):
        assert client.get(f"/safety/looks/{id}", headers=as_(who)).status_code == 403
