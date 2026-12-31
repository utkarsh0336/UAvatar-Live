"""The yes of the parents (3.5): written down by the office, read at each use, and what is taken back stops at once."""
from __future__ import annotations

import pytest

from school import db
from school.modules.people import agreed, practice
from school.offers import ask, there
from school.people import by_email


@pytest.fixture
def clean(haifa):
    yield
    with db.school(haifa) as c:
        c.execute("delete from people.agreed")


def says(haifa, student: str, function: str) -> bool:
    with db.school(haifa) as c:
        return ask("people.agreed", c, student, function, stand_in=None)


def test_the_office_writes_it_down_and_it_counts_at_once(client, as_, haifa, clean):
    who, other = by_email("student1@haifa.example").id, by_email("student2@haifa.example").id
    assert there("people.agreed") and says(haifa, who, "camera"), "a practice school that has not begun with this: everybody counts as a yes"
    assert client.put(f"/people/agreed/{who}", headers=as_("admin@haifa"), json={"yes": list(agreed.ALL)}).status_code == 204
    assert says(haifa, who, "camera") and not says(haifa, other, "camera"), "from the first answer on, no answer is no yes"
    assert client.put(f"/people/agreed/{who}", headers=as_("admin@haifa"), json={"yes": ["voice", "history", "photo", "outside"]}).status_code == 204
    assert says(haifa, who, "voice") and not says(haifa, who, "camera")
    now = client.get("/people/agreed", headers=as_("admin@haifa")).json()
    assert now["yes"] == 0 and [(b["id"], b["stopped"]) for b in now["back"]] == [(who, ["camera"])] and other in [o["id"] for o in now["open"]]
    with db.school(haifa) as c:
        kinds = [r["what"] for r in c.execute("select what from core.audit where what like 'people.agreed%' order by n desc limit 2").fetchall()]
    assert kinds == ["people.agreed_back", "people.agreed"]


def test_on_a_server_nobody_is_assumed(haifa, monkeypatch):
    monkeypatch.setattr(agreed, "practice", lambda: False)
    assert not says(haifa, by_email("student1@haifa.example").id, "voice")


def test_only_the_office_and_only_its_own_school(client, as_, clean):
    there_ = by_email("student1@bergen.example").id
    for who in ("teacher@haifa", "parent@haifa", "student1@haifa", "platform@uavatar"):
        assert client.get("/people/agreed", headers=as_(who)).status_code == 403
        assert client.put(f"/people/agreed/{there_}", headers=as_(who), json={"yes": []}).status_code == 403
    assert client.put(f"/people/agreed/{there_}", headers=as_("admin@haifa"), json={"yes": []}).status_code == 404
    assert client.put(f"/people/agreed/{by_email('teacher@haifa.example').id}", headers=as_("admin@haifa"), json={"yes": []}).status_code == 404, "only a student"
    assert client.put(f"/people/agreed/{by_email('student1@haifa.example').id}", headers=as_("admin@haifa"), json={"yes": ["everything"]}).status_code == 422


def test_practice_data_once_and_never_on_a_server(monkeypatch, haifa, bergen, clean):
    monkeypatch.setattr(practice, "practice", lambda: False)
    assert practice.build() == []
    monkeypatch.setattr(practice, "practice", lambda: True)
    assert {"haifa", "bergen"} <= set(practice.build()) and practice.build() == []
    with db.school(bergen) as c:
        c.execute("delete from people.agreed")
