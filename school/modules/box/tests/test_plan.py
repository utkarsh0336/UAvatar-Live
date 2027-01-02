"""A school without "offline" gets no new packages for its boxes. What a box still holds of its classes always comes up, and a stolen box can always be blocked."""
from __future__ import annotations

from datetime import timedelta

import pytest

from school import db
from school.modules.licences.tests.test_licences import clean, day, licence, plan, school_id
from school.modules.um import gate

from .test_boxes import ADMIN, act, begin, box, compare, one  # noqa: F401 - the box of this room
from .test_package import his_folder  # noqa: F401

PLATFORM = {"X-Stand-In": "platform@uavatar"}


@pytest.fixture(autouse=True)
def nothing_left():
    clean()
    gate._kept.clear()
    yield
    clean()
    gate._kept.clear()


@pytest.fixture
def without(request, client, as_):
    """The three ways in which a school has no classes without internet: not in its plan, switched off, and the licence over."""
    def begin_(how: str) -> None:
        today = day("haifa")
        ends = today - timedelta(days=1) if how == "over" else today + timedelta(days=100)
        licence(client, as_, "haifa", plan(client, as_, functions=("quizzes", "assistant") if how == "plan" else ("quizzes", "offline", "assistant"))["id"], today - timedelta(days=30), ends)
        with db.pool().connection() as c:
            c.execute("insert into licences.switch (school_id, key, is_on) values (%s, 'offline', %s) on conflict (school_id, key) do update set is_on = excluded.is_on", (school_id("haifa"), how != "off"))
        gate._kept.clear()
    return begin_


@pytest.mark.parametrize(("how", "code"), [("plan", "not_in_plan"), ("off", "not_in_plan"), ("over", "licence_over")])
def test_no_new_packages_but_what_happened_comes_up(client, box, his_folder, without, how, code):  # noqa: F811
    assert box.round(lessons=True)
    held = box.rows("select avatar, path from boxed.file where here order by 1, 2")
    assert held
    sid = begin(box)  # a class that runs on the box while UAvatar takes it away
    without(how)
    for path in ("/box/centre/lessons", "/box/centre/file?avatar=eitan&path=avatar.json"):
        no = client.get(path, headers=box.line.head)
        assert no.status_code == 403 and no.json()["code"] == code, (path, no.text)
    (his_folder / "poses/ready/try-01/pose.png").write_bytes(b"\x89PNG a new picture of him")
    act(box, sid, "end")
    assert box.round(lessons=True), "no package is no broken line: the next rounds come as often as before"
    assert compare(box, sid)["core.session"] == 1, "what happened in the class is in the centre"
    state = box.rows("select line, waiting, lessons from boxed.state")[0]
    assert state["line"] and state["waiting"] == 0 and state["lessons"] >= 1
    assert box.rows("select avatar, path from boxed.file where here order by 1, 2") == held, "what lies there stays, and nothing new came"
    assert [x["wrong"] for x in box.rows("select wrong from boxed.round where way = 'lessons' order by id desc limit 1")] == [code], "the log of the box says why"
    told = box.rows("select count(*) as n from boxed.round where wrong = %s", code)[0]["n"]
    assert box.round(lessons=True) and box.rows("select count(*) as n from boxed.round where wrong = %s", code)[0]["n"] == told, "once, not with every round"


def test_the_answer_for_one_call_never_stands_for_another(client, box, without):  # noqa: F811
    """The door keeps its answers for five seconds: a call of the box that is open and one that is closed come right after each other."""
    without("plan")
    down = {"now": "2027-01-02T10:00:00+00:00", "waiting": 0, "refused": 0, "disk": "unknown", "version": "", "have": {}}
    for _ in range(2):
        assert client.get("/box/centre/lessons", headers=box.line.head).status_code == 403
        said = client.post("/box/centre/down", headers=box.line.head, json=down)
        assert said.status_code in (200, 422) and "not_in_plan" not in said.text, said.text
        assert client.get("/box/boxes", headers=ADMIN).status_code == 200


def test_a_stolen_box_can_be_blocked_whatever_the_plan_says(client, box, without):  # noqa: F811
    without("plan")
    assert client.post("/box/boxes", headers=ADMIN, json={"name": "one more", "class_ids": [one(client, box)["classes"][0]["id"]]}).json()["code"] == "not_in_plan"
    assert client.post(f"/box/boxes/{box.id}/code", headers=ADMIN).json()["code"] == "not_in_plan", "and one answer does not stand for the other"
    blocked = client.post(f"/box/boxes/{box.id}/block", headers=ADMIN)
    assert blocked.status_code == 200 and blocked.json()["state"] == "blocked", blocked.text
