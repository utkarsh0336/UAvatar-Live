"""A list whose columns do not belong together any more, a child who would come in twice, and the list of another school: what the second review found, and its neighbours."""
from __future__ import annotations

import time

import pytest

from school.modules.links import files

from .test_lists import NOTHING, bring, look, out, school
from .test_who import oneroster, sheet, students

KIDS = [("Ada", "One"), ("Bea", "Two"), ("Cem", "Three"), ("Dov", "Four"), ("Eli", "Five"), ("Fay", "Six")]


def six(name: str) -> tuple[str, object, list[list]]:
    """A school with six children in two classes, and its own list as rows."""
    sid, office = school(name, 0, ("8A", "8B"))
    bring(office, sheet(*[["", g, f, "8A" if i < 3 else "8B", 8, f"{g.lower()}@example.org"] for i, (g, f) in enumerate(KIDS)]))
    return sid, office, [[uid, *s[0].split(), s[2][0], 8, s[1]] for uid, s in students(sid).items()]


def slip(rows: list[list], *columns: int) -> list[list]:
    """These columns one row further down, the last one on top: what happens when somebody sorts or moves only them."""
    return [[rows[i - 1][n] if n in columns else v for n, v in enumerate(row)] for i, row in enumerate(rows)]


@pytest.mark.parametrize("columns, top, each", [
    ((0,), "slipped_ids", "id_name"),  # only the IDs
    ((5,), "slipped_emails", "id_email"),  # only the e-mails
    ((0, 5), "slipped_ids", "id_name"),  # the IDs and the e-mails together: they agree, and only the name says something else
    ((1, 2), "slipped_ids", "id_name"),  # both names
    ((1, 2, 3), "slipped_ids", "id_name"),
    ((1,), "slipped_names", ""),  # only the given names: nobody has such a name, but each of them is the name of another row
    ((2,), "slipped_names", ""),
    ((1, 5), "slipped_emails", "id_email"),
])
def test_a_column_that_slipped_changes_no_child(columns, top, each):
    """Before: "changed 5, moved 2", ready; after it one child had the name and the sign-in of another."""
    sid, office, rows = six(f"Slipped {columns}")
    before = students(sid)
    data = sheet(*slip(rows, *columns))
    p = look(office, data)
    first = p.questions[0]
    assert not p.ready and (first["key"], first["why"], first["n"], first["answer"]) == ("list:slipped", top, 6, "")
    assert not look(office, data, {"list:slipped": "new"}).ready, "there is no such answer"
    asked = [q for q in p.questions if q["of"] == "student"]
    assert [q["why"] for q in asked] == [each] * (6 if each else 0) and not any(q["other"] for q in asked)
    if each:
        assert not p._of("student_change", "student") and not look(office, data, {"list:slipped": "rows"}).ready, "then each row is asked about"
    assert students(sid) == before


def test_a_row_with_the_id_of_one_and_the_name_of_another_is_what_the_office_says():
    sid, office, rows = six("One Row")
    (ada, *_), (bea, *_) = rows[:2]
    data = sheet([ada, "bea", "TWO", "8B", 8, "bea@example.org"])  # the ID of Ada, everything else of Bea
    p = look(office, data)
    (q,) = p.questions
    assert not p.ready and (q["why"], q["holder"], q["other"]) == ("id_name", "Bea Two", False)
    assert [(x["id"], x["given"], x["aside"]) for x in q["choices"]] == [(ada, "Ada", []), (f"{ada}|email", "Ada", ["email"]), (bea, "Bea", ["id"])]
    p = look(office, data, {f"id:{ada}": bea})
    assert p.ready and [(m["uid"], m["joins"]) for m in p.moved()] == [(bea, ["8B"])] and p.counts()["linked"] == 0
    assert not look(office, data, {f"id:{ada}": "new"}).ready
    bring(office, data, {f"id:{ada}": bea})
    assert students(sid)[ada] == ["Ada One", "ada@example.org", ["8A"], True] and students(sid)[bea] == ["bea TWO", "bea@example.org", ["8B"], True]


def test_the_same_with_the_ids_of_another_program():
    sid, office = school("One Row Outside", 0, ("8A",))
    names = [(f"u{i}", g, f, f"{g.lower()}@example.org") for i, (g, f) in enumerate(KIDS)]
    sits = [(u[0], "c1") for u in names]
    bring(office, oneroster(names, [("c1", "8A", "08")], sits))
    before = students(sid)
    p = look(office, oneroster([(names[i - 1][0], *u[1:]) for i, u in enumerate(names)], [("c1", "8A", "08")], sits))
    assert not p.ready and p.questions[0]["why"] == "slipped_ids" and p.open == 7
    p = look(office, oneroster([("u0", "Bea", "Two", "")], [("c1", "8A", "08")], [("u0", "c1")]))
    assert [q["why"] for q in p.questions] == ["id_name"]
    assert students(sid) == before


def test_accents_and_the_other_order_of_the_names_say_who_it_is_too():
    sid, office = school("Written Otherwise", 0, ("8A",))
    bring(office, sheet(["", "René", "Ben-Ari", "8A", 8, ""], ["", "Dana", "Levi", "8A", 8, ""]))
    rene, dana = students(sid) if list(students(sid).values())[0][0].startswith("René") else list(students(sid))[::-1]
    for row in ([dana, "RENE", "Ben Ari", "8A", 8, ""], [dana, "Ben-Ari", "René", "8A", 8, ""]):
        p = look(office, sheet(row))
        assert [q["why"] for q in p.questions] == ["id_name"] and p.questions[0]["choices"][1]["uid"] == rene, row
    p = look(office, sheet(["", "Levi", "Dana", "8A", 8, ""]))
    assert [(q["why"], q["choices"][0]["uid"]) for q in p.questions] == [("order", dana)], "without an ID: before, a second child"
    p = look(office, sheet(["", "rene", "ben ari", "8A", 8, ""]))
    assert not p.questions and p.counts()["new"] == 0, "the only René of this class, however he is written"


def test_a_whole_list_with_the_two_names_exchanged_is_one_question():
    _, office, rows = six("Exchanged")
    p = look(office, sheet(*[[r[0], r[2], r[1], *r[3:]] for r in rows]))
    assert not p.ready and [(q["key"], q["why"], q["n"]) for q in p.questions] == [("list:slipped", "names_exchanged", 6)]
    p = look(office, sheet(*[["", r[2], r[1], r[3], 8, ""] for r in rows]))
    assert not p.ready and p.questions[0]["why"] == "names_exchanged" and p.counts()["new"] == 0 and p.open == 7


def test_a_new_child_written_over_the_row_of_another_is_a_question():
    """The office takes the row of a child who has gone and writes a new one into it: the ID stays, and with it the account."""
    sid, office, rows = six("Written Over")
    ada = rows[0][0]
    data = sheet([ada, "Zoe", "New", "8A", 8, "zoe@example.org"])
    p = look(office, data)
    assert [(q["why"], q["other"]) for q in p.questions] == [("id_stranger", True)] and not p.ready
    bring(office, data, {f"id:{ada}": "new"})
    assert students(sid)[ada][:2] == ["Ada One", "ada@example.org"] and len(students(sid)) == 7
    assert look(office, sheet([ada, "Ada", "Married", "8A", 8, "ada@example.org"])).ready, "a new family name is a change, not a question"


def test_an_email_of_one_beside_the_name_of_another_without_ids():
    _, office, rows = six("E-Mails Without IDs")
    data = slip([["", *r[1:]] for r in rows], 5)
    p = look(office, sheet(*data))
    assert not p.ready and p.questions[0]["why"] == "slipped_emails" and p.open == 7
    p = look(office, sheet(data[1]))  # the name of Bea, the e-mail of Ada
    (q,) = p.questions
    assert [(x["given"], x["aside"]) for x in q["choices"]] == [("Ada", []), ("Bea", ["email"])]
    p = look(office, sheet(data[1]), {q["key"]: q["choices"][1]["id"]})
    assert p.ready and p.counts() == NOTHING | {"same": 1, "not_in_file": 5}


# ---- nobody comes in twice

def test_a_child_under_a_new_id_is_a_question():
    """Before: "new 1", ready, and two Danas sat in one class."""
    sid, office = school("New ID", 0, ("8A", "8B"))
    bring(office, sheet(["x-dana", "Dana", "Levi", "8A", 8, ""]))
    (dana,) = students(sid)
    for row in (["x-dana-2", "Dana", "Levi", "8A", 8, ""], ["x-dana-2", "Dana", "Levi", "8B", 8, ""], ["x-dana-2", "Dana", "Levi", "8A", 8, "dana@example.org"], ["x-dana-2", "Dana", "Levi", "", "", ""]):
        p = look(office, sheet(row))
        assert not p.ready and [(q["why"], q["choices"][0]["uid"], q["choices"][0]["sid"]) for q in p.questions if q["of"] == "student"] == [("name", dana, "x-dana")], row
    p = look(office, sheet(["x-dana", "Dana", "Levi", "8A", 8, ""], ["x-dana-2", "Dana", "Levi", "8A", 8, ""]))
    assert not p.ready and p.questions[0]["row"] == 3, "beside her in the same class: one child or two?"
    assert look(office, sheet(["x-dana", "Dana", "Levi", "8A", 8, "a@example.org"], ["x-dana-2", "Dana", "Levi", "8A", 8, "b@example.org"])).ready is False, "she had no e-mail until now"
    data = sheet(["x-dana-2", "Dana", "Levi", "8A", 8, ""])
    bring(office, data, {"id:x-dana-2": dana})
    assert list(students(sid)) == [dana] and look(office, data).counts() == NOTHING | {"same": 1}


def test_a_oneroster_list_with_new_ids_makes_nobody_twice():
    sid, office = school("New IDs", 0, ("8A",))
    users = [(f"u{i}", g, f, "") for i, (g, f) in enumerate(KIDS)]
    bring(office, oneroster(users, [("c1", "8A", "08")], [(u[0], "c1") for u in users]))
    data = oneroster([(f"n{i}", *u[1:]) for i, u in enumerate(users)], [("c1", "8A", "08")], [(f"n{i}", "c1") for i in range(6)])
    p = look(office, data)
    assert p.open == 6 and p.counts()["new"] == 0
    bring(office, data, {q["key"]: q["choices"][0]["id"] for q in p.questions})
    assert len(students(sid)) == 6 and look(office, data).counts() == NOTHING | {"same": 6}


@pytest.mark.parametrize("sign", ["\u200e", "\u200f", "\u202a", "\u202e", "\u2066", "\u2069", "\u200b", "\ufeff", "\u00a0", "\u202f"])
def test_a_sign_that_nobody_sees_makes_no_second_child(sign):
    """Before: "Dana" with U+200F behind it was new, and ready."""
    sid, office = school(f"Unseen {ord(sign):x}", 0, ("8A",))
    bring(office, sheet(["", "Dana", "Levi", "8A", 8, "dana@example.org"]))
    s = sign
    p = look(office, sheet([f"{s}", f"Dana{s}", f"{s}Levi", f"8A{s}", 8, f"{s}dana@example.org"]))
    assert p.ready and p.counts() == NOTHING | {"same": 1}, p.shown("", "")
    p = look(office, oneroster([(f"u1{s}", f"Dana{s}", f"{s}Levi", "")], [("c1", f"8A{s}", "08")], [("u1", "c1")]))
    assert p.ready and (p.counts()["new"], p.counts()["changed"], p.counts()["linked"]) == (0, 0, 1)
    fresh = look(office, sheet(["", f"Zo{s}e", "New", "8A", 8, ""]))
    assert not any(files.INVISIBLE.search(o["given"]) for o in fresh._of("student")), "and none is saved"


# ---- the list of another school

def test_a_list_of_another_school_is_refused_and_does_not_say_whose_it_is():
    """Before: "new 3", ready; and the zip of the other school would have been taken for the school's own program."""
    a, _ = school("Somebody Elses", 6, ("8A",))
    sid, office = school("Not Theirs", 0, ("8A",))
    for kind in ("excel", "oneroster"):
        p = look(office, out(a, kind))
        assert [f.code for f in p.faults] == ["other_school"] and not p.ops and not p.questions
        assert "Somebody" not in p.faults[0].said()["say"] and "Somebody" not in str(p.shown("", ""))
    uid = next(iter(students(a)))
    assert [f.code for f in look(office, sheet(["", "Ada", "One", "8A", 8, ""], [uid.lower(), "Bea", "Two", "8A", 8, ""])).faults] == ["other_school"]
    assert not look(office, sheet([uid.replace("-", ""), "Bea", "Two", "8A", 8, ""])).faults, "an ID of another program that only looks a little like one"
    assert not students(sid)


def test_a_first_list_of_another_program_asks_whether_it_is_of_this_school():
    _, office = school("Which School", 0, ("8A",))
    data = oneroster([("u1", "Ada", "One", "")], [("c1", "8A", "08")], [("u1", "c1")])
    p = look(office, data, {"list:school": ""})
    (q,) = p.questions
    assert not p.ready and (q["of"], q["name"], q["sid"], q["choices"][0]["name"], q["other"]) == ("school", "Other Program School", "org-1", "Which School", False)
    assert not p.shown("oneroster", "")["school_link"]
    bring(office, data)
    assert not look(office, data, {"list:school": ""}).questions, "asked once"


def test_the_id_of_a_teacher_is_no_student():
    sid, office = school("Teacher In The List", 1, ("8A",), office="office@noteacher")
    from school import db
    with db.school_by_id(sid) as c:
        staff = c.execute("select uid from core.person where kind = 'staff'").fetchone()["uid"]
    p = look(office, sheet([staff, "Ada", "One", "8A", 8, ""]))
    assert [(f.row, f.column, f.code) for f in p.faults] == [(2, "ID", "not_a_student")]


# ---- a list in which nobody has a class

@pytest.mark.parametrize("kind", ["oneroster", "excel"])
def test_a_list_without_any_class_is_a_question_before_everybody_leaves(kind):
    """Before: "moved 5", ready."""
    sid, office = school(f"No Class At All {kind}", 0, ("8A",))
    users = [(f"u{i}", g, f, "") for i, (g, f) in enumerate(KIDS)]
    bring(office, oneroster(users, [("c1", "8A", "08")], [(u[0], "c1") for u in users]))
    data = oneroster(users, [("c1", "8A", "08")], []) if kind == "oneroster" else sheet(*[[u[0], u[1], u[2], "", "", ""] for u in users])
    p = look(office, data)
    if kind == "excel":  # an Excel list without a class says nothing about classes: nobody leaves his
        assert p.ready and p.counts() == NOTHING | {"same": 6}
        return
    assert not p.ready and [(q["key"], q["why"], q["n"]) for q in p.questions] == [("list:classes", "no_classes", 6)] and not p.moved()
    assert look(office, data, {"list:classes": "stay"}).counts() == NOTHING | {"same": 6}
    assert look(office, data, {"list:classes": "leave"}).counts()["moved"] == 6


# ---- many rows with one name

@pytest.mark.parametrize("mail", [False, True])
def test_thousands_of_rows_with_one_name_cost_no_more_than_others(mail):
    """Before: 1200 rows took 14 seconds, each row was compared with each other."""
    _, office = school(f"One Name {mail}", 0, ("8A", "8B"))
    rows = [["", "Gal", "Paz", "8A" if i % 2 else "8B", 8, f"g{i}@example.org" if mail else ""] for i in range(4000)]
    data = sheet(*rows)
    start = time.thread_time()
    p = look(office, data) if not mail else None
    if mail:
        bring(office, data)
        start = time.thread_time()
        p = look(office, sheet(*[r[:5] + [""] for r in rows[:-1]]))  # one row fewer, and no e-mail: in 8A as many rows as students, in 8B every row is a question about 4000 students
    spent = time.thread_time() - start
    print(f"4000 rows with one name, e-mails {mail}: {spent:.1f} s of the processor, {p.open} questions")
    assert p.open >= (1999 if mail else 3998) and spent < 12


# ---- the words of a fault, and grades as schools write them

@pytest.mark.parametrize("text, grade", [("ח", 8), ("ז׳", 7), ("ז'", 7), ("גן", 0), ("גן חובה", 0), ("י\"ב", 12), ("י״ב", 12), ("יא", 11), ("כיתה ח", 8), ("٨", 8), ("١٢", 12), ("الثامن", 8), ("الصف الثامن", 8), ("روضة", 0),
                                         ("KG", 0), ("08", 8), ("Grade 8", 8), ("13", 13), ("14", None), ("8א", None), ("٩٩", None), ("?", None)])
def test_a_grade_as_schools_write_it(text, grade):
    assert files.grade_of(text) == grade


@pytest.mark.parametrize("head, grade, year, family", [
    (["שם פרטי", "שם משפחה", "כיתה"], "שכבה", "שנת לימודים", "שם משפחה"),
    (["الاسم الشخصي", "اسم العائلة", "الصف"], "المرحلة", "السنة الدراسية", "اسم العائلة"),
])
def test_a_fault_names_the_column_in_the_language_of_the_sheet(head, grade, year, family):
    """Before: "Grade" and "School year", which do not stand in such a sheet."""
    _, office = school(f"Titles {grade}", 0, ())
    p = look(office, sheet(["Ada", "One", "9A"], head=head))
    assert [(f.column, f.code) for f in p.faults] == [(grade, "grade_needed")]
    p = look(office, sheet(["Ada", "9A"], head=[head[0], head[2]]))
    assert [(f.column, f.code) for f in p.faults] == [(family, "missing_column")]
    p = look(office, sheet(["Ada", "One", "9A", "?"], head=[*head, grade]))
    assert [(f.column, f.code) for f in p.faults] == [(grade, "bad_grade")], "one fault for one cell"
    p = look(office, sheet(["Ada", "One", "9A", "8", "2031"], head=[*head, grade, year]))
    assert [(f.column, f.code) for f in p.faults] == [(year, "unknown_year")]


def test_a_new_student_without_a_family_name_is_said():
    _, office = school("One Name Only", 0, ("8A",))
    p = look(office, sheet(["", "Ada", "", "8A", 8, ""], ["", "Bea", "Two", "8A", 8, ""]))
    assert p.ready and p.shown("excel", "")["notes"] == [{"code": "no_family", "n": 1, "values": ["Ada"]}]


def test_faults_stand_in_the_order_of_the_rows():
    _, office = school("In Order", 0, ("8A",))
    p = look(office, sheet(["", "Ada", "One", "9Z", "", ""], ["", "Bea", "Two", "8A", 8, "no address"], ["", "Cem", "Three", "9Y", "", ""], ["", "Dov", "Four", "8A", 8, "nor this"]))
    rows = [f["row"] for f in p.shown("excel", "")["faults"]]
    assert rows == sorted(rows) and len(rows) == 4

