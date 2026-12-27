"""How long data stays (14.1): the number of days within its borders, the look that is exact and deletes nothing, and the yes that deletes exactly what was shown."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
import pytest

from school import db, events
from school.modules.safety import keeping
from school.people import by_email

URL = "/safety/clean-up"


@pytest.fixture
def old_lesson(haifa):
    """A lesson of 800 days ago with 3 people and 4 events, a question of 400 days ago in a newer lesson, and one of today. What tests of other modules left
    behind goes first, so that only this is counted."""
    now = datetime.now(UTC)
    with db.school(by_email("admin@haifa.example")) as c:
        keeping.clean(c, now, really=True)
    keeping.clean_uavatar(now, really=True)
    ago = lambda days: datetime.now(UTC) - timedelta(days=days)
    with db.school(haifa) as c:
        group = c.execute("select class_id, subject_id from core.teaches where person_id = %s limit 1", (haifa.id,)).fetchone()
        lesson = lambda days: str(c.execute("""insert into core.session (school_id, class_id, subject_id, state, planned_at, ended_at) values (%s, %s, %s, 'ended', %s, %s) returning id""",
                                            (haifa.school_id, group["class_id"], group["subject_id"], ago(days), ago(days))).fetchone()["id"])
        old, newer = lesson(800), lesson(400)
        people = [r["person_id"] for r in c.execute("select person_id from core.class_student where class_id = %s limit 3", (group["class_id"],)).fetchall()]
        for p in people:
            c.execute("insert into classroom.participant (school_id, session_id, person_id, way, named, joined_at) values (%s, %s, %s, 'qr', true, %s)", (haifa.school_id, old, p, ago(800)))
            events.record(c, haifa, "student.joined", session=old, person=str(p), at=ago(800).isoformat(), data={"way": "qr"})
        events.record(c, haifa, "student.joined", person=str(people[0]), at=ago(760).isoformat(), data={"way": "qr"})  # without a lesson
        for session, days in ((newer, 400), (newer, 0)):
            c.execute("insert into classroom.question (school_id, session_id, way, text, at) values (%s, %s, 'text', 'practice', %s)", (haifa.school_id, session, ago(days)))
    yield {"old": old, "newer": newer}
    with db.school(haifa) as c:
        c.execute("delete from core.session where id = any(%s::uuid[])", ([old, newer],))
        c.execute("delete from safety.keep")
    with db.pool().connection() as c:  # only the owner of the database can: events may only grow
        c.execute("delete from core.event where at < now() - make_interval(days => 700)")


def _rows(haifa) -> dict[str, int]:
    with db.school(haifa) as c:
        return {t: c.execute(f"select count(*) as n from {t}").fetchone()["n"] for t in ("core.session", "core.event", "classroom.participant", "classroom.question", "core.person", "core.audit", "core.tombstone")}


def test_the_look_is_exact_and_deletes_nothing(client, as_, haifa, old_lesson):
    before = _rows(haifa)
    look = client.get(URL, headers=as_("admin@haifa"))
    assert look.status_code == 200, look.text
    going = {g["what"]["en"]: g for g in look.json()["going"]}
    assert going["Lessons held"]["rows"] == 1 and going["Lessons held"]["days"] == 730
    assert going["What happened in a lesson"]["rows"] == 4, "also what may only grow: in the role of the clean-up"
    assert going["Who joined"]["rows"] == 3 and going["Questions asked in class"]["rows"] == 1
    assert look.json()["total"] == 9
    assert _rows(haifa) == before, "nothing is gone, not even a note of a deletion"


def test_the_yes_deletes_exactly_that_and_stands_in_the_log(client, as_, haifa, old_lesson):
    before, office = _rows(haifa), by_email("admin@haifa.example")
    look = client.get(URL, headers=as_("admin@haifa")).json()
    done = client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]})
    assert done.status_code == 200 and done.json()["total"] == look["total"] == 9, done.text
    after = _rows(haifa)
    assert {t: before[t] - after[t] for t in before} == {"core.session": 1, "core.event": 4, "classroom.participant": 3, "classroom.question": 1, "core.person": 0, "core.audit": -1, "core.tombstone": -9}
    with db.school(haifa) as c:
        line = c.execute("select person_id::text as who, what, detail from core.audit order by n desc limit 1").fetchone()
        assert c.execute("select count(*) as n from classroom.question where session_id = %s", (old_lesson["newer"],)).fetchone()["n"] == 1, "the young one stays"
    assert line["what"] == "safety.data_deleted" and line["who"] == office.id
    assert line["detail"]["total"] == 9 and line["detail"]["rows"] == {"classroom.participant": 3, "classroom.question": 1, "core.event": 4, "core.session": 1}
    again = client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]})
    assert again.status_code == 409 and again.json()["code"] == "look_again", "the same yes counts once"
    assert client.get("/safety/keep", headers=as_("admin@haifa")).json()["last"][0]["total"] == 9


def test_a_yes_counts_only_for_what_was_shown(client, as_, haifa, old_lesson):
    look = client.get(URL, headers=as_("admin@haifa")).json()
    before = _rows(haifa)
    yes = lambda **other: client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]} | other)
    long_ago, soon = (datetime.now(UTC) - timedelta(hours=2)).isoformat(), (datetime.now(UTC) + timedelta(days=4000)).isoformat()
    for wrong in ({"mark": "0" * 32}, {"at": long_ago}, {"at": soon}, {"at": look["at"].replace("Z", "")}):
        assert yes(**wrong).status_code == 409, wrong
    with db.school(haifa) as c:  # one more old row since the look
        events.record(c, haifa, "student.joined", session=old_lesson["old"], at=(datetime.now(UTC) - timedelta(days=790)).isoformat(), data={"way": "qr"})
    assert yes().status_code == 409
    assert _rows(haifa)["core.session"] == before["core.session"] and _rows(haifa)["core.audit"] == before["core.audit"]


def test_the_school_chooses_within_the_borders(client, as_, haifa, old_lesson):
    put = lambda kind, days, who="admin@haifa": client.put(f"/safety/keep/{kind}", headers=as_(who), json={"days": days})
    rule = next(r for r in client.get("/safety/keep", headers=as_("admin@haifa")).json()["rules"] if r["kind"] == "class_presence")
    assert (rule["days"], rule["proposal"], rule["least"], rule["most"], rule["fixed"]) == (365, 365, 30, 1095, False)
    assert put("learning_record", 1000).status_code == 200
    look = client.get(URL, headers=as_("admin@haifa")).json()
    assert "Lessons held" not in {g["what"]["en"] for g in look["going"]}, "800 days are not over 1000"
    assert put("class_presence", 500).json()["rules"]
    assert "Questions asked in class" not in {g["what"]["en"] for g in client.get(URL, headers=as_("admin@haifa")).json()["going"]}
    with db.school(haifa) as c:
        assert c.execute("select detail from core.audit where what = 'safety.days_changed' order by n desc limit 1").fetchone()["detail"] == {"before": 365, "after": 500}
    for kind, days, status, code in (("learning_record", 364, 422, "days_outside"), ("learning_record", 1096, 422, "days_outside"), ("audit", 731, 409, "fixed_days"), ("audit", 30, 409, "fixed_days"),
                                     ("sign_in_try", 60, 404, "no_kind"), ("with_person", 5, 404, "no_kind"), ("nothing", 5, 404, "no_kind"), ("learning_record", 0, 422, "wrong_input"), ("learning_record", 99999, 422, "wrong_input")):
        answer = put(kind, days)
        assert (answer.status_code, answer.json()["code"]) == (status, code), (kind, days)
    assert next(r for r in client.get("/safety/keep", headers=as_("admin@bergen")).json()["rules"] if r["kind"] == "learning_record")["days"] == 730, "the other school keeps its own"


def test_a_number_outside_the_borders_never_counts(haifa):
    """If the map becomes stricter after a school had chosen, the border counts, not the old choice."""
    with db.school(haifa) as c, c.transaction(force_rollback=True):
        c.execute("insert into safety.keep (school_id, kind, days) values (%s, 'learning_record', 2), (%s, 'audit', 1)", (haifa.school_id, haifa.school_id))
        assert keeping.days(c, "learning_record") == 365 and keeping.days(c, "audit") == 730


def test_the_database_itself_keeps_the_clean_up_in_its_borders(haifa, bergen):
    with db.school(haifa) as c, c.transaction(force_rollback=True):
        young = c.execute("select count(*) as n from core.event").fetchone()["n"]
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("delete from core.event")  # the service of a school may not, as before
        c.execute("select set_config('role', 'school_cleaner', true)")
        assert c.execute("delete from core.event").rowcount == 0 and young > 0, "nothing that is younger than a year"
        assert c.execute("select count(*) as n from core.event where school_id = %s", (bergen.school_id,)).fetchone()["n"] == 0, "and nothing of another school"
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("update core.event set kind = 'x.y'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
            c.execute("select 1 from core.audit")


def test_a_person_who_left_goes_with_everything_and_what_is_needed_stays(client, as_, haifa, old_lesson):
    """Two people left long ago. One made an avatar that is still there (module 19): he cannot go yet, and the page says so. The other one goes with all that is his."""
    with db.school(haifa) as c:
        person = lambda name: str(c.execute("""insert into core.person (school_id, kind, given_name, shown_name, left_on) values (%s, 'student', %s, %s, current_date - 400) returning id""",
                                            (haifa.school_id, name, name)).fetchone()["id"])
        goes, stays = person("Goes"), person("Stays")
        events.record(c, haifa, "student.joined", person=goes, data={"way": "qr"})
        avatar = c.execute("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Old', 'old-one') returning id", (haifa.school_id,)).fetchone()["id"]
        c.execute("insert into studio.avatar (school_id, avatar_id, maker_id, trainer_id, name, language, person, adult) values (%s, %s, %s, 'old-one', 'Old', 'en', 'ai', true)", (haifa.school_id, avatar, stays))
    try:
        look = client.get(URL, headers=as_("admin@haifa")).json()
        people = next(g for g in look["going"] if g["what"]["en"] == "People")
        assert people["rows"] == 1 and people["stuck"] == 1 and {a["what"]["en"]: a["rows"] for a in people["along"]} == {"What happened in a lesson": 1}
        assert client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]}).status_code == 200
        with db.school(haifa) as c:
            assert [r["id"] for r in c.execute("select id::text from core.person where id = any(%s::uuid[])", ([goes, stays],)).fetchall()] == [stays]
            assert c.execute("select count(*) as n from core.event where person_id = %s", (goes,)).fetchone()["n"] == 0
    finally:
        with db.school(haifa) as c:
            c.execute("delete from studio.avatar where trainer_id = 'old-one'")
            c.execute("delete from core.avatar where trainer_id = 'old-one'")
            c.execute("delete from core.person where id = any(%s::uuid[])", ([goes, stays],))


def test_a_lesson_that_is_not_over_loses_nothing(client, as_, haifa, old_lesson):
    """Planned 60 days ago and never held, or standing still since then: where it stands and what went to its screens stays. After its end it goes (reviewer 1, point 2)."""
    old = datetime.now(UTC) - timedelta(days=60)
    with db.school(haifa) as c:
        group = c.execute("select class_id, subject_id from core.teaches where person_id = %s limit 1", (haifa.id,)).fetchone()
        ids = {state: str(c.execute("insert into core.session (school_id, class_id, subject_id, state, planned_at) values (%s, %s, %s, %s, %s) returning id",
                                    (haifa.school_id, group["class_id"], group["subject_id"], state, old)).fetchone()["id"]) for state in ("planned", "paused", "ended")}
        for n, id in enumerate(ids.values()):
            c.execute("insert into classroom.run (school_id, session_id, code, changed_at) values (%s, %s, %s, %s)", (haifa.school_id, id, f"SAFE0{n}", old))
            c.execute("insert into classroom.message (school_id, session_id, n, kind, at) values (%s, %s, 1, 'state', %s)", (haifa.school_id, id, old))
    try:
        look = client.get(URL, headers=as_("admin@haifa")).json()
        going = {g["what"]["en"]: g["rows"] for g in look["going"]}
        assert going["Where a lesson stands"] == 1 and going["Messages to the screens"] == 1, going
        assert client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]}).status_code == 200
        with db.school(haifa) as c:
            for table in ("classroom.run", "classroom.message"):
                left = {r["id"] for r in c.execute(f"select session_id::text as id from {table} where session_id = any(%s::uuid[])", (list(ids.values()),)).fetchall()}
                assert left == {ids["planned"], ids["paused"]}, table
    finally:
        with db.school(haifa) as c:
            c.execute("delete from core.session where id = any(%s::uuid[])", (list(ids.values()),))


def test_the_yes_belongs_to_these_people_and_not_to_their_number(client, as_, haifa, old_lesson):
    """The look names who would go. When it is somebody else by the time of the yes, with the same numbers, nothing goes (reviewer 1, point 3). And the day a person left is
    the day in the school, whatever clock the database has."""
    with db.school(haifa) as c:
        person = lambda name, days: c.execute("""insert into core.person (school_id, kind, given_name, family_name, shown_name, left_on)
                                                 values (%s, 'student', %s, 'Practice', %s, (now() at time zone 'Asia/Jerusalem')::date - %s::int) returning id::text as id, uid, left_on""",
                                              (haifa.school_id, name, name, days)).fetchone()
        many = [person(f"Many{i:02}", 500 - i) for i in range(23)]
    first = many[0]
    try:
        look = client.get(URL, headers=as_("admin@haifa")).json()
        people = next(g for g in look["going"] if g["what"]["en"] == "People")
        assert people["rows"] == 23 and len(people["people"]) == 20 and people["people"][0] == {"uid": first["uid"], "name": "Many00 Practice"}
        assert datetime.fromisoformat(people["oldest"]).astimezone(ZoneInfo("Asia/Jerusalem")).isoformat()[:16] == f"{first['left_on']}T00:00"
        with db.school(haifa) as c:  # one came back, another one is over his time since then: 23 again
            c.execute("update core.person set left_on = null where id = %s", (first["id"],))
            other = person("Other", 500)
            many.append(other)
        assert client.get(URL, headers=as_("admin@haifa")).json()["total"] == look["total"]
        answer = client.post(URL, headers=as_("admin@haifa"), json={"at": look["at"], "mark": look["mark"]})
        assert answer.status_code == 409 and answer.json()["code"] == "look_again"
        with db.school(haifa) as c:
            assert c.execute("select count(*) as n from core.person where id = any(%s::uuid[])", ([p["id"] for p in many],)).fetchone()["n"] == 24, "nobody is gone"
    finally:
        with db.school(haifa) as c:
            c.execute("delete from core.person where id = any(%s::uuid[])", ([p["id"] for p in many],))


def test_what_the_school_may_not_delete_is_said_and_not_hidden(client, as_, haifa, old_lesson):
    """Two old proposals, one of them decided by UAvatar: the school's service may delete only the other one (module 4), and the look says that one stays."""
    with db.pool().connection() as c:
        for state in ("proposed", "refused"):
            c.execute("""insert into knowledge.proposal (school_id, person_id, by_name, title, kind, file_hash, size, state, decided_at, at)
                         values (%s, %s, 'Dana', 'safety-old', 'text', 'x', 1, %s, now(), now() - interval '400 days')""", (haifa.school_id, haifa.id, state))
    try:
        going = {g["what"]["en"]: g for g in client.get(URL, headers=as_("admin@haifa")).json()["going"]}
        assert (going["Proposed material"]["rows"], going["Proposed material"]["stuck"]) == (1, 1)
    finally:
        with db.pool().connection() as c:
            c.execute("delete from knowledge.proposal where title = 'safety-old'")


def test_uavatar_cleans_its_own_and_sees_no_school(client, as_, old_lesson):
    old = datetime.now(UTC) - timedelta(days=100)
    with db.door() as c:
        for i in range(3):
            c.execute("insert into people.attempt (at, address, login, step, ok) values (%s, '203.0.113.9', 'x', 'password', false)", (old if i else datetime.now(UTC),))
        c.execute("insert into people.session (token, person_id, factors, started, seen, ends) values ('safety-test', %s, 2, %s, %s, %s)", (by_email("platform@uavatar.example").id, old, old, old))
    try:
        look = client.get(URL, headers=as_("platform@uavatar")).json()
        assert {g["what"]["en"]: g["rows"] for g in look["going"]} == {"Tries to sign in": 2, "Who is signed in": 1}
        assert client.post(URL, headers=as_("platform@uavatar"), json={"at": look["at"], "mark": look["mark"]}).json() == {"total": 3}
        with db.door() as c:
            assert c.execute("select count(*) as n from people.attempt where address = '203.0.113.9'").fetchone()["n"] == 1
        with db.platform() as c:
            assert c.execute("select what, detail->'total' as n from core.platform_audit order by n desc limit 1").fetchone()["what"] == "safety.data_deleted"
        keep = client.get("/safety/keep", headers=as_("platform@uavatar")).json()
        assert {r["kind"] for r in keep["rules"]} == {"sign_in_try", "sign_in_session", "security_note", "audit"}
        assert client.put("/safety/keep/sign_in_try", headers=as_("platform@uavatar"), json={"days": 60}).status_code == 200
        assert client.put("/safety/keep/learning_record", headers=as_("platform@uavatar"), json={"days": 400}).status_code == 404, "the school decides about its own data"
    finally:
        with db.door() as c:
            c.execute("delete from people.attempt where address = '203.0.113.9'")
        with db.platform() as c:
            c.execute("delete from safety.platform_keep")


def test_nobody_else(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
        assert client.get("/safety/keep", headers=as_(who)).status_code == 403, who
        assert client.get(URL, headers=as_(who)).status_code == 403, who
        assert client.post(URL, headers=as_(who), json={"at": datetime.now(UTC).isoformat(), "mark": "x"}).status_code == 403, who
        assert client.put("/safety/keep/learning_record", headers=as_(who), json={"days": 400}).status_code == 403, who
    assert client.get("/safety/keep").status_code == client.get(URL).status_code == 401


def test_the_command_does_the_same(haifa, old_lesson, capsys):
    from school.modules.safety.__main__ import main
    before = _rows(haifa)
    assert main(["clean-up"]) == 0 and "core.session 1" in capsys.readouterr().out and _rows(haifa) == before
    assert main(["clean-up", "--really"]) == 0 and _rows(haifa)["core.session"] == before["core.session"] - 1
    with db.school(haifa) as c:
        assert c.execute("select what from core.audit order by n desc limit 1").fetchone()["what"] == "safety.data_deleted"
