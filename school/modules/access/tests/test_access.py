"""Module 8: each person's own help. Tried with every role, the wrong class, the wrong school, wrong input, and straight against the database."""
from __future__ import annotations

from types import SimpleNamespace

import psycopg
import pytest

from school import db, demo
from school.modules.access import api as access_api
from school.modules.access import offers
from school.offers import ask
from school.people import by_email

EVERYONE = ["student1@haifa", "teacher@haifa", "teacher2@haifa", "admin@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"]
TESTED = ["student3@haifa", "student4@haifa", "student10@haifa", "teacher@haifa", "student3@bergen"]
CHOSEN = {"captions": {"on": True, "size": 1.5, "colour": "yellow", "place": "top", "sounds": True, "read": True}, "text_size": 1.25, "contrast": True,
          "more_time": 1.5, "speech": 0.85, "simple": True, "answer_by": ["text", "picture"]}


def person(name: str):
    return by_email(f"{name}.example")


@pytest.fixture
def clean():
    """Each one deletes his own row: the database lets nobody else do it."""
    def wipe():
        for name in TESTED:
            me = person(name)
            with db.school(me) as c:
                c.execute("delete from access.setting where person_id = %s", (me.id,))
    wipe()
    yield
    wipe()


def class_id(name: str, school: str = "haifa") -> str:
    with db.school(person(f"teacher@{school}")) as c:
        return str(c.execute("select id from core.class where name = %s", (name,)).fetchone()["id"])


def test_everybody_asks_and_gets_the_standard_at_first(client, as_, clean):
    for who in EVERYONE:
        answer = client.get("/access/mine", headers=as_(who))
        assert answer.status_code == 200, (who, answer.text)
        assert answer.json()["saved"] is False and answer.json()["settings"] == offers.STANDARD
    assert client.get("/access/mine", headers=as_("teacher@haifa")).json()["kept"] == "account"
    assert client.get("/access/mine", headers=as_("platform@uavatar")).json()["kept"] == "browser", "UAvatar's people belong to no school: the page keeps it"
    assert client.get("/access/mine").status_code == 401


def test_a_student_chooses_and_it_follows_him(client, as_, clean):
    saved = client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    assert saved.status_code == 200, saved.text
    assert saved.json() == {"uid": person("student3@haifa").uid, "settings": CHOSEN, "saved": True, "kept": "account"}
    assert client.get("/access/mine", headers=as_("student3@haifa")).json()["settings"] == CHOSEN, "another device asks the service: the same help"
    again = client.patch("/access/mine", headers=as_("student3@haifa"), json={"more_time": None, "text_size": 2})
    assert again.json()["settings"]["more_time"] is None and again.json()["settings"]["text_size"] == 2, "a second choice replaces the first; None: no time limit"
    assert client.get("/access/mine", headers=as_("student4@haifa")).json()["saved"] is False, "another student"
    assert client.get("/access/mine", headers=as_("student3@bergen")).json()["saved"] is False, "the same name in another school"
    me = person("student3@haifa")
    with db.school(me) as c:
        assert c.execute("select count(*) as n from access.setting where person_id = %s", (me.id,)).fetchone()["n"] == 1
        audit = c.execute("select what, target, detail from core.audit where person_id = %s order by n desc limit 1", (me.id,)).fetchone()
    assert audit == {"what": "people.settings_changed", "target": me.id, "detail": {}}, "the office reads the log: it learns neither that it was help nor what"


def test_only_what_he_changed_is_written(client, as_, clean):
    """A phone that was open since yesterday changes one thing: it never puts its old choices over the newer ones of another device."""
    me = as_("student4@haifa")
    answer = client.patch("/access/mine", headers=me, json={"contrast": True})
    assert answer.status_code == 200 and answer.json()["settings"] == {**offers.STANDARD, "contrast": True} and answer.json()["saved"] is True
    client.patch("/access/mine", headers=me, json={"text_size": 2, "more_time": None, "captions": {"colour": "yellow", "size": 2}})  # the laptop, now
    old = client.patch("/access/mine", headers=me, json={"captions": {"size": 1.25}}).json()["settings"]  # the phone, still open
    assert old == {**offers.STANDARD, "contrast": True, "text_size": 2, "more_time": None, "captions": {**offers.STANDARD["captions"], "colour": "yellow", "size": 1.25}}
    assert client.patch("/access/mine", headers=me, json={"more_time": 1}).json()["settings"]["more_time"] == 1, "no limit is taken back"
    twice = client.patch("/access/mine", headers=me, json={"answer_by": ["text", "text", "picture"]}).json()["settings"]
    assert twice["answer_by"] == ["text", "picture"] and twice["contrast"] is True, "a way named twice counts once, the rest stays"


def test_nothing_changed_makes_no_row(client, as_, clean):
    for nothing in ({}, {"captions": {}}):
        answer = client.patch("/access/mine", headers=as_("student4@haifa"), json=nothing).json()
        assert answer["settings"] == offers.STANDARD and answer["saved"] is False


def test_an_old_page_of_another_person_writes_nothing(client, as_, clean):
    """Yusuf's page is still open when the next one signs in on that computer: what Yusuf chose there is not written for him, and not deleted for him."""
    yusuf, other = person("student3@haifa"), person("student4@haifa")
    client.patch("/access/mine", headers=as_("student4@haifa"), json={"simple": True})
    for answer in (client.patch(f"/access/mine?who={yusuf.uid}", headers=as_("student4@haifa"), json={"contrast": True}),
                   client.delete(f"/access/mine?who={yusuf.uid}", headers=as_("student4@haifa"))):
        assert (answer.status_code, answer.json()["code"]) == (409, "other_person")
    now = client.get("/access/mine", headers=as_("student4@haifa")).json()
    assert now["uid"] == other.uid and now["settings"] == {**offers.STANDARD, "simple": True}
    assert client.patch(f"/access/mine?who={other.uid}", headers=as_("student4@haifa"), json={"contrast": True}).status_code == 200


def test_back_to_the_standard(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    back = client.delete("/access/mine", headers=as_("student3@haifa"))
    assert back.status_code == 200 and back.json()["settings"] == offers.STANDARD and back.json()["saved"] is False
    me = person("student3@haifa")
    with db.school(me) as c:
        assert c.execute("select count(*) as n from access.setting where person_id = %s", (me.id,)).fetchone()["n"] == 0, "nothing of it stays"
        said = c.execute("select what, detail from core.audit where person_id = %s order by n desc limit 2", (me.id,)).fetchall()
    assert said == [{"what": "people.settings_changed", "detail": {}}] * 2, "chosen or taken back: the same neutral word"
    assert client.delete("/access/mine", headers=as_("student3@haifa")).status_code == 200, "twice is no mistake"


def test_since_when_he_has_more_time(client, as_, clean):
    """Module 7 asks when he chose it. Only a new choice of the time counts, not one of the letters."""
    me = person("student3@haifa")

    def since():
        with db.school(me) as c:
            return offers.more_time(c, me.id)
    assert since() == (1.0, None)
    client.patch("/access/mine", headers=as_("student3@haifa"), json={"more_time": 2})
    factor, first = since()
    assert factor == 2.0 and first
    client.patch("/access/mine", headers=as_("student3@haifa"), json={"contrast": True, "more_time": 2})
    assert since() == (2.0, first)
    client.patch("/access/mine", headers=as_("student3@haifa"), json={"more_time": None})
    assert since()[0] is None and since()[1] > first


def test_invented_students_are_called_so(client, as_, clean, monkeypatch):
    groups = lambda: [g["practice"] for g in client.get("/access/classes", headers=as_("teacher@haifa")).json()]  # noqa: E731
    assert groups() == [True, True]
    monkeypatch.setattr(access_api, "practice", lambda: False)
    assert groups() == [False, False], "a real school"


def test_cedar_hill_is_there_before_the_others_put_their_practice_data_in(monkeypatch):
    """The show needs the help of its students at the very first start."""
    order = []
    monkeypatch.setattr("importlib.import_module", lambda name: SimpleNamespace(build=lambda: order.append(name.split(".")[2])))
    demo.modules()
    assert order[0] == "home" and "access" in order and order[1:] == sorted(order[1:])


@pytest.mark.parametrize("wrong", [
    {"text_size": 3}, {"text_size": 0.5}, {"text_size": "big"}, {"captions": {"size": 1.1}}, {"captions": {"colour": "red"}}, {"captions": {"place": "left"}},
    {"more_time": 3}, {"more_time": 0}, {"speech": 0.2}, {"speech": 2}, {"answer_by": []}, {"answer_by": ["dance"]}, {"answer_by": ["voice"] * 4},
    {"person_id": "x"}, {"school_id": "x"}, {"captions": {"colour": "light", "who": "x"}}, {"contrast": None}, {"captions": None}, {"text_size": None}, [], "big",
])
def test_wrong_input(client, as_, clean, wrong):
    answer = client.patch("/access/mine", headers=as_("student3@haifa"), json=wrong)
    assert answer.status_code == 422, answer.text
    assert answer.json()["code"] == "wrong_input"
    assert client.get("/access/mine", headers=as_("student3@haifa")).json()["saved"] is False


def test_only_people_of_a_school_keep_it_in_the_service(client, as_, clean):
    assert client.patch("/access/mine", headers=as_("platform@uavatar"), json=CHOSEN).status_code == 403
    assert client.delete("/access/mine", headers=as_("platform@uavatar")).status_code == 403
    assert client.patch("/access/mine", json=CHOSEN).status_code == 401
    for who in ("teacher@haifa", "admin@haifa", "parent@haifa", "trustee@haifa"):
        assert client.patch("/access/mine", headers=as_(who), json={"text_size": 1.5}).status_code == 200, "every grown-up has his own help too"
        me = person(who)
        with db.school(me) as c:
            c.execute("delete from access.setting where person_id = %s", (me.id,))


def test_only_his_teachers_see_it_in_the_service(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    a, b = class_id("8A"), class_id("8B")
    assert {g["name"]: g["students"] for g in client.get("/access/classes", headers=as_("teacher@haifa")).json()} == {"8A": 8, "8B": 4}, "in charge of both"
    assert [g["name"] for g in client.get("/access/classes", headers=as_("teacher2@haifa")).json()] == ["8B"], "teaches only 8B"
    rows = client.get(f"/access/classes/{a}", headers=as_("teacher@haifa"))
    assert rows.status_code == 200, rows.text
    seen = {r["name"]: r for r in rows.json()}
    assert len(seen) == 8 and seen["Yusuf"]["saved"] is True and seen["Yusuf"]["settings"] == CHOSEN
    assert seen["Noam"]["saved"] is False and seen["Noam"]["settings"] == offers.STANDARD
    assert client.get(f"/access/classes/{a}", headers=as_("teacher2@haifa")).status_code == 404, "not his class: as if it did not exist"
    assert client.get(f"/access/classes/{a}", headers=as_("teacher@bergen")).status_code == 404, "another school"
    assert client.get(f"/access/classes/{class_id('8A', 'bergen')}", headers=as_("teacher@haifa")).status_code == 404, "a class of another school"
    assert client.get("/access/classes/not-an-id", headers=as_("teacher@haifa")).status_code == 422
    for who in ("admin@haifa", "principal@haifa", "parent@haifa", "trustee@haifa", "student3@haifa", "platform@uavatar"):
        assert client.get(f"/access/classes/{a}", headers=as_(who)).status_code == 403, who
        assert client.get("/access/classes", headers=as_(who)).status_code == 403, who
    assert client.get(f"/access/classes/{b}", headers=as_("teacher2@haifa")).status_code == 200
    me = person("teacher@haifa")
    with db.school(me) as c:
        audit = c.execute("select what, target from core.audit where person_id = %s order by n desc limit 1", (me.id,)).fetchone()
    assert audit == {"what": "access.seen", "target": a}, "each look at the help of a class stands in the log"


@pytest.fixture
def last_year():
    """8A of Haifa becomes a class of last year for a moment: the same people, a school year that is over."""
    admin = person("admin@haifa")
    a = class_id("8A")
    with db.school(admin) as c:
        year = c.execute("select year_id from core.class where id = %s", (a,)).fetchone()["year_id"]
        old = c.execute("insert into core.year (school_id, name, starts_on, ends_on) values (%s, 'over', current_date - 500, current_date - 2) returning id", (admin.school_id,)).fetchone()["id"]

    def move(to):
        with db.school(admin) as c:
            c.execute("update core.class set year_id = %s where id = %s", (to, a))
    move(old)
    yield a, old
    move(year)
    with db.school(admin) as c:
        c.execute("delete from core.year where id = %s", (old,))


def test_the_teacher_of_last_year_no_longer_reads_it(client, as_, clean, last_year):
    """He taught 8A until the summer. What his students choose this year is not his to know: not on his page, not with straight SQL, not through the offers."""
    a, old = last_year
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    student = person("student3@haifa")
    assert "8A" not in [g["name"] for g in client.get("/access/classes", headers=as_("teacher@haifa")).json()]
    assert client.get(f"/access/classes/{a}", headers=as_("teacher@haifa")).status_code == 404
    with db.school(person("teacher@haifa")) as c:
        assert c.execute("select count(*) as n from access.setting where person_id = %s", (student.id,)).fetchone()["n"] == 0
        assert offers.settings(c, student.id) == offers.STANDARD
    with db.school(person("admin@haifa")) as c:  # next year: he is in the class, but it has not begun
        c.execute("update core.year set starts_on = current_date + 30, ends_on = current_date + 300 where id = %s", (old,))
    assert client.get(f"/access/classes/{a}", headers=as_("teacher@haifa")).status_code == 404
    with db.school(person("admin@haifa")) as c:  # the last day of the year still counts
        c.execute("update core.year set starts_on = current_date - 300, ends_on = greatest(current_date, (now() at time zone 'Asia/Jerusalem')::date) where id = %s", (old,))
    assert client.get(f"/access/classes/{a}", headers=as_("teacher@haifa")).status_code == 200
    assert client.get("/access/mine", headers=as_("student3@haifa")).json()["settings"] == CHOSEN, "the student himself always reads his own"


def test_a_student_who_left_is_neither_counted_nor_read(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    student, a = person("student3@haifa"), class_id("8A")
    count = lambda: next(g["students"] for g in client.get("/access/classes", headers=as_("teacher@haifa")).json() if g["name"] == "8A")
    before = count()
    try:
        with db.school(person("admin@haifa")) as c:
            c.execute("update core.person set left_on = current_date where id = %s", (student.id,))
        assert count() == before - 1 == len(client.get(f"/access/classes/{a}", headers=as_("teacher@haifa")).json()), "the number beside the class and the rows of the table are the same"
        with db.school(person("teacher@haifa")) as c:
            assert c.execute("select count(*) as n from access.setting where person_id = %s", (student.id,)).fetchone()["n"] == 0
    finally:
        with db.school(person("admin@haifa")) as c:
            c.execute("update core.person set left_on = null where id = %s", (student.id,))


def test_two_students_with_one_first_name_can_be_told_apart(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    yusuf, other = person("student3@haifa"), person("student4@haifa")
    with db.school(person("admin@haifa")) as c:
        before = c.execute("select shown_name, family_name from core.person where id = %s", (other.id,)).fetchone()
        family = c.execute("select family_name from core.person where id = %s", (yusuf.id,)).fetchone()["family_name"]
        c.execute("update core.person set shown_name = 'Yusuf', family_name = 'Testfamily' where id = %s", (other.id,))
    try:
        seen = {r["name"]: r["saved"] for r in client.get(f"/access/classes/{class_id('8A')}", headers=as_("teacher@haifa")).json()}
        assert seen[f"Yusuf {family}"] is True and seen["Yusuf Testfamily"] is False and "Yusuf" not in seen
        assert "Noam" in seen, "a first name that is there once stays alone"
    finally:
        with db.school(person("admin@haifa")) as c:
            c.execute("update core.person set shown_name = %s, family_name = %s where id = %s", (before["shown_name"], before["family_name"], other.id))


def test_the_wall_is_in_the_database(clean, client, as_):
    """Straight SQL, past the service: the row of a student is read only by him and the teachers of his class, and written only by him."""
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    student = person("student3@haifa")
    count = lambda c: c.execute("select count(*) as n from access.setting where person_id = %s", (student.id,)).fetchone()["n"]
    for who, n in (("student3@haifa", 1), ("teacher@haifa", 1), ("teacher2@haifa", 0), ("admin@haifa", 0), ("principal@haifa", 0), ("parent@haifa", 0),
                   ("student4@haifa", 0), ("teacher@bergen", 0)):
        with db.school(person(who)) as c:
            assert count(c) == n, who
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(person("teacher@haifa")) as c:
        c.execute("update access.setting set contrast = false where person_id = %s", (student.id,))  # he may read it: changing it is refused aloud
    for who in ("teacher@haifa", "admin@haifa", "student4@haifa"):
        with db.school(person(who)) as c:
            if who != "teacher@haifa":
                assert c.execute("update access.setting set contrast = false where person_id = %s", (student.id,)).rowcount == 0, who
            assert c.execute("delete from access.setting where person_id = %s", (student.id,)).rowcount == 0, who
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(person(who)) as c:
            c.execute("insert into access.setting (school_id, person_id) values (%s, %s)", (student.school_id, person("student10@haifa").id))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(student) as c:
        c.execute("update access.setting set person_id = %s where person_id = %s", (person("student4@haifa").id, student.id))
    with db.school_by_id(student.school_id) as c:
        assert count(c) == 1, "work without a person, such as a timer at night, may read it"
    with db.school(student) as c:
        assert offers.settings(c, student.id) == CHOSEN, "nothing of it was changed"


def test_what_the_other_modules_get(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    student, other = person("student3@haifa"), person("student4@haifa")
    with db.school(person("teacher@haifa")) as c:
        assert ask("access.settings", c, student.id, stand_in={}) == CHOSEN
        assert ask("access.time_for", c, student.id, 600, stand_in=600) == 900, "half as much again"
        assert ask("access.time_for", c, other.id, 600, stand_in=600) == 600, "nothing chosen: the time of everybody"
        assert ask("access.time_for", c, student.id, 45, stand_in=45) == 68, "rounded up: never less than he should get"
    with db.school(person("teacher2@haifa")) as c:
        assert offers.settings(c, student.id) == offers.STANDARD, "a teacher who does not teach him gets the standard"
    with db.school(person("teacher@bergen")) as c:
        assert offers.settings(c, student.id) == offers.STANDARD, "another school"
    client.patch("/access/mine", headers=as_("student3@haifa"), json={**CHOSEN, "more_time": None})
    with db.school(student) as c:
        assert offers.time_for(c, student.id, 600) is None, "no limit"
        exported = offers.export_person(c, student.id)
        assert exported["more_time"] is None and exported["captions"] == CHOSEN["captions"] and exported["changed_at"]
        assert offers.export_person(c, other.id) == {}


def test_a_deleted_person_takes_his_help_with_him(client, as_, clean):
    client.patch("/access/mine", headers=as_("student3@haifa"), json=CHOSEN)
    student = person("student3@haifa")
    with db.school(student) as c:
        row = c.execute("select id from access.setting where person_id = %s", (student.id,)).fetchone()["id"]
    with pytest.raises(ZeroDivisionError), db.school(person("admin@haifa")) as c:
        c.execute("delete from core.person where id = %s", (student.id,))
        assert c.execute("select count(*) as n from core.tombstone where row_id = %s", (row,)).fetchone()["n"] == 1, "his row went with him, past the second wall"
        raise ZeroDivisionError  # puts everything back
    with db.school(student) as c:
        assert c.execute("select count(*) as n from access.setting where id = %s", (row,)).fetchone()["n"] == 1
