"""What the office changes in the timetable on one date (module 18) is true for the planned lessons of the AI teacher and for the page of the teacher."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from school import db
from school.people import by_email

OFFICE = "admin@haifa"


@pytest.fixture
def planned(client, as_):
    """A lesson with the AI teacher in 8A on the next Monday at 9, planned by Dana."""
    get = lambda path, who: client.get(path, headers=as_(who)).json()  # noqa: E731
    today = date.fromisoformat(get(f"/masters/days?since={date.today()}&until={date.today()}", OFFICE)["today"])
    monday = today + timedelta(days=7 - today.weekday())
    slot = next(s for s in get("/masters/slots", OFFICE) if s["class_name"] == "8A" and s["weekday"] == 1)
    lesson = get("/classroom/today", "teacher@haifa")["lessons"][0]["id"]
    made = client.post("/classroom/sessions", headers=as_("teacher@haifa"), json={"class_id": slot["class_id"], "lesson_id": lesson, "day": str(monday), "at": slot["starts"][:5]})
    assert made.status_code == 201, made.text
    yield {"id": made.json()["id"], "slot": slot, "monday": monday}
    with db.pool().connection() as c:
        c.execute("delete from masters.change")
        c.execute("delete from masters.cover")
        c.execute("update core.session set state = 'ended', ended_at = now() where id = %s", (made.json()["id"],))


def rows(client, as_, who="teacher@haifa"):
    return [(s["day"], s["at"], s["class_name"], s["session_id"]) for s in client.get("/classroom/ahead?days=14", headers=as_(who)).json()["slots"]]


def test_a_moved_lesson_takes_the_planned_one_along(client, as_, planned):
    monday, slot = planned["monday"], planned["slot"]
    assert (str(monday), "09:00", "8A", planned["id"]) in rows(client, as_)
    thursday = monday + timedelta(days=3)
    assert client.put(f"/masters/slots/{slot['id']}/days/{monday}", headers=as_(OFFICE), json={"what": "move", "to_day": str(thursday), "starts": "11:00"}).status_code == 204
    seen = rows(client, as_)
    assert (str(thursday), "11:00", "8A", planned["id"]) in seen and not [s for s in seen if s[0] == str(monday) and s[2] == "8A"]
    assert client.put(f"/masters/slots/{slot['id']}/days/{monday}", headers=as_(OFFICE), json={"what": "usual"}).status_code == 204
    assert (str(monday), "09:00", "8A", planned["id"]) in rows(client, as_), "and back again"


def test_a_cancelled_lesson_is_gone_from_the_page(client, as_, planned):
    monday, slot = planned["monday"], planned["slot"]
    assert client.put(f"/masters/slots/{slot['id']}/days/{monday}", headers=as_(OFFICE), json={"what": "cancel"}).status_code == 204
    assert not [s for s in rows(client, as_) if s[0] == str(monday) and s[2] == "8A"]
    with db.pool().connection() as c:
        assert c.execute("select state from core.session where id = %s", (planned["id"],)).fetchone()["state"] == "ended"


def test_who_stands_in_gets_the_planned_lesson(client, as_, planned):
    monday, slot = planned["monday"], planned["slot"]
    karim, dana = by_email("teacher2@haifa.example").id, by_email("teacher@haifa.example").id
    with db.pool().connection() as c:  # his own lesson of that hour lies elsewhere
        c.execute("insert into masters.change (school_id, slot_id, day, kind) select school_id, id, %s, 'cancelled' from core.slot where person_id = %s and weekday = 1", (monday, karim))
    body = {"person_id": dana, "from_on": str(monday), "until_on": str(monday), "who": [{"class_id": slot["class_id"], "subject_id": slot["subject_id"], "person_id": karim}]}
    made = client.post("/masters/away", headers=as_(OFFICE), json=body)
    assert made.status_code == 201, made.text
    assert (str(monday), "09:00", "8A", planned["id"]) in rows(client, as_, "teacher2@haifa") and not [s for s in rows(client, as_) if s[0] == str(monday)]
    assert client.delete(f"/masters/away/{made.json()['id']}", headers=as_(OFFICE)).status_code == 204
    assert (str(monday), "09:00", "8A", planned["id"]) in rows(client, as_)


def test_the_teacher_sees_who_teaches_and_only_classes_of_this_year(client, as_):
    """The avatar that the office chose for a grade stands beside the class; a class of the next year is not taught now."""
    today = client.get("/classroom/today", headers=as_("teacher@haifa")).json()
    k, avatar = today["classes"][0], today["avatars"][-1]["id"]
    with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
        kept = c.execute("select grade, avatar_id, explains from classroom.manner").fetchall()
        c.execute("delete from classroom.manner")
        c.execute("insert into classroom.manner (school_id, grade, avatar_id) values (core.this_school(), %s, %s)", (k["grade"], avatar))
        year = c.execute("""insert into core.year (school_id, name, starts_on, ends_on) values (core.this_school(), 'Next one', current_date + 300, current_date + 600) returning id""").fetchone()["id"]
        next_ = c.execute("insert into core.class (school_id, year_id, grade, name, in_charge) values (core.this_school(), %s, 9, 'Next 9', %s) returning id", (year, by_email("teacher@haifa.example").id)).fetchone()["id"]
    try:
        seen = {x["id"]: x for x in client.get("/classroom/today", headers=as_("teacher@haifa")).json()["classes"]}
        assert seen[k["id"]]["avatar_id"] == avatar and str(next_) not in seen and len(seen) == len(today["classes"])
    finally:
        with db.school_by_id(by_email("teacher@haifa.example").school_id) as c:
            c.execute("delete from core.class where id = %s", (next_,))
            c.execute("delete from core.year where id = %s", (year,))
            c.execute("delete from classroom.manner")
            for m in kept:
                c.execute("insert into classroom.manner (school_id, grade, avatar_id, explains) values (core.this_school(), %s, %s, %s)", (m["grade"], m["avatar_id"], m["explains"]))
