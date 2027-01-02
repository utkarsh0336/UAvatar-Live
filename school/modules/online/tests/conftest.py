from __future__ import annotations

import pytest

from school import db
from school.modules.online import calm, door, line, livekit

from .server import StandIn

SECRET = " ".join(["only for the tests", "of this folder"]) * 2  # made up, and written so that the search for keys does not take it for one


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    """No line is set, nobody has asked anything, and never the real avatars of this PC."""
    for k in ("SCHOOL_LINE", "LIVEKIT_URL", "LIVEKIT_OUTSIDE", "LIVEKIT_KEY", "LIVEKIT_SECRET", "TRAINER_FACE", "CLASSROOM_FACE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLASSROOM_TEACHER", "practice")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path))
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    calm.forget(), door.forget()
    monkeypatch.setattr(line, "_made", None)
    monkeypatch.setattr(line, "_said", False)
    yield
    calm.forget(), door.forget()


@pytest.fixture
def kit(monkeypatch):
    """A LiveKit that is only rules (server.py), and the service set to it."""
    server = StandIn(livekit.Keys("", "", "schoolkey", SECRET))
    for k, v in (("SCHOOL_LINE", "livekit"), ("LIVEKIT_URL", server.address), ("LIVEKIT_OUTSIDE", "wss://school.example.com/school-line"), ("LIVEKIT_KEY", "schoolkey"), ("LIVEKIT_SECRET", SECRET)):
        monkeypatch.setenv(k, v)
    yield server
    server.close()


def plan(client, as_, who: str = "teacher@haifa", group: str = "8A") -> dict:
    data = client.get("/classroom/today", headers=as_(who)).json()
    k = next((k for k in data["classes"] if k["name"] == group), data["classes"][0])
    made = client.post("/classroom/sessions", headers=as_(who), json={"class_id": k["id"], "lesson_id": data["lessons"][0]["id"]})
    assert made.status_code == 201, made.text
    return made.json()


def away(*ids: str) -> None:
    with db.pool().connection() as c:
        c.execute("delete from core.session where id = any(%s)", (list(ids),))


@pytest.fixture
def lesson(client, as_):
    made = plan(client, as_)
    yield made
    away(made["id"])


@pytest.fixture
def runs(client, as_, lesson):
    do(client, as_, lesson, "start")
    return lesson


def do(client, as_, lesson, what: str, who: str = "teacher@haifa"):
    said = client.post(f"/classroom/sessions/{lesson['id']}/do", headers=as_(who), json={"what": what})
    assert said.status_code == 200, said.text
    return said.json()
