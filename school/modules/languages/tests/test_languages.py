"""Module 7: the languages, the choice of each person, the glossary and the check of chosen files. Tried with every role, another school and wrong input."""
from __future__ import annotations

import io
import zipfile

import pytest

from school import db
from school.modules.languages.offers import of
from school.people import by_email

EVERYONE = ["student1@haifa", "teacher@haifa", "admin@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"]


def test_three_languages_two_from_right_to_left(client, as_):
    for who in EVERYONE:
        answer = client.get("/languages/known", headers=as_(who))
        assert answer.status_code == 200, (who, answer.text)
    known = {k["code"]: k for k in answer.json()}
    assert list(known) == ["en", "he", "ar"]
    assert known["en"]["dir"] == "ltr" and known["he"]["dir"] == known["ar"]["dir"] == "rtl"
    assert known["en"]["state"] == "works" and known["he"]["state"] == known["ar"]["state"] == "first_version", "honest: nobody who speaks them has checked them yet"
    assert known["en"]["texts"] > 50 and known["he"]["texts"] == known["en"]["texts"] == known["ar"]["texts"], "kit.test.ts demands every text in every language"


def test_texts_of_each_module(client, as_):
    rows = {r["module"]: r for r in client.get("/languages/texts", headers=as_("teacher@haifa")).json()}
    assert {"kit", "languages"} <= set(rows)
    assert rows["kit"]["en"] == rows["kit"]["he"] == rows["kit"]["ar"] > 20
    assert "kit.entries" not in str(rows), "forms of a number count as one text"


@pytest.fixture
def clean():
    yield
    for name in ("student1@haifa", "student2@haifa", "teacher@bergen"):
        me = by_email(f"{name}.example")
        with db.school(me) as c:
            c.execute("delete from languages.choice where person_id = %s", (me.id,))


def test_each_person_chooses_his_own(client, as_, clean):
    first = client.get("/languages/mine", headers=as_("student1@haifa")).json()
    assert first["language"] in ("en", "he", "ar") and first["chosen"] is False
    saved = client.put("/languages/mine", headers=as_("student1@haifa"), json={"language": "ar"})
    assert saved.status_code == 200 and saved.json() == {"language": "ar", "chosen": True}
    assert client.get("/languages/mine", headers=as_("student1@haifa")).json() == {"language": "ar", "chosen": True}
    assert client.put("/languages/mine", headers=as_("student1@haifa"), json={"language": "he"}).json()["language"] == "he", "a second choice replaces the first"
    assert client.get("/languages/mine", headers=as_("student2@haifa")).json()["chosen"] is False, "another student"
    assert client.get("/languages/mine", headers=as_("teacher@bergen")).json()["chosen"] is False, "another school"
    me = by_email("student1@haifa.example")
    with db.school(me) as c:
        assert c.execute("select count(*) as n from languages.choice where person_id = %s", (me.id,)).fetchone()["n"] == 1
        audit = c.execute("select what, detail from core.audit where person_id = %s order by n desc limit 1", (me.id,)).fetchone()
    assert audit["what"] == "language.chosen" and audit["detail"] == {"language": "he"}


def test_wrong_language_and_wrong_person(client, as_, clean):
    for wrong in ({"language": "fr"}, {"language": ""}, {}, {"language": "he", "person_id": "x"}):
        answer = client.put("/languages/mine", headers=as_("student1@haifa"), json=wrong)
        assert answer.status_code in (200, 422), answer.text
        if answer.status_code == 200:
            assert wrong.get("person_id"), "only an unknown field may be passed over, and it changes only the own choice"
            assert client.get("/languages/mine", headers=as_("student2@haifa")).json()["chosen"] is False
        else:
            assert answer.json()["code"] == "wrong_input"
    assert client.put("/languages/mine", headers=as_("platform@uavatar"), json={"language": "he"}).status_code == 403, "the platform belongs to no school: it keeps the language in the browser"
    assert client.get("/languages/mine", headers=as_("platform@uavatar")).json() == {"language": "en", "chosen": False}, "but it may ask: a page never meets a no"
    assert client.get("/languages/mine").status_code == 401


def test_the_choice_stays_behind_the_wall(client, as_, clean):
    client.put("/languages/mine", headers=as_("teacher@bergen"), json={"language": "ar"})
    bergen, haifa = by_email("teacher@bergen.example"), by_email("teacher@haifa.example")
    with db.school(haifa) as c:
        assert c.execute("select count(*) as n from languages.choice where person_id = %s", (bergen.id,)).fetchone()["n"] == 0
        assert of(c, bergen.id) == "en", "a person of another school is not found"
    with db.school(bergen) as c:
        assert of(c, bergen.id) == "ar"


def test_the_language_of_a_person(client, as_, clean):
    student = by_email("student2@haifa.example")
    with db.school(student) as c:
        assert of(c, student.id) == "en", "the practice people have English as their own language"
    client.put("/languages/mine", headers=as_("student2@haifa"), json={"language": "he"})
    with db.school(student) as c:
        assert of(c, student.id) == "he"


def test_the_glossary_is_a_long_list(client, as_):
    first = client.get("/languages/words?size=10", headers=as_("student1@haifa")).json()
    assert first["total"] >= 60 and len(first["rows"]) == 10 and first["page"] == 1
    second = client.get("/languages/words?size=10&page=2", headers=as_("student1@haifa")).json()
    assert not {w["key"] for w in first["rows"]} & {w["key"] for w in second["rows"]}
    every = client.get(f"/languages/words?size=100", headers=as_("platform@uavatar")).json()["rows"]
    assert all(w["en"] and w["he"] and w["ar"] for w in every)
    assert len({w["key"] for w in every}) == len(every) == first["total"]
    assert [w["en"].casefold() for w in every] == sorted(w["en"].casefold() for w in every)
    far = client.get("/languages/words?page=99", headers=as_("teacher@haifa")).json()
    assert far["rows"] == [] and far["total"] == first["total"]
    for wrong in ("page=0", "size=0", "size=101", "q=" + "x" * 81):
        assert client.get(f"/languages/words?{wrong}", headers=as_("teacher@haifa")).status_code == 422


def test_search_in_every_language_also_with_vowel_signs(client, as_):
    find = lambda q: [w["key"] for w in client.get("/languages/words", params={"q": q, "size": 100}, headers=as_("teacher@haifa")).json()["rows"]]
    assert find("CLASS")[:1] and "class" in find("CLASS")
    assert "class" in find("כיתה")
    assert "teacher" in find("מוֹרֶה"), "Hebrew with niqqud finds the word without"
    assert "teacher" in find("مُعَلِّم"), "Arabic with harakat finds the word with only a shadda"
    assert find("zzz-nothing") == []


def _docx() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    return out.getvalue()


def test_chosen_files_are_checked_by_their_content(client, as_):
    sent = [
        ("files", ("chapter 3.pdf", b"%PDF-1.7\n1 0 obj", "application/pdf")),
        ("files", ("board.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 20, "image/png")),
        ("files", ("notes.docx", _docx(), "application/octet-stream")),
        ("files", ("photo.pdf", b"\xff\xd8\xff\xe0" + b"\0" * 20, "application/pdf")),
        ("files", ("run.exe", b"MZ\x90\0", "application/octet-stream")),
        ("files", ("../../secret/שיעור.pdf", b"%PDF-1.4", "application/pdf")),
    ]
    answer = client.post("/languages/files", headers=as_("teacher@haifa"), files=sent)
    assert answer.status_code == 200, answer.text
    got = {f["name"]: f for f in answer.json()}
    assert got["chapter 3.pdf"] | {"size": 0} == {"name": "chapter 3.pdf", "size": 0, "kind": "pdf", "ok": True, "why": ""}
    assert got["board.png"]["kind"] == "png" and got["board.png"]["ok"]
    assert got["notes.docx"]["kind"] == "word" and got["notes.docx"]["ok"]
    assert got["photo.pdf"]["kind"] == "jpeg" and got["photo.pdf"]["why"] == "name", "the name says PDF, the content is a photo"
    assert got["run.exe"]["kind"] == "unknown" and got["run.exe"]["why"] == "kind"
    assert "שיעור.pdf" in got, "only the name, never a folder"


def test_files_limits(client, as_):
    many = [("files", (f"{i}.pdf", b"%PDF-1.4", "application/pdf")) for i in range(11)]
    assert client.post("/languages/files", headers=as_("student1@haifa"), files=many).json()["code"] == "too_many_files"
    assert client.post("/languages/files", headers=as_("student1@haifa")).status_code == 422
    assert client.post("/languages/files", files=many[:1]).status_code == 401
    other = client.post("/languages/files", headers=as_("student1@haifa") | {"Origin": "https://elsewhere.example"}, files=many[:1])
    assert other.status_code == 403, "another website cannot send files here"


def test_what_module_7_holds_about_a_person(client, as_, clean):
    from school.modules.languages.offers import export_person
    student = by_email("student1@haifa.example")
    with db.school(student) as c:
        assert export_person(c, student.id) == {}
    client.put("/languages/mine", headers=as_("student1@haifa"), json={"language": "ar"})
    with db.school(student) as c:
        held = export_person(c, student.id)
    assert held["language"] == "ar" and held["chosen_at"]
    with db.school(by_email("teacher@bergen.example")) as c:
        assert export_person(c, student.id) == {}, "another school sees nothing of him"
