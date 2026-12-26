"""The tests of a module: it works, and nobody sees or changes what is not for him. `client` and `as_` come from school/tests/conftest.py."""
from __future__ import annotations

import pytest


@pytest.fixture
def notice(client, as_):
    group = client.get("/pattern/classes", headers=as_("teacher@haifa")).json()[0]
    made = client.post("/pattern/notices", headers=as_("teacher@haifa"), json={"class_id": group["id"], "text": "Bring a ruler."})
    assert made.status_code == 201, made.text
    yield made.json() | {"class_id": group["id"]}
    client.delete(f"/pattern/notices/{made.json()['id']}", headers=as_("teacher@haifa"))


def test_the_class_reads_it(client, as_, notice):
    ids = lambda who: [n["id"] for n in client.get("/pattern/notices", headers=as_(who)).json()]
    assert notice["id"] in ids("teacher@haifa") and notice["id"] in ids("student1@haifa")
    assert notice["id"] not in ids("teacher2@haifa"), "another class"
    assert notice["id"] not in ids("student12@haifa"), "a student of another class"
    assert notice["id"] not in ids("teacher@bergen"), "another school"


def test_nobody_else_writes_or_deletes(client, as_, notice):
    new = {"class_id": notice["class_id"], "text": "x"}
    assert client.post("/pattern/notices", headers=as_("student1@haifa"), json=new).status_code == 403
    assert client.post("/pattern/notices", headers=as_("teacher2@haifa"), json=new).status_code == 404
    assert client.post("/pattern/notices", headers=as_("teacher@bergen"), json=new).status_code == 404
    assert client.delete(f"/pattern/notices/{notice['id']}", headers=as_("teacher2@haifa")).status_code == 404
    empty = client.post("/pattern/notices", headers=as_("teacher@haifa"), json=new | {"text": ""})
    assert empty.status_code == 422 and empty.json()["code"] == "wrong_input"
