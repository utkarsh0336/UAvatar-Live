"""The yes of the parents (3.5): written down by the office, read at each use, and what is taken back stops at once."""
from __future__ import annotations

import re

import psycopg
import pytest

from school import db
from school.modules.people import agreed, practice
from school.offers import ask, there
from school.people import by_email
from school.settings import MODULES


@pytest.fixture
def clean(haifa, bergen):
    yield
    for school in (haifa, bergen):
        with db.school(school) as c:
            c.execute("delete from people.agreed")


def says(haifa, student: str, function: str) -> bool:
    with db.school(haifa) as c:
        return ask("people.agreed", c, student, function, stand_in=None)


def test_the_office_writes_it_down_and_it_counts_at_once(client, as_, haifa, clean):
    who, other = by_email("student1@haifa.example").id, by_email("student2@haifa.example").id
    assert there("people.agreed") and says(haifa, who, "camera"), "a practice school that has not begun with this: everybody counts as a yes"
    assert client.put(f"/people/agreed/{who}", headers=as_("admin@haifa"), json={"yes": list(agreed.ALL)}).status_code == 204
    assert says(haifa, who, "camera") and not says(haifa, other, "camera"), "from the first answer on, no answer is no yes"
    assert client.put(f"/people/agreed/{who}", headers=as_("admin@haifa"), json={"yes": ["voice", "history", "outside"]}).status_code == 204
    assert says(haifa, who, "voice") and not says(haifa, who, "camera")
    now = client.get("/people/agreed", headers=as_("admin@haifa")).json()
    assert now["yes"] == 0 and [(b["id"], b["stopped"]) for b in now["back"]] == [(who, ["camera"])] and other in [o["id"] for o in now["open"]]
    with db.school(haifa) as c:
        kinds = [r["what"] for r in c.execute("select what from core.audit where what like 'people.agreed%' order by n desc limit 2").fetchall()]
    assert kinds == ["people.agreed_back", "people.agreed"]


def test_every_yes_is_read_where_the_thing_is_done():
    """Nobody is asked for a yes to something that does not exist, and nothing that is on the form runs without looking."""
    code = "\n".join(f.read_text("utf-8") for f in MODULES.glob("*/*.py") if f.parent.name != "people")
    asked = set(re.findall(r'ask\("people\.agreed", .*?"(\w+)", stand_in', code))
    assert asked == set(agreed.ALL + agreed.APART)


def test_whether_a_student_looks_at_the_lesson_is_a_yes_of_its_own(client, as_, haifa, clean):
    """Nobody gives it by the way: not with "yes to all", and not when something else is taken back. Who does not give it has refused nothing."""
    who, office = by_email("student1@haifa.example").id, as_("admin@haifa")
    change = lambda **what: client.patch(f"/people/agreed/{who}", headers=office, json=what)
    assert change(add=["attention"]).json()["code"] == "no_letter", "first the letter of the school"
    assert client.put(f"/people/agreed/{who}", headers=office, json={"yes": list(agreed.ALL)}).status_code == 204
    now = client.get("/people/agreed", headers=office).json()
    assert now["yes"] == 1 and not now["back"] and now["attention"] == [] and not says(haifa, who, "attention"), "yes to all four, and that is all"
    assert change(stop=["voice"]).status_code == 204 and not says(haifa, who, "attention") and not says(haifa, who, "voice") and says(haifa, who, "camera")
    assert change(add=["voice"]).status_code == 422, "the others stand on the first letter"
    client.put(f"/people/agreed/{who}", headers=office, json={"yes": list(agreed.ALL)})
    assert change(add=["attention"]).status_code == 204 and says(haifa, who, "attention") and client.get("/people/agreed", headers=office).json()["attention"] == [who]
    assert change(stop=["attention"]).status_code == 204 and not says(haifa, who, "attention") and says(haifa, who, "camera")
    now = client.get("/people/agreed", headers=office).json()
    assert now["yes"] == 1 and not now["back"] and now["attention"] == []
    assert change(add=["attention"]).status_code == 204 and change(stop=list(agreed.ALL + agreed.APART)).status_code == 204 and not any(says(haifa, who, f) for f in agreed.ALL + agreed.APART)
    with db.school(haifa) as c:
        last = [(r["what"], r["detail"]["kind"]) for r in c.execute("select what, detail from core.audit where what like 'people.agreed%' order by n desc limit 4").fetchall()]
    assert last == [("people.agreed_back", list(agreed.ALL + agreed.APART)), ("people.agreed", ["attention"]), ("people.agreed_back", ["attention"]), ("people.agreed", ["attention"])]


def test_in_the_eu_and_the_eea_nobody_is_asked_for_it(client, as_, bergen, clean):
    who, office = by_email("student1@bergen.example").id, as_("admin@bergen")
    assert not says(bergen, who, "attention") and says(bergen, who, "camera"), "not even in practice"
    for yes in (["attention"], [*agreed.ALL, "attention"]):
        said = client.put(f"/people/agreed/{who}", headers=office, json={"yes": yes})
        assert (said.status_code, said.json()["code"]) == (409, "attention_not_here")
    assert client.put(f"/people/agreed/{who}", headers=office, json={"yes": list(agreed.ALL)}).status_code == 204
    assert client.patch(f"/people/agreed/{who}", headers=office, json={"add": ["attention"]}).json()["code"] == "attention_not_here"
    assert client.get("/people/agreed", headers=office).json()["attention"] is None
    with pytest.raises(psycopg.errors.CheckViolation), db.school(bergen) as c:  # and past the service neither
        c.execute("update people.agreed set yes = yes || '{attention}'")
    with db.pool().connection() as c, c.transaction(force_rollback=True):  # a school that moves there has no such yes any more, whatever stands in the row
        c.execute("update core.school set country = 'IL' where id = %s", (bergen.school_id,))
        c.execute("update people.agreed set yes = yes || '{attention}' where person_id = %s", (who,))
        c.execute("update core.school set country = 'NO' where id = %s", (bergen.school_id,))
        c.execute("select set_config('app.school', %s, true)", (str(bergen.school_id),))
        assert not agreed.agreed(c, who, "attention")


def test_the_countries_are_those_of_the_camera(database):
    attention = pytest.importorskip("school.modules.camera.attention", reason="the camera of module 10 does not look for it yet")
    with db.pool().connection() as c:
        codes = [a + b for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
        refused = {r["code"] for r in c.execute("select code from unnest(%s::text[]) as code where not people.attention_possible(code)", (codes,)).fetchall()}
    assert refused == attention.NOT_IN


def test_on_a_server_nobody_is_assumed(haifa, monkeypatch):
    monkeypatch.setattr(agreed, "practice", lambda: False)
    assert not says(haifa, by_email("student1@haifa.example").id, "voice")


def test_only_the_office_and_only_its_own_school(client, as_, clean):
    there_ = by_email("student1@bergen.example").id
    for who in ("teacher@haifa", "parent@haifa", "student1@haifa", "platform@uavatar"):
        for student in (there_, by_email("student1@haifa.example").id):
            assert client.patch(f"/people/agreed/{student}", headers=as_(who), json={"add": ["attention"]}).status_code == 403
        assert client.get("/people/agreed", headers=as_(who)).status_code == 403
        assert client.put(f"/people/agreed/{there_}", headers=as_(who), json={"yes": []}).status_code == 403
    assert client.put(f"/people/agreed/{there_}", headers=as_("admin@haifa"), json={"yes": []}).status_code == 404
    assert client.patch(f"/people/agreed/{there_}", headers=as_("admin@haifa"), json={"add": ["attention"]}).status_code == 404
    assert client.put(f"/people/agreed/{by_email('teacher@haifa.example').id}", headers=as_("admin@haifa"), json={"yes": []}).status_code == 404, "only a student"
    assert client.put(f"/people/agreed/{by_email('student1@haifa.example').id}", headers=as_("admin@haifa"), json={"yes": ["everything"]}).status_code == 422


def test_practice_data_once_and_never_on_a_server(monkeypatch, haifa, bergen, clean):
    monkeypatch.setattr(practice, "practice", lambda: False)
    assert practice.build() == []
    monkeypatch.setattr(practice, "practice", lambda: True)
    assert {"haifa", "bergen"} <= set(practice.build()) and practice.build() == []
    assert says(haifa, by_email("student1@haifa.example").id, "attention") and not says(bergen, by_email("student1@bergen.example").id, "attention")
