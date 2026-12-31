"""Which school asked for which link; and a student whose parents have not said yes is not in what another program reads."""
from __future__ import annotations

import pytest

from school import db
from school.people import by_email

from .test_keys import bearer, key  # noqa: F401 - a fixture


@pytest.fixture(autouse=True)
def clean(haifa):
    yield
    with db.school(haifa) as c:
        c.execute("delete from links.wish")
        c.execute("delete from people.agreed")


def test_on_the_list_and_off_again(client, as_, haifa):
    where = f"/links/wishes/moodle?school={haifa.school_id}"
    assert client.put(where, headers=as_("platform@uavatar")).status_code == 200
    rows = client.put(where, headers=as_("platform@uavatar")).json()
    assert [(r["kind"], r["school"]) for r in rows if r["school_id"] == haifa.school_id] == [("moodle", "Haifa Practice School")], "twice is once"
    assert client.get("/links/wishes", headers=as_("admin@bergen")).json() == [], "a school sees only its own"
    assert client.delete("/links/wishes/moodle", headers=as_("admin@haifa")).json() == []
    assert client.put("/links/wishes/moodle", headers=as_("teacher@haifa")).status_code == 403
    assert client.put("/links/wishes/moodle", headers=as_("platform@uavatar")).json()["code"] == "no_school"


def test_another_program_gets_only_who_said_yes(client, as_, key):  # noqa: F811
    classes = client.get("/links/v1/classes", headers=bearer(key["key"])).json()
    group = next(k["id"] for k in classes if k["name"] == "8A")
    read = lambda: {s["id"] for s in client.get(f"/links/v1/classes/{group}/students", headers=bearer(key["key"])).json()}
    who = by_email("student1@haifa.example")
    assert who.uid in read()
    client.put(f"/people/agreed/{who.id}", headers=as_("admin@haifa"), json={"yes": ["voice", "camera", "history", "photo"]})
    assert who.uid not in read()
