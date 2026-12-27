"""Who is who in a list, and that a preview says exactly what is done: every case that a reviewer found, each with the school he used it on."""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date

import pytest
from openpyxl import Workbook

from school import db

from .test_lists import NOTHING, bring, look, of_another_program, out, parts, school

HEAD = ["ID", "Given name", "Family name", "Class", "Grade", "E-mail"]


def sheet(*rows: list, head: list[str] = HEAD) -> bytes:
    book = Workbook()
    book.active.title = "Students"
    for row in (head, *rows):
        book.active.append(row)
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def zipped(p: dict[str, str]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in p.items():
            z.writestr(name, text)
    return data.getvalue()


def oneroster(users: list[tuple], classes: list[tuple], enrollments: list[tuple], years: list[tuple] = (("y1", "2026-2027", "2026-09-01", "2027-06-30"),), manifest: str = "", org: str = "org-1") -> bytes:
    """A small list of another program. users: (id, given, family, email[, enabledUser]); classes: (id, title, grade[, year]); enrollments: (user, class[, begin, end])."""
    pad = lambda row, n: [*row, *[""] * (n - len(row))]
    table = lambda head, rows: "\r\n".join([head, *(",".join(map(str, r)) for r in rows)]) + "\r\n"
    return zipped({
        "manifest.csv": "propertyName,value\r\nmanifest.version,1.0\r\noneroster.version,1.2\r\n" + manifest,
        "academicSessions.csv": table("sourcedId,title,type,startDate,endDate", [(y[0], y[1], "schoolYear", y[2], y[3]) for y in years]),
        "orgs.csv": table("sourcedId,name,type", [(org, "Other Program School", "school")]),
        "classes.csv": table("sourcedId,title,grades,termSourcedIds", [(k[0], k[1], k[2], k[3] if len(k) > 3 else "y1") for k in classes]),
        "users.csv": table("sourcedId,givenName,familyName,email,enabledUser", [pad(u, 5) for u in users]),
        "roles.csv": table("userSourcedId,roleType,role", [(u[0], "primary", "student") for u in users]),
        "enrollments.csv": table("classSourcedId,userSourcedId,role,beginDate,endDate", [(e[1], e[0], "student", *pad(e[2:], 2)) for e in enrollments]),
    })


def students(sid: str) -> dict[str, list]:
    """All students of a school: uid -> [name, e-mail, classes, active]."""
    with db.school_by_id(sid) as c:
        return {r["uid"]: [r["name"], r["email"], r["classes"], r["active"]] for r in c.execute(
            """select p.uid, p.given_name || ' ' || p.family_name as name, coalesce(p.email, '') as email, p.left_on is null as active,
                      array(select k.name from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id order by 1) as classes
               from core.person p where p.kind = 'student' order by 2, 3""").fetchall()}


def classes(sid: str) -> dict[str, str]:
    with db.school_by_id(sid) as c:
        return {r["name"]: r["uid"] for r in c.execute("select name, uid from core.class").fetchall()}


# ---- Excel without IDs

def test_two_rows_with_one_name_are_two_students():
    """Before: "New: 1", and one child was lost."""
    sid, office = school("Two In One Class", 0, ("8A",))
    data = sheet(["", "Gal", "Paz", "8A", 8, "gal1@example.org"], ["", "Gal", "Paz", "8A", 8, "gal2@example.org"])
    p = look(office, data)
    assert p.ready and p.counts()["new"] == 2
    assert bring(office, data)["new"] == 2
    assert [s[:3] for s in students(sid).values()] == [["Gal Paz", "gal1@example.org", ["8A"]], ["Gal Paz", "gal2@example.org", ["8A"]]]
    assert bring(office, data) == NOTHING | {"same": 2}


def test_two_rows_with_one_name_and_nothing_else_are_a_question():
    sid, office = school("Two Without Mail", 0, ("8A", "8B"))
    data = sheet(["", "Gal", "Paz", "8A", 8, ""], ["", "Gal", "Paz", "8B", 8, ""])
    p = look(office, data)
    assert not p.ready and p.open == 1
    q = p.questions[0]
    assert (q["why"], q["row"], [x["id"] for x in q["choices"]]) == ("twice", 3, ["=row:2"]) and q["choices"][0]["classes"] == ["8A"]
    two = look(office, data, {"row:3": "new"})
    assert two.ready and two.counts()["new"] == 2
    one = look(office, data, {"row:3": "=row:2"})
    assert one.ready and one.counts()["new"] == 1 and one.shown("excel", "")["new"][0]["classes"] == ["8A", "8B"]
    bring(office, data, {"row:3": "=row:2"})
    assert [s[2] for s in students(sid).values()] == [["8A", "8B"]]


def test_a_second_child_with_the_name_of_one_who_is_there_is_a_question():
    """Before: "Changed: 1", and the first child had the e-mail of the second."""
    sid, office = school("Two With One Name", 0, ("8A",))
    bring(office, sheet(["", "Noam", "Cohen", "8A", 8, "noam@example.org"]))
    (uid,) = students(sid)
    data = sheet(["", "Noam", "Cohen", "8A", 8, "other.noam@example.org"])
    p = look(office, data)
    assert not p.ready and not p.ops and p.questions[0]["choices"][0]["id"] == uid and p.questions[0]["choices"][0]["email"] == "noam@example.org"
    assert not p.absent, "who is asked about is not said to be missing"
    other = look(office, data, {"row:2": "new"})
    assert other.counts() == NOTHING | {"new": 1, "not_in_file": 1}
    same = look(office, data, {"row:2": uid})
    assert same.shown("excel", "")["changed"] == [{"uid": uid, "given": "Noam", "family": "Cohen", "fields": [{"field": "email", "before": "noam@example.org", "after": "other.noam@example.org"}]}]
    bring(office, data, {"row:2": "new"})
    assert sorted(s[1] for s in students(sid).values()) == ["noam@example.org", "other.noam@example.org"]


def test_a_student_in_another_class_is_a_question_not_a_second_student():
    """Before: a second Noam was made in 8B and the first stayed in 8A, without a word."""
    sid, office = school("One Who Moves", 0, ("8A", "8B"))
    bring(office, sheet(["", "Noam", "Levi", "8A", 8, ""]))
    (uid,) = students(sid)
    data = sheet(["", "Noam", "Levi", "8B", 8, ""])
    p = look(office, data)
    assert not p.ready and p.questions[0]["why"] == "name"
    moved = look(office, data, {"row:2": uid})
    assert moved.shown("excel", "")["moved"] == [{"uid": uid, "given": "Noam", "family": "Levi", "leaves": ["8A"], "joins": ["8B"]}], "from and to, by name"
    bring(office, data, {"row:2": uid})
    assert [s[2] for s in students(sid).values()] == [["8B"]]


def test_a_row_that_says_what_the_school_has_asks_nothing():
    sid, office = school("Nothing New", 0, ("8A", "8B"))
    data = sheet(["", "Noam", "Levi", "8A", 8, ""], ["", "Gal", "Paz", "8A", 8, ""], ["", "Gal", "Paz", "8A", 8, "gal@example.org"])
    p = look(office, data)
    assert p.open == 1 and p.questions[0]["row"] == 4, "one with an e-mail and one without: only the office knows"
    bring(office, data, {"row:4": "new"})
    plain = sheet(["", "Noam", "Levi", "8A", 8, ""])
    assert look(office, plain).ready and bring(office, plain)["same"] == 1
    both = sheet(["", "Gal", "Paz", "8A", 8, ""], ["", "Gal", "Paz", "8A", 8, ""])
    assert look(office, both).ready and bring(office, both)["same"] == 2, "two Gal Paz there, two in the list"
    assert look(office, sheet(["", "Gal", "Paz", "8A", 8, ""])).open == 1, "only one in the list: which of the two?"
    assert len(students(sid)) == 3


def test_the_id_in_excel_decides_and_the_class_can_change():
    sid, office = school("By ID", 0, ("8A", "8B"))
    bring(office, sheet(["", "Noam", "Levi", "8A", 8, "n@example.org"]))
    (uid,) = students(sid)
    data = sheet([uid, "Noam", "Levy", "8B", 8, "new@example.org"])
    p = look(office, data)
    assert p.ready
    assert p.shown("excel", "")["changed"][0]["fields"] == [{"field": "family", "before": "Levi", "after": "Levy"}, {"field": "email", "before": "n@example.org", "after": "new@example.org"}]
    bring(office, data)
    assert students(sid) == {uid: ["Noam Levy", "new@example.org", ["8B"], True]}


def test_two_students_may_change_their_emails_and_one_may_take_that_of_one_who_left():
    sid, office = school("E-Mails", 0, ("8A",))
    bring(office, sheet(["", "Ada", "One", "8A", 8, "a@example.org"], ["", "Bea", "Two", "8A", 8, "b@example.org"]))
    ada, bea = students(sid)
    swap = sheet([ada, "Ada", "One", "8A", 8, "b@example.org"], [bea, "Bea", "Two", "8A", 8, "a@example.org"])
    p = look(office, swap)
    assert not p.ready and not p._of("student_change") and [(q["why"], q["holder"]) for q in p.questions] == [("id_email", "Bea Two"), ("id_email", "Ada One")], "the e-mail is the sign-in: only the office gives it to another child"
    kept = look(office, swap, {f"id:{ada}": f"{ada}|email", f"id:{bea}": f"{bea}|email"})
    assert kept.ready and kept.counts() == NOTHING | {"same": 2}, "the e-mails of the list left aside"
    bring(office, swap, {f"id:{ada}": ada, f"id:{bea}": bea})
    assert [s[1] for s in students(sid).values()] == ["b@example.org", "a@example.org"]


# ---- what a clean preview shows can be done

def test_who_comes_back_does_not_take_the_email_of_somebody_else():
    """Before: a clean preview, then an error 500."""
    sid, office = school("Old E-Mail", 0, ("8A",))
    bring(office, sheet(["", "Ada", "One", "8A", 8, "shared@example.org"]))
    (ada,) = students(sid)
    with db.school(office) as c:
        c.execute("update core.person set left_on = current_date where uid = %s", (ada,))
    bring(office, sheet(["", "Bea", "Two", "8A", 8, "shared@example.org"]))
    data = sheet([ada, "Ada", "One", "8A", 8, ""])
    p = look(office, data)
    assert p.ready and p.counts()["back"] == 1
    assert p.shown("excel", "")["changed"][0]["fields"] == [{"field": "email", "before": "shared@example.org", "after": ""}], "it is said that he comes back without it"
    assert bring(office, data)["back"] == 1
    data = sheet([ada, "Ada", "One", "8A", 8, "shared@example.org"])
    (q,) = look(office, data).questions
    assert (q["why"], q["holder"], [x["aside"] for x in q["choices"]]) == ("id_email", "Bea Two", [[], ["email"]]), "the e-mail is Bea's now: who is meant?"
    assert [f.code for f in look(office, data, {q["key"]: ada}).faults] == ["email_taken"]
    p = look(office, data, {q["key"]: f"{ada}|email"})
    assert p.ready and p.counts() == NOTHING | {"same": 1, "not_in_file": 1}, "without it nothing changes for her"


def test_two_years_or_two_classes_with_one_title_are_faults():
    """Before: a clean preview, then an error 500, when the school had this year or this class."""
    sid, office = school("Titles Twice", 0, ("8A",))
    user = [("u1", "Ada", "One", "")]
    p = look(office, oneroster(user, [("c1", "8A", "08")], [("u1", "c1")], years=[("y1", "2026-2027", "2026-09-01", "2027-06-30"), ("y2", "2026-2027", "2026-09-01", "2027-06-30")]))
    assert ("academicSessions.csv", 3, "year_twice") in [(f.where, f.row, f.code) for f in p.faults]
    p = look(office, oneroster(user, [("c1", "8A", "08"), ("c2", "8A", "08")], [("u1", "c1")]))
    assert ("classes.csv", 3, "class_twice") in [(f.where, f.row, f.code) for f in p.faults]
    assert not students(sid)


def test_a_clean_preview_is_tried_and_what_the_database_refuses_is_a_fault(monkeypatch):
    from school.modules.links import roster
    _, office = school("Tried Out", 0, ("8A",))
    data = sheet(["", "Ada", "One", "8A", 8, "a@example.org"], ["", "Bea", "Two", "8A", 8, "b@example.org"])
    monkeypatch.setattr(roster._Compare, "_ops", lambda self, whos: [self.p.add(op="student", ref=f"new:{i}", given="Ada", family="One", email="same@example.org", sid="", classes=[]) for i in range(2)])
    p = look(office, data)  # a mistake of our own in the comparison: two with one e-mail
    assert [f.code for f in p.faults] == ["not_savable"] and not p.ready


# ---- OneRoster: classes by their ID

def test_a_renamed_class_and_a_new_one_with_its_old_name():
    """Before: 8A was renamed to 8C and a new 8A came: everybody sat in 8C, and there was no 8A."""
    sid, office = school("Classes By ID", 0, ())
    users = [("u1", "Ada", "One", ""), ("u2", "Bea", "Two", "")]
    bring(office, oneroster(users, [("c1", "8A", "08")], [("u1", "c1"), ("u2", "c1")]))
    first = classes(sid)["8A"]
    data = oneroster(users, [("c9", "8A", "08"), ("c1", "8C", "08")], [("u1", "c1"), ("u2", "c9")])
    p = look(office, data)
    shown = p.shown("oneroster", "")
    assert shown["class_changes"] == [{"name": "8C", "grade": 8, "before": {"name": "8A", "grade": 8}}] and [k["name"] for k in shown["classes"]] == ["8A"]
    bea = next(uid for uid, s in students(sid).items() if s[0] == "Bea Two")
    assert shown["moved"] == [{"uid": bea, "given": "Bea", "family": "Two", "leaves": ["8C"], "joins": ["8A"]}]
    bring(office, data)
    assert classes(sid)["8C"] == first and classes(sid)["8A"] != first
    assert {s[0]: s[2] for s in students(sid).values()} == {"Ada One": ["8C"], "Bea Two": ["8A"]}


def test_two_classes_may_change_their_names():
    sid, office = school("Swap", 0, ())
    users = [("u1", "Ada", "One", ""), ("u2", "Bea", "Two", "")]
    sits = [("u1", "c1"), ("u2", "c2")]
    bring(office, oneroster(users, [("c1", "8A", "08"), ("c2", "8B", "08")], sits))
    before = classes(sid)
    assert bring(office, oneroster(users, [("c1", "8B", "08"), ("c2", "8A", "08")], sits)) == NOTHING | {"class_changes": 2, "same": 2}
    assert classes(sid) == {"8A": before["8B"], "8B": before["8A"]}


def test_a_class_that_only_has_a_new_name_is_a_change():
    """Before: "The school already has this list exactly", and the new name never came."""
    sid, office = school("Only The Name", 0, ())
    users = [("u1", "Ada", "One", "")]
    bring(office, oneroster(users, [("c1", "8A", "08")], [("u1", "c1")]))
    data = oneroster(users, [("c1", "8Z", "08")], [("u1", "c1")])
    shown = look(office, data).shown("oneroster", "")
    assert not shown["nothing"] and shown["counts"]["class_changes"] == 1 and shown["class_changes"][0]["before"]["name"] == "8A"
    bring(office, data)
    assert list(classes(sid)) == ["8Z"]
    assert look(office, data).shown("oneroster", "")["nothing"]


def test_a_new_name_that_another_class_has_is_a_fault():
    _, office = school("Name Taken", 0, ())
    bring(office, oneroster([("u1", "Ada", "One", "")], [("c1", "8A", "08"), ("c2", "8B", "08")], [("u1", "c1")]))
    p = look(office, oneroster([("u1", "Ada", "One", "")], [("c1", "8B", "08")], [("u1", "c1")]))
    assert [(f.where, f.row, f.code) for f in p.faults] == [("classes.csv", 2, "class_taken")]


def test_a_class_under_a_new_id_is_a_question():
    sid, office = school("New Program", 0, ())
    users = [("u1", "Ada", "One", "")]
    bring(office, oneroster(users, [("c1", "8A", "08")], [("u1", "c1")]))
    uid = classes(sid)["8A"]
    data = oneroster(users, [("other-1", "8A", "08")], [("u1", "other-1")])
    p = look(office, data)
    assert not p.ready and p.questions[0]["of"] == "class" and p.questions[0]["choices"][0]["id"] == uid
    assert not p.moved(), "no word about a move while the class is not known"
    p = look(office, data, {"class:other-1": uid})
    assert p.ready and p.shown("oneroster", "")["class_links"] == [{"name": "8A", "sid": "other-1"}] and not p.moved()
    p = look(office, data, {"class:other-1": "new"})
    assert [f.code for f in p.faults] == ["class_taken"], "a second 8A needs another name"


# ---- the first list of another program for a school that has its students from Excel

def test_the_first_oneroster_list_links_whom_it_knows_and_asks_about_the_others():
    """Before: everybody came in twice without a word; with the same e-mail it was a fault that could never be repaired."""
    sid, office = school("From Excel To OneRoster", 0, ("8A",))
    bring(office, sheet(["", "Ada", "One", "8A", 8, "ada@example.org"], ["", "Bea", "Two", "8A", 8, ""], ["", "Cem", "Three", "8A", 8, ""]))
    ada, bea, cem = students(sid)
    data = oneroster([("u1", "Ada", "One", "ada@example.org"), ("u2", "Bea", "Two", ""), ("u3", "Cem", "Three", "")], [("c1", "8A", "08")], [(f"u{i}", "c1") for i in (1, 2, 3)])
    p = look(office, data)
    shown = p.shown("oneroster", "")
    assert p.faults == [] and p.counts()["new"] == 0 and p.open == 0, "Ada by her e-mail; one Bea and one Cem in the class, here and there: they are linked, and it is said by name"
    assert [(x["uid"], x["sid"]) for x in shown["linked"]] == [(ada, "u1"), (bea, "u2"), (cem, "u3")]
    assert shown["class_links"] == [{"name": "8A", "sid": "c1"}] and shown["year_links"] == [{"name": "2026-2027", "sid": "y1"}] and shown["school_link"] == "org-1"
    bring(office, data)
    assert len(students(sid)) == 3 and list(classes(sid)) == ["8A"]
    assert bring(office, data) == NOTHING | {"same": 3}
    # now each of them is known by the ID, whatever happens to the rest
    bring(office, oneroster([("u1", "Adah", "Uno", "x@example.org"), ("u2", "Bea", "Two", ""), ("u3", "Cem", "Three", "")], [("c1", "8A", "08")], [(f"u{i}", "c1") for i in (1, 2, 3)]))
    assert students(sid)[ada][:2] == ["Adah Uno", "x@example.org"]


def test_the_same_email_with_another_name_or_another_id_is_a_question():
    sid, office = school("E-Mail Question", 0, ("8A",))
    bring(office, sheet(["", "Ada", "One", "8A", 8, "ada@example.org"]))
    (ada,) = students(sid)
    data = oneroster([("u1", "Adah", "Uno", "ada@example.org")], [("c1", "8A", "08")], [("u1", "c1")])
    p = look(office, data)
    assert [q["why"] for q in p.questions if q["of"] == "student"] == ["email"] and not p.ready
    assert [f.code for f in look(office, data, {"id:u1": "new"}).faults] == ["email_taken"], "another student cannot have it"
    bring(office, data, {"id:u1": ada})
    assert students(sid) == {ada: ["Adah Uno", "ada@example.org", ["8A"], True]}
    data = oneroster([("u77", "Adah", "Uno", "ada@example.org")], [("c1", "8A", "08")], [("u77", "c1")])
    p = look(office, data)
    assert [q["why"] for q in p.questions if q["of"] == "student"] == ["new_id"]
    p = look(office, data, {"id:u77": ada})
    assert p.shown("oneroster", "")["linked"] == [{"uid": ada, "given": "Adah", "family": "Uno", "sid": "u77", "was": "u1"}]
    bring(office, data, {"id:u77": ada})
    assert list(students(sid)) == [ada] and bring(office, data)["same"] == 1


# ---- OneRoster's signs for "no longer"

def test_an_enrollment_that_has_ended_counts_no_more():
    """Before: 8A had ended on 15 October and 8B began, and she sat in both."""
    sid, office = school("Changed In October", 0, ())
    user, two = [("u1", "Ada", "One", "")], [("c1", "8A", "08"), ("c2", "8B", "08")]
    bring(office, oneroster(user, two, [("u1", "c1")]))
    data = oneroster(user, two, [("u1", "c1", "2026-09-01", "2026-10-15"), ("u1", "c2", "2026-10-15", "2027-06-30")])
    p = look(office, data)
    assert [(m["leaves"], m["joins"]) for m in p.moved()] == [(["8A"], ["8B"])] and p.notes == {"ended": ["Ada One, 8A"]}
    bring(office, data)
    assert [s[2] for s in students(sid).values()] == [["8B"]]
    early = look(office, data, today=date(2026, 8, 1))  # in the holidays before: the first day of the year counts
    assert early.notes == {"later": ["Ada One, 8B"]}
    assert not look(office, data, today=date(2027, 7, 20)).ops, "in the holidays after it, its last day"


def test_a_list_without_classes_takes_nobody_out_of_his_class():
    sid, office = school("Only Names", 0, ())
    full = oneroster([("u1", "Ada", "One", "")], [("c1", "8A", "08")], [("u1", "c1")])
    bring(office, full)
    p = {n: b.decode() for n, b in parts(full).items() if n != "enrollments.csv"}
    p["manifest.csv"] += "file.enrollments,absent\r\n"
    p["users.csv"] = p["users.csv"].replace("Ada", "Adah")
    assert bring(office, zipped(p)) == NOTHING | {"changed": 1}
    assert [s[:3] for s in students(sid).values()] == [["Adah One", "", ["8A"]]]


def test_who_is_switched_off_is_not_brought_back():
    """Before: enabledUser=false for a student who had left: "Come back: 1", and he was active again."""
    sid, office = school("Switched Off", 0, ())
    bring(office, oneroster([("u1", "Ada", "One", ""), ("u2", "Bea", "Two", "")], [("c1", "8A", "08")], [("u1", "c1"), ("u2", "c1")]))
    with db.school(office) as c:
        c.execute("update core.person set left_on = current_date where given_name = 'Ada'")
    data = oneroster([("u1", "Ada", "One", "", "false"), ("u2", "Bea", "Two", "", "false"), ("u3", "Cem", "Three", "", "false")], [("c1", "8A", "08")], [("u1", "c1"), ("u2", "c1")])
    p = look(office, data)
    assert not p.ops and p.notes == {"off": ["Bea Two"], "off_new": ["Cem Three"]}, "said by name; nobody is made to leave by a file"
    bring(office, data)
    assert [s[3] for s in students(sid).values()] == [False, True]


@pytest.mark.parametrize("manifest, code", [("file.enrollments,delta\r\n", "delta"), ("file.users,Delta\r\n", "delta")])
def test_a_delta_is_not_taken_for_a_whole_list(manifest, code):
    """Before: who was not in the changes lost his class."""
    sid, office = school("Delta", 0, ())
    bring(office, oneroster([("u1", "Ada", "One", ""), ("u2", "Bea", "Two", "")], [("c1", "8A", "08")], [("u1", "c1"), ("u2", "c1")]))
    p = look(office, oneroster([("u1", "Ada", "One", ""), ("u2", "Bea", "Two", "")], [("c1", "8A", "08")], [("u1", "c1")], manifest=manifest))
    assert [(f.where, f.row, f.code) for f in p.faults] == [("manifest.csv", 4, code)] and not p.ops
    assert all(s[2] == ["8A"] for s in students(sid).values())


def test_a_term_belongs_to_its_year_and_two_schools_or_a_strange_version_are_refused():
    _, office = school("Terms", 0, ())
    good = oneroster([("u1", "Ada", "One", "")], [("c1", "8A", "08")], [("u1", "c1")])
    p = {n: b.decode() for n, b in parts(good).items()}
    p["academicSessions.csv"] = "sourcedId,title,type,startDate,endDate,parentSourcedId\r\ny0,2026-2027,schoolYear,2026-09-01,2027-06-30,\r\ny1,Term 1,term,2026-09-01,2027-01-31,y0\r\n"
    assert look(office, zipped(p)).counts()["classes"] == 1
    p["orgs.csv"] += "org-2,Second School,school\r\n"
    assert "many_schools" in [f.code for f in look(office, zipped(p)).faults]
    p["manifest.csv"] = "propertyName,value\r\noneroster.version,2.0\r\n"
    assert [f.code for f in look(office, zipped(p)).faults] == ["version"]


# ---- through the page: the questions and their answers

def test_questions_are_answered_on_the_page_and_nothing_is_saved_before(client, as_):
    sid, office = school("Asked On The Page", 0, ("8A",), office="office@asked")
    me = as_("office@asked")
    bring(office, sheet(["", "Noam", "Cohen", "8A", 8, "noam@example.org"]))
    data = sheet(["", "Noam", "Cohen", "8A", 8, "other@example.org"])
    send = lambda to, **form: client.post(f"/links/lists/{to}", headers=me, files={"file": ("l.xlsx", data)}, data=form)
    first = send("preview").json()
    assert first["open"] == 1 and not first["ready"] and not first["nothing"]
    refused = send("import", plan=first["plan"])
    assert refused.status_code == 422 and refused.json()["code"] == "list_questions"
    answers = json.dumps({first["questions"][0]["key"]: "new"})
    second = send("preview", answers=answers).json()
    assert second["ready"] and second["counts"]["new"] == 1 and second["questions"][0]["answer"] == "new"
    assert send("import", plan=second["plan"]).json()["code"] in ("list_changed", "list_questions"), "the answers belong to the plan"
    assert send("import", plan=second["plan"], answers=answers).json()["counts"]["new"] == 1
    assert len(students(sid)) == 2
    assert send("preview", answers="[1]").json()["code"] == "answers_wrong"


def test_more_students_than_the_licence_has_places_is_a_fault(monkeypatch):
    from school.modules.links import roster
    _, office = school("Few Places", 0, ("8A",))
    monkeypatch.setattr(roster, "ask", lambda name, *a, stand_in=None: {"state": "active", "seats": 1, "students": 0})
    p = look(office, sheet(["", "Ada", "One", "8A", 8, ""], ["", "Bea", "Two", "8A", 8, ""]))
    assert [(f.code, f.value) for f in p.faults] == [("no_seats", "2 / 1")]
    monkeypatch.setattr(roster, "ask", lambda name, *a, stand_in=None: {"state": "ended", "seats": 100, "students": 0})
    assert [f.code for f in look(office, sheet(["", "Ada", "One", "8A", 8, ""])).faults] == ["licence_ended"]


def test_an_exported_list_of_a_school_with_namesakes_comes_back_without_a_question():
    a, _ = school("Namesakes", 45, ("8A", "8B"))  # GIVEN repeats: the same given name with other families; and two exactly alike:
    with db.school_by_id(a) as c:
        c.execute("update core.person set given_name = 'Noa', family_name = 'Levi', email = null where kind = 'student' and id in (select id from core.person where kind = 'student' order by uid limit 6)")
    of_another_program(a)
    b, office = school("Namesakes", 0, ())
    assert bring(office, out(a, "oneroster"))["new"] == 45
    assert bring(office, out(a, "excel"))["same"] == 45
    assert out(a, "oneroster") == out(b, "oneroster")

