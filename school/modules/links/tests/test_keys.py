"""Keys for other programs (task 11.1). Done when: another program can read a class list with a key."""
from __future__ import annotations

import base64
from urllib.parse import quote

import pytest

from school import db
from school.modules.links import keys
from school.people import by_email

pytestmark = pytest.mark.usefixtures("interface")
NEW = {"name": "Timetable program", "scopes": ["classes.read", "students.read"], "days": 30, "per_minute": 60}


def bearer(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture
def key(client, as_, interface):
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
    assert client.get("/links/v1/oneroster", headers=bearer(key["key"])).status_code == 403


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


def alive(client, key: dict) -> bool:
    return client.get("/links/v1/school", headers=bearer(key["key"])).status_code == 200


# Every way in which a key was written into an address and lived on, or could.
WRITTEN = {
    "as a value of any name": lambda k: f"/links/v1/classes?x={k}",
    "with Bearer before it": lambda k: f"/links/v1/classes?authorization=Bearer%20{k}",
    "with a space before it": lambda k: f"/links/v1/classes?token=%20{k}",
    "as a name without a value": lambda k: f"/links/v1/classes?{k}",
    "behind another value": lambda k: f"/links/v1/classes?next=abc{k}def",
    "with percent signs twice": lambda k: f"/links/v1/classes?token={quote(quote('Bearer ' + k, safe=''), safe='')}",
    "every sign as percent": lambda k: "/links/v1/classes?token=" + "".join(f"%{ord(s):02x}" for s in k),
    "with a line break in it": lambda k: f"/links/v1/classes?token={k[:20]}%0A{k[20:]}",
    "as base64": lambda k: f"/links/v1/classes?token={base64.urlsafe_b64encode(k.encode()).decode().rstrip('=')}",
    "as the ID of a class": lambda k: f"/links/v1/classes/{k}",
    "in the middle of the path": lambda k: f"/links/v1/classes/{k}/students",
    "at a call that does not exist": lambda k: f"/links/v1/nothing/{k}",
    "at another call of the school": lambda k: f"/me?key={k}",
    "at an address of nobody": lambda k: f"/nowhere?key={k}",
}


@pytest.mark.parametrize("way", WRITTEN)
def test_a_key_in_an_address_is_revoked_however_it_is_written(client, as_, key, way):
    """Also when the header is right: before this, `?authorization=Bearer <key>` said "revoked" and the key read on, and a key in the path stood in the log for ever."""
    answer = client.get(WRITTEN[way](key["key"]), headers=bearer(key["key"]))
    assert answer.status_code == 400 and answer.json()["code"] == "key_in_address", answer.text
    assert key["key"] not in answer.text
    assert client.get("/links/v1/classes", headers=bearer(key["key"])).json()["code"] == "key_wrong", "revoked before the answer"
    with db.school(by_email("admin@haifa.example")) as c:
        assert not c.execute("select 1 from core.audit where detail::text like %s or target like %s", (f"%{key['key']}%", f"%{key['key']}%")).fetchone(), "never in the log"
        assert c.execute("select detail->>'why' as why from core.audit where what = 'key.revoked' and target = %s", (key["id"],)).fetchone()["why"] == "in_address"


@pytest.mark.parametrize("header", [lambda k: {"X-Api-Key": k}, lambda k: {"Referer": f"http://127.0.0.1:8911/links/v1/classes?key={k}"}, lambda k: {"Cookie": f"key={k}"},
                                    lambda k: {"Authorization": "Basic " + base64.b64encode(f"{k}:".encode()).decode()}])  # what curl and a browser make of https://KEY@address
def test_a_key_in_another_header_is_revoked_too(client, key, header):
    assert client.get("/links/v1/classes", headers=header(key["key"])).json()["code"] == "key_in_address"
    assert not alive(client, key)


def test_the_right_header_and_a_harmless_address_revoke_nothing(client, key):
    assert client.get("/links/v1/classes?page=1&note=uak_short", headers=bearer(key["key"])).status_code == 200
    assert client.get("/links/v1/classes?x=" + "A" * 300, headers=bearer(key["key"])).status_code == 200
    assert client.get("/links/v1/classes?token=uak_" + "B" * 43).json()["code"] == "key_in_address", "a made up key gets the same answer as a real one"
    assert alive(client, key)


def test_the_log_says_the_route_and_the_class_never_the_address(client, key):
    k = client.get("/links/v1/classes", headers=bearer(key["key"])).json()[0]["id"]
    client.get(f"/links/v1/classes/{k}/students?secret=of-somebody", headers=bearer(key["key"]))
    client.get("/links/v1/classes/what-somebody-typed/students", headers=bearer(key["key"]))
    with db.school(by_email("admin@haifa.example")) as c:
        log = [r["detail"] for r in c.execute("select detail from core.audit where what = 'key.used' and target = %s order by n", (key["id"],)).fetchall()]
    assert [d["call"] for d in log] == ["/links/v1/classes", "/links/v1/classes/{uid}/students", "/links/v1/classes/{uid}/students"]
    assert log[1]["of"] == k and "of" not in log[2]
    assert "somebody" not in str(log)


def test_a_key_as_the_name_of_a_key_is_refused_and_revoked(client, as_, key):
    answer = client.post("/links/keys", headers=as_("admin@haifa"), json=NEW | {"name": f"my {key['key']}"})
    assert answer.status_code == 422 and answer.json()["code"] == "key_in_name" and answer.json()["field"] == "name"
    assert not alive(client, key)


def test_a_school_without_the_interface_is_told_before_a_key_is_made(client, as_, key, interface):
    """On main no key of a practice school worked, and the page said only "Answer 403"."""
    office, admin = as_("admin@haifa"), as_("platform@uavatar")
    assert client.get("/links/overview", headers=office).json()["interface"] == "on" and alive(client, key)
    interface("haifa", False)
    assert client.get("/links/overview", headers=office).json()["interface"] == "off"
    refused = client.post("/links/keys", headers=office, json=NEW)
    assert refused.status_code == 403 and refused.json()["code"] == "no_interface", "no key that would not work"
    answer = client.get("/links/v1/school", headers=bearer(key["key"]))
    assert answer.status_code == 403 and answer.json()["code"] == "no_interface" and "licence" in answer.json()["say"]
    schools = {s["name"]: s for s in client.get("/links/schools", headers=admin).json()}
    assert schools["Haifa Practice School"]["interface"] == "off" and schools["Bergen Practice School"]["interface"] == "on"
    assert client.post(f"/links/keys/{key['id']}/revoke", headers=office).status_code == 200, "its old keys can still be seen and revoked"
    interface("haifa", True)
    assert client.post("/links/keys", headers=office, json=NEW).status_code == 201


def test_the_keys_of_a_closed_school_read_nothing(client, key):
    school = by_email("admin@haifa.example").school_id
    with db.platform() as c:
        c.execute("update core.school set state = 'closed' where id = %s", (school,))
    try:
        assert client.get("/links/v1/classes", headers=bearer(key["key"])).json()["code"] == "school_closed"
    finally:
        with db.platform() as c:
            c.execute("update core.school set state = 'active' where id = %s", (school,))
    assert alive(client, key)


def test_the_practice_schools_of_the_show_have_the_interface(database):
    """Cedar Hill and Haifa can be shown; Bergen shows what a school without the interface reads. (licences/practice.py; the build itself is tried by the show.)"""
    from school.modules.licences import practice as licences
    plans = {code: functions for code, _, functions, _ in licences.PLANS}
    plan, _, on = licences.SCHOOLS["Haifa Practice School"]
    assert "api" in plans[plan] and "api" in on
    assert "Cedar Hill" not in licences.SCHOOLS and "api" in plans["C"], "a school that is not named gets plan C with everything"
    plan, _, on = licences.SCHOOLS["Bergen Practice School"]
    assert "api" not in plans[plan] and "api" not in on


def test_a_look_at_a_call_costs_nothing():
    import time
    usual = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) " * 4 + "session=" + "A1b2" * 60
    start = time.perf_counter()
    for _ in range(200):
        keys.written(usual)
    assert (time.perf_counter() - start) / 200 < 0.005
    start = time.perf_counter()
    keys.written("uak_" * 16000), keys.written("%25" * 21000)  # the longest address that uvicorn takes
    assert time.perf_counter() - start < 3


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
