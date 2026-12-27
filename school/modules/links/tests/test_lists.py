"""Student lists in and out (task 11.2). Done when: 100 students go out and come back unchanged, as OneRoster 1.2 and as Excel, with Hebrew and Arabic names."""
from __future__ import annotations

import csv
import io
import uuid
import zipfile
from dataclasses import replace
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook

from school import db
from school.modules.links import excel, files, roster
from school.people import Person

TODAY = date(2026, 12, 27)  # in the school year of the tests, on every day on which they run

# Invented names only: Hebrew, Arabic and Latin, and one that a spreadsheet would take for a formula.
GIVEN = ["נועה", "איתי", "מאיה", "יונתן", "תמר", "ليان", "يوسف", "مريم", "عمر", "سلمى", "Lea", "Jonas", "Ida", "Emil", "Sara", "אורי", "رامي", "Nora", "הדר", "نور"]
FAMILY = ["כהן", "לוי", "מזרחי", "حداد", "خوري", "نصار", "Berg", "Dahl", "שפירא", "منصور"]


def school(name: str, students: int = 0, classes: tuple[str, ...] = (), year: bool = True, office: str = "") -> tuple[str, Person]:
    """A school of its own for one test, so that the practice schools stay as they are. students: so many, spread over the classes, the first with an
    e-mail and a formula-like name. office: the e-mail of a school_admin for the calls through the pages (as_("office@...") without .example)."""
    with db.platform() as c:
        sid = str(c.execute("insert into core.school (name, country, language) values (%s, 'IL', 'he') returning id", (name,)).fetchone()["id"])
    me = Person(str(uuid.uuid4()), "", "Test office", frozenset({"school_admin"}), sid)
    with db.school_by_id(sid) as c:
        if office:
            me = replace(me, id=str(c.execute("insert into core.person (school_id, kind, given_name, shown_name, email) values (%s, 'staff', 'Office', 'Office', %s) returning id",
                                               (sid, f"{office}.example")).fetchone()["id"]))
            c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, 'school_admin', 'office')", (me.id, sid))
        y = c.execute("insert into core.year (school_id, name, starts_on, ends_on) values (%s, '2026-2027', '2026-09-01', '2027-06-30') returning id", (sid,)).fetchone()["id"] if year else None
        made = [c.execute("insert into core.class (school_id, year_id, grade, name) values (%s, %s, %s, %s) returning id", (sid, y, int(k[0]), k)).fetchone()["id"] for k in classes]
        for i in range(students):
            given, family = GIVEN[i % len(GIVEN)], FAMILY[i // len(GIVEN) % len(FAMILY)]
            if i == 0:
                family = "=1+2"
            p = c.execute("insert into core.person (school_id, kind, given_name, family_name, shown_name, email) values (%s, 'student', %s, %s, %s, %s) returning id",
                          (sid, given, family, given, "first.student@example.org" if i == 0 else None)).fetchone()["id"]
            c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'student')", (p, sid))
            c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (made[i % len(made)], p, sid))
    return sid, me


def out(sid: str, kind: str, language: str = "he") -> bytes:
    with db.school_by_id(sid) as c:
        r = roster.read_school(c)
        return files.write_oneroster(r) if kind == "oneroster" else excel.write_excel(r, language)


def of_another_program(sid: str) -> None:
    """Every person, class, year and the school itself get an ID of another program, so that the list may go into another school: one with U Avatar IDs may not."""
    with db.school_by_id(sid) as c:
        for kind, sql in (("person_id", "select id, uid from core.person where kind = 'student'"), ("class_id", "select id, uid from core.class"), ("year_id", "select id, 'y-' || name as uid from core.year")):
            c.execute(f"insert into links.outside (school_id, {kind}, sourced_id) select core.this_school(), x.id, 'x-' || lower(x.uid) from ({sql}) x")
        c.execute("insert into links.outside (school_id, sourced_id) values (core.this_school(), 'x-org')")


def look(me: Person, data: bytes, answers: dict | None = None, today: date = TODAY) -> roster.Plan:
    """The preview: what the list would do. Nothing is saved, also not by the trial."""
    with db.school(me) as c:
        return _look(c, me, data, answers, today)[0]


def _look(c, me: Person, data: bytes, answers: dict | None, today: date) -> tuple[roster.Plan, str]:
    kind, faults = files.kind_of(data), files.Faults()
    r = files.read_oneroster(data, faults, today) if kind == "oneroster" else excel.read_excel(data, faults, roster.current_year(c))
    p = roster.plan(c, r, kind, faults, {"list:school": "yes"} | (answers or {}))  # a list of another program says once that it is of this school
    if p.ready:
        roster.tried(c, me, p, kind)
    return p, kind


def bring(me: Person, data: bytes, answers: dict | None = None, today: date = TODAY) -> dict:
    with db.school(me) as c:
        p, kind = _look(c, me, data, answers, today)
        assert p.ready, [f.said() for f in p.faults] or p.questions
        return roster.apply(c, me, p, kind)


NOTHING = dict.fromkeys(("new", "changed", "back", "moved", "same", "linked", "classes", "class_changes", "years", "not_in_file", "others"), 0)


def parts(data: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {n: z.read(n) for n in z.namelist()}


def cells(data: bytes) -> list[list]:
    return [list(r) for r in load_workbook(io.BytesIO(data)).active.iter_rows(values_only=True)]


def test_100_students_go_out_and_come_back_unchanged_as_oneroster():
    a, _ = school("Round Trip School", 100, ("8A", "8B", "9A", "9B"))
    of_another_program(a)
    first = out(a, "oneroster")
    b, office = school("Round Trip School", 0, (), year=False)  # empty: no year, no class, no student
    counts = bring(office, first)
    assert counts["new"] == 100 and counts["classes"] == 4 and counts["years"] == 1
    again = out(b, "oneroster")
    assert again == first, "the same bytes"
    users = parts(again)["users.csv"].decode("utf-8")
    assert "כהן" in users and "حداد" in users and "'=1+2" in users, "a formula-like name goes out with ' before it"
    assert next(csv.reader(io.StringIO(users))) == files.COLUMNS["users"]
    assert parts(again)["manifest.csv"].decode().splitlines()[2] == "oneroster.version,1.2"
    assert bring(office, again) == NOTHING | {"same": 100}, "twice makes nobody twice"


def test_100_students_go_out_and_come_back_unchanged_as_excel():
    a, _ = school("Excel Round Trip", 100, ("7A", "7B", "8A"))
    of_another_program(a)
    first = out(a, "excel", "ar")
    b, office = school("Excel Round Trip", 0, ())  # the school year is there, nothing else
    assert bring(office, first)["new"] == 100
    again = out(b, "excel", "ar")
    assert cells(again) == cells(first), "sign for sign, cell for cell"
    sheet = load_workbook(io.BytesIO(again)).active
    assert sheet.title == "الطلاب" and sheet.sheet_view.rightToLeft
    formula_like = next(c for c in sheet["C"] if c.value == "=1+2")
    assert formula_like.data_type == "s", "a text is text, never a formula"
    assert bring(office, again)["same"] == 100


def test_the_preview_changes_nothing_and_names_every_fault(client, as_):
    book = Workbook()
    sheet = book.active
    sheet.title = "Students"
    sheet.append(["ID", "Given name", "Family name", "Class", "Grade", "School year", "E-mail"])
    sheet.append(["", "", "Kahn", "8A", 8, "", ""])  # row 2: no given name
    sheet.append(["", "Dina\tX", "Kahn", "8A", 8, "", ""])  # row 3: a control sign (openpyxl itself writes no NUL; see the test below)
    sheet.append(["", "Rina", "Kahn", "9Z", None, "", ""])  # row 4: a new class without its grade
    sheet.append(["", "Gal", "Kahn", "8A", 8, "1999-2000", ""])  # row 5: an unknown year
    sheet.append(["", "Tal", "Kahn", "8A", 8, "", "not-an-email"])  # row 6
    sheet.append(["", "Ora", "x" * 101, "8A", 8, "", ""])  # row 7: too long
    sheet["B8"] = "=1+1"  # row 8: a real formula
    sheet["D8"] = "8A"
    data = io.BytesIO()
    book.save(data)
    me = as_("admin@haifa")
    before = client.get("/links/lists", headers=me).json()
    shown = client.post("/links/lists/preview", headers=me, files={"file": ("list.xlsx", data.getvalue())})
    assert shown.status_code == 200, shown.text
    faults = {(f["row"], f["column"], f["code"]) for f in shown.json()["faults"]}
    assert {(2, "Given name", "empty"), (3, "Given name", "bad_sign"), (4, "Grade", "grade_needed"), (5, "School year", "unknown_year"),
            (6, "E-mail", "bad_email"), (7, "Family name", "too_long"), (8, "Given name", "formula")} <= faults
    assert all(f["where"] == "Students" for f in shown.json()["faults"])
    assert "\x00" not in shown.text
    assert not shown.json()["ready"]
    refused = client.post("/links/lists/import", headers=me, files={"file": ("list.xlsx", data.getvalue())}, data={"plan": shown.json()["plan"]})
    assert refused.status_code == 422 and refused.json()["code"] == "list_faults"
    assert client.get("/links/lists", headers=me).json() == before, "all or nothing: nothing"


def test_a_list_comes_in_once_also_people_who_left(client, as_):
    _, office = school("Left And Back", 3, ("8A",))
    with db.school(office) as c:
        r = roster.read_school(c)
        c.execute("update core.person set left_on = current_date where id = (select id from core.person where kind = 'student' order by uid limit 1)")
    data = files.write_oneroster(r)  # the list of before: all three active
    counts = bring(office, data)
    assert counts["back"] == 1 and counts["new"] == 0
    assert bring(office, data)["same"] == 3
    with db.school(office) as c:
        assert c.execute("select count(*) as n from core.person where kind = 'student'").fetchone()["n"] == 3
        assert c.execute("select count(*) as n from core.audit where what = 'student.returned'").fetchone()["n"] == 1


def test_import_through_the_page_with_preview_and_plan(client, as_):
    school("Page Test School", 12, ("8A", "8B"), office="office@pagetest")
    me = as_("office@pagetest")
    data = client.get("/links/lists/students.xlsx?language=he", headers=me).content
    book = load_workbook(io.BytesIO(data))
    sheet = book.active
    assert sheet.title == "תלמידים" and sheet["B1"].value == "שם פרטי"
    sheet.append(["", "רוני", "חדד", "8B", 8, "", ""])  # a new student, without an ID
    changed = io.BytesIO()
    book.save(changed)
    shown = client.post("/links/lists/preview", headers=me, files={"file": ("list.xlsx", changed.getvalue())}).json()
    assert shown["ready"] and shown["counts"]["new"] == 1 and shown["counts"]["same"] == 12
    assert shown["new"][0]["given"] == "רוני" and shown["new"][0]["classes"] == ["8B"]
    assert client.post("/links/lists/import", headers=me, files={"file": ("l.xlsx", changed.getvalue())}, data={"plan": "0" * 32}).json()["code"] == "list_changed"
    done = client.post("/links/lists/import", headers=me, files={"file": ("l.xlsx", changed.getvalue())}, data={"plan": shown["plan"]})
    assert done.status_code == 200 and done.json()["counts"]["new"] == 1
    again = client.post("/links/lists/preview", headers=me, files={"file": ("l.xlsx", changed.getvalue())}).json()
    assert again["counts"]["new"] == 0 and again["counts"]["same"] == 13, "the same file twice makes nobody twice"


def test_other_roles_and_other_schools_get_no_list(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        assert client.get("/links/lists/oneroster.zip", headers=as_(who)).status_code == 403, who
        assert client.post("/links/lists/preview", headers=as_(who), files={"file": ("x.zip", b"PK")}).status_code == 403, who
    bergen = client.get("/links/lists/oneroster.zip", headers=as_("admin@bergen")).content
    assert "Haifa" not in str(parts(bergen)), "only the own school"
    # a list of Bergen brought into Haifa makes new students of Haifa, it never reaches the students of Bergen
    shown = client.post("/links/lists/preview", headers=as_("admin@haifa"), files={"file": ("b.zip", bergen)}).json()
    assert shown["counts"]["same"] == 0


@pytest.mark.parametrize("data, code", [
    (b"\x07\x01not a zip at all", "file_damaged"),
    (b"PK\x03\x04" + b"\x00" * 50, "file_damaged"),
])
def test_a_damaged_file_is_a_clean_refusal(client, as_, data, code):
    answer = client.post("/links/lists/preview", headers=as_("admin@haifa"), files={"file": ("x.xlsx", data)})
    assert answer.status_code == 422 and answer.json()["code"] == code


def test_a_zip_bomb_stops_before_it_is_unpacked(client, as_):
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.csv", b"propertyName,value\r\n")
        z.writestr("users.csv", b"\0" * (30 * 1024 * 1024))  # 30 MB that pack into a few KB
    assert len(bomb.getvalue()) < 200_000
    answer = client.post("/links/lists/preview", headers=as_("admin@haifa"), files={"file": ("bomb.zip", bomb.getvalue())})
    assert answer.status_code == 422 and answer.json()["code"] == "file_too_large_unpacked"


def test_a_part_that_lies_about_its_size_is_cut(monkeypatch):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.csv", b"x" * 5000)
    monkeypatch.setattr(files, "MOST_PART", 1000)
    with pytest.raises(Exception, match="too large"):
        files.read_part(zipfile.ZipFile(io.BytesIO(data.getvalue())), "manifest.csv")


def test_oneroster_faults_name_file_row_and_column():
    good = out(school("Faulty Source", 3, ("8A",))[0], "oneroster")
    p = parts(good)
    users = p["users.csv"].decode().splitlines()
    first = users[1].split(",")
    users.append(",".join([first[0], *first[1:]]))  # row 5: the same sourcedId twice
    p["users.csv"] = ("\r\n".join(users) + "\r\n").encode()
    p["enrollments.csv"] += b"x-1,,,no-such-class,org,nobody,student,,,\r\n"
    p["classes.csv"] = p["classes.csv"].replace(b"\r\n", b"\r\n", 1)
    del p["orgs.csv"]
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as z:
        for name, data in p.items():
            z.writestr(name, data)
    faults = files.Faults()
    files.read_oneroster(broken.getvalue(), faults, TODAY)
    assert [(f.where, f.code) for f in faults] == [("orgs.csv", "missing_file")]
    p["orgs.csv"] = parts(good)["orgs.csv"]
    again = io.BytesIO()
    with zipfile.ZipFile(again, "w") as z:
        for name, data in p.items():
            z.writestr(name, data)
    faults = files.Faults()
    files.read_oneroster(again.getvalue(), faults, TODAY)
    said = {(f.where, f.row, f.column, f.code) for f in faults}
    assert ("users.csv", 5, "sourcedId", "duplicate_id") in said
    assert ("enrollments.csv", 5, "userSourcedId", "unknown_user") in said


def test_a_nul_hidden_in_excel_never_comes_in():
    """Excel writes a control sign as _x0000_; whatever openpyxl makes of it, NUL and U+FFFF never reach the list."""
    book = Workbook()
    book.active.append(["Given name", "Family name", "Class"])
    book.active.append(["DinaQQQQ", "Kahn", "8A"])
    book.active.append(["RinaWWWW", "Kahn", "8A"])
    plain = io.BytesIO()
    book.save(plain)
    changed = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(plain.getvalue())) as z, zipfile.ZipFile(changed, "w") as w:
        for name in z.namelist():
            w.writestr(name, z.read(name).replace(b"QQQQ", b"_x0000_").replace(b"WWWW", b"_xFFFF_"))
    faults = files.Faults()
    r = excel.read_excel(changed.getvalue(), faults, "2026-2027")
    names = [s.given for s in r.students]
    assert not any("\x00" in n or "\uffff" in n for n in names)
    assert all(f.code == "bad_sign" for f in faults)


def test_text_out_is_never_a_formula():
    for start in ("=", "+", "-", "@", "\t", "\r"):
        assert files.guard_csv(f"{start}x").startswith("'") or start in "\t\r"
        assert files.unguard_csv(files.guard_csv(f"{start}x")) in (f"{start}x", "x")
    assert files.guard_csv("a\x00b\uffffc") == "abc", "NUL and U+FFFF never reach a file"
    assert files.bad("a\x00") and files.bad("a\uffff") and files.bad("a\tb") and not files.bad("נועה حداد")
