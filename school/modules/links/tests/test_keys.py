"""Keys for other programs (task 11.1). Done when: another program can read a class list with a key."""
from __future__ import annotations

import pytest

from school import db
from school.people import by_email

NEW = {"name": "Timetable program", "scopes": ["classes.read", "students.read"], "days": 30, "per_minute": 60}


def bearer(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture
def key(client, as_):
    made = client.post("/links/keys", headers=as_("admin@haifa"), json=NEW)
    assert made.status_code == 201, made.text
    yield made.json()
    client.post(f"/links/keys/{made.json()['id']}/revoke", headers=as_("admin@haifa"))


def test_another_program_reads_a_class_list(client, key):
    classes = client.get("/links/v1/classes", headers=bearer(key["key"]))
    assert classes.status_code == 200, classes.text
    eight_a = next(k for k in classes.json() if k["name"] == "8A")
    students = client.get(f"/links/v1/classes/{eight_a['id']}/students", headers=bearer(key["key"]))
    assert students.status_code == 200
    assert len(students.json()) == eight_a["students"] == 8
    assert {"Noam", "Tamar"} <= {s["given_name"] for s in students.json()}
    assert set(students.json()[0]) == {"id", "outside_id", "given_name", "family_name", "seat"}, "no e-mail, no inner id"


def test_the_key_is_shown_once_and_kept_only_as_a_hash(client, as_, key):
    assert key["key"].startswith("uak_") and len(key["key"]) == 47 and key["prefix"] == key["key"][:10]
    listed = client.get("/links/keys", headers=as_("admin@haifa")).json()
    row = next(k for k in listed if k["id"] == key["id"])
    assert "key" not in row and "hash" not in row and row["state"] == "active"
    assert key["key"] not in str(listed)
    office = by_email("admin@haifa.example")
    with db.school(office) as c:
        with pytest.raises(Exception, match="permission denied"):
            c.execute("select hash from links.key")
    with db.door() as c:
        kept = c.execute("select hash from links.key where id = %s", (key["id"],)).fetchone()["hash"]
    assert len(kept) == 64 and key["key"] not in kept


def test_scopes_limit_what_a_key_reads(client, key):
    k = client.get("/links/v1/classes", headers=bearer(key["key"])).json()[0]["id"]
    assert client.get(f"/links/v1/classes/{k}/teachers", headers=bearer(key["key"])).json()["code"] == "key_scope"
    assert client.get("/links/v1/oneroster.zip", headers=bearer(key["key"])).status_code == 403


def test_a_key_opens_nothing_but_its_own_calls(client, key):
    for path in ("/me", "/links/keys", "/links/lists", "/pattern/notices", "/people/accounts"):
        assert client.get(path, headers=bearer(key["key"])).status_code in (401, 403), path


def test_nothing_of_another_school_also_not_by_its_id(client, as_):
    bergen = client.post("/links/keys", headers=as_("admin@bergen"), json=NEW).json()
    haifa_class = client.get("/links/v1/classes", headers=bearer(client.post("/links/keys", headers=as_("admin@haifa"), json=NEW).json()["key"])).json()[0]["id"]
    assert client.get(f"/links/v1/classes/{haifa_class}/students", headers=bearer(bergen["key"])).status_code == 404
    assert client.get(f"/links/v1/classes/{haifa_class}", headers=bearer(bergen["key"])).status_code == 404
    assert all(k["id"] != haifa_class for k in client.get("/links/v1/classes", headers=bearer(bergen["key"])).json())
    assert client.get("/links/v1/school", headers=bearer(bergen["key"])).json()["name"] == "Bergen Practice School"
    # the office of Bergen does not see, nor revoke, a key of Haifa
    haifa_key = client.get("/links/keys", headers=as_("admin@haifa")).json()[0]["id"]
    assert all(k["id"] != haifa_key for k in client.get("/links/keys", headers=as_("admin@bergen")).json())
    assert client.post(f"/links/keys/{haifa_key}/revoke", headers=as_("admin@bergen")).status_code == 404


def test_the_office_works_only_for_its_own_school(client, as_):
    haifa = next(s for s in client.get("/links/schools", headers=as_("platform@uavatar")).json() if s["name"] == "Haifa Practice School")
    made = client.post(f"/links/keys?school={haifa['id']}", headers=as_("admin@bergen"), json=NEW).json()
    assert client.get("/links/v1/school", headers=bearer(made["key"])).json()["name"] == "Bergen Practice School", "?school= means nothing for an office"
    assert client.get("/links/schools", headers=as_("admin@bergen")).status_code == 403


def test_wrong_roles_make_no_keys(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
        assert client.get("/links/keys", headers=as_(who)).status_code == 403, who
        assert client.post("/links/keys", headers=as_(who), json=NEW).status_code == 403, who
    assert client.post("/links/keys", headers=as_("admin@haifa"), json=NEW | {"scopes": ["students.write"]}).status_code == 422
    assert client.post("/links/keys", headers=as_("admin@haifa"), json=NEW | {"days": 400}).status_code == 422
    assert client.post("/links/keys", headers=as_("admin@haifa"), json=NEW | {"name": "a\x00b"}).status_code == 422


def test_our_admin_makes_a_key_for_one_school(client, as_):
    me = as_("platform@uavatar")
    assert client.post("/links/keys", headers=me, json=NEW).json()["code"] == "no_school"
    haifa = next(s for s in client.get("/links/schools", headers=me).json() if s["name"] == "Haifa Practice School")
    made = client.post(f"/links/keys?school={haifa['id']}", headers=me, json=NEW)
    assert made.status_code == 201
    assert any(k["id"] == made.json()["id"] for k in client.get("/links/keys", headers=as_("admin@haifa")).json()), "the school sees it"
    assert client.get("/links/v1/school", headers=bearer(made.json()["key"])).json()["name"] == "Haifa Practice School"
    with db.platform() as c:
        assert c.execute("select 1 from core.platform_audit where what = 'key.made' and target = %s", (made.json()["id"],)).fetchone()


def test_revoked_and_ended_keys_are_refused(client, as_, key):
    assert client.post(f"/links/keys/{key['id']}/revoke", headers=as_("admin@haifa")).json()["state"] == "revoked"
    answer = client.get("/links/v1/classes", headers=bearer(key["key"]))
    assert answer.status_code == 401 and answer.json()["code"] == "key_wrong"
    ended = client.post("/links/keys", headers=as_("admin@haifa"), json=NEW).json()
    with db.pool().connection() as c:  # the owner of the database: only a test moves the end date into the past
        c.execute("update links.key set expires_at = now() - interval '1 minute' where id = %s", (ended["id"],))
    assert client.get("/links/v1/classes", headers=bearer(ended["key"])).json()["code"] == "key_wrong"
    assert next(k for k in client.get("/links/keys", headers=as_("admin@haifa")).json() if k["id"] == ended["id"])["state"] == "ended"


def test_no_key_and_a_made_up_key(client):
    assert client.get("/links/v1/classes").json()["code"] == "key_missing"
    assert client.get("/links/v1/classes", headers=bearer("uak_" + "A" * 43)).json()["code"] == "key_wrong"
    assert client.get("/links/v1/classes", headers=bearer("x" * 5000)).json()["code"] == "key_wrong"
    assert client.get("/links/v1/classes", headers={"X-Stand-In": "admin@haifa"}).json()["code"] == "key_missing", "a person is not a program"


def test_a_key_in_an_address_is_refused_and_revoked(client, as_, key):
    answer = client.get(f"/links/v1/classes?key={key['key']}")
    assert answer.status_code == 400 and answer.json()["code"] == "key_in_address"
    assert client.get("/links/v1/classes", headers=bearer(key["key"])).json()["code"] == "key_wrong", "it may stand in a log now"
    row = next(k for k in client.get("/links/keys", headers=as_("admin@haifa")).json() if k["id"] == key["id"])
    assert row["state"] == "revoked" and row["revoked_why"] == "in_address"


def test_each_use_counts_is_limited_and_logged(client, as_):
    made = client.post("/links/keys", headers=as_("admin@haifa"), json=NEW | {"per_minute": 3}).json()
    answers = [client.get("/links/v1/school", headers=bearer(made["key"])).status_code for _ in range(5)]
    assert answers[:3] == [200, 200, 200] and answers[3:] == [429, 429]
    row = next(k for k in client.get("/links/keys", headers=as_("admin@haifa")).json() if k["id"] == made["id"])
    assert row["uses"] == 5 and row["last_used_at"]
    with db.school(by_email("admin@haifa.example")) as c:
        log = c.execute("select detail->>'answer' as answer from core.audit where what = 'key.used' and target = %s order by n", (made["id"],)).fetchall()
        assert [r["answer"] for r in log] == ["ok", "ok", "ok", "limit"], "every use, and the limit once"
        assert c.execute("select 1 from core.audit where what = 'key.made' and target = %s", (made["id"],)).fetchone()
        assert not c.execute("select 1 from core.audit where detail::text like %s", (f"%{made['key']}%",)).fetchone(), "never the key itself"
