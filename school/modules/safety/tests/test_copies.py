"""UMaster's page "Health": what really lies in the second place, and the wish for a copy (task 14.2)."""
from __future__ import annotations

import pytest

from school import db, keeper

P = "platform@uavatar"


@pytest.fixture
def second(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
    monkeypatch.delenv("SCHOOL_NIGHT", raising=False)
    empty = lambda c: c.execute("delete from core.keeper") and c.execute("delete from core.task")
    with db.pool().connection() as c:
        empty(c)
    yield tmp_path / "second"
    with db.pool().connection() as c:
        empty(c)


def test_only_uavatar_sees_it(client, as_, second):
    for who in ("admin@haifa", "teacher@haifa", "student1@haifa", "parent@haifa"):
        assert client.get("/safety/copies", headers=as_(who)).status_code == 403
        assert client.post("/safety/copies", headers=as_(who), json={"what": "copy"}).status_code == 403
    assert client.get("/safety/copies").status_code == 401
    assert client.post("/safety/copies", headers=as_(P), json={"what": "delete"}).status_code == 422


def test_from_no_keeper_to_a_copy_that_came_back(client, as_, second, monkeypatch):
    look = lambda: client.get("/safety/copies", headers=as_(P)).json()
    first = look()
    assert not first["keeper"] and first["last"] is None and first["state"] == "look"
    no = client.post("/safety/copies", headers=as_(P), json={"what": "copy"})
    assert no.status_code == 409 and no.json()["code"] == "no_keeper", "a wish that nobody hears is not taken"
    k = keeper.Keeper()
    k.once()
    assert look()["keeper"] and look()["place"] == "same_disk"
    assert client.post("/safety/copies", headers=as_(P), json={"what": "proof"}).json()["code"] == "no_copy"
    asked = client.post("/safety/copies", headers=as_(P), json={"what": "copy"})
    assert asked.status_code == 202 and asked.json()["running"]["what"] == "copy" and asked.json()["running"]["waits"]
    assert client.post("/safety/copies", headers=as_(P), json={"what": "copy"}).status_code == 202  # a second click
    assert k.once() == 1, "two clicks are one copy"
    after = look()
    assert after["last"]["rows"] > 200 and after["count"] == 1 and after["running"] is None and after["proof"] is None and after["state"] == "look"
    client.post("/safety/copies", headers=as_(P), json={"what": "proof"})
    k.once()
    proven = look()
    assert proven["proof"]["of"] == proven["last"]["at"] and proven["proof"]["until_back"] > 0
    assert str(second) not in str(proven), "no name of a folder"
    monkeypatch.setitem(keeper.WORK, "copy", lambda _: 1 / 0)
    client.post("/safety/copies", headers=as_(P), json={"what": "copy"})
    k.once()
    broken = look()
    assert broken["failed"] == "ZeroDivisionError" and broken["state"] == "bad" and broken["last"], "the good one is still named"
    log = client.get("/safety/log", headers=as_(P)).json()["lines"]
    assert [x["what"] for x in log if x["what"].startswith("safety.backup")][:3] == ["safety.backup_asked", "safety.backup_tried", "safety.backup_asked"]


def test_a_disk_that_is_away_is_told(client, as_, second, monkeypatch):
    monkeypatch.setenv("SCHOOL_BACKUP", str(second / "not" / "there"))
    keeper.Keeper().once()
    said = client.get("/safety/copies", headers=as_(P)).json()
    assert said["place"] == "away" and said["state"] == "bad" and said["last"] is None
