"""The report of the day by itself (6.4): at the hour of the office, by the clock and the calendar of the school, once, also when the service was off; for each teacher one short
page of his own day. The tests move the clock themselves, in a week of May that no other test uses. In the practice school Monday and Wednesday have lessons."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

from school import db, events
from school.modules.reports import evening
from school.people import by_email

MONDAY = date(2027, 5, 3)
TUESDAY, WEDNESDAY = MONDAY + timedelta(days=1), MONDAY + timedelta(days=2)


def at(day: date, clock: str, zone: str = "Asia/Jerusalem") -> datetime:
    with db.pool().connection() as c:
        return c.execute("select (%s::date + %s::time) at time zone %s as at", (day, clock, zone)).fetchone()["at"]


@pytest.fixture
def week(haifa, bergen):
    """Lessons of these days, as the test needs them; afterwards nothing of it is left."""
    made: list[str] = []

    def lesson(day: date, clock: str = "09:00", who=haifa, name: str = "8A", state: str = "ended", there: int = 7, zone: str = "Asia/Jerusalem") -> str:
        begins = at(day, clock, zone)
        with db.school(who) as c:
            k = c.execute("select id from core.class where name = %s", (name,)).fetchone()["id"]
            row = c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, lesson_id, state, planned_at, started_at, ended_at)
                               select school_id, %(k)s, subject_id, %(t)s, id, %(s)s, %(at)s, case when %(s)s <> 'planned' then %(at)s::timestamptz end,
                                      case when %(s)s = 'ended' then %(at)s::timestamptz + interval '45 minutes' end from core.lesson where state = 'approved' order by id limit 1 returning id""",
                            {"k": k, "t": who.id, "s": state, "at": begins}).fetchone()
            made.append(str(row["id"]))
            for p in c.execute("select person_id::text as id from core.class_student where class_id = %s order by seat, person_id limit %s", (k, there)).fetchall():
                events.record(c, who, "student.joined", session=made[-1], person=p["id"], data={"way": "code"}, at=begins.isoformat())
        return made[-1]

    yield lesson
    with db.pool().connection() as c:
        c.execute("delete from core.event where session_id = any(%s::uuid[])", (made,))
        c.execute("delete from core.session where id = any(%s::uuid[])", (made,))
        c.execute("delete from reports.sent where day between %s and %s", (MONDAY - timedelta(days=150), MONDAY + timedelta(days=21)))
        c.execute("delete from reports.evening; delete from masters.free where name = 'Evening test'")


def went_up(who, day: date) -> list[str]:
    with db.school(who) as c:
        return [r["level"] for r in c.execute("select level from reports.sent where day = %s order by level", (day,)).fetchall()]


def test_a_day_is_not_lost_when_the_service_was_off_over_midnight(week, haifa):
    week(MONDAY)
    assert evening.look(at(MONDAY, "17:50")) == 0 and not went_up(haifa, MONDAY)
    assert evening.look(at(TUESDAY, "07:10")) > 0, "made up for at the next start"
    assert went_up(haifa, MONDAY) == ["class", "school", "teacher"]
    assert evening.look(at(TUESDAY, "07:20")) == 0 and evening.look(at(TUESDAY, "18:30")) == 0, "never twice"


def test_no_evening_on_a_day_off(week, haifa):
    week(MONDAY)
    with db.school(haifa) as c:
        c.execute("insert into masters.free (school_id, name, from_on, until_on) values (%s, 'Evening test', %s, %s)", (haifa.school_id, MONDAY, TUESDAY))
    assert evening.look(at(MONDAY, "18:10")) == 0 and evening.look(at(TUESDAY, "08:00")) == 0, "a day off stays quiet"
    assert evening.look(at(WEDNESDAY, "08:00")) > 0 and went_up(haifa, MONDAY), "who taught on a day off has the page on the next day"


def read(client, as_, who: str, query: str = "") -> dict:
    got = client.get(f"/reports/evening/page{query}", headers=as_(who))
    assert got.status_code == 200, got.text
    return got.json()


def test_each_teacher_has_one_short_page_of_his_own_day(client, as_, week, haifa):
    karim = by_email("teacher2@haifa.example")
    first, second, his = week(MONDAY), week(MONDAY, "11:00", name="8B", there=0), week(MONDAY, "10:00", who=karim, name="8B", there=8)
    week(MONDAY, "13:00", state="planned"), week(MONDAY, "14:00", state="paused")
    assert read(client, as_, "teacher@haifa", f"?on={MONDAY}")["page"] is None, "not before the evening"
    evening.look(at(MONDAY, "18:10"))
    mine, other = (read(client, as_, who, f"?on={MONDAY}")["page"] for who in ("teacher@haifa", "teacher2@haifa"))
    assert [(x["class"], x["starts"], x["present"]) for x in mine["taught"]] == [("8A", "09:00", 7), ("8B", "11:00", 0)] and mine["by_itself"]
    assert len(mine["missing"]) == 1 and mine["missing"][0]["class"] == "8A" and mine["unknown"] == ["8B"], "nobody joined in 8B: then nobody there is called missing"
    assert mine["next"]["day"] == WEDNESDAY.isoformat() and mine["next"]["at"] == "10:00" and mine["next"]["class"] == "8A" and mine["next"]["lesson"] == ""
    assert [(x["class"], x["starts"]) for x in other["taught"]] == [("8B", "10:00")] and other["missing"] == [] and other["unknown"] == [], "the day of another teacher is not in it"
    assert mine["unfinished"] == [] and mine["questions"] == [], "these hours have not come yet, and nothing is made up"
    for who in ("student1@haifa", "parent@haifa", "principal@haifa", "trustee@haifa"):
        assert client.get(f"/reports/evening/page?on={MONDAY}", headers=as_(who)).status_code == 403, who
    assert read(client, as_, "teacher@bergen", f"?on={MONDAY}")["page"] is None, "another school"
    with db.school(haifa) as c:
        people = {r["person"] for r in c.execute("select person_id::text as person from reports.sent where day = %s", (MONDAY,)).fetchall()}
        assert not c.execute("select 1 from core.person where id = any(%s::uuid[]) and kind <> 'staff'", (list(people),)).fetchone(), "parents and students get nothing by it"
    assert {first, second, his}


def test_who_came_to_one_of_two_lessons_was_there(client, as_, week):
    week(MONDAY, there=3), week(MONDAY, "10:00", there=6), week(MONDAY, "11:00", there=0)
    evening.look(at(MONDAY, "18:10"))
    page = read(client, as_, "teacher@haifa", f"?on={MONDAY}")["page"]
    assert len(page["missing"]) == 2 and page["unknown"] == [], "eight sit in 8A, six came to the second lesson"


def test_what_was_not_finished_and_which_questions_wait(client, as_, week, haifa):
    """In the real past, where "not begun" can be known: ten days ago or so, on a day without another lesson of this teacher."""
    day = MONDAY - timedelta(days=140)  # 14 December 2026
    ids = [week(day, "09:00"), week(day, "13:00", state="planned"), week(day, "14:00", state="paused")]
    with db.school(haifa) as c:
        c.execute("insert into classroom.run (school_id, session_id, code, position) values (%s, %s, 'EVEN1G', 20)", (haifa.school_id, ids[0]))
        who = c.execute("select person_id::text as id, shown_name as name from core.class_student x join core.person p on p.id = x.person_id join core.class k on k.id = x.class_id where k.name = '8A' order by seat limit 1").fetchone()
        for text, state in (("Why do we take five away?", "waiting"), ("What is x?", "not_sure"), ("Is it hard?", "answered"), ("Enough", "done")):
            c.execute("insert into classroom.question (school_id, session_id, person_id, way, text, state) values (%s, %s, %s, 'text', %s, %s)", (haifa.school_id, ids[0], who["id"], text, state))
    evening.look(at(day, "18:10"))
    page = read(client, as_, "teacher@haifa", f"?on={day}")["page"]
    assert [q["text"] for q in page["questions"]] == ["Why do we take five away?", "What is x?"] and {q["who"] for q in page["questions"]} == {who["name"]}
    assert [x["why"] for x in page["unfinished"]] == ["stopped", "not_begun", "not_ended"] and 0 < page["unfinished"][0]["steps"] < page["unfinished"][0]["of"]
    # the word of the teacher, as in the lesson: it waits no more
    q = page["questions"][0]
    assert client.post(f"/classroom/sessions/{q['session']}/questions/{q['id']}", headers=as_("teacher2@haifa"), json={"what": "done"}).status_code == 404
    assert client.post(f"/classroom/sessions/{q['session']}/questions/{q['id']}", headers=as_("teacher@haifa"), json={"what": "done"}).status_code == 200
    assert [q["text"] for q in read(client, as_, "teacher@haifa", f"?on={day}")["page"]["questions"]] == ["What is x?"]


def test_the_bell_rings_once_and_stops_when_the_page_is_read(client, as_, week, haifa):
    waits = lambda: [s for s in client.get("/home/start", headers=as_("teacher@haifa")).json()["steps"] if s["key"] == "evening"]  # noqa: E731
    day = MONDAY + timedelta(days=7)  # no other test has read the page of this day
    week(day)
    before = waits()
    evening.look(at(day, "18:10"))
    assert not before and waits() == [{"key": "evening", "path": "/reports/evening", "module": 6, "n": 1}]
    assert read(client, as_, "teacher@haifa")["page"]["day"] == day.isoformat(), "without a date: the newest"
    assert not waits() and evening.look(at(day + timedelta(days=1), "09:00")) == 0 and not waits()
    with db.pool().connection() as c:  # one that nobody opened for days does not ring for ever
        c.execute("update reports.sent set at = now() - interval '5 days', day = day + 1 where day = %s", (day,))
    assert not waits()


def test_the_office_switches_it_off_and_chooses_the_hour(client, as_, week, haifa):
    week(MONDAY), week(TUESDAY)
    put = lambda who, **new: client.put("/reports/evening", headers=as_(who), json=new)  # noqa: E731
    assert [put(who, at="18:00", on=False).status_code for who in ("teacher@haifa", "student1@haifa", "parent@haifa")] == [403] * 3
    assert put("admin@haifa", at="18:00", on=False).status_code == 200
    assert evening.look(at(MONDAY, "18:10")) == 0 and evening.look(at(TUESDAY, "08:00")) == 0 and not went_up(haifa, MONDAY)
    assert put("admin@haifa", at="20:00", on=True).status_code == 200
    with db.pool().connection() as c:  # switched on on Tuesday at noon
        c.execute("alter table reports.evening disable trigger mark_change")
        c.execute("update reports.evening set changed_at = %s", (at(TUESDAY, "12:00"),))
        c.execute("alter table reports.evening enable trigger mark_change")
    assert evening.look(at(TUESDAY, "12:10")) == 0 and not went_up(haifa, MONDAY), "what was switched off on Monday does not come on Tuesday"
    assert evening.look(at(TUESDAY, "19:50")) == 0 and evening.look(at(TUESDAY, "20:10")) > 0 and went_up(haifa, TUESDAY)


def test_every_school_has_its_own_clock(week, haifa, bergen):
    week(MONDAY), week(MONDAY, who=bergen, zone="Europe/Oslo")
    assert evening.look(at(MONDAY, "18:10")) > 0
    assert went_up(haifa, MONDAY) and not went_up(bergen, MONDAY), "in Bergen it is ten past five"
    assert evening.look(at(MONDAY, "18:10", "Europe/Oslo")) > 0 and went_up(bergen, MONDAY)


def test_a_weekend_lies_between_but_no_school_day(week, haifa):
    week(WEDNESDAY)
    later = WEDNESDAY + timedelta(days=5)  # the next Monday: Thursday to Sunday have no lessons in the timetable
    assert evening.look(at(later, "07:00")) > 0 and went_up(haifa, WEDNESDAY)
    week(MONDAY)
    assert evening.look(at(WEDNESDAY + timedelta(days=1), "07:00")) == 0 and not went_up(haifa, MONDAY), "a school day has gone by: the page would be old"


def test_no_lesson_no_page_and_the_log_says_by_itself(client, as_, week, haifa):
    lines = lambda: [x for x in client.get("/safety/log?what=report.evening_made", headers=as_("admin@haifa")).json()["rows"] if x["target"] == MONDAY.isoformat()]  # noqa: E731
    week(MONDAY, state="planned"), week(MONDAY, "12:00", state="running")
    assert evening.look(at(MONDAY, "18:10")) == 0 and not went_up(haifa, MONDAY), "planned or still running is not a day that was taught"
    week(MONDAY, "10:00")
    assert evening.look(at(MONDAY, "18:20")) > 0 and evening.look(at(MONDAY, "18:30")) == 0
    with db.school(haifa) as c:
        made = c.execute("select person_id::text as who, detail from core.audit where what = 'report.evening_made' and target = %s order by n desc", (MONDAY.isoformat(),)).fetchall()
    assert made[0]["who"] == evening.ITSELF and made[0]["detail"] == {"n": 1}


def test_what_was_sent_by_hand_stays_and_its_page_is_there(client, as_, week, haifa):
    day = MONDAY - timedelta(days=139)  # 15 December 2026
    week(day)
    assert client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": str(day), "level": "teacher", "note": "Two were ill."}).status_code == 200
    evening.look(at(day, "18:10"))
    with db.school(haifa) as c:
        assert evening.waiting(c, haifa) == 1, "he hears of it in the evening like everybody"
        c.execute("update reports.evening set is_on = false")
        c.execute("insert into reports.evening (school_id, is_on) values (%s, false) on conflict (school_id) do nothing", (haifa.school_id,))
        assert evening.waiting(c, haifa) == 0, "but not when the office has switched the evening off"
        c.rollback()
    page = read(client, as_, "teacher@haifa", f"?on={day}")["page"]
    assert page and not page["by_itself"]
    with db.school(haifa) as c:
        assert c.execute("select note, by_itself from reports.sent where day = %s and level = 'teacher'", (day,)).fetchall() == [{"note": "Two were ill.", "by_itself": False}]


def test_a_fault_in_one_school_does_not_stop_the_others(monkeypatch, week, haifa, bergen):
    week(MONDAY), week(MONDAY, who=bergen, zone="Europe/Oslo")
    real = evening.school
    monkeypatch.setattr(evening, "school", lambda id, now: 1 / 0 if id == haifa.school_id else real(id, now))
    assert evening.look(at(MONDAY, "19:30")) > 0 and went_up(bergen, MONDAY) and not went_up(haifa, MONDAY)


def test_what_is_left_of_a_lesson_only_its_own_teacher_hears(week, haifa, bergen):
    """The offer of module 2: another teacher, a class that is not his (any more), a lesson that still runs, another school: nothing."""
    from school.modules.classroom.offers import left_over
    karim = by_email("teacher2@haifa.example")
    mine, running, not_his = week(MONDAY), week(MONDAY, "11:00", state="running"), week(MONDAY, "12:00", who=karim, name="8A")
    with db.school(haifa) as c:
        for n, s in enumerate((mine, running, not_his)):
            c.execute("insert into classroom.run (school_id, session_id, code, position) values (%s, %s, %s, %s)", (haifa.school_id, s, f"EVEN2{n}", 1e6))
            c.execute("insert into classroom.question (school_id, session_id, way, text, picture, state) values (%s, %s, 'picture', '', 'help', 'waiting')", (haifa.school_id, s))
    with db.school(haifa) as c:
        got = left_over(c, haifa, [mine, running, not_his])
        assert list(got) == [mine] and got[mine]["steps"] == got[mine]["of"] > 0, "only his own one that is over, and that one was said to its end"
        assert [bool(q["text"]) and q["who"] == "" for q in got[mine]["questions"]] == [True], "a picture has its words, and who asked at the big screen has no name"
    with db.school(karim) as c:
        assert left_over(c, karim, [mine, running, not_his]) == {}, "8A is not his class, though he once led a lesson there"
    with db.school(bergen) as c:
        assert left_over(c, bergen, [mine, running, not_his]) == {}
