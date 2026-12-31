"""Student: the lessons to read again, and what waits for a student in the bell. `client` and `as_` come from school/tests/conftest.py."""
from __future__ import annotations

import pytest

from school import db
from school.people import by_email


def test_a_student_reads_the_lessons_of_the_own_class_again(client, as_):
    """Haifa: 8A had one lesson yesterday (school/demo.py), 8B none."""
    mine = client.get("/st/things", headers=as_("student1@haifa")).json()
    assert len(mine) == 1 and mine[0]["steps"] and mine[0]["teacher"] == "Dana Levi"
    assert all(s["say"] for s in mine[0]["steps"]) and any(s["write"] for s in mine[0]["steps"])
    assert client.get("/st/things", headers=as_("student12@haifa")).json() == [], "a student of another class"
    assert mine[0]["id"] not in {x["id"] for x in client.get("/st/things", headers=as_("student1@bergen")).json()}, "another school"
    for who in ("teacher@haifa", "parent@haifa", "admin@haifa"):
        assert client.get("/st/things", headers=as_(who)).status_code == 403, who


def test_a_withdrawn_lesson_and_a_young_class_show_nothing(client, as_):
    me = by_email("teacher@haifa.example")
    for change, back in (("update core.lesson set state = 'withdrawn' where state = 'approved'", "update core.lesson set state = 'approved' where state = 'withdrawn'"),
                         ("update core.class set grade = 3 where name = '8A'", "update core.class set grade = 8 where name = '8A'")):
        with db.school(me) as c:
            c.execute(change)
        try:
            assert client.get("/st/things", headers=as_("student1@haifa")).json() == [], change
        finally:
            with db.school(me) as c:
                c.execute(back)


@pytest.fixture
def running():
    """A class of 8A in Haifa that runs now."""
    me = by_email("teacher@haifa.example")
    with db.school(me) as c:
        old = c.execute("select class_id, subject_id, teacher_id, avatar_id, lesson_id from core.session where state = 'ended' limit 1").fetchone()
        new = c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, avatar_id, lesson_id, state, started_at)
                           values (%s, %s, %s, %s, %s, %s, 'running', now()) returning id""", (me.school_id, *old.values())).fetchone()["id"]
    yield new
    with db.school(me) as c:
        c.execute("delete from core.session where id = %s", (new,))


def test_the_bell_rings_only_for_the_class_that_runs(client, as_, running):
    step = lambda who: next(s for s in client.get("/home/start", headers=as_(who)).json()["steps"] if s["key"] == "join")
    assert step("student1@haifa")["n"] and step("student12@haifa")["n"] is None  # a whole test run leaves other lessons of this class open: at least the one of here
