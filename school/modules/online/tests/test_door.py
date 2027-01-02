"""The time at the door: one true word, no card from a student's page, and no lesson that waits for a face."""
from __future__ import annotations

import pytest

from school import db
from school.modules.online import calm, door


@pytest.fixture
def places(monkeypatch):
    """What the machines say (module 15), and who asked."""
    from school.modules.machines import offers
    said = {"now": {"state": "none", "address": "", "wait": 0}, "asked": 0}

    def face(c, session):
        said["asked"] += 1
        return said["now"]
    monkeypatch.setattr(offers, "face", face)
    return said


def at(client, as_, lesson, who="student1@haifa"):
    return client.get(f"/online/sessions/{lesson['id']}/door", headers=as_(who))


def begins(lesson, minutes: float) -> None:
    with db.pool().connection() as c:
        c.execute("update core.session set planned_at = now() + make_interval(secs => %s) where id = %s", (minutes * 60, lesson["id"]))


@pytest.mark.parametrize("machines, face, seconds", [({"state": "ready", "address": "10.0.0.1:1"}, "ready", 0), ({"state": "starting", "wait": 90}, "starting", 90), ({"state": "waiting"}, "waiting", 0),
                                                     ({"state": "waiting", "why": "full"}, "full", 0), ({"state": "waiting", "why": "limit"}, "limit", 0), ({"state": "none", "why": "limit"}, "limit", 0),
                                                     ({"state": "none"}, "none", 0), ({"state": "unknown"}, "none", 0)])
def test_every_state_has_its_word(client, as_, runs, places, machines, face, seconds):
    places["now"] = machines
    said = at(client, as_, runs).json()
    assert (said["lesson"], said["face"], said["seconds"]) == ("running", face, seconds) and "10.0.0.1" not in str(said), "never an address"


def test_a_student_at_the_door_starts_no_card(client, as_, lesson, places):
    places["now"] = {"state": "starting", "wait": 60}
    begins(lesson, 3)
    said = at(client, as_, lesson).json()
    assert said["face"] == "soon" and 170 <= said["begins_in"] <= 180 and places["asked"] == 0
    assert at(client, as_, lesson, "teacher@haifa").json()["face"] == "starting" and places["asked"] == 1, "the teacher's page asks for it"
    assert at(client, as_, lesson).json()["face"] == "starting" and places["asked"] == 1, "and the class reads what she heard"


def test_not_an_hour_before(client, as_, lesson, places):
    begins(lesson, 60)
    assert at(client, as_, lesson, "teacher@haifa").json()["face"] == "soon"
    begins(lesson, -60)  # she forgot to start it
    assert at(client, as_, lesson, "teacher@haifa").json()["face"] == "soon" and places["asked"] == 0


def test_a_whole_class_is_one_question(client, as_, runs, places):
    for n in range(1, 7):
        assert at(client, as_, runs, f"student{n}@haifa").status_code == 200
    assert places["asked"] == 1


def test_after_the_lesson(client, as_, runs, places):
    client.post(f"/classroom/sessions/{runs['id']}/do", headers=as_("teacher@haifa"), json={"what": "end"})
    places["asked"] = 0
    door.forget()
    assert at(client, as_, runs).json()["face"] == "over" and places["asked"] == 0


@pytest.mark.parametrize("who, status", [("student12@haifa", 404), ("student1@bergen", 404), ("teacher2@haifa", 404), ("teacher@bergen", 404), ("parent@haifa", 403), ("admin@haifa", 403)])
def test_only_who_belongs_to_the_class(client, as_, runs, places, who, status):
    assert at(client, as_, runs, who).status_code == status and places["asked"] == 0


def test_guessed_codes_become_slow():
    from school.problems import Refused
    for _ in range(calm.TRIES):
        calm.code("a")
        calm.code("a", wrong=True)
    with pytest.raises(Refused) as no:
        calm.code("a")
    assert no.value.status == 429 and 0 < no.value.problem.wait <= calm.IN
    calm.code("b")
