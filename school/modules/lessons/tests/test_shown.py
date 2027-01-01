"""Pictures and drawings as a step of a lesson (point 52), and who says yes to a lesson of another subject than maths (point 317)."""
from __future__ import annotations

import json
import uuid

import pytest

from school import db
from school.modules.lessons import checks, maker, offers, shown, sources
from school.modules.lessons.sample import class8
from school.people import by_email

from .test_lessons import attached, eitan, made, no_trainer  # noqa: F401 - the fixtures

LINE = {"kind": "line", "low": -3, "high": 5, "marks": [2]}
TRIANGLE = {"kind": "triangle", "sides": [3, 4, 5], "unit": "cm"}
BARS = {"kind": "bars", "bars": [{"name": "Mon", "value": 4}, {"name": "Tue", "value": 6.5}]}
PLANE = {"kind": "plane", "points": [{"name": "A", "x": 2, "y": -3}, {"name": "", "x": 0, "y": 0}], "joined": True}


def target(d: dict) -> str:
    return json.dumps(d)


@pytest.mark.parametrize("drawing, said", [(LINE, "A number line from −3 to 5. Marked: 2."), (TRIANGLE, "A triangle with the sides 3 cm, 4 cm, 5 cm. It has a right angle."),
                                           (BARS, "A bar chart: Mon 4, Tue 6.5."), (PLANE, "A coordinate plane. A at x 2, y −3; a point at x 0, y 0. The points are joined by lines.")])
def test_a_drawing_says_what_it_shows(drawing, said):
    show = shown.read(target(drawing))
    assert shown.words(show, "en") == said == offers.shown_words(target(drawing), "en")
    assert shown.words(show, "he") != said and shown.words(show, "ar") != said
    assert shown.read(shown.kept(show)) == show


@pytest.mark.parametrize("wrong", [
    {"kind": "triangle", "sides": [1, 2, 3]}, {"kind": "triangle", "sides": [0, 2, 2]}, {"kind": "line", "low": 5, "high": 1}, {"kind": "line", "low": 0, "high": 400},
    {"kind": "line", "low": 0, "high": 5, "marks": [9]}, {"kind": "bars", "bars": [{"name": "a", "value": 1}]}, {"kind": "bars", "bars": [{"name": "a", "value": -1}, {"name": "b", "value": 1}]},
    {"kind": "plane", "points": []}, {"kind": "plane", "points": [{"x": 99, "y": 0}]}, {"kind": "picture", "id": "../x", "words": "a cat"}, {"kind": "picture", "id": str(uuid.uuid4()), "words": ""},
    {"kind": "script"}, {"kind": "line", "low": 0, "high": 5, "more": 1}, {"kind": "plane", "points": [{"x": float("nan"), "y": 0}]}])
def test_what_cannot_be_drawn_is_refused(wrong):
    with pytest.raises(ValueError):
        shown.read(target(wrong))
    assert offers.shown_words(target(wrong), "en") == ""
    with pytest.raises(ValueError):
        shown.read("not a drawing")


def with_drawings() -> tuple[dict, dict, dict]:
    """One of the ten lessons, with a drawing after its first page and a second one right behind it."""
    plan = json.loads(json.dumps(class8.plans()[0]))
    at = next(i for i, s in enumerate(plan["steps"]) if s[0] == "page") if any(s[0] == "page" for s in plan["steps"]) else len(plan["steps"]) - 1
    plan["steps"][at:at] = [["show", target(LINE), ""], ["show", target(TRIANGLE), "Look at the three sides."]]
    return plan, *maker.build(plan)


def test_it_has_a_page_of_its_own_and_passes_every_check():
    plan, body, links = with_drawings()
    steps = body["steps"]
    for i, s in enumerate(steps):
        if s["event"] == "board.show":
            assert steps[i - 1]["event"] == "board.new_page" and steps[i + 1]["event"] in ("board.new_page", "lesson.end"), i
    first = next(s for s in steps if s["event"] == "board.show")
    assert first["say"] == "Look at this number line." and first["seconds"] >= maker.SHOWN
    found = {c["name"]: c for c in checks.run(body, plan["facts"], links, seen={"Look at the three sides."})}
    assert [n for n, c in found.items() if c["ok"] is False and n != "words"] == [], found
    # and the other way round: the same plan, the same lesson
    again, _ = maker.build(maker.plan_of(body, {k: v for k, v in plan.items() if k != "steps"}, links))
    assert again["steps"] == steps


def test_nobody_writes_over_a_drawing():
    plan, body, _ = with_drawings()
    at = next(i for i, s in enumerate(body["steps"]) if s["event"] == "board.show")
    write = next(s for s in body["steps"] if s["event"] == "board.write")
    broken = body | {"steps": [*body["steps"][:at + 1], write | {"id": "s99"}, *body["steps"][at + 1:]]}
    assert "over the picture" in next(c for c in checks.run(broken) if c["name"] == "board")["say"]
    no_drawing = body | {"steps": [s | {"target": "{}"} if s["event"] == "board.show" else s for s in body["steps"]]}
    assert next(c for c in checks.run(no_drawing) if c["name"] == "board")["ok"] is False


def _with(lesson: dict, *new: dict) -> dict:
    steps = lesson["body"]["steps"]
    return {"title": lesson["title"], "steps": [*steps[:-1], *({"id": f"new{i}", "event": "board.show"} | n for i, n in enumerate(new)), steps[-1]]}


def test_a_teacher_puts_a_drawing_into_a_lesson(client, as_, made):  # noqa: F811
    lesson = client.get(f"/lessons/{made['id']}", headers=as_("teacher@haifa")).json()
    put = client.put(f"/lessons/{made['id']}", headers=as_("teacher@haifa"), json=_with(lesson, {"target": target(PLANE), "say": ""}))
    assert put.status_code == 200, put.text
    step = next(s for s in put.json()["body"]["steps"] if s["event"] == "board.show")
    assert step["say"] == "Look at this coordinate plane." and put.json()["shown"][step["id"]].startswith("A coordinate plane. A at x 2")
    board = client.get(f"/lessons/{made['id']}/board", headers=as_("teacher@haifa")).json()
    assert board["shown"][step["id"]] and any(c["step"] == step["id"] for c in board["cues"])
    bad = client.put(f"/lessons/{made['id']}", headers=as_("teacher@haifa"), json=_with(lesson, {"target": target({"kind": "triangle", "sides": [1, 1, 9]}), "say": ""}))
    assert bad.status_code == 422 and bad.json()["code"] == "wrong_lesson"
    for who in ("student1@haifa", "parent@haifa", "admin@haifa"):
        assert client.put(f"/lessons/{made['id']}", headers=as_(who), json=_with(lesson, {"target": target(LINE)})).status_code == 403, who
    assert client.put(f"/lessons/{made['id']}", headers=as_("admin@bergen"), json=_with(lesson, {"target": target(LINE)})).status_code in (403, 404)


def test_only_an_approved_picture(client, as_, made, monkeypatch):  # noqa: F811
    """A picture is one of module 4 that the avatar has in its sets; taken away there, the lesson is not approved with it."""
    id, lesson = str(uuid.uuid4()), client.get(f"/lessons/{made['id']}", headers=as_("teacher@haifa")).json()
    shelf: list[dict] = []
    monkeypatch.setattr(sources, "pictures", lambda c, avatar: shelf)
    step = {"target": target({"kind": "picture", "id": id, "words": "A green leaf with its parts"}), "say": ""}
    no = client.put(f"/lessons/{made['id']}", headers=as_("teacher@haifa"), json=_with(lesson, step))
    assert no.status_code == 409 and no.json()["code"] == "picture_gone"
    shelf.append({"id": id, "title": "Leaf", "words": "A green leaf"})
    assert client.get("/lessons/pictures", headers=as_("teacher@haifa"), params={"avatar_id": eitan()}).json() == shelf
    assert client.get("/lessons/pictures", headers=as_("student1@haifa"), params={"avatar_id": eitan()}).status_code == 403
    yes = client.put(f"/lessons/{made['id']}", headers=as_("teacher@haifa"), json=_with(lesson, step))
    assert yes.status_code == 200 and "A green leaf with its parts" in yes.json()["shown"].values(), yes.text
    assert client.post(f"/lessons/{made['id']}/review", headers=as_("teacher@haifa"), json={"verdict": "yes"}).status_code == 201
    shelf.clear()
    gone = client.post(f"/lessons/{made['id']}/approve", headers=as_("teacher@haifa"))
    assert gone.status_code == 409 and gone.json()["code"] == "picture_gone", gone.text
    shelf.append({"id": id, "title": "Leaf", "words": "A green leaf"})
    assert client.post(f"/lessons/{made['id']}/approve", headers=as_("teacher@haifa")).json()["state"] == "approved"


def test_an_approved_lesson_is_spoken_at_once(client, as_, made, monkeypatch):  # noqa: F811
    from school.modules.lessons import api
    asked = []
    monkeypatch.setattr(api, "there", lambda what: what == "classroom.speak")
    monkeypatch.setattr(api, "ask", lambda what, c, id, stand_in=None: asked.append((what, id)))
    client.post(f"/lessons/{made['id']}/review", headers=as_("teacher@haifa"), json={"verdict": "yes"})
    ok = client.post(f"/lessons/{made['id']}/approve", headers=as_("teacher@haifa"))
    assert ok.status_code == 200 and asked == [("classroom.speak", made["id"])], ok.text


def test_the_teacher_of_the_subject_says_yes(client, as_, made):  # noqa: F811
    """A lesson of science is read by who teaches science: teaching maths is not enough, and the other way round."""
    me = by_email("teacher@haifa.example")
    with db.school_by_id(me.school_id) as c:
        subject = c.execute("insert into core.subject (school_id, code, name) values (%s, 'science-of-the-test', 'Science of the test') returning id", (me.school_id,)).fetchone()["id"]
        before = c.execute("select subject_id from core.lesson where id = %s", (made["id"],)).fetchone()["subject_id"]
        c.execute("update core.lesson set subject_id = %s where id = %s", (subject, made["id"]))
    try:
        no = client.post(f"/lessons/{made['id']}/review", headers=as_("teacher@haifa"), json={"verdict": "yes"})
        assert no.status_code == 403 and no.json()["code"] == "not_maths_teacher"
        with db.school_by_id(me.school_id) as c:
            c.execute("""insert into core.teaches (school_id, class_id, person_id, subject_id) select school_id, class_id, person_id, %s from core.teaches where person_id = %s limit 1""", (subject, me.id))
        assert client.post(f"/lessons/{made['id']}/review", headers=as_("teacher@haifa"), json={"verdict": "yes"}).status_code == 201
    finally:
        with db.school_by_id(me.school_id) as c:
            c.execute("delete from core.teaches where subject_id = %s", (subject,))
            c.execute("update core.lesson set subject_id = %s where id = %s", (before, made["id"]))
            c.execute("delete from core.subject where id = %s", (subject,))
