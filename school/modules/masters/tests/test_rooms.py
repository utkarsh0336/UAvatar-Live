"""The classrooms: the office adds one, types nothing twice, and the computer of the room says that it is on, without anybody signing in there."""
from __future__ import annotations

import pytest

from school import db

OFFICE = "admin@haifa"


@pytest.fixture
def ask(client, as_):
    def call(method: str, path: str, who: str = OFFICE, **body):
        return client.request(method, f"/masters{path}", headers=as_(who) if who else {}, **({"json": body} if body else {}))

    return call


def room(ask, id: str) -> dict:
    return next(r for r in ask("GET", "/rooms").json() if r["id"] == id)


def test_a_new_classroom_and_the_code_of_its_computer(ask, undo):
    klass = ask("GET", "/classes").json()[0]
    made = ask("POST", "/rooms", name="Room 77", class_id=klass["id"], seats=20, things=["board", "mic"])
    assert made.status_code == 201, made.text
    id, code = made.json()["id"], made.json()["code"]
    new = room(ask, id)
    assert (new["name"], new["class_name"], new["seats"], new["things"], new["on"], new["waiting"]) == ("Room 77", klass["name"], 20, ["board", "mic"], False, True)
    assert ask("POST", "/rooms", name="room 77").json()["code"] == "twice"
    assert ask("POST", "/rooms/join", "", code="AAAA-AAAA").status_code == 404
    here = ask("POST", "/rooms/join", "", code=code.lower().replace("-", " "))
    assert here.status_code == 200 and (here.json()["room"], here.json()["school"]) == ("Room 77", "Haifa Practice School")
    assert ask("POST", "/rooms/join", "", code=code).status_code == 404, "a code works once"
    assert room(ask, id)["on"] and not room(ask, id)["waiting"]
    sign = here.json()["sign"]
    with db.pool().connection() as c:
        c.execute("update core.device set last_seen = now() - interval '3 days' where id = %s", (id,))
        kept = c.execute("select code_hash, sign_hash from masters.room where device_id = %s", (id,)).fetchone()
        assert kept["code_hash"] is None and sign not in kept["sign_hash"], "only a hash is kept"
        assert c.execute("select key_hash from core.device where id = %s", (id,)).fetchone()["key_hash"] is None, "the key of a room opens no knowledge"
    assert not room(ask, id)["on"]
    again = ask("POST", "/rooms/here", "", sign=sign)
    assert again.status_code == 200 and again.json() == {"room": "Room 77", "school": "Haifa Practice School", "sign": ""} and room(ask, id)["on"]
    assert ask("POST", f"/rooms/{id}/code").status_code == 200
    assert ask("POST", "/rooms/here", "", sign=sign).status_code == 404, "a new code: the old computer is no longer known"


def test_an_old_code_and_a_blocked_room_say_nothing(ask, undo):
    made = ask("POST", "/rooms", name="Room 78").json()
    with db.pool().connection() as c:
        c.execute("update masters.room set code_until = now() - interval '1 minute' where device_id = %s", (made["id"],))
    assert ask("POST", "/rooms/join", "", code=made["code"]).json()["code"] == "wrong_room_code"
    sign = ask("POST", "/rooms/join", "", code=ask("POST", f"/rooms/{made['id']}/code").json()["code"]).json()["sign"]
    assert ask("PATCH", f"/devices/{made['id']}", name="Room 78", kind="classroom", blocked=True).status_code == 200
    assert ask("POST", "/rooms/here", "", sign=sign).status_code == 404


def test_a_room_of_the_lists_keeps_its_class_when_it_gets_a_code(ask, undo):
    old = next(r for r in ask("GET", "/rooms").json() if r["class_id"])
    assert old["things"] is None, "nobody has said yet what stands in it"
    assert ask("POST", f"/rooms/{old['id']}/code").status_code == 200
    assert room(ask, old["id"])["class_id"] == old["class_id"]


def test_a_room_added_by_mistake_goes_and_one_with_lessons_stays(ask, undo):
    id, held = ask("POST", "/rooms", name="Room 81").json()["id"], next(r for r in ask("GET", "/rooms").json() if r["class_id"])
    assert ask("DELETE", f"/rooms/{id}", "admin@bergen").status_code == 404 and ask("DELETE", f"/rooms/{id}", "teacher@haifa").status_code == 403
    assert ask("DELETE", f"/rooms/{id}").status_code == 204 and id not in {r["id"] for r in ask("GET", "/rooms").json()}
    assert ask("DELETE", f"/rooms/{held['id']}").json()["code"] == "room_held" and room(ask, held["id"]) == held


def test_only_the_office_and_only_its_own_rooms(ask, undo):
    id = ask("POST", "/rooms", name="Room 79").json()["id"]
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        assert ask("GET", "/rooms", who).status_code == 403 == ask("POST", f"/rooms/{id}/code", who).status_code
    assert id not in {r["id"] for r in ask("GET", "/rooms", "admin@bergen").json()}
    assert ask("PATCH", f"/rooms/{id}", "admin@bergen", name="Mine").status_code == 404 == ask("POST", f"/rooms/{id}/code", "admin@bergen").status_code
    strange = ask("GET", "/classes", "admin@bergen").json()[0]["id"]
    assert ask("PATCH", f"/rooms/{id}", name="Room 79", class_id=strange).status_code == 404
    for wrong in ({"name": ""}, {"name": "Room 80", "seats": 0}, {"name": "Room 80", "things": ["gun"]}):
        assert ask("POST", "/rooms", **wrong).status_code == 422


def test_all_the_teaching_of_the_school(ask):
    rows = ask("GET", "/teaching").json()
    one = ask("GET", f"/classes/{rows[0]['class_id']}").json()["teaching"]
    assert {r["id"] for r in rows if r["class_id"] == rows[0]["class_id"]} == {r["id"] for r in one}
    assert not {r["id"] for r in rows} & {r["id"] for r in ask("GET", "/teaching", "admin@bergen").json()}
    assert ask("GET", "/teaching", "teacher@haifa").status_code == 403
