"""Help: a report from every role, its answer, and that UAvatar learns neither who wrote nor the name of a child."""
from __future__ import annotations

import psycopg
import pytest

from school import db
from school.people import by_email

UM = "platform@uavatar"


@pytest.fixture(autouse=True)
def nothing_left(database):
    yield
    with db.pool().connection() as c:
        c.execute("delete from um.ticket")


@pytest.fixture
def ask(client, as_):
    def go(method: str, path: str, body: object = None, caller: str = "teacher@haifa", want: int = 200):
        answer = client.request(method, path, json=body, headers=as_(caller))
        assert answer.status_code == want, f"{method} {path}: {answer.status_code} {answer.text[:300]}"
        return answer.json() if answer.content else None
    return go


def test_from_every_role_to_the_answer(ask):
    for who, role in (("student1@haifa", "student"), ("teacher@haifa", "teacher"), ("admin@haifa", "school_admin"), ("parent@haifa", "guardian")):
        made = ask("POST", "/um/help", {"kind": "broken", "page": "te.live", "words": f"The sound stops. {role}"}, caller=who, want=201)
        assert made[0]["mine"] and made[0]["role"] == role and made[0]["state"] == "open"
    assert len(ask("GET", "/um/help")) == 1 and len(ask("GET", "/um/help", caller="student2@haifa")) == 0, "everybody reads the own ones"
    assert len(ask("GET", "/um/help", caller="admin@haifa")) == 4 and ask("GET", "/um/help", caller="admin@bergen") == [], "the office reads those of its own school"
    seen = ask("GET", "/um/helps", caller=UM)
    me = by_email("teacher@haifa.example")
    assert len(seen) == 4 and me.name not in str(seen) and me.id not in str(seen) and seen[0]["school"] == "Haifa Practice School"
    one = next(t for t in seen if t["role"] == "teacher")["id"]
    assert next(s for s in ask("GET", "/home/start", caller=UM)["steps"] if s["key"] == "helps")["n"] == 4
    ask("POST", f"/um/helps/{one}/answer", {"words": "Please try again now."}, caller=UM)
    mine = ask("GET", "/um/help")[0]
    assert mine["state"] == "answered" and mine["new"] and [w["ours"] for w in mine["said"]] == [False, True]
    assert next(s for s in ask("GET", "/home/start")["steps"] if s["key"] == "help_new")["n"] == 1
    assert not ask("POST", f"/um/help/{one}/seen")[0]["new"] and not any(s["key"] == "help_new" for s in ask("GET", "/home/start")["steps"])
    assert ask("POST", f"/um/help/{one}/words", {"words": "It still stops."})[0]["state"] == "open"
    assert ask("POST", f"/um/help/{one}/close")[0]["state"] == "closed"


def test_no_student_in_it(ask):
    child = next(p for p in ask("GET", "/masters/people/students", caller="admin@haifa") if p["family_name"])
    name = f"{child['given_name']} {child['family_name']}"
    for words in (f"The page of {name} is empty", f"the page of {name.upper()} is empty", f"{child['family_name']}  {child['given_name']}", f"Look at {child['uid']}"):
        assert ask("POST", "/um/help", {"kind": "broken", "words": words}, want=422)["code"] == "name_in_it"
    assert ask("GET", "/um/help") == []


def test_nobody_else(ask):
    made = ask("POST", "/um/help", {"kind": "question", "words": "How?"}, want=201)[0]["id"]
    for who in ("teacher2@haifa", "admin@haifa", "teacher@bergen", "student1@haifa"):
        ask("POST", f"/um/help/{made}/words", {"words": "x"}, caller=who, want=404)
        ask("POST", f"/um/help/{made}/close", caller=who, want=404)
        ask("GET", "/um/helps", caller=who, want=403)
        ask("POST", f"/um/helps/{made}/answer", {"words": "x"}, caller=who, want=403)
    ask("GET", "/um/help", caller=UM, want=403)
    for body in ({"kind": "other", "words": "x"}, {"kind": "broken", "words": " "}, {"kind": "broken", "words": "x", "page": "<b>"}):
        ask("POST", "/um/help", body, want=422)


def test_the_walls_of_the_database(ask):
    made = ask("POST", "/um/help", {"kind": "question", "words": "How?"}, want=201)[0]["id"]
    with db.school(by_email("teacher2@haifa.example")) as c:
        assert not c.execute("select 1 from um.ticket").fetchone() and not c.execute("select 1 from um.ticket_word").fetchone()
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("insert into um.ticket_word (school_id, ticket_id, ours, words) values (core.this_school(), %s, false, 'x')", (made,))
    with db.school(by_email("teacher@haifa.example")) as c, pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
        c.execute("insert into um.ticket_word (school_id, ticket_id, ours, words) values (core.this_school(), %s, true, 'as if UAvatar said it')", (made,))
    with db.platform() as c, pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
        c.execute("select person_id from um.ticket")
