"""Who decides what an avatar knows: only UAvatar's own admin. Tried with every role of the practice schools, through a call and without one."""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from school import rights
from school.people import Person, by_email
from school.problems import Refused

EVERYBODY = ["admin@haifa", "principal@haifa", "trustee@haifa", "teacher@haifa", "teacher2@haifa", "parent@haifa", "student1@haifa", "admin@bergen", "teacher@bergen"]


@pytest.fixture(scope="module")
def door(database):
    app = FastAPI()
    app.add_exception_handler(Refused, lambda _, e: JSONResponse(e.problem.model_dump(), status_code=e.status))

    @app.post("/try")
    def try_it(me: Person = rights.knowledge_admin()):
        return {"who": me.uid}

    return TestClient(app)


def test_only_the_platform_admin_gets_through_the_door(door):
    assert door.post("/try", headers={"X-Stand-In": "platform@uavatar"}).status_code == 200
    for who in EVERYBODY:
        said = door.post("/try", headers={"X-Stand-In": who})
        assert said.status_code == 403 and said.json()["code"] == "no_right", who
    assert door.post("/try").status_code == 401


def test_every_role_without_a_call(database):
    assert rights.may_manage_knowledge(by_email("platform@uavatar.example"))
    for who in EVERYBODY:
        me = by_email(f"{who}.example")
        assert me and not rights.may_manage_knowledge(me), who
        assert not rights.may_manage_knowledge(me, me.school_id), who


def test_on_a_server_the_admin_needs_a_second_factor(database, monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    admin = by_email("platform@uavatar.example")
    assert not rights.may_manage_knowledge(admin)
    assert rights.may_manage_knowledge(Person(admin.id, admin.uid, admin.name, admin.roles, factors=2))


def test_the_one_switch_gives_the_office_its_own_school_only(database, monkeypatch):
    monkeypatch.setattr(rights, "KNOWLEDGE_BY_SCHOOL_OFFICE", True)
    office, principal, teacher = (by_email(f"{who}@haifa.example") for who in ("admin", "principal", "teacher"))
    bergen = by_email("admin@bergen.example")
    assert rights.may_manage_knowledge(office) and rights.may_manage_knowledge(office, office.school_id)
    assert not rights.may_manage_knowledge(office, bergen.school_id)
    assert not rights.may_manage_knowledge(principal) and not rights.may_manage_knowledge(teacher)


def test_only_uavatar_and_teachers_make_avatars(database):
    """The owner's decision of 31 December 2026: not the school's office, not a parent, and never a student."""
    for who in ("platform@uavatar", "teacher@haifa", "teacher@bergen"):
        assert rights.may_make_avatar(by_email(f"{who}.example")), who
    for who in ("admin@haifa", "principal@haifa", "trustee@haifa", "parent@haifa", "student1@haifa"):
        assert not rights.may_make_avatar(by_email(f"{who}.example")), who
