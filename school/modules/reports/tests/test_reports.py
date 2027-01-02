"""Module 6: every answer counts once, the numbers of a report equal the stored answers of exactly what it names, each level of the day adds up the
one below, a student who left counts for his time, and nobody sees what is not his: the wrong role, the wrong class, the wrong school, and the trustee
never one child, also not as the difference of two of his numbers."""
from __future__ import annotations

import hashlib
import io
import itertools
import json
import uuid
import zipfile
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from xml.etree import ElementTree

import psycopg
import pytest

from school import db, demo, events
from school.modules.reports import count, offers, xlsx
from school.modules.reports.term import MARK, term
from school.people import Person, by_email
from school.settings import REPO


@pytest.fixture(scope="module")
def made(haifa):
    """A practice term of four weeks in Haifa: both classes, their timetable, invented answers. Taken away again afterwards, with all its events."""
    begun = datetime.now(UTC)
    _forget_kept_days(haifa)
    with db.school(haifa) as c:
        ids = term(c, haifa.school_id, weeks=4, seed=6)
        _at_home(c, haifa)
    yield ids
    with db.pool().connection() as c:  # the owner of the tables: events may only grow for the service, so the owner takes the practice term away
        c.execute("""delete from core.event where school_id = %s and (session_id = any(%s::uuid[]) or data->>'homework' like %s
                     or (session_id is null and data->>'question' like %s))""", (haifa.school_id, ids, f"{MARK}%", f"{MARK}%"))
        c.execute("delete from core.session where id = any(%s::uuid[])", (ids,))
        c.execute("delete from reports.sent where school_id = %s", (haifa.school_id,))
        c.execute("delete from reports.trustee_day where school_id = %s", (haifa.school_id,))
        c.execute("delete from core.tombstone where school_id = %s and at >= %s and of_table in ('core.event', 'core.session', 'reports.sent', 'reports.trustee_day')",
                  (haifa.school_id, begun))


def _at_home(c: psycopg.Connection, haifa) -> None:
    """Quizzes at home, outside a lesson (module 5): each student of 8A answers two questions of a quiz given to 8A, each of 8B one of a quiz given
    to 8B, and each of 8A one question he practised for himself, without a class. Each has a topic of its own, so that a report shows where it went."""
    maths = c.execute("select id::text as id from core.subject where code = 'maths'").fetchone()["id"]
    for k in c.execute("select id::text as id, name from core.class where name in ('8A', '8B')").fetchall():
        quiz, n = str(uuid.uuid4()), 2 if k["name"] == "8A" else 1
        for p in c.execute("select person_id::text as id from core.class_student where class_id = %s", (k["id"],)).fetchall():
            for q in range(n):
                events.record(c, haifa, "answer.given", person=p["id"], data={"question": f"{MARK}home-{k['name']}-{q}", "topic": f"home.only_{k['name'].lower()}",
                                                                              "right": q == 0, "points": int(q == 0), "of": 1, "way": "text", "quiz": quiz, "class": k["id"], "subject": maths})
            if k["name"] == "8A":
                events.record(c, haifa, "answer.given", person=p["id"], data={"question": f"{MARK}home-own", "topic": "home.own", "right": True, "points": 1, "of": 1,
                                                                              "way": "text", "subject": maths})


def _forget_kept_days(haifa) -> None:
    """The trustee's days are kept as first seen: a test that makes lessons on a day starts from a day nobody has seen yet. Its tombstones go at the end."""
    with db.pool().connection() as c:
        c.execute("delete from reports.trustee_day where school_id = %s", (haifa.school_id,))


def ids_of(client, as_, who: str) -> dict:
    return client.get("/reports/mine", headers=as_(who)).json()


def a_class(client, as_, who: str, name: str) -> str:
    return next(k["id"] for k in ids_of(client, as_, who)["classes"] if k["name"] == name)


def test_one_answer_counts_once_also_when_it_comes_twice(haifa):
    """The same event twice is stored once; the same question in the same lesson again (a box that sends after a broken line) counts with its last answer."""
    me = by_email("teacher@haifa.example")
    with db.school(me) as c:
        student = c.execute("select person_id::text as id from core.class_student x join core.class k on k.id = x.class_id where k.name = '8A' order by seat limit 1").fetchone()["id"]
        session = c.execute("select id::text as id from core.session order by started_at limit 1").fetchone()["id"]
        before = count.tally(count.answers(c, [student]))
        same = "0190f000-0000-7000-8000-00000000abcd"
        for _ in range(2):
            events.record(c, me, "answer.given", person=student, session=session, id=same, at="2026-12-01T09:00:00+00:00",
                          data={"question": "twice-1", "topic": "equations.balance", "right": False, "points": 0, "of": 1, "way": "text"})
        events.record(c, me, "answer.given", person=student, session=session, at="2026-12-01T09:01:00+00:00",
                      data={"question": "twice-1", "topic": "equations.balance", "right": True, "points": 1, "of": 1, "way": "text"})
        assert c.execute("select count(*) as n from core.event where id = %s", (same,)).fetchone()["n"] == 1
        after = count.tally(count.answers(c, [student]))
        assert after["answers"] == before["answers"] + 1 and after["right"] == before["right"] + 1, "only the last answer to the same question counts"
        assert count.answers(c, [student]) == count.answers(c, [student]), "counting again from zero gives the same"
        c.rollback()


def test_a_lesson_counts_when_it_has_ended_and_an_answer_on_paper_waits_for_nobody_here(client, as_, made, haifa):
    """A lesson that still runs lowers no attendance and brings no answer into a report; when it has ended it counts. An answer on paper without a mark is named
    as that, never as work of the teacher that no page of his shows. Homework: no number where none was given."""
    group = a_class(client, as_, "teacher@haifa", "8A")
    totals = lambda: client.get(f"/reports/class/{group}", headers=as_("teacher@haifa")).json()["totals"]  # noqa: E731
    before = totals()
    assert before["homework"] > 0 and before["paper"] == 0
    with db.school(haifa) as c:
        student, maths = (c.execute(sql).fetchone()["id"] for sql in ("select person_id::text as id from core.class_student x join core.class k on k.id = x.class_id where k.name = '8A' order by seat limit 1",
                                                                      "select id::text as id from core.subject where code = 'maths'"))
        s = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at)
                             values (%s, %s, %s, %s, 'running', now(), now()) returning id""", (haifa.school_id, group, maths, haifa.id)).fetchone()["id"])
        made.append(s)  # taken away with the practice term
        events.record(c, haifa, "student.joined", session=s, person=student, data={"way": "code"})
        events.record(c, haifa, "answer.given", session=s, person=student, data={"question": f"{MARK}running", "topic": "equations.balance", "right": True, "points": 1, "of": 1, "way": "text"})
        events.record(c, haifa, "question.asked", session=s, person=student, data={"way": "text", "text": "Practice question", "answered": "yes"})
    assert totals() == before, "it still runs"
    with db.school(haifa) as c:
        c.execute("update core.session set state = 'ended', ended_at = now() where id = %s", (s,))
    after = totals()
    assert (after["held"], after["present"], after["answers"], after["questions"]) == tuple(before[k] + 1 for k in ("held", "present", "answers", "questions"))
    with db.school(haifa) as c:
        for n in range(2):
            events.record(c, haifa, "answer.given", person=student, data={"question": f"{MARK}paper-{n}", "topic": "equations.balance", "right": None, "points": None, "of": 1, "way": "paper",
                                                                          "quiz": "Maths quiz on paper", "class": group, "subject": maths})
    t = totals()
    assert (t["paper"], t["waiting"], t["answers"]) == (after["paper"] + 2, after["waiting"], after["answers"] + 2)
    assert t["answers"] == t["right"] + t["wrong"] + t["waiting"] + t["paper"]
    own = client.get(f"/reports/student/{student}", headers=as_("teacher@haifa")).json()["totals"]
    assert own["paper"] == 2
    long_ago = client.get(f"/reports/class/{group}?until=2020-01-01", headers=as_("teacher@haifa")).json()["totals"]
    assert long_ago["homework"] is None and long_ago["held"] == 0, "nothing was given then: no number"
    for path in (f"class?id={group}&until=2020-01-01", f"student?id={student}&until=2020-01-01"):
        assert client.get(f"/reports/excel/{path}", headers=as_("teacher@haifa")).status_code == 200, "the file for Excel leaves the number out too"


def test_the_rule_of_a_level():
    row = lambda n, right: {"at": datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=n), "id": str(n), "right": right}  # noqa: E731
    assert count.level([row(i, True) for i in range(4)]) is None, "fewer than five: too few to say"
    assert count.level([row(i, i % 2 == 0) for i in range(5)]) == 0.6
    assert count.level([row(i, i >= 4) for i in range(14)]) == 1.0, "only the last ten count"
    assert count.level([row(i, None) for i in range(9)]) is None, "not marked: not counted"
    assert [count.word(x) for x in (None, 0.9, 0.6, 0.2)] == ["too_few", "sure", "on_the_way", "more_practice"]


def test_the_numbers_of_a_report_equal_the_stored_answers(client, as_, made, haifa):
    """A class counts the answers in its lessons and those to the quizzes its teachers gave it at home: lessons + at home = its total. Its row of a
    student is the total of the student's own report without the practice he did for himself, which stands only there, named."""
    group = a_class(client, as_, "teacher@haifa", "8A")
    report = client.get(f"/reports/class/{group}", headers=as_("teacher@haifa")).json()
    with db.school(haifa) as c:  # the second way: straight from the events, without count.py; the class of the lesson, or outside a lesson the one the answer names
        # an answer to a quiz: right or wrong only by the mark the teacher gave out (released), its newest; otherwise the right of the event
        mine_ = """select count(*) as answers, count(*) filter (where g.right) as right, count(*) filter (where not g.right) as wrong
                   from core.event e left join core.session s on s.id = e.session_id
                   left join lateral (select case when e.data->>'quiz' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then (
                       select coalesce(m.correct, m.points >= m.out_of) from learning.answer a join learning.quiz z on z.id = a.quiz_id join learning.mark m on m.answer_id = a.id
                       where z.released_at is not null and a.quiz_id::text = e.data->>'quiz' and a.question_id::text = e.data->>'question' and a.person_id = e.person_id
                       order by m.at desc limit 1) else (e.data->>'right')::boolean end as right) g on true
                   where e.kind = 'answer.given' and coalesce(s.class_id::text, e.data->>'class') = %(k)s::text
                     and e.person_id in (select person_id from core.class_student where class_id = %(k)s::uuid)"""
        direct = c.execute(mine_, {"k": group}).fetchone()
        home = c.execute(mine_ + " and e.session_id is null", {"k": group}).fetchone()
        lessons = c.execute("select count(*) as n from core.session where class_id = %s and started_at is not null", (group,)).fetchone()["n"]
    t = report["totals"]
    assert (t["answers"], t["right"], t["wrong"]) == (direct["answers"], direct["right"], direct["wrong"]) and t["answers"] > 42
    assert (report["home"]["answers"], report["home"]["right"]) == (home["answers"], home["right"]) and home["answers"] >= 2 * len(report["students"])
    assert t["held"] == lessons == len(report["lessons"])
    assert sum(s["answers"] for s in report["students"]) == t["answers"] == sum(x["answers"] for x in report["topics"]) == sum(w["answers"] for w in report["weeks"])
    assert sum(x["answers"] for x in report["lessons"]) + report["home"]["answers"] == t["answers"], "lessons + at home = total"
    assert [s["name"] for s in report["students"]] == sorted((s["name"] for s in report["students"]), key=str.casefold), "by name, never a ranking"
    one = report["students"][0]
    mine = client.get(f"/reports/student/{one['id']}", headers=as_("teacher@haifa")).json()
    own = mine["own"]
    assert own["answers"] >= 1 and "home.own" not in {x["code"] for x in report["topics"]}, "practice of his own: only in his own report"
    assert (mine["totals"]["answers"] - own["answers"], mine["totals"]["right"] - own["right"]) == (one["answers"], one["right"])
    assert sum(x["answers"] for x in mine["lessons"]) + mine["home"]["answers"] + own["answers"] == mine["totals"]["answers"]
    assert sum(x["answers"] for s in mine["subjects"] for x in s["topics"]) == mine["totals"]["answers"]
    for s in mine["subjects"]:
        for x in s["topics"]:
            assert (x["level"] is None) == (x["right"] + x["wrong"] < count.TOO_FEW)
    with db.school(haifa) as c:
        assert offers.levels(c, one["id"]) == {x["code"]: {"level": x["level"], "answers": x["right"] + x["wrong"]} for s in mine["subjects"] for x in s["topics"] if x["level"] is not None}
    assert report["rules"]["too_few"] == 5 and report["practice"] is True


def test_subject_and_school_add_up(client, as_, made):
    """The school is the sum of its classes, each exactly its class report (lessons and quizzes at home); the practice of a student's own is in none of them."""
    school = client.get("/reports/school", headers=as_("principal@haifa")).json()
    assert school["totals"]["answers"] == sum(k["answers"] for k in school["classes"]) == sum(s["answers"] for s in school["subjects"])
    for k in school["classes"]:
        alone = client.get(f"/reports/class/{k['id']}", headers=as_("principal@haifa")).json()["totals"]
        assert (k["answers"], k["right"], k["wrong"]) == (alone["answers"], alone["right"], alone["wrong"]), k["name"]
    assert "home.own" not in {x["code"] for x in school["topics"]}
    maths = next(s for s in ids_of(client, as_, "principal@haifa")["subjects"] if s["name"] == "Mathematics")
    subject = client.get(f"/reports/subject/{maths['id']}", headers=as_("principal@haifa")).json()
    assert subject["totals"]["answers"] == sum(k["answers"] for k in subject["classes"]) == school["totals"]["answers"]
    only_mine = client.get(f"/reports/subject/{maths['id']}", headers=as_("teacher2@haifa")).json()
    assert [k["name"] for k in only_mine["classes"]] == ["8B"], "a teacher sees his own classes in a subject"


def test_the_quizzes_at_home_of_a_class_never_go_to_another_class_or_school(client, as_, made):
    """The answers to a quiz at home stand in the class it was given to, its subject and its school, and nowhere else."""
    a, b = (a_class(client, as_, "teacher@haifa", k) for k in ("8A", "8B"))
    topics = lambda report: {x["code"] for x in report["topics"]}  # noqa: E731
    in_a = client.get(f"/reports/class/{a}", headers=as_("teacher@haifa")).json()
    in_b = client.get(f"/reports/class/{b}", headers=as_("teacher2@haifa")).json()
    assert "home.only_8a" in topics(in_a) and not {"home.only_8b", "home.own"} & topics(in_a)
    assert "home.only_8b" in topics(in_b) and not {"home.only_8a", "home.own"} & topics(in_b)
    assert in_b["home"]["answers"] >= len(in_b["students"]) and in_a["home"]["answers"] >= 2 * len(in_a["students"])
    maths = next(s for s in ids_of(client, as_, "teacher2@haifa")["subjects"] if s["name"] == "Mathematics")
    only_b = client.get(f"/reports/subject/{maths['id']}", headers=as_("teacher2@haifa")).json()
    assert "home.only_8b" in topics(only_b) and "home.only_8a" not in topics(only_b), "the teacher of 8B sees in his subject only 8B"
    assert {"home.only_8a", "home.only_8b"} <= topics(client.get("/reports/school", headers=as_("principal@haifa")).json())
    other = client.get("/reports/school", headers=as_("admin@bergen")).json()
    assert not {"home.only_8a", "home.only_8b", "home.own"} & topics(other), "another school"
    for k in other["classes"]:
        assert not {"home.only_8a", "home.only_8b"} & topics(client.get(f"/reports/class/{k['id']}", headers=as_("admin@bergen")).json()), k["name"]


def test_who_sees_whom(client, as_, made):
    own = ids_of(client, as_, "student1@haifa")["students"]
    assert len(own) == 1
    me = own[0]["id"]
    other = a_class(client, as_, "teacher@haifa", "8A")
    eight_b = a_class(client, as_, "teacher@haifa", "8B")
    others = [s["id"] for s in client.get(f"/reports/class/{eight_b}", headers=as_("teacher@haifa")).json()["students"]]
    assert client.get(f"/reports/student/{me}", headers=as_("student1@haifa")).status_code == 200
    assert client.get(f"/reports/student/{others[0]}", headers=as_("student1@haifa")).status_code == 404, "another student"
    assert client.get(f"/reports/student/{me}", headers=as_("parent@haifa")).status_code == 200, "the own child"
    assert client.get(f"/reports/student/{others[0]}", headers=as_("parent@haifa")).status_code == 404, "another child"
    assert client.get(f"/reports/student/{me}", headers=as_("teacher2@haifa")).status_code == 404, "a teacher of another class"
    assert client.get(f"/reports/class/{other}", headers=as_("teacher2@haifa")).status_code == 404, "another class"
    assert client.get(f"/reports/class/{other}", headers=as_("teacher@bergen")).status_code == 404, "another school"
    assert client.get(f"/reports/student/{me}", headers=as_("admin@bergen")).status_code == 404, "another school"
    assert client.get(f"/reports/class/{other}", headers=as_("student1@haifa")).status_code == 403, "the wrong role"
    assert client.get("/reports/school", headers=as_("teacher@haifa")).status_code == 403
    assert client.get("/reports/trustee", headers=as_("parent@haifa")).status_code == 403, "a parent is no trustee"
    assert client.get("/reports/mine").status_code == 401
    assert client.get("/reports/mine", headers=as_("platform@uavatar")).status_code == 403, "UAvatar's own people see no child"
    assert client.get(f"/reports/student/{me}?since=2026-12-10&until=2026-12-01", headers=as_("student1@haifa")).json()["code"] == "wrong_period"


def test_the_trustee_sees_totals_only(client, as_, made, haifa):
    me = ids_of(client, as_, "trustee@haifa")
    assert me["trustee"] and not me["students"] and not me["classes"] and me["days"] == ["trustee"]
    a = a_class(client, as_, "teacher@haifa", "8A")
    student = ids_of(client, as_, "student1@haifa")["students"][0]["id"]
    assert client.get(f"/reports/student/{student}", headers=as_("trustee@haifa")).status_code == 404
    assert client.get(f"/reports/class/{a}", headers=as_("trustee@haifa")).status_code == 403
    assert client.get("/reports/day?level=school", headers=as_("trustee@haifa")).status_code == 403
    got = client.get("/reports/trustee", headers=as_("trustee@haifa"))
    report = got.json()
    with db.school(haifa) as c:
        people = c.execute("select id::text as id, uid, given_name, family_name from core.person where kind = 'student'").fetchall()
    for p in people:
        for secret in (p["id"], p["uid"], p["given_name"], p["family_name"]):
            assert secret not in got.text, secret
    assert report["totals"]["shown"] and report["totals"]["students"] == 12, "twelve students answered: the school total is shown"
    assert all(not k["shown"] and "answers" not in k for k in report["classes"]), "8 and 4 students: fewer than ten, not shown"
    assert all(k["students"] < 10 for k in report["classes"])
    file = client.get("/reports/excel/trustee?language=he", headers=as_("trustee@haifa"))
    text = json.dumps(xlsx.read(file.content), ensure_ascii=False)
    assert file.status_code == 200 and "פחות מ־10" in text
    for p in people:
        assert p["given_name"] not in text and p["uid"] not in text


def test_each_level_of_the_day_adds_up_the_one_below(client, as_, made):
    monday = next(d for d in (date.today() - timedelta(days=n) for n in range(3, 30)) if d.isoweekday() == 1)
    day = lambda who, level: client.get(f"/reports/day?on={monday}&level={level}", headers=as_(who)).json()  # noqa: E731
    first, second = day("teacher@haifa", "teacher"), day("teacher2@haifa", "teacher")
    in_charge, school, trustee = day("teacher@haifa", "class"), day("principal@haifa", "school"), day("principal@haifa", "trustee")
    assert first["totals"]["lessons"] >= 1 and second["totals"]["lessons"] >= 1
    keys = ("enrolled", "present", "answers", "right", "wrong", "hands", "questions")
    by_id = {x["id"]: x for x in school["lessons"]}
    for below in (first, second, in_charge):  # a lesson counts the same on every level
        for x in below["lessons"]:
            assert all(x[k] == by_id[x["id"]][k] for k in keys), x["id"]
        for k in keys:
            assert below["totals"][k] == sum(x[k] for x in below["lessons"]), k
    for k in keys:
        assert school["totals"][k] == sum(g[k] for g in school["classes"]) == sum(x[k] for x in school["lessons"]), k
    if {x["id"] for x in first["lessons"] + second["lessons"]} == set(by_id):
        assert all(first["totals"][k] + second["totals"][k] == school["totals"][k] for k in keys)
    if trustee["totals"]["shown"]:
        assert all(trustee["totals"][k] == school["totals"][k] for k in ("lessons", "present", "answers", "right"))
    assert "missing" in first["lessons"][0] and all("missing" not in x for x in school["lessons"]), "the principal sees no names of who was missing"
    assert "lessons" not in trustee and all(set(k) <= {"name", "shown", "lessons", "counted", "expected", "present", "answers", "right", "wrong", "share", "attendance"}
                                            for k in trustee["classes"])
    assert client.get(f"/reports/day?on={monday}&level=class", headers=as_("teacher2@haifa")).status_code == 403, "not in charge of a class"
    assert client.get(f"/reports/day?on={monday}&level=teacher", headers=as_("parent@haifa")).status_code == 403
    assert client.get(f"/reports/day?on={monday}&level=teacher", headers=as_("student1@haifa")).status_code == 403


def test_the_report_of_the_day_goes_up(client, as_, made):
    monday = next(d for d in (date.today() - timedelta(days=n) for n in range(3, 30)) if d.isoweekday() == 1)
    sent = client.post("/reports/day/send", headers=as_("teacher2@haifa"), json={"on": str(monday), "level": "teacher", "note": "8B worked well."})
    assert sent.status_code == 200 and sent.json()["sent"]["mine"]["note"] == "8B worked well."
    above = client.get(f"/reports/day?on={monday}&level=class", headers=as_("teacher@haifa")).json()["sent"]
    assert above["below"] == [{"name": "Karim Mansour", "at": above["below"][0]["at"], "note": "8B worked well."}] and above["waiting_for"] == ["Dana Levi"]
    client.post("/reports/day/send", headers=as_("principal@haifa"), json={"on": str(monday), "level": "school", "note": "Noam was ill."})
    top = client.get(f"/reports/day?on={monday}&level=trustee", headers=as_("trustee@haifa"))
    assert top.status_code == 200 and "Noam" not in top.text and "note" not in top.json()["sent"]["below"][0], "the trustee never gets a note"
    assert client.post("/reports/day/send", headers=as_("teacher2@haifa"), json={"on": str(monday), "level": "class", "note": ""}).status_code == 403
    assert client.post("/reports/day/send", headers=as_("trustee@haifa"), json={"on": str(monday), "level": "school"}).status_code == 403
    future = client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": str(date.today() + timedelta(days=3)), "level": "teacher"})
    assert future.status_code == 422 and future.json()["code"] == "future_day"
    empty = client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": "1900-01-01", "level": "teacher"})
    assert empty.status_code == 422 and empty.json()["code"] == "no_lessons", "a day without a lesson is not sent"
    principal = client.get(f"/reports/day?on={monday}&level=school", headers=as_("principal@haifa")).json()["sent"]
    assert principal["waiting_for"] == ["Dana Levi"], "the principal waits for the class teacher in charge, at her level"
    client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": str(monday), "level": "class", "note": "A good day."})
    principal = client.get(f"/reports/day?on={monday}&level=school", headers=as_("principal@haifa")).json()["sent"]
    assert principal["waiting_for"] == [] and [b["note"] for b in principal["below"]] == ["A good day."]
    long = client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": str(monday), "level": "teacher", "note": "x" * 1001})
    assert long.status_code == 422


def test_excel_holds_the_same_numbers_and_goes_into_the_log(client, as_, made, haifa):
    group = a_class(client, as_, "teacher@haifa", "8A")
    report = client.get(f"/reports/class/{group}", headers=as_("teacher@haifa")).json()
    file = client.get(f"/reports/excel/class?id={group}&language=ar", headers=as_("teacher@haifa"))
    assert file.status_code == 200 and file.headers["content-type"].startswith("application/vnd.openxmlformats")
    sheets = xlsx.read(file.content)
    students = sheets["الطلاب"]
    assert [r[0] for r in students[1:]] == [s["name"] for s in report["students"]]
    assert [int(r[3]) for r in students[1:]] == [s["answers"] for s in report["students"]]
    import zipfile, io  # noqa: E401
    assert b'rightToLeft="1"' in zipfile.ZipFile(io.BytesIO(file.content)).read("xl/worksheets/sheet1.xml")
    with db.school(haifa) as c:
        whats = Counter(r["what"] for r in c.execute("select what from core.audit where target = %s", (group,)).fetchall())
    assert whats["report.exported"] >= 1 and whats["report.read"] >= 1
    assert client.get("/reports/excel/class", headers=as_("teacher@haifa")).status_code == 422
    assert client.get(f"/reports/excel/class?id={group}", headers=as_("teacher2@haifa")).status_code == 404
    assert client.get(f"/reports/excel/school", headers=as_("teacher@haifa")).status_code == 403
    assert client.get(f"/reports/excel/class?id={group}", headers=as_("student1@haifa")).status_code == 403


def test_a_text_that_looks_like_a_formula_stays_text():
    content = xlsx.workbook([("A", [["name"], ["=HYPERLINK(\"x\")"], ["<b>&"], ["a\uffffb\ufffe\ud800c\x01"]])])
    assert xlsx.read(content)["A"] == [["name"], ["=HYPERLINK(\"x\")"], ["<b>&"], ["abc"]], "signs that XML does not allow are left out"
    import zipfile, io  # noqa: E401
    assert b"<f>" not in zipfile.ZipFile(io.BytesIO(content)).read("xl/worksheets/sheet1.xml")


def test_the_practice_term_is_always_the_same(haifa):
    with db.school(haifa) as c:
        first = term(c, haifa.school_id, weeks=1, seed=3)
        a = c.execute("select count(*) as n, count(*) filter (where data->>'right' = 'true') as r from core.event where session_id = any(%s::uuid[])", (first,)).fetchone()
        c.rollback()
    with db.school(haifa) as c:
        again = term(c, haifa.school_id, weeks=1, seed=3)
        b = c.execute("select count(*) as n, count(*) filter (where data->>'right' = 'true') as r from core.event where session_id = any(%s::uuid[])", (again,)).fetchone()
        c.rollback()
    assert a == b and a["n"] > 0


def test_pdf_through_the_browser_of_this_pc():
    made = offers.pdf("<h1>Report</h1><p>שלום مرحبا</p><script>document.body.textContent = 'changed by a script'</script>")
    if offers.browser() is None:
        assert made is None, "no browser: the page prints"
        return
    import io
    from pypdf import PdfReader
    assert made and made.startswith(b"%PDF")
    page = PdfReader(io.BytesIO(made)).pages[0]
    assert "Report" in page.extract_text() and "changed" not in page.extract_text(), "no script runs"
    assert round(float(page.mediabox.width) / 72 * 25.4) == 210 and round(float(page.mediabox.height) / 72 * 25.4) == 297, "A4"


def test_the_demo_stays_as_it_is(haifa):
    """The practice term of the tests is taken away again: the small practice school keeps its 42 answers for the others."""
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.event where kind = 'answer.given'").fetchone()["n"] >= 42
    assert demo.TOPICS == [t["code"] for t in count.PRACTICE_TOPICS]
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("delete from core.event where kind = 'answer.given'")


# --- the trustee: no number of his, and no difference of two of them, stands for fewer than ten students ---

def _sums(c, sessions: list[str]) -> dict[str, dict]:
    """Straight from the events, per lesson: answers, right, wrong, who was there, and everybody who took part."""
    rows = c.execute("""select s.id::text as id,
                               (select count(*) from core.event e where e.session_id = s.id and e.kind = 'answer.given') as answers,
                               (select count(*) from core.event e where e.session_id = s.id and e.kind = 'answer.given' and e.data->>'right' = 'true') as right,
                               (select count(*) from core.event e where e.session_id = s.id and e.kind = 'answer.given' and e.data->>'right' = 'false') as wrong,
                               (select count(distinct e.person_id) from core.event e where e.session_id = s.id and e.kind = 'student.joined') as present,
                               array(select distinct e.person_id::text from core.event e where e.session_id = s.id and e.kind in ('answer.given', 'student.joined')) as people
                        from core.session s where s.id = any(%s::uuid[])""", (sessions,)).fetchall()
    return {r["id"]: r for r in rows}


KEYS = ("answers", "right", "wrong", "present")


def _behind(c, sessions: list[str], rest: dict) -> list[set]:
    """The attacker: every set of lessons of the day whose numbers give exactly this rest, and the students behind each."""
    per = _sums(c, sessions)
    found = []
    for n in range(1, len(sessions) + 1):
        for some in itertools.combinations(sessions, n):
            if all(sum(per[s][k] for s in some) == rest[k] for k in KEYS):
                found.append(set().union(*(set(per[s]["people"]) for s in some)))
    return found


def _rest(total: dict, parts: list[dict]) -> dict:
    return {k: total.get(k, 0) - sum(x[k] for x in parts if x.get("shown")) for k in KEYS}


@pytest.fixture
def big_and_small(haifa):
    """Practice only, a day long before the term: a class 9T of eleven invented students with two lessons of Mathematics and one of Science that only
    one of them came to, and a class 9S of one student with one lesson. Taken away again afterwards."""
    begun, on = datetime.now(UTC), date.today() - timedelta(days=60)
    teacher = by_email("teacher@haifa.example")
    me = Person(teacher.id, "", "", frozenset({"teacher"}), teacher.school_id)
    _forget_kept_days(haifa)
    with db.school(haifa) as c:
        year = c.execute("select year_id::text as y from core.class limit 1").fetchone()["y"]
        students = [r["id"] for r in c.execute("select id::text as id from core.person where kind = 'student' and left_on is null order by given_name, id").fetchall()]
        subjects = {r["name"]: r["id"] for r in c.execute("select id::text as id, name from core.subject").fetchall()}
        big, small = (str(c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, 9, %s) returning id", (haifa.school_id, year, name)).fetchone()["id"])
                      for name in ("9T", "9S"))
        for k, group in ((big, students[:11]), (small, students[11:12])):
            for p in group:
                c.execute("insert into core.class_student (class_id, person_id, school_id, seat) values (%s, %s, %s, '')", (k, p, haifa.school_id))

        def lesson(klass: str, subject: str, hour: int, who: list[str], answers: int) -> str:
            start = datetime.combine(on, time(hour), tzinfo=UTC)
            s = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at, ended_at)
                                 values (%s, %s, %s, %s, 'ended', %s, %s, %s) returning id""", (haifa.school_id, klass, subjects[subject], teacher.id, start, start, start + timedelta(minutes=45))).fetchone()["id"])
            for n, p in enumerate(who):
                events.record(c, me, "student.joined", session=s, person=p, data={"way": "seat"}, at=(start + timedelta(minutes=1)).isoformat())
                for q in range(answers):
                    right = (n + q + hour) % 3 != 0
                    events.record(c, me, "answer.given", session=s, person=p, at=(start + timedelta(minutes=5 + q)).isoformat(),
                                  data={"question": f"guard-{q}", "topic": "equations.one_step", "right": right, "points": int(right), "of": 1, "way": "text"})
            return s

        lessons = [lesson(big, "Mathematics", 7, students[:11], 2), lesson(big, "Mathematics", 9, students[:11], 3),
                   lesson(small, "Mathematics", 11, students[11:12], 3), lesson(big, "Science", 12, students[:1], 2)]
    yield {"on": on, "lessons": lessons, "classes": [big, small], "me": me, "students": students}
    with db.pool().connection() as c:
        made = [r["id"] for r in c.execute("select id::text as id from core.session where class_id = any(%s::uuid[]) or started_at::date = %s", ([big, small], on - timedelta(days=1))).fetchall()]
        c.execute("delete from core.event where session_id = any(%s::uuid[]) or data->>'question' like 'guard-%%'", (made,))
        c.execute("delete from core.session where id = any(%s::uuid[])", (made,))
        c.execute("delete from core.class_student where class_id = any(%s::uuid[])", ([big, small],))
        c.execute("delete from core.class where id = any(%s::uuid[])", ([big, small],))
        c.execute("delete from reports.trustee_day where school_id = %s", (haifa.school_id,))
        c.execute("""delete from core.tombstone where school_id = %s and at >= %s
                     and of_table in ('core.event', 'core.session', 'core.class_student', 'core.class', 'reports.trustee_day')""", (haifa.school_id, begun))


def test_the_trustee_cannot_work_out_a_small_class_or_subject(client, as_, big_and_small, haifa):
    """Ways b and c: the school minus the classes that are shown, the school minus the subjects that are shown."""
    on = big_and_small["on"]
    report = client.get(f"/reports/trustee?since={on}&until={on}", headers=as_("trustee@haifa")).json()
    t = report["totals"]
    by = {k["name"]: k for k in report["classes"]}
    assert t["shown"] and by["9T"]["shown"] and not by["9S"]["shown"] and "answers" not in by["9S"], "a class of one is never shown"
    assert not next(x for x in report["subjects"] if x["name"] == "Science")["shown"], "a subject of one is never shown"
    with db.school(haifa) as c:
        everything = _sums(c, big_and_small["lessons"])
        assert t["answers"] == sum(x["answers"] for x in everything.values()), "all four lessons stand behind the total of the day"
        for parts in (report["classes"], report["subjects"]):
            rest = _rest(t, parts)
            assert all(v >= 0 for v in rest.values())
            if any(rest.values()):
                behind = _behind(c, big_and_small["lessons"], rest)
                assert behind and all(len(p) >= count.SMALLEST_GROUP for p in behind), (rest, [len(p) for p in behind])


def test_the_trustee_cannot_work_out_a_small_class_of_one_day(client, as_, big_and_small, haifa):
    """Way d: the report of the day minus the classes that are shown."""
    on = big_and_small["on"]
    day = client.get(f"/reports/day?level=trustee&on={on}", headers=as_("trustee@haifa")).json()
    assert day["totals"]["shown"] and "lessons" not in day
    by = {k["name"]: k for k in day["classes"]}
    assert not by["9S"]["shown"] and set(by["9S"]) == {"name", "lessons", "shown"}
    with db.school(haifa) as c:
        rest = _rest(day["totals"], day["classes"])
        if any(rest.values()):
            behind = _behind(c, big_and_small["lessons"], rest)
            assert behind and all(len(p) >= count.SMALLEST_GROUP for p in behind), (rest, [len(p) for p in behind])
    today = client.get(f"/reports/day?level=trustee&on={date.today() + timedelta(days=1)}", headers=as_("trustee@haifa"))
    assert today.status_code == 422 and today.json()["code"] == "day_not_ended", "the trustee sees only a day that is over"


def test_two_periods_of_the_trustee_never_single_out_a_child(client, as_, made, big_and_small, haifa):
    """Way a: the totals up to one day minus the totals up to the day before, for every day; a child alone outside a lesson, or alone in a lesson on a
    day without others, changes nothing the trustee sees."""
    def totals(until: date | None = None) -> dict:
        t = client.get(f"/reports/trustee{f'?until={until}' if until else ''}", headers=as_("trustee@haifa")).json()["totals"]
        return {k: t.get(k, 0) for k in KEYS}

    before = totals()
    me, on, students = big_and_small["me"], big_and_small["on"], big_and_small["students"]
    with db.school(haifa) as c:
        for n, right in enumerate([True, False, False]):  # a make-up at home, two days ago
            events.record(c, me, "answer.given", person=students[7], at=datetime.combine(date.today() - timedelta(days=2), time(15, n), tzinfo=UTC).isoformat(),
                          data={"question": f"guard-home-{n}", "topic": "equations.two_step", "right": right, "points": int(right), "of": 1, "way": "text"})
        lone = on - timedelta(days=1)
        start = datetime.combine(lone, time(9), tzinfo=UTC)
        s = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at, ended_at)
                             values (%s, %s, (select id from core.subject order by name limit 1), %s, 'ended', %s, %s, %s) returning id""",
                          (haifa.school_id, big_and_small["classes"][1], me.id, start, start, start)).fetchone()["id"])
        events.record(c, me, "student.joined", session=s, person=students[11], data={"way": "seat"}, at=start.isoformat())
        events.record(c, me, "answer.given", session=s, person=students[11], at=start.isoformat(),
                      data={"question": "guard-lone", "topic": "equations.one_step", "right": False, "points": 0, "of": 1, "way": "text"})
        days = [r["d"] for r in c.execute("""select distinct (started_at at time zone %s)::date as d from core.session where started_at is not null order by 1""", (count.zone(c),)).fetchall()]
        zone = count.zone(c)
    assert totals() == before, "one child outside a lesson, and a lesson of one child alone on its day, change nothing"
    with db.school(haifa) as c:
        for d in (d for d in days if d < date.today()):
            rest = {k: a - b for (k, a), b in zip(totals(d).items(), totals(d - timedelta(days=1)).values())}
            if any(rest.values()):
                students_of_day = c.execute("""select count(distinct e.person_id) as n from core.event e join core.session s on s.id = e.session_id
                                               where e.kind in ('answer.given', 'student.joined') and (s.started_at at time zone %s)::date = %s""", (zone, d)).fetchone()["n"]
                assert students_of_day >= count.SMALLEST_GROUP, (d, rest)


def test_a_late_mark_or_a_late_answer_never_changes_what_the_trustee_saw(client, as_, made, haifa):
    """Way a over time (review round 2): the same figure read twice must not show one child's answer turning from wrong to right. A wrong answer of a past
    lesson marked again later, and an answer that comes in later from a classroom box: the principal sees both, the trustee's figures of that day stay."""
    begun = datetime.now(UTC)
    with db.school(haifa) as c:
        zone = count.zone(c)
        wrongs = c.execute("""select distinct on (day) * from (select e.session_id::text as session, e.person_id::text as person, e.at, e.data, (e.at at time zone %s)::date as day
                              from core.event e where e.kind = 'answer.given' and e.session_id = any(%s::uuid[]) and e.data->>'right' = 'false') x
                              where day < (now() at time zone %s)::date order by day desc, at""", (zone, made, zone)).fetchall()

    def seen(on: date) -> tuple[dict, dict]:
        return (client.get(f"/reports/trustee?since={on}&until={on}", headers=as_("trustee@haifa")).json()["totals"],
                client.get(f"/reports/day?level=trustee&on={on}", headers=as_("trustee@haifa")).json()["totals"])

    def principal(on: date) -> dict:
        return client.get(f"/reports/day?level=school&on={on}", headers=as_("principal@haifa")).json()["totals"]

    wrong = next(w for w in sorted(wrongs, key=lambda w: w["day"], reverse=True) if seen(w["day"])[0]["shown"])
    on = wrong["day"]
    before, school = seen(on), principal(on)
    teacher = by_email("teacher@haifa.example")
    me = Person(teacher.id, "", "", frozenset({"teacher"}), teacher.school_id)
    with db.school(haifa) as c:
        late = [events.record(c, me, "answer.given", session=wrong["session"], person=wrong["person"], at=(wrong["at"] + timedelta(minutes=1)).isoformat(),
                              data={**wrong["data"], "right": True, "points": 1}),  # the same question marked again, today, for that day
                events.record(c, me, "answer.given", session=wrong["session"], person=wrong["person"], at=(wrong["at"] + timedelta(minutes=2)).isoformat(),
                              id=str(uuid.uuid4()), data={**wrong["data"], "question": "late-from-the-box", "right": False, "points": 0})]
    try:
        now = principal(on)
        assert (now["answers"], now["right"], now["wrong"]) == (school["answers"] + 1, school["right"] + 1, school["wrong"]), "the principal sees both"
        assert seen(on) == before, "the trustee's figures of that day are the same as when he first saw them"
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.event where id = any(%s::uuid[])", (late,))
            c.execute("delete from core.tombstone where school_id = %s and at >= %s and of_table = 'core.event'", (haifa.school_id, begun))


LESSON_KEYS = {"class", "subject", "alone", "places", "present", "answers", "right", "wrong"}
TOPIC_KEYS = {"subject", "topic", "students", "answers", "right", "wrong"}


def _no_way_back(c, text: str) -> None:
    """No id of an event, a lesson or a student, no uid, and no hash of a student's id (as the first version kept it) is in this text."""
    secrets = [r["id"] for r in c.execute("select id::text as id from core.event union all select id::text from core.session").fetchall()]
    for p in c.execute("select id::text as id, uid from core.person where kind = 'student'").fetchall():
        digest = hashlib.sha256(p["id"].encode()).hexdigest()
        secrets += [p["id"], p["uid"], digest, digest[:16]]
    found = [s for s in secrets if s and s in text]
    assert not found, found[:3]


def test_a_kept_day_of_the_trustee_holds_counts_only(client, as_, made, haifa):
    """Review of module 6: the kept days hold counts per lesson and topic, no id of an answer, a lesson or a student and no mark of one, so that no row
    of reports.trustee_day can be joined to a child or an event, also not by the school."""
    report = client.get("/reports/trustee", headers=as_("trustee@haifa")).json()
    with db.pool().connection() as c:
        rows = c.execute("select * from reports.trustee_day where school_id = %s", (haifa.school_id,)).fetchall()
        assert set(rows[0]) == {"id", "school_id", "day", "lessons", "topics", "at", "changed_at"}
        assert any(r["lessons"] for r in rows) and any(r["topics"] for r in rows), "the practice term was kept"
        for r in rows:
            assert all(set(x) == LESSON_KEYS for x in r["lessons"]) and all(set(t) == TOPIC_KEYS for t in r["topics"]), r["day"]
            assert all(isinstance(x[k], int) for x in r["lessons"] for k in ("places", "present", "answers", "right", "wrong"))
        _no_way_back(c, json.dumps([[r["lessons"], r["topics"]] for r in rows]))
        kept = sum(x["answers"] for r in rows for x in r["lessons"])
    assert report["totals"]["answers"] == kept, "the trustee's total is the sum of the kept counts"


def test_the_days_kept_before_lose_their_ids_and_tokens(haifa):
    """The migration of the review turns a day kept the old way (each answer with its event's id and a token of the student) into counts."""
    begun = datetime.now(UTC)
    with db.pool().connection() as c:
        people = [r["id"] for r in c.execute("select id::text as id from core.person where school_id = %s and kind = 'student' order by id limit 2", (haifa.school_id,)).fetchall()]
        events_ = [r["id"] for r in c.execute("select id::text as id from core.event where school_id = %s limit 3", (haifa.school_id,)).fetchall()]
        token = lambda p: hashlib.sha256(p.encode()).hexdigest()[:16]  # noqa: E731
        old = [{"id": str(uuid.uuid4()), "class": "k", "subject": "j", "day": "2000-01-03", "alone": True, "places": 12, "present": 11,
                "rows": [{"id": e, "person": token(p), "topic": "equations.one_step", "subject": "j", "right": right, "day": "2000-01-03", "at": "2000-01-03T09:00:00+00:00"}
                         for e, p, right in zip(events_, [people[0], people[1], people[0]], [True, False, True])]}]
        c.execute("insert into reports.trustee_day (school_id, day, lessons) values (%s, '2000-01-03', %s)", (haifa.school_id, json.dumps(old)))
    try:
        with db.pool().connection() as c:
            c.execute((REPO / "school/modules/reports/migrations/2026-12-27_2330_trustee_counts.sql").read_text("utf-8"))
        with db.pool().connection() as c:
            row = c.execute("select lessons, topics from reports.trustee_day where school_id = %s and day = '2000-01-03'", (haifa.school_id,)).fetchone()
            assert row["lessons"] == [{"class": "k", "subject": "j", "alone": True, "places": 12, "present": 11, "answers": 3, "right": 2, "wrong": 1}]
            assert row["topics"] == [{"subject": "j", "topic": "equations.one_step", "students": 2, "answers": 3, "right": 2, "wrong": 1}]
            _no_way_back(c, json.dumps(row))
    finally:
        with db.pool().connection() as c:
            c.execute("delete from reports.trustee_day where school_id = %s and day = '2000-01-03'", (haifa.school_id,))
            c.execute("delete from core.tombstone where school_id = %s and at >= %s and of_table = 'reports.trustee_day'", (haifa.school_id, begun))


# --- a report counts exactly what it names ---

def test_a_subject_and_a_class_count_only_their_own_lessons(client, as_, made, haifa):
    """Student 1 of 8A sits also in 8B: the teacher of 8B sees in Mathematics and in 8B only the lessons of 8B, not his answers, questions or homework of 8A."""
    begun = datetime.now(UTC)
    student1 = ids_of(client, as_, "student1@haifa")["students"][0]["id"]
    b = a_class(client, as_, "teacher@haifa", "8B")
    with db.school(haifa) as c:
        c.execute("insert into core.class_student (class_id, person_id, school_id, seat) values (%s, %s, %s, 'X1')", (b, student1, haifa.school_id))
    try:
        maths = next(s for s in ids_of(client, as_, "teacher2@haifa")["subjects"] if s["name"] == "Mathematics")
        subject = client.get(f"/reports/subject/{maths['id']}", headers=as_("teacher2@haifa")).json()
        klass = client.get(f"/reports/class/{b}", headers=as_("teacher2@haifa")).json()
        with db.school(haifa) as c:
            in_b = c.execute("""select count(*) as n from core.event e left join core.session s on s.id = e.session_id
                                where e.kind = 'answer.given' and coalesce(s.class_id::text, e.data->>'class') = %s""", (b,)).fetchone()["n"]
            maths_in_b = c.execute("""select count(*) as n from core.event e left join core.session s on s.id = e.session_id
                                      where e.kind = 'answer.given' and coalesce(s.class_id::text, e.data->>'class') = %s
                                        and coalesce(s.subject_id::text, e.data->>'subject') = %s""", (b, maths["id"])).fetchone()["n"]
        assert klass["totals"]["answers"] == in_b and subject["totals"]["answers"] == maths_in_b > 0
        one = next(x for x in klass["students"] if x["id"] == student1)
        assert (one["answers"], one["hands"], one["questions"], one["homework"]) == (0, 0, 0, 0), "nothing of 8A in 8B"
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.class_student where class_id = %s and person_id = %s", (b, student1))
            c.execute("delete from core.tombstone where school_id = %s and at >= %s and of_table = 'core.class_student'", (haifa.school_id, begun))


def test_a_student_who_left_counts_for_his_time_only(client, as_, made, haifa):
    """Three of the four students of 8B leave in the middle of the term: before that day the lessons of 8B have four places, from it one; nobody is
    ever there more than the places; their answers count up to that day and never after."""
    b = a_class(client, as_, "teacher@haifa", "8B")
    with db.school(haifa) as c:
        leavers = [r["id"] for r in c.execute("""select p.id::text as id from core.class_student x join core.person p on p.id = x.person_id
                                                 where x.class_id = %s order by x.seat, p.id limit 3""", (b,)).fetchall()]
        zone = count.zone(c)
        days = [r["d"] for r in c.execute("select distinct (started_at at time zone %s)::date as d from core.session where class_id = %s and started_at is not null order by 1",
                                          (zone, b)).fetchall()]
        left_on = days[len(days) // 2]
        c.execute("update core.person set left_on = %s where id = any(%s::uuid[])", (left_on, leavers))
    try:
        klass = client.get(f"/reports/class/{b}", headers=as_("teacher2@haifa")).json()
        for x in klass["lessons"]:
            assert x["enrolled"] == (4 if date.fromisoformat(x["day"]) < left_on else 1) and x["present"] <= x["enrolled"], x
        assert klass["class"]["students"] == 1 and sum(x["left_on"] == left_on.isoformat() for x in klass["students"]) == 3, "who left is still named, with the day"
        with db.school(haifa) as c:
            direct = c.execute("""select count(*) as n from core.event e left join core.session s on s.id = e.session_id
                                  where e.kind = 'answer.given' and coalesce(s.class_id::text, e.data->>'class') = %s
                                    and (e.person_id <> all(%s::uuid[]) or (e.at at time zone %s)::date < %s)""",
                               (b, leavers, zone, left_on)).fetchone()["n"]
        assert klass["totals"]["answers"] == direct and klass["totals"]["present"] <= klass["totals"]["expected"]
        school = client.get("/reports/school", headers=as_("principal@haifa")).json()
        assert all(k["present"] <= k["expected"] for k in school["classes"])
        late = client.get(f"/reports/day?level=teacher&on={days[-1]}", headers=as_("teacher2@haifa")).json()
        assert all(x["enrolled"] == 1 and x["present"] <= 1 and len(x["missing"]) <= 1 for x in late["lessons"])
    finally:
        with db.school(haifa) as c:
            c.execute("update core.person set left_on = null where id = any(%s::uuid[])", (leavers,))


# --- the smaller things ---

def test_the_day_opens_on_my_own_last_lesson_and_goes_into_the_log(client, as_, made, haifa):
    mine = client.get("/reports/day?level=teacher", headers=as_("teacher2@haifa")).json()
    assert mine["totals"]["lessons"] >= 1, "the last day of my own lessons, not of the school"
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'report.read' and target = %s", (f"day teacher {mine['day']}",)).fetchone()["n"] >= 1


def test_the_files_say_what_they_cover_in_the_language_of_the_page(client, as_, made):
    group = a_class(client, as_, "teacher@haifa", "8A")
    since = str(date.today() - timedelta(days=7))
    file = client.get(f"/reports/excel/class?id={group}&since={since}&language=en", headers=as_("teacher@haifa"))
    first = next(iter(xlsx.read(file.content).values()))
    lines = {r[0]: r[1] for r in first[:8] if len(r) > 1}
    assert first[0] == ["Report of a class"] and lines["Report on"] == "8A" and lines["Time"].startswith(since) and lines["Made"] and lines["By"]
    assert since in file.headers["content-disposition"] and "8A" in file.headers["content-disposition"]
    for x in ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(file.content)).read("xl/worksheets/sheet4.xml")).iter():
        assert x.tag != "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c" or x.get("t") != "inlineStr" or "-12-" not in (x.findtext(".//{*}t") or ""), "a date is a date"
    days = sorted({x["day"] for x in client.get(f"/reports/class/{group}", headers=as_("teacher@haifa")).json()["lessons"]})
    top = client.get(f"/reports/excel/day?level=trustee&on={days[0]}&language=en", headers=as_("principal@haifa")).headers["content-disposition"]
    assert "Haifa" in top and "Trustee" in top and days[0] in top, "the trustee's day is named after the school, its level and its day"
    for d in days:
        report = client.get(f"/reports/day?level=class&on={d}", headers=as_("teacher@haifa")).json()
        if any(x["explain_again"] for x in report["lessons"]):
            file = client.get(f"/reports/excel/day?level=class&on={d}&language=he", headers=as_("teacher@haifa"))
            text = json.dumps(xlsx.read(file.content), ensure_ascii=False)
            assert "מחנך הכיתה" in text and "Two-step" not in text and "One-step" not in text and "balanced" not in text, "topic names in Hebrew"
            assert "Class in charge" not in file.headers["content-disposition"] and d in file.headers["content-disposition"]
            break
    else:
        pytest.fail("no day of the practice term needs another explanation")


# --- AI Recommendations and the teacher's own note (the pages of the teacher) ---------------------------------------------------------------------------------------

@pytest.fixture
def undecided():
    yield
    with db.pool().connection() as c:
        c.execute("delete from reports.idea")
        c.execute("delete from reports.note")
        c.execute("delete from core.tombstone where of_table in ('reports.idea', 'reports.note')")


def test_each_idea_has_the_numbers_of_the_report_behind_it(client, as_, made, undecided):
    got = client.get("/reports/ideas", headers=as_("teacher@haifa")).json()
    assert 1 <= len(got["ideas"]) == got["all"] <= 4
    for i in got["ideas"]:
        report = client.get(f"/reports/class/{i['class_id']}?since={i['since']}", headers=as_("teacher@haifa")).json()
        if i["kind"] == "catch_up":
            assert i["names"] and set(i["names"]) <= {s["name"] for s in report["students"]}
            continue
        t = next(t for t in report["topics"] if t["code"] == i["topic"])
        assert (i["right"], i["of"], i["share"]) == (t["right"], t["right"] + t["wrong"], t["share"])
        assert {"explain": t["explain_again"], "practise": not t["explain_again"] and len(i["names"]) == t["more_practice"] > 0, "go_on": t["reached"]}[i["kind"]]


def test_how_the_last_lesson_went_counts_only_this_lesson(client, as_, made):
    who = as_("teacher@haifa")
    for k in client.get("/reports/mine", headers=who).json()["classes"]:
        got = client.get(f"/reports/class/{k['id']}/last", headers=who).json()
        if not got["lesson"]:
            continue
        assert sum(s["right"] for s in got["students"]) == got["lesson"]["right"] and sum(s["wrong"] for s in got["students"]) == got["lesson"]["wrong"]
        [row] = [x for x in client.get(f"/reports/class/{k['id']}", headers=who).json()["lessons"] if x["id"] == got["lesson"]["id"]]
        assert (row["right"], row["wrong"], row["share"], row["day"]) == tuple(got["lesson"][x] for x in ("right", "wrong", "share", "day")), "the same numbers as in the report of the class"
        for s in got["students"]:
            assert s["group"] == ("" if s["share"] is None else "got_it" if s["share"] >= 0.8 else "not_yet" if s["share"] < 0.5 else "nearly")
        break
    else:
        pytest.fail("no class with a last lesson")
    assert client.get(f"/reports/class/{k['id']}/last", headers=as_("teacher@bergen")).status_code == 404


def test_right_after_a_lesson_the_page_says_how_many_answered_when_they_are_too_few(client, as_, made, haifa):
    """"How it went" showed the lesson of another day without a word, when fewer than five students had answered in the one that had just ended."""
    who, group = as_("teacher@haifa"), a_class(client, as_, "teacher@haifa", "8A")
    last = lambda: client.get(f"/reports/class/{group}/last", headers=who).json()  # noqa: E731
    before = last()
    assert before["lesson"]
    with db.school(haifa) as c:
        students = [r["id"] for r in c.execute("select person_id::text as id from core.class_student x join core.class k on k.id = x.class_id where k.name = '8A' order by seat limit 5").fetchall()]
        s = str(c.execute("""insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at, ended_at)
                             values (%s, %s, (select id from core.subject where code = 'maths'), %s, 'ended', now(), now(), now()) returning id""", (haifa.school_id, group, haifa.id)).fetchone()["id"])
        made.append(s)  # taken away with the practice term
    answers = lambda some: [events.record(c, haifa, "answer.given", session=s, person=p, data={"question": f"{MARK}few", "topic": "equations.balance", "right": True, "points": 1, "of": 1, "way": "text"})  # noqa: E731
                            for p in some]
    assert (last()["few"]["answered"], last()["few"]["needed"]) == (0, 5)
    with db.school(haifa) as c:
        answers(students[:2])
    now = last()
    assert (now["lesson"], now["students"]) == (before["lesson"], before["students"]), "no name and no mark out of so few"
    assert (now["few"]["id"], now["few"]["answered"], now["few"]["needed"]) == (s, 2, 5) and set(now["few"]) == {"id", "day", "title", "subject", "answered", "needed"}
    with db.school(haifa) as c:
        answers(students[2:])
    assert last()["lesson"]["id"] == s and last()["few"] is None, "with five it is the report of this lesson"


def test_the_teacher_decides_and_an_idea_comes_back_only_with_new_answers(client, as_, made, haifa, undecided):
    who = as_("teacher@haifa")
    first = client.get("/reports/ideas", headers=who).json()
    i = next(x for x in first["ideas"] if x["topic"])
    left = client.post("/reports/ideas", headers=who, json={"kind": i["kind"], "class_id": i["class_id"], "topic": i["topic"], "decided": "away", "reason": "time"}).json()
    assert len(left["ideas"]) == len(first["ideas"]) - 1 and left["all"] == first["all"]
    with db.school(haifa) as c:
        assert offers.ideas(c, by_email("teacher@haifa.example")) == len(left["ideas"])
    with db.pool().connection() as c:  # as if he had decided before the last answers came
        c.execute("update reports.idea set at = at - interval '60 days'")
    assert len(client.get("/reports/ideas", headers=who).json()["ideas"]) == len(first["ideas"])
    client.post("/reports/ideas", headers=who, json={"kind": i["kind"], "class_id": i["class_id"], "topic": i["topic"], "decided": "do"})
    assert client.request("DELETE", "/reports/ideas", headers=who).json() == first, "all of them again"
    strange = client.post("/reports/ideas", headers=as_("teacher@bergen"), json={"kind": i["kind"], "class_id": i["class_id"], "topic": i["topic"], "decided": "do"})
    assert strange.status_code == 404
    assert client.get("/reports/ideas", headers=as_("student1@haifa")).status_code == 403


def test_a_note_about_a_student_is_read_only_by_who_wrote_it(client, as_, haifa, undecided):
    student = by_email("student1@haifa.example").id
    path, who = f"/reports/student/{student}/note", as_("teacher@haifa")
    assert client.get(path, headers=who).json() == {"text": ""}
    assert client.put(path, headers=who, json={"text": "  A drawing first. "}).json() == {"text": "A drawing first."}
    assert client.get(path, headers=who).json() == {"text": "A drawing first."}
    for other in ("admin@haifa", "principal@haifa", "student1@haifa", "parent@haifa"):
        assert client.get(path, headers=as_(other)).status_code == 403, other
    assert client.get(path, headers=as_("teacher@bergen")).status_code == 404
    with db.school(by_email("admin@haifa.example")) as c:
        assert c.execute("select count(*) as n from reports.note").fetchone()["n"] == 0, "the wall stands in the database too"
        assert [n["text"] for n in offers.export_person(c, student)["notes"]] == ["A drawing first."], "a family's copy has it: the office asks for that copy"
        assert c.execute("select count(*) as n from reports.note").fetchone()["n"] == 0, "and the wall is shut again"
    for other in ("teacher2@haifa.example", "admin@bergen.example"):
        with db.school(by_email(other)) as c:
            assert offers.export_person(c, student) == {}, other
    assert client.put(path, headers=who, json={"text": " "}).json() == {"text": ""}
    with db.school(by_email("teacher@haifa.example")) as c:
        assert c.execute("select count(*) as n from reports.note").fetchone()["n"] == 0


def test_how_to_explain_to_one_student_comes_from_his_answers_and_never_from_his_age(haifa, made):
    """`reports.teach`: nothing known is the middle, whatever the class level; right answers raise it, wrong ones bring simple words; earlier questions only with the family's yes."""
    from school.modules.reports import teach
    with db.school(haifa) as c:
        rows = c.execute("select x.person_id::text as id, k.id::text as class, k.grade from core.class_student x join core.class k on k.id = x.class_id where k.name = '8A' order by seat").fetchall()
        sure, unsure = rows[2]["id"], rows[3]["id"]
        lesson = c.execute("select l.id::text as id, l.subject_id::text as subject, l.grade from core.lesson l join core.subject j on j.id = l.subject_id where j.code = 'maths' limit 1").fetchone()
        other = c.execute("select id::text as id from core.subject where code <> 'maths' limit 1").fetchone()
        for person, right in ((sure, True), (unsure, False)):
            for topic in ("equations.balance", "equations.one_step", "equations.two_step"):
                for n in range(10):
                    events.record(c, haifa, "answer.given", person=person, data={"question": f"{MARK}teach-{topic}-{n}", "topic": topic, "right": right, "points": 0, "of": 1, "way": "text", "subject": lesson["subject"]})
        good, bad = offers.teach(c, sure, lesson["id"]), offers.teach(c, unsure, lesson["id"])
        assert set(good) == {"level", "grade", "subject_id", "before", "style"} and good["level"] == 1.0 and good["style"] == {"words": "normal", "sentences": 4, "age": "12-14"}, good
        assert bad["level"] == 0.0 and bad["style"] == {"words": "simple", "sentences": 2, "age": "12-14"} and bad["grade"] == good["grade"] == lesson["grade"], "the same class level, another way to explain"
        assert good["subject_id"] == lesson["subject"]
        session = str(c.execute("insert into core.session (school_id, class_id, subject_id, teacher_id, state, planned_at, started_at) values (%s, %s, %s, %s, 'running', now(), now()) returning id",
                                (haifa.school_id, rows[0]["class"], lesson["subject"], haifa.id)).fetchone()["id"])
        assert offers.teach(c, unsure, session)["level"] == 0.0, "also with the class that runs"
        if other:
            strange = str(c.execute("insert into core.lesson (school_id, subject_id, grade, language, title, body) values (%s, %s, 8, 'en', 'x', '{}') returning id", (haifa.school_id, other["id"])).fetchone()["id"])
            assert offers.teach(c, unsure, strange)["level"] == teach.MIDDLE, "what he cannot do in one subject says nothing about another"
        for text in ("What is a variable?", "Why do we take five away?"):
            events.record(c, haifa, "question.asked", session=session, person=unsure, data={"way": "text", "text": text, "answered": "yes"})
        c.execute("insert into people.agreed (school_id, person_id, yes) values (%s, %s, '{voice}')", (haifa.school_id, unsure))
        assert offers.teach(c, unsure, session)["before"] == [], "no yes, no earlier question"
        c.execute("update people.agreed set yes = '{voice,history}' where person_id = %s", (unsure,))
        assert offers.teach(c, unsure, session)["before"][-2:] == ["What is a variable?", "Why do we take five away?"], "the newest last"
        assert offers.teach(c, haifa.id, session) == {} and offers.teach(c, str(uuid.uuid4()), "no lesson") == {}, "a teacher, or nobody: what everybody gets"
        assert [teach.age(g) for g in (None, 1, 5, 8, 10, 12)] == ["", "6-9", "9-12", "12-14", "14-16", "16-19"]
        c.rollback()


# --- help that follows from the numbers (6.3, 6.4) --------------------------------------------------------------------------------------------------------

@pytest.fixture
def helped(haifa, undecided):
    """Plans, explanations, sets of exercises and the evening of a test are taken away again."""
    yield
    with db.pool().connection() as c:
        c.execute("delete from reports.plan; delete from reports.explanation; delete from reports.evening; delete from learning.quiz where kind <> 'quiz'; delete from reports.sent where by_itself")


@pytest.fixture(scope="module")
def topics(haifa):
    """The practice topics and questions of module 5, put in once: these tests need them, whichever module's tests run first."""
    from school.modules.learning import bank
    with db.school(haifa) as c:
        return bank.seed(c, haifa.school_id, str(c.execute("select id from core.subject where code = 'maths'").fetchone()["id"]), haifa.id)


@pytest.fixture
def older(haifa, made, topics):
    """Three students of 8A answered a topic three weeks ago and were not sure in it: two of six right."""
    with db.school(haifa) as c:
        klass = c.execute("select id::text as id from core.class where name = '8A'").fetchone()["id"]
        maths = c.execute("select id::text as id from core.subject where code = 'maths'").fetchone()["id"]
        people = [r["id"] for r in c.execute("select person_id::text as id from core.class_student where class_id = %s order by seat limit 3", (klass,)).fetchall()]
        at = (datetime.now(UTC) - timedelta(days=21)).isoformat()
        for p in people:
            for q in range(6):
                events.record(c, haifa, "answer.given", person=p, at=at, data={"question": f"{MARK}older-{q}", "topic": "equations.words", "right": q < 2, "points": int(q < 2), "of": 1, "way": "text", "class": klass, "subject": maths})
    yield klass, maths, people
    with db.pool().connection() as c:
        c.execute("delete from core.event where data->>'question' like %s", (f"{MARK}older-%",))


def test_a_revision_of_older_topics_is_an_idea_and_the_teachers_yes_gives_it(client, as_, older, helped):
    klass, maths, people = older
    who = as_("teacher@haifa")
    idea = lambda: next((i for i in client.get("/reports/ideas", headers=who).json()["ideas"] if i["kind"] == "revise" and i["class_id"] == klass), None)  # noqa: E731
    found = idea()
    assert found and len(found["names"]) == 3 and (found["right"], found["of"]) == (6, 18) and found["name"] == "Word problems", found
    quizzes = lambda name: [q for q in client.get("/learning/quizzes", headers=as_(name)).json() if q["kind"] == "revision"]  # noqa: E731
    assert quizzes("student1@haifa") == [], "nothing happens before the yes"
    yes = {"kind": "revise", "class_id": klass, "topic": "", "decided": "do"}
    assert client.post("/reports/ideas", headers=as_("teacher@bergen"), json=yes).status_code == 404 and client.post("/reports/ideas", headers=as_("student1@haifa"), json=yes).status_code == 403
    done = client.post("/reports/ideas", headers=who, json=yes)
    assert done.status_code == 200 and done.json()["given"], done.text
    [mine] = quizzes("student1@haifa")
    assert mine["why"] == [{"topic": "equations.words", "names": mine["why"][0]["names"], "right": 2, "of": 6, "n": mine["questions"]}] and quizzes("student8@haifa") == []
    assert idea() is None, "decided"


def test_a_learning_plan_is_a_draft_until_the_teacher_says_yes(client, as_, older, helped, haifa):
    klass, maths, people = older
    who, path = as_("teacher@haifa"), f"/reports/student/{people[0]}/plan"
    seen = client.get(path, headers=who).json()
    assert seen["plans"] == [] and seen["subject_id"] == maths and seen["draft"], seen
    step = next(s for s in seen["draft"] if s["topic"] == "equations.words")
    assert (step["kind"], step["right"], step["of"]) == ("practise", 2, 6), "the reason in numbers"
    for other in ("student1@haifa", "parent@haifa"):
        assert client.get(path, headers=as_(other)).json() == {"plans": [], "subjects": [], "subject_id": None, "draft": [], "look_at": None}, "nobody but the teacher reads a draft"
    look = (date.today() + timedelta(days=10)).isoformat()
    new = {"subject_id": maths, "look_at": look, "steps": [{"kind": "practise", "topic": "equations.words", "right": 99, "of": 99, "text": "Two a day"}, {"kind": "own", "text": "Read the question aloud"}]}
    for other, code in (("student1@haifa", 403), ("parent@haifa", 403), ("admin@haifa", 403), ("teacher@bergen", 404)):
        assert client.put(path, headers=as_(other), json=new).status_code == code, other
    assert client.put(path, headers=who, json=new | {"look_at": "2020-01-01"}).status_code == 422
    assert client.put(path, headers=who, json=new | {"steps": [{"kind": "practise", "topic": "no.such"}]}).status_code == 404
    assert client.put(path, headers=who, json=new).status_code == 200
    for other in ("student1@haifa", "parent@haifa", "admin@haifa"):
        [plan] = client.get(path, headers=as_(other)).json()["plans"]
        assert [(s["kind"], s["right"], s["of"], s["now_right"], s["now_of"], s["text"]) for s in plan["steps"]] == [("practise", 2, 6, 2, 6, "Two a day"), ("own", 0, 0, 0, 0, "Read the question aloud")]
        assert plan["look_at"] == look and not plan["due"]
    for other in ("student2@haifa", "teacher@bergen"):
        assert client.get(path, headers=as_(other)).status_code in (403, 404), other
    assert client.get("/reports/plans", headers=who).json() == []
    with db.pool().connection() as c:
        c.execute("update reports.plan set look_at = current_date - 1")
    assert [p["person_id"] for p in client.get(f"/reports/plans?class_id={klass}", headers=who).json()] == [people[0]], "the day to look again has come"
    with db.school(haifa) as c:
        assert offers.plans_due(c, haifa) == 1 and offers.export_person(c, people[0])["learning_plans"][0]["subject"] == "Mathematics"
        assert c.execute("select count(*) as n from core.audit where what = 'report.read' and detail->>'kind' = 'plan' and target = %s and person_id = %s", (people[0], by_email("parent@haifa.example").id)).fetchone()["n"] == 1, "who looked stands in the log, once for the same page"
    assert client.request("DELETE", f"{path}?subject_id={maths}", headers=as_("teacher2@haifa")).status_code in (403, 404)
    assert client.request("DELETE", f"{path}?subject_id={maths}", headers=who).json()["plans"] == []


def test_another_explanation_is_read_by_the_teacher_first(client, as_, made, helped, monkeypatch):
    from school.modules.knowledge import find as knowledge
    from school.modules.reports import plan
    klass, said = a_class(client, as_, "teacher@haifa", "8A"), []
    real = plan.ask

    def books(what, *args, **more):
        if what != "knowledge.answer":
            return real(what, *args, **more)
        said.append(more.get("way", ""))
        text = {"": "A two-step equation has two steps.", "simpler": "First take away, then divide.", "example": "2x + 1 = 7: x is 3."}[more.get("way", "")]
        return knowledge.Reply(kind="about the lesson", sure=True, sentences=[text], sources=["Solving equations, page 4"], way=more.get("way", "")).plain()  # the form that it really has
    monkeypatch.setattr(plan, "ask", books)
    path = f"/reports/explanation?class_id={klass}&topic=equations.two_step"
    seen = client.get(path, headers=as_("teacher@haifa")).json()
    assert seen["approved"] is None and seen["proposed"]["text"] == "First take away, then divide. 2x + 1 = 7: x is 3." and said == ["", "simpler", "example"]
    assert client.get(path, headers=as_("student1@haifa")).json() == {"approved": None, "proposed": None}, "a student reads nothing that no teacher has read"
    new = {"class_id": klass, "topic": "equations.two_step", "text": "First take away. Then divide."}
    assert client.post("/reports/explanation", headers=as_("student1@haifa"), json=new).status_code == 403 and client.post("/reports/explanation", headers=as_("teacher@bergen"), json=new).status_code == 404
    client.post("/reports/explanation", headers=as_("teacher@haifa"), json=new)
    got = client.get(path, headers=as_("student1@haifa")).json()["approved"]
    assert got["text"] == "First take away. Then divide." and got["source"] == ["Solving equations, page 4"], "as the teacher changed it, with the page of the book"
    assert client.get("/reports/explanation?topic=equations.two_step", headers=as_("student1@haifa")).json()["approved"] == got, "a student does not name his class"
    assert client.get(path, headers=as_("teacher@bergen")).status_code == 404


def test_two_times_and_two_classes_side_by_side(client, as_, made):
    a, b = (a_class(client, as_, "teacher@haifa", n) for n in ("8A", "8B"))
    who, today = as_("teacher@haifa"), date.today()
    got = client.get(f"/reports/compare?class_id={a}&days=14&language=en", headers=who).json()
    for side in ("a", "b"):
        report = client.get(f"/reports/class/{a}?since={got[side]['since']}&until={got[side]['until']}", headers=who).json()
        assert (got[side]["right"], got[side]["wrong"], got[side]["share"]) == tuple(report["totals"][x] for x in ("right", "wrong", "share")), "the same numbers as in the report of this time"
        assert {(t["code"], t["subject"]) for t in report["topics"] if t["code"]} <= {(t["code"], t["subject"]) for t in got["topics"]}, "the page shows a teacher only his own subjects"
        assert {t["code"]: t[side] for t in got["topics"] if t[side] is not None} == {t["code"]: t["share"] for t in report["topics"] if t["share"] is not None and t["code"]}
    assert date.fromisoformat(got["a"]["since"]) - date.fromisoformat(got["b"]["until"]) == timedelta(days=1)
    two = client.get(f"/reports/compare?class_id={a}&with_class={b}", headers=who).json()
    assert two["b"]["class"] == "8B" and two["a"]["since"] == two["b"]["since"]
    assert client.get(f"/reports/compare?class_id={a}&with_class={a}", headers=who).json()["code"] == "same_class"
    assert client.get(f"/reports/compare?class_id={a}&with_class={b}", headers=as_("teacher2@haifa")).status_code == 404, "not with a class of somebody else"
    for other, code in (("student1@haifa", 403), ("parent@haifa", 403), ("trustee@haifa", 403), ("teacher@bergen", 404)):
        assert client.get(f"/reports/compare?class_id={a}", headers=as_(other)).status_code == code, other


def test_the_goals_of_the_curriculum_and_an_early_sign_for_the_office(client, as_, made, haifa, topics):
    a = a_class(client, as_, "teacher@haifa", "8A")
    [maths] = [s for s in client.get(f"/reports/class/{a}/goals", headers=as_("teacher@haifa")).json() if s["subject"] == "Mathematics"]
    report = {t["code"]: t for t in client.get(f"/reports/class/{a}", headers=as_("teacher@haifa")).json()["topics"]}
    assert maths["topics"] and maths["reached"] == sum(t["state"] == "reached" for t in maths["topics"])
    for t in maths["topics"]:
        assert t["state"] == ("open" if t["code"] not in report else "reached" if report[t["code"]]["reached"] else "begun"), t
    assert client.get(f"/reports/class/{a}/goals", headers=as_("student1@haifa")).status_code == 403
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa"):
        assert client.get("/reports/signs", headers=as_(who)).status_code == 403, who
    before = client.get("/reports/signs", headers=as_("admin@haifa")).json()
    assert not any(s["kind"] == "falls" for s in before), before
    with db.school(haifa) as c:  # a fortnight in which the class answers everything wrong
        people = [r["id"] for r in c.execute("select person_id::text as id from core.class_student where class_id = %s", (a,)).fetchall()]
        subject = c.execute("select id::text as id from core.subject where code = 'maths'").fetchone()["id"]
        for p in people:
            for q in range(40):
                events.record(c, haifa, "answer.given", person=p, data={"question": f"{MARK}falls-{q}", "topic": "equations.balance", "right": False, "points": 0, "of": 1, "way": "text", "class": a, "subject": subject})
    after = client.get("/reports/signs", headers=as_("principal@haifa")).json()
    [falls] = [s for s in after if s["kind"] == "falls"]
    assert falls["class"] == "8A" and falls["before"] - falls["now"] >= 0.15 and not any("name" in s or "names" in s for s in after), "a class, never a student"
    with db.pool().connection() as c:
        c.execute("delete from core.event where data->>'question' like %s", (f"{MARK}falls-%",))


def test_the_report_of_the_day_goes_up_by_itself_in_the_evening(client, as_, made, helped, haifa):
    from school.modules.reports import evening
    with db.school(haifa) as c:
        day = count.held(c, [r["id"] for r in c.execute("select id::text as id from core.class").fetchall()])[-1]["day"]
        assert evening.setting(c) == evening.Evening(at="18:00", on=True)
    with db.pool().connection() as c:
        c.execute("delete from reports.sent where day = %s", (day,))
        at = lambda clock: c.execute("select (%s::date + %s::time) at time zone 'Asia/Jerusalem' as at", (day, clock)).fetchone()["at"]  # noqa: E731
        at_dawn, early, late = at("06:00"), at("17:50"), at("18:10")
    evening.look(at_dawn)  # what was missed on the day before is made up for first (test_evening.py); from here on it is about this day alone
    assert evening.look(early) == 0
    for who in ("teacher@haifa", "student1@haifa"):
        assert client.put("/reports/evening", headers=as_(who), json={"at": "19:00", "on": True}).status_code == 403
    assert client.put("/reports/evening", headers=as_("admin@haifa"), json={"at": "19:00", "on": True}).json() == {"at": "19:00", "on": True}
    assert client.put("/reports/evening", headers=as_("admin@haifa"), json={"at": "03:00", "on": True}).status_code == 422
    assert evening.look(late) == 0, "at the time that the school has chosen"
    client.put("/reports/evening", headers=as_("admin@haifa"), json={"at": "18:00", "on": False})
    assert evening.look(late) == 0
    client.put("/reports/evening", headers=as_("admin@haifa"), json={"at": "18:00", "on": True})
    client.post("/reports/day/send", headers=as_("teacher@haifa"), json={"on": day.isoformat(), "level": "teacher", "note": "Two were ill."})
    assert evening.look(late) > 0 and evening.look(late) == 0, "once"
    got = client.get(f"/reports/day?on={day}&level=school", headers=as_("principal@haifa")).json()["sent"]
    assert got["waiting_for"] == [] and got["below"] and all(b.get("by_itself") for b in got["below"])
    with db.school(haifa) as c:
        [own] = c.execute("select note, by_itself from reports.sent where day = %s and level = 'teacher' and person_id = %s", (day, haifa.id)).fetchall()
    assert own == {"note": "Two were ill.", "by_itself": False}, "what somebody sent by hand stays"
