"""No list of one school holds another school up: limits before the work, the work beside the event loop, and 5000 students in a few seconds."""
from __future__ import annotations

import io
import threading
import time
import zipfile

import pytest
from openpyxl import Workbook

from school import db
from school.modules.links import excel, files, roster

from .test_lists import FAMILY, GIVEN, NOTHING, TODAY, look, parts, school
from .test_who import oneroster, sheet, students, zipped


def refusal(client, headers, data: bytes, name: str = "x.xlsx") -> dict:
    answer = client.post("/links/lists/preview", headers=headers, files={"file": (name, data)})
    assert answer.status_code == 422, answer.text[:300]
    return answer.json()


def with_part(name: str, content: bytes) -> bytes:
    """A good Excel file with one part replaced."""
    data = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(sheet(["", "Ada", "One", "8A", 8, ""]))) as z, zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as w:
        for part in z.namelist():
            if part != name:
                w.writestr(part, z.read(part))
        w.writestr(name, content)
    return data.getvalue()


SHEET = '<?xml version="1.0"?>{dtd}<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1">{cells}</row></sheetData></worksheet>'
CELL = '<c r="A{n}" t="inlineStr"><is><t>{text}</t></is></c>'
HEAVY = {
    "one cell of eight million signs": (lambda: with_part("xl/worksheets/sheet1.xml", SHEET.format(dtd="", cells=CELL.format(n=1, text="x" * 7_900_000)).encode()), "cell_too_long"),
    "an entity that is repeated": (lambda: with_part("xl/worksheets/sheet1.xml", SHEET.format(dtd=f'<!DOCTYPE w [<!ENTITY a "{"y" * 60_000}">]>', cells="".join(CELL.format(n=1, text="&a;") for _ in range(130))).encode()), "xml_entities"),
    "the same in another alphabet": (lambda: with_part("xl/worksheets/sheet1.xml", SHEET.replace('version="1.0"', 'version="1.0" encoding="UTF-16"').format(dtd='<!DOCTYPE w [<!ENTITY a "yyy">]>', cells=CELL.format(n=1, text="&a;")).encode("utf-16")), "xml_entities"),
    "a document type without an entity": (lambda: with_part("xl/workbook.xml", b'<?xml version="1.0"?><!DOCTYPE workbook><workbook/>'), "xml_entities"),
    "400,000 shared texts": (lambda: with_part("xl/sharedStrings.xml", b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' + b"<si><t/></si>" * 400_000 + b"</sst>"), "excel_too_much"),
    "an alphabet of two bytes": (lambda: with_part("xl/workbook.xml", b'<?xml version="1.0" encoding="shift_jis"?><workbook/>'), "file_damaged"),
    "an alphabet that nobody knows": (lambda: with_part("xl/workbook.xml", b'<?xml version="1.0" encoding="nope"?><workbook/>'), "file_damaged"),
    "a million elements": (lambda: with_part("xl/styles.xml", b"<styleSheet>" + b"<a/>" * 1_000_000 + b"</styleSheet>"), "excel_too_much"),
}


@pytest.mark.parametrize("what", HEAVY)
def test_a_small_file_that_means_much_work_is_refused_at_once(client, as_, what):
    make, code = HEAVY[what]
    data = make()
    assert refusal(client, as_("admin@haifa"), data)["code"] == code
    start = time.thread_time()
    with pytest.raises(files.Refused):
        excel.read_excel(data, files.Faults(), "2026-2027")
    assert time.thread_time() - start < 3, "seconds of the processor; before: 11 to 24"


@pytest.mark.parametrize("row", [1_048_576, 999_999_999_999])
def test_a_lone_cell_far_below_the_list_costs_no_time(row):
    data = with_part("xl/worksheets/sheet1.xml", b"""<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
        <row r="1"><c r="A1" t="inlineStr"><is><t>Given name</t></is></c><c r="B1" t="inlineStr"><is><t>Family name</t></is></c><c r="C1" t="inlineStr"><is><t>Class</t></is></c></row>
        <row r="2"><c r="A2" t="inlineStr"><is><t>Ada</t></is></c><c r="B2" t="inlineStr"><is><t>One</t></is></c><c r="C2" t="inlineStr"><is><t>8A</t></is></c></row>
        <row r="%d"><c r="A%d" t="inlineStr"><is><t></t></is></c></row></sheetData></worksheet>""" % (row, row))
    start = time.thread_time()
    r = excel.read_excel(data, files.Faults(), "2026-2027")
    assert [s.given for s in r.students] == ["Ada"] and time.thread_time() - start < 3


def test_the_time_for_one_list_has_an_end():
    data = sheet(*[["", f"Ada{i}", "One", "8A", 8, ""] for i in range(200)])
    with pytest.raises(files.Refused, match="too long to read"):
        excel.read_excel(data, files.Faults(), "2026-2027", files.Clock(-1))
    with pytest.raises(files.Refused, match="too long to read"):
        files.read_oneroster(oneroster([(f"u{i}", "Ada", "One", "") for i in range(200)], [("c1", "8A", "08")], []), files.Faults(), TODAY, files.Clock(-1))


@pytest.mark.parametrize("name, data, code", [
    ("list.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "old_excel"),
    ("list.csv", "Given name,Class\r\nNoa,8A\r\n".encode(), "plain_text"),
    ("list.csv", "שם פרטי;כיתה\r\nנועה;8A\r\n".encode("utf-8-sig"), "plain_text"),
    ("list.txt", "Given name\tClass\r\n".encode("utf-16"), "plain_text"),
    ("other.zip", zipped({"readme.txt": "nothing"}), "file_unknown"),
])
def test_a_file_of_another_kind_is_named_as_what_it_is(client, as_, name, data, code):
    said = refusal(client, as_("admin@haifa"), data, name)
    assert said["code"] == code and said["do"], "and what to do with it"


def test_a_part_that_stands_twice_is_refused(client, as_):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z, pytest.warns(UserWarning):
        z.writestr("manifest.csv", "propertyName,value\r\n")
        z.writestr("users.csv", "sourcedId\r\n1\r\n")
        z.writestr("users.csv", "sourcedId\r\n2\r\n")
    assert refusal(client, as_("admin@haifa"), data.getvalue(), "x.zip")["code"] == "part_twice"


def test_what_is_not_read_or_not_a_value_is_said():
    book = Workbook()
    book.active.append(["First name", "Surname", "Class", "Grade", "E-Mail Address", "Shoe size", "Locker"])
    book.active.append(["Ada", "One", "8A", 8, "ada@example.org", 38, 4])
    book.active.append(["#N/A", "Two", "8A", 9, "", None, None])
    book.active.append(["Cem", "Three", TODAY, 8, "", None, None])
    data = io.BytesIO()
    book.save(data)
    faults = files.Faults()
    r = excel.read_excel(data.getvalue(), faults, "2026-2027")
    assert (r.students[0].given, r.students[0].family, r.students[0].email) == ("Ada", "One", "ada@example.org")
    assert r.notes == {"unread": ["Shoe size", "Locker"]}
    assert {(f.row, f.column, f.code) for f in faults} >= {(3, "First name", "cell_error"), (3, "Grade", "two_grades"), (4, "Class", "date_cell")}
    faults = files.Faults()
    excel.read_excel(sheet(["Ada", 8], head=["Given name", "Grade"]), faults, "2026-2027")
    assert {(f.column, f.code) for f in faults} == {("Family name", "missing_column"), ("Class", "missing_column")}


@pytest.mark.parametrize("language", ["en", "he", "ar"])
def test_ids_and_names_go_out_and_come_back_as_they_are(language):
    """Before: an ID that begins with - came back with a ' before it, and a name '=x came back as =x."""
    sid, office = school(f"Strange Signs {language}", 0, ("8A",))
    names = [("-a1", "'=x", "One"), ("+972-1", "=1+1", "'Two"), ("a-1", "O'Neill", "@home"), ("7", "''=y", "-Dash"), ("08", "Prince", "")]
    with db.school(office) as c:
        klass = c.execute("select id from core.class").fetchone()["id"]
        for outside, given, family in names:
            p = c.execute("insert into core.person (school_id, kind, given_name, family_name, shown_name) values (%s, 'student', %s, %s, %s) returning id", (sid, given, family, given)).fetchone()["id"]
            c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'student')", (p, sid))
            c.execute("insert into core.class_student (class_id, person_id, school_id) values (%s, %s, %s)", (klass, p, sid))
            c.execute("insert into links.outside (school_id, person_id, sourced_id) values (%s, %s, %s)", (sid, p, outside))
        r = roster.read_school(c)
    zipped_, book = files.write_oneroster(r), excel.write_excel(r, language)
    users = parts(zipped_)["users.csv"].decode()
    assert "\r\n-a1," in users and "\r\n+972-1," in users, "the ID as another program knows it"
    assert "Prince,Prince," in users, "the standard forbids an empty familyName"
    for data in (zipped_, book):
        p = look(office, data)
        assert not p.faults and p.counts() == NOTHING | {"same": 5}, p.shown("", "")
    p = look(office, oneroster([("=1+1", "Ada", "One", "")], [("c1", "8A", "08")], []))
    assert "unsafe_id" in [f.code for f in p.faults]


def test_an_empty_school_gives_a_zip_without_empty_files():
    sid, _ = school("Nobody Yet", 0, (), year=False)
    with db.school_by_id(sid) as c:
        p = parts(files.write_oneroster(roster.read_school(c)))
    assert sorted(p) == ["manifest.csv", "orgs.csv"]
    said = dict(line.split(",") for line in p["manifest.csv"].decode().splitlines())
    assert said["file.users"] == said["file.enrollments"] == "absent" and said["file.orgs"] == "bulk"


def big(n: int) -> tuple[bytes, bytes]:
    names = [(f"u{i}", f"{GIVEN[i % len(GIVEN)]}{i // 200}", FAMILY[i // 20 % len(FAMILY)], f"s{i}@example.org") for i in range(n)]
    return oneroster(names, [(f"c{k}", f"K{k}", "08") for k in range(n // 25)], [(f"u{i}", f"c{i // 25}") for i in range(n)]), sheet(*[["", g, f, f"K{i // 25}", 8, m] for i, (_, g, f, m) in enumerate(names)])


def test_5000_students_come_in_go_out_and_the_service_answers_meanwhile(client, as_):
    """Before: 17.8 seconds in which nobody of any school got an answer, and 25.7 seconds for the Excel list."""
    sid, office = school("Five Thousand", 0, (), office="office@fivethousand")
    me, (data, book) = as_("office@fivethousand"), big(5000)
    ours = {"answers": '{"list:school": "yes"}'}  # the zip names a school of its own
    waits, done = [], threading.Event()

    def others() -> None:
        while not done.is_set():
            start = time.perf_counter()
            assert client.get("/health").status_code == 200
            waits.append(time.perf_counter() - start)
            time.sleep(0.05)

    watch = threading.Thread(target=others)
    watch.start()
    start = time.perf_counter()
    try:
        shown = client.post("/links/lists/preview", headers=me, files={"file": ("big.zip", data)}, data=ours)
        looked = time.perf_counter() - start
        assert shown.status_code == 200 and shown.json()["ready"] and shown.json()["counts"]["new"] == 5000, shown.text[:500]
        start = time.perf_counter()
        saved = client.post("/links/lists/import", headers=me, files={"file": ("big.zip", data)}, data=ours | {"plan": shown.json()["plan"]})
        saving = time.perf_counter() - start
        assert saved.status_code == 200, saved.text[:500]
        start = time.perf_counter()
        again = client.post("/links/lists/preview", headers=me, files={"file": ("big.xlsx", book)}).json()
        compared = time.perf_counter() - start
        assert again["counts"] == NOTHING | {"same": 5000} and again["nothing"], again["counts"]
        start = time.perf_counter()
        assert len(client.get("/links/lists/students.xlsx", headers=me).content) > 100_000
        written = time.perf_counter() - start
    finally:
        done.set()
        watch.join()
    print(f"5000 students: preview {looked:.1f} s, import {saving:.1f} s, the same as Excel {compared:.1f} s, Excel out {written:.1f} s; longest wait of another call {max(waits):.2f} s ({len(waits)} calls)")
    assert max(waits) < 5 and looked < 40 and saving < 40 and compared < 40 and written < 40, "generous for a full computer; alone it is a few seconds"
    assert len(students(sid)) == 5000
    with db.school_by_id(sid) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'student.added'").fetchone()["n"] == 5000


def test_one_list_of_a_school_at_a_time(client, as_, monkeypatch):
    from school.modules.links import api
    school("One At A Time", 0, ("8A",), office="office@onelist")
    me, data = as_("office@onelist"), sheet(["", "Ada", "One", "8A", 8, ""])
    inside, go = threading.Event(), threading.Event()
    real = api._plan

    def slow(*a):
        inside.set()
        assert go.wait(20)
        return real(*a)

    monkeypatch.setattr(api, "_plan", slow)
    first = []
    t = threading.Thread(target=lambda: first.append(client.post("/links/lists/preview", headers=me, files={"file": ("l.xlsx", data)})))
    t.start()
    try:
        assert inside.wait(20)
        busy = client.post("/links/lists/preview", headers=me, files={"file": ("l.xlsx", data)})
        assert busy.status_code == 429 and busy.json()["code"] == "list_busy"
        assert client.get("/health").status_code == 200
    finally:
        go.set()
        t.join()
    assert first[0].status_code == 200
    monkeypatch.setattr(api, "_plan", real)
    assert client.post("/links/lists/preview", headers=me, files={"file": ("l.xlsx", data)}).status_code == 200


def test_too_many_students_are_a_fault():
    data = oneroster([(f"u{i}", "Ada", "One", "") for i in range(files.MOST_STUDENTS + 1)], [("c1", "8A", "08")], [])
    faults = files.Faults()
    files.read_oneroster(data, faults, TODAY)
    assert [f.code for f in faults] == ["too_many_students"]


def test_the_answer_is_written_beside_the_other_calls_too(client, as_, monkeypatch):
    """Before: thousands of names became JSON on the event loop, and everybody else waited."""
    from school.modules.links import api
    school("Written Beside", 0, ("8A",), office="office@beside")
    where, real = [], api.Utf8.render
    monkeypatch.setattr(api.Utf8, "render", lambda self, content: where.append(threading.current_thread().name) or real(self, content))
    answer = client.post("/links/lists/preview", headers=as_("office@beside"), files={"file": ("l.xlsx", sheet(["", "Ada", "One", "8A", 8, ""]))})
    assert answer.json()["counts"]["new"] == 1 and [w.startswith("links-list") for w in where] == [True]


def test_a_long_list_lets_the_others_have_their_turn(monkeypatch):
    slept, mine, sleep = [], threading.get_ident(), time.sleep
    monkeypatch.setattr(files.time, "sleep", lambda s: slept.append(s) if threading.get_ident() == mine else sleep(s))  # time is one for all: other threads rest in the background
    clock, end = files.Clock(), time.perf_counter() + 0.2
    while time.perf_counter() < end:
        clock.tick()
    assert 3 <= len(slept) <= 11 and max(slept) < 0.01, "a moment every few hundredths of a second"
