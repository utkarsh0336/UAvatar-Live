"""Module 6: every answer counts once, the numbers of a report equal the stored answers, each level of the day adds up the one below,
and nobody sees what is not his: the wrong role, the wrong class, the wrong school, and the trustee never one child."""
from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, date, datetime, timedelta

import psycopg
import pytest

from school import db, demo, events
from school.modules.reports import count, offers, xlsx
from school.modules.reports.term import MARK, term
from school.people import by_email


@pytest.fixture(scope="module")
def made(haifa):
    """A practice term of four weeks in Haifa: both classes, their timetable, invented answers. Taken away again afterwards, with all its events."""
    begun = datetime.now(UTC)
    with db.school(haifa) as c:
        ids = term(c, haifa.school_id, weeks=4, seed=6)
    yield ids
    with db.pool().connection() as c:  # the owner of the tables: events may only grow for the service, so the owner takes the practice term away
        c.execute("delete from core.event where school_id = %s and (session_id = any(%s::uuid[]) or data->>'homework' like %s)", (haifa.school_id, ids, f"{MARK}%"))
        c.execute("delete from core.session where id = any(%s::uuid[])", (ids,))
        c.execute("delete from reports.sent where school_id = %s", (haifa.school_id,))
        c.execute("delete from core.tombstone where school_id = %s and at >= %s and of_table in ('core.event', 'core.session', 'reports.sent')", (haifa.school_id, begun))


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


def test_the_rule_of_a_level():
    row = lambda n, right: {"at": datetime(2026, 12, 1, tzinfo=UTC) + timedelta(minutes=n), "id": str(n), "right": right}  # noqa: E731
    assert count.level([row(i, True) for i in range(4)]) is None, "fewer than five: too few to say"
    assert count.level([row(i, i % 2 == 0) for i in range(5)]) == 0.6
    assert count.level([row(i, i >= 4) for i in range(14)]) == 1.0, "only the last ten count"
    assert count.level([row(i, None) for i in range(9)]) is None, "not marked: not counted"
    assert [count.word(x) for x in (None, 0.9, 0.6, 0.2)] == ["too_few", "sure", "on_the_way", "more_practice"]


def test_the_numbers_of_a_report_equal_the_stored_answers(client, as_, made, haifa):
    group = a_class(client, as_, "teacher@haifa", "8A")
    report = client.get(f"/reports/class/{group}", headers=as_("teacher@haifa")).json()
    with db.school(haifa) as c:  # the second way: straight from the events, without count.py
        direct = c.execute("""select count(*) as answers, count(*) filter (where e.data->>'right' = 'true') as right, count(*) filter (where e.data->>'right' = 'false') as wrong
                              from core.event e left join core.session s on s.id = e.session_id
                              where e.kind = 'answer.given' and (s.class_id = %(k)s or e.session_id is null)
                                and e.person_id in (select person_id from core.class_student where class_id = %(k)s)""", {"k": group}).fetchone()
        lessons = c.execute("select count(*) as n from core.session where class_id = %s and started_at is not null", (group,)).fetchone()["n"]
    t = report["totals"]
    assert (t["answers"], t["right"], t["wrong"]) == (direct["answers"], direct["right"], direct["wrong"]) and t["answers"] > 42
    assert t["held"] == lessons == len(report["lessons"])
    assert sum(s["answers"] for s in report["students"]) == t["answers"] == sum(x["answers"] for x in report["topics"]) == sum(w["answers"] for w in report["weeks"])
    assert sum(x["answers"] for x in report["lessons"]) == t["answers"]
    assert [s["name"] for s in report["students"]] == sorted((s["name"] for s in report["students"]), key=str.casefold), "by name, never a ranking"
    one = report["students"][0]
    mine = client.get(f"/reports/student/{one['id']}", headers=as_("teacher@haifa")).json()
    assert (mine["totals"]["answers"], mine["totals"]["right"]) == (one["answers"], one["right"])
    assert sum(x["answers"] for s in mine["subjects"] for x in s["topics"]) == mine["totals"]["answers"]
    for s in mine["subjects"]:
        for x in s["topics"]:
            assert (x["level"] is None) == (x["right"] + x["wrong"] < count.TOO_FEW)
    with db.school(haifa) as c:
        assert offers.levels(c, one["id"]) == {x["code"]: {"level": x["level"], "answers": x["right"] + x["wrong"]} for s in mine["subjects"] for x in s["topics"] if x["level"] is not None}
    assert report["rules"]["too_few"] == 5 and report["practice"] is True


def test_subject_and_school_add_up(client, as_, made):
    school = client.get("/reports/school", headers=as_("principal@haifa")).json()
    assert school["totals"]["answers"] == sum(k["answers"] for k in school["classes"]) == sum(s["answers"] for s in school["subjects"])
    maths = next(s for s in ids_of(client, as_, "principal@haifa")["subjects"] if s["name"] == "Mathematics")
    subject = client.get(f"/reports/subject/{maths['id']}", headers=as_("principal@haifa")).json()
    assert subject["totals"]["answers"] == sum(k["answers"] for k in subject["classes"]) == school["totals"]["answers"]
    only_mine = client.get(f"/reports/subject/{maths['id']}", headers=as_("teacher2@haifa")).json()
    assert [k["name"] for k in only_mine["classes"]] == ["8B"], "a teacher sees his own classes in a subject"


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
    assert "lessons" not in trustee and all(set(k) <= {"name", "shown", "lessons", "enrolled", "present", "answers", "right", "wrong", "waiting", "share"} for k in trustee["classes"])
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
    content = xlsx.workbook([("A", [["name"], ["=HYPERLINK(\"x\")"], ["<b>&"]])])
    assert xlsx.read(content)["A"] == [["name"], ["=HYPERLINK(\"x\")"], ["<b>&"]]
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
