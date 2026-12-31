"""How the AI teacher teaches: chosen by the office for all grades or for one, and it counts at the next lesson and the next question."""
from __future__ import annotations

import pytest

from school import db
from school.modules.classroom import manner
from school.people import by_email

from .test_classroom import choices, joined, lesson, practice, running  # noqa: F401 - fixtures

OFFICE = "admin@haifa"


@pytest.fixture(autouse=True)
def clean(haifa):
    yield
    with db.school(haifa) as c:
        for t in ("classroom.manner", "safety.may", "people.agreed"):
            c.execute(f"delete from {t}")
        c.execute("delete from core.avatar where name = 'Another one'")


def test_one_grade_or_all(client, as_, haifa):
    with db.school(haifa) as c:
        other = str(c.execute("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Another one', 'nobody') returning id", (haifa.school_id,)).fetchone()["id"])
        first = str(c.execute("select id from core.avatar where active and name <> 'Another one' order by name").fetchone()["id"])
    now = client.get("/classroom/manner", headers=as_(OFFICE)).json()
    assert 8 in now["grades"] and now["chosen"] == [] and {other, first} <= {a["id"] for a in now["avatars"]}
    client.put("/classroom/manner", headers=as_(OFFICE), json={"grade": 8, "avatar_id": first, "explains": "short"})
    data, group = choices(client, as_)
    new = {"class_id": group["id"], "lesson_id": data["lessons"][0]["id"]}
    planned = lambda: _avatar(client.post("/classroom/sessions", headers=as_("teacher@haifa"), json=new).json())
    assert planned() == first, "8A is grade 8: its own choice counts, not the order of the names"
    with db.school(haifa) as c:
        assert manner.of(c, group["id"])["explains"] == "short"
    now = client.put("/classroom/manner", headers=as_(OFFICE), json={"avatar_id": other, "explains": "depth"}).json()
    assert now["chosen"] == [{"grade": None, "avatar_id": other, "explains": "depth"}], "for all: the choice of a single grade goes"
    assert planned() == other


def _avatar(session: dict) -> str:
    with db.pool().connection() as c:
        return str(c.execute("delete from core.session where id = %s returning avatar_id", (session["id"],)).fetchone()["avatar_id"])


def test_who_may_choose(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "platform@uavatar"):
        assert client.put("/classroom/manner", headers=as_(who), json={"explains": "short"}).status_code == 403
    theirs = client.get("/classroom/manner", headers=as_("admin@bergen")).json()["avatars"][0]["id"]
    assert client.put("/classroom/manner", headers=as_(OFFICE), json={"avatar_id": theirs}).status_code == 404


def test_how_much_he_explains_reaches_the_books(client, as_, lesson, monkeypatch):  # noqa: F811
    from school.modules.classroom import teacher
    seen = []
    asks = teacher.ask
    monkeypatch.setattr(teacher, "ask", lambda what, *a, **k: seen.append(k["level"]) or asks(what, *a, **k) if what == "knowledge.answer" else asks(what, *a, **k))
    running(client, as_, lesson)
    ask = lambda text: client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("teacher@haifa"), json={"way": "text", "text": text}).json()
    ask("What is a coefficient of a polynomial?")
    client.put("/classroom/manner", headers=as_(OFFICE), json={"explains": "depth"})
    ask("What is a denominator of a fraction?")
    assert seen == [manner.LEVEL["steps"], manner.LEVEL["depth"]]


def test_a_school_or_a_parent_that_wants_no_answers_of_the_ai(client, as_, lesson):  # noqa: F811
    running(client, as_, lesson)
    joined(client, as_, lesson)
    ask = lambda: client.post(f"/classroom/sessions/{lesson['id']}/ask", headers=as_("student1@haifa"), json={"way": "text", "text": "What is x?"}).json()
    client.put("/safety/may/listen", headers=as_(OFFICE), json={"on": False})
    assert ask()["state"] == "waiting", "the question goes to the teacher"
    client.put("/safety/may/listen", headers=as_(OFFICE), json={"on": True})
    client.put(f"/people/agreed/{by_email('student1@haifa.example').id}", headers=as_(OFFICE), json={"yes": ["camera"]})
    assert ask()["state"] == "waiting"
    voice = client.post(f"/classroom/sessions/{lesson['id']}/ask-voice", headers=as_("student1@haifa") | {"Content-Type": "application/octet-stream"}, content=b"\x00\x01" * 16000)
    assert voice.json()["code"] == "no_voice_yes"
