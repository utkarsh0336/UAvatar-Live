"""The knowledge base: folders in folders, files, the bin, who sees what, and the way of one document to an avatar with every yes in between."""
from __future__ import annotations

import hashlib
import time
import uuid

import psycopg
import pytest

from school import db
from school.modules.knowledge import offers as knowledge
from school.modules.library import api, offers
from school.people import by_email

UM, OFFICE, TEACHER, OTHER, FAR = "platform@uavatar", "admin@haifa", "teacher@haifa", "teacher2@haifa", "admin@bergen"
TEXT = b"Keeping the balance\n\nAn equation is like a scale. Both sides weigh the same.\n\nTo keep the balance, we do the same to both sides."
LICENCE = {"licence": "Invented for the tests", "allowed_by": "UAvatar", "sure": True}


@pytest.fixture(autouse=True)
def empty(database):
    """Every test begins without folders and without knowledge."""
    with db.pool().connection() as c:
        c.execute("""delete from library.given; delete from library.item; delete from library.ours; delete from knowledge.attached; delete from knowledge.set_book; delete from knowledge.kset;
                     delete from knowledge.passage; delete from knowledge.book; delete from knowledge.proposal""")
    yield


@pytest.fixture
def do(client, as_):
    """do("teacher@haifa", "GET", "/library/folders/top") gives the answer; with ok= another number than 2xx is wanted."""

    def one(who: str, method: str, path: str, ok: int | None = None, **more):
        said = client.request(method, path, headers=as_(who), **more)
        assert said.status_code == ok if ok else said.status_code < 300, f"{who} {method} {path}: {said.status_code} {said.text[:300]}"
        return said.json() if said.content and "json" in said.headers.get("content-type", "") else said.content

    return one


@pytest.fixture
def put(do):
    """put("teacher@haifa", "mine", "a.txt") uploads a small text and gives the item."""
    return lambda who, at="top", name="balance.txt", content=TEXT, ok=None, **form: do(who, "POST", "/library/files", ok, files={"file": (name, content)},
                                                                                     data={"at": at, "subject": "maths", "grade": 8, "language": "en"} | form)


def names(folder: dict) -> list[str]:
    return [t["name"] or t["id"] for t in folder["things"]]


def until(do, who: str, id: str, state: str) -> dict:
    """The reading goes on in the background: wait until the avatar has it."""
    for _ in range(200):
        item = do(who, "GET", f"/library/items/{id}")
        if [g["state"] for g in item["given"]] == [state]:
            return item
        time.sleep(0.05)
    raise AssertionError(f"not {state} in ten seconds: {item['given']}")


def test_folders_in_folders_and_what_lies_in_them(do, put):
    maths = do(OFFICE, "POST", "/library/folders", json={"name": "Mathematics", "subject": "maths"})
    inner = do(OFFICE, "POST", "/library/folders", json={"name": "Class 8", "at": maths["id"], "grade": 8})
    file = put(OFFICE, inner["id"], subject="", grade="", language="en")
    assert (file["subject"], file["grade"], file["reading"], file["format"], file["pages"]) == ("maths", 8, "read", "text", 1), "subject and class level come from the folders around it"
    assert file["begins"].startswith("Keeping the balance") and file["outline"] == [{"page": 1, "text": "Keeping the balance"}]
    assert [p["name"] for p in file["path"]] == ["Haifa Practice School", "Mathematics", "Class 8"]
    top = do(TEACHER, "GET", "/library/folders/top")
    assert names(top) == ["mine", "Mathematics"] and top["things"][1]["files"] == 1 and not top["may_add"]
    seen = do(TEACHER, "GET", f"/library/folders/{inner['id']}")
    assert names(seen) == ["balance.txt"] and not seen["things"][0]["mine"] and not seen["may_add"] and seen["subject"] == "maths" and seen["grade"] == 8
    assert do(OFFICE, "POST", "/library/folders", 409, json={"name": "mathematics"})["code"] == "name_there"
    assert put(OFFICE, inner["id"])["name"] == "balance (2).txt", "a second upload never replaces the first"
    assert do(TEACHER, "GET", f"/library/items/{file['id']}/file") == TEXT


def test_rename_move_and_no_folder_into_itself(do, put):
    a, b = (do(OFFICE, "POST", "/library/folders", json={"name": n}) for n in ("A", "B"))
    inner = do(OFFICE, "POST", "/library/folders", json={"name": "Inner", "at": a["id"]})
    file = put(OFFICE, inner["id"])
    assert do(OFFICE, "PATCH", f"/library/items/{a['id']}", 409, json={"at": inner["id"]})["code"] == "into_itself"
    assert do(OFFICE, "PATCH", f"/library/items/{a['id']}", 409, json={"at": a["id"]})["code"] == "into_itself"
    do(OFFICE, "PATCH", f"/library/items/{inner['id']}", json={"at": b["id"], "name": "Moved"})
    assert [p["name"] for p in do(OFFICE, "GET", f"/library/items/{file['id']}")["path"]] == ["Haifa Practice School", "B", "Moved"]
    assert do(OFFICE, "PATCH", f"/library/items/{b['id']}", 409, json={"name": "a"})["code"] == "name_there"
    assert do(OFFICE, "PATCH", f"/library/items/{b['id']}", 422, json={"name": " \n "})["code"] == "no_name"
    assert {t["name"] for t in do(OFFICE, "GET", "/library/tree")} == {"Haifa Practice School", "A", "B", "Moved"}
    deep = b["id"]
    for i in range(20):
        said = do(OFFICE, "POST", "/library/folders", 201 if i < api.MOST_DEEP - 1 else 409, json={"name": "x", "at": deep})
        if said.get("code"):
            assert said["code"] == "too_deep"
            break
        deep = said["id"]
    else:
        raise AssertionError("folders without end")


def test_the_bin_first_and_for_good_only_from_there(do, put):
    f = do(OFFICE, "POST", "/library/folders", json={"name": "Old"})
    file = put(OFFICE, f["id"])
    path = api._folder_of_files(by_email("admin@haifa.example").school_id) / hashlib.sha256(TEXT).hexdigest()
    assert path.is_file()
    assert do(OFFICE, "DELETE", f"/library/items/{f['id']}?for_good=true", 409)["code"] == "not_in_bin"
    do(OFFICE, "DELETE", f"/library/items/{f['id']}")
    assert names(do(OFFICE, "GET", "/library/folders/top")) == [] and names(do(OFFICE, "GET", "/library/folders/bin")) == ["Old"]
    assert do(OFFICE, "GET", "/library/folders/bin")["things"][0]["files"] == 1
    do(TEACHER, "GET", f"/library/items/{file['id']}", 404)
    do(OFFICE, "POST", "/library/folders", json={"name": "Old"})
    back = do(OFFICE, "POST", f"/library/items/{f['id']}/back")
    assert back["name"] == "Old (2)" and back["files"] == 1, "everything inside comes back, and the name is free"
    do(OFFICE, "DELETE", f"/library/items/{f['id']}")
    do(OFFICE, "DELETE", f"/library/items/{f['id']}?for_good=true")
    do(OFFICE, "GET", f"/library/items/{file['id']}", 404)
    assert not path.exists(), "the file is gone too"


def test_after_thirty_days_the_bin_empties_itself(do, put):
    file = put(OFFICE)
    do(OFFICE, "DELETE", f"/library/items/{file['id']}")
    with db.pool().connection() as c:
        c.execute("update library.item set binned_at = now() - interval '31 days'")
    assert do(OFFICE, "GET", "/library/folders/bin")["things"] == []


def test_a_teacher_has_a_place_of_the_own_that_no_other_teacher_sees(do, put):
    mine = put(TEACHER, "mine")
    assert do(TEACHER, "POST", "/library/folders", 403, json={"name": "For all"})["code"] == "not_yours"
    school = do(OFFICE, "POST", "/library/folders", json={"name": "School"})
    put(TEACHER, school["id"], ok=403)
    do(TEACHER, "PATCH", f"/library/items/{mine['id']}", 403, json={"at": school["id"]})
    for what in ("", "/file"):
        do(OTHER, "GET", f"/library/items/{mine['id']}{what}", 404)
    do(OTHER, "PATCH", f"/library/items/{mine['id']}", 404, json={"name": "x"})
    do(OTHER, "DELETE", f"/library/items/{mine['id']}", 404)
    assert do(OTHER, "GET", "/library/find?q=balance") == []
    # the office sees everything of its school, and changes only the school's
    top = do(OFFICE, "GET", "/library/folders/top")
    assert names(top) == ["School", "teachers"]
    who = do(OFFICE, "GET", "/library/folders/teachers")["things"][0]
    assert who["name"] == "Dana Levi" and names(do(OFFICE, "GET", f"/library/folders/{who['id']}")) == ["balance.txt"]
    assert do(OFFICE, "PATCH", f"/library/items/{mine['id']}", 403, json={"name": "x"})["code"] == "not_yours"
    assert [p["name"] or p["id"] for p in do(OFFICE, "GET", f"/library/items/{mine['id']}")["path"]] == ["Haifa Practice School", "teachers", "Dana Levi"]
    do(OTHER, "GET", "/library/folders/teachers", 404)
    do(OTHER, "GET", f"/library/folders/{who['id']}", 404)


def test_another_school_sees_nothing(do, put, bergen, haifa):
    f = do(OFFICE, "POST", "/library/folders", json={"name": "School"})
    file = put(OFFICE, f["id"])
    do(OFFICE, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})
    for who in (FAR, "teacher@bergen"):
        assert do(who, "GET", "/library/find?q=balance") == []
        for method, path, body in (("GET", f"/library/folders/{f['id']}", None), ("GET", f"/library/items/{file['id']}", None), ("GET", f"/library/items/{file['id']}/file", None),
                                   ("PATCH", f"/library/items/{file['id']}", {"name": "x"}), ("DELETE", f"/library/items/{file['id']}", None),
                                   ("POST", f"/library/items/{file['id']}/avatars", {"avatar": "eitan"}), ("DELETE", f"/library/items/{file['id']}/avatars/eitan", None)):
            do(who, method, path, 404, json=body)
        do(who, "POST", "/library/folders", 404, json={"name": "x", "at": f["id"]})
    assert do(FAR, "GET", f"/library/folders/of-{haifa.id}", 404)["code"] == "no_item"
    with db.school(bergen) as c:
        for table in ("item", "given"):
            assert c.execute(f"select count(*) as n from library.{table}").fetchone()["n"] == 0
        assert c.execute("update library.item set name = 'x' where id = %s", (file["id"],)).rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(bergen) as c:
        c.execute("insert into library.item (school_id, kind, name) values (%s, 'folder', 'x')", (haifa.school_id,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(bergen) as c:
        c.execute("insert into library.ours (kind, name, shared) values ('folder', 'x', true)")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
        c.execute("select * from library.item")


def test_students_and_parents_stay_outside(client, as_):
    for who in ("student1@haifa", "parent@haifa", "trustee@haifa"):
        for method, path in (("GET", "/library/folders/top"), ("GET", "/library/find?q=a"), ("GET", "/library/waiting"), ("POST", "/library/folders")):
            assert client.request(method, path, headers=as_(who), json={"name": "x"} if method == "POST" else None).status_code == 403, (who, path)
    assert client.get("/library/folders/top").status_code == 401
    assert client.get("/library/waiting", headers=as_(TEACHER)).json()["code"] == "no_right"


def test_uavatar_shares_with_all_schools_and_keeps_the_rest(do, put):
    draft = do(UM, "POST", "/library/folders", json={"name": "Next year", "at": "drafts"})
    file = put(UM, draft["id"])
    assert names(do(UM, "GET", "/library/folders/top")) == ["drafts"] and [p["id"] for p in file["path"]] == ["top", "drafts", draft["id"]]
    assert names(do(TEACHER, "GET", "/library/folders/top")) == ["mine"]
    do(TEACHER, "GET", f"/library/items/{file['id']}", 404)
    do(UM, "PATCH", f"/library/items/{draft['id']}", json={"at": "top"})
    for who in (TEACHER, OFFICE, FAR):
        assert "uavatar" in names(do(who, "GET", "/library/folders/top"))
        assert names(do(who, "GET", "/library/folders/uavatar")) == ["Next year"] and do(who, "GET", f"/library/items/{file['id']}/file") == TEXT
        do(who, "PATCH", f"/library/items/{file['id']}", 403, json={"name": "x"})
        do(who, "DELETE", f"/library/items/{file['id']}", 403)
    do(UM, "PATCH", f"/library/items/{file['id']}", json={"at": "drafts"})
    do(TEACHER, "GET", f"/library/items/{file['id']}", 404)
    do(UM, "GET", "/library/folders/mine", 404)


def test_a_teachers_file_needs_the_yes_of_the_office_and_of_uavatar(do, put, client, as_, haifa, bergen):
    file = put(TEACHER, "mine")
    asked = do(TEACHER, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})
    assert asked["asked"] == 1 and asked["item"]["given"] == [{"avatar": "eitan", "name": "Eitan", "state": "office", "reason": "", "answer": ""}]
    assert do(TEACHER, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})["asked"] == 0, "asked once is enough"
    assert do(TEACHER, "PATCH", f"/library/items/{file['id']}", 409, json={"grade": 9})["code"] == "taught_from"
    assert do(UM, "GET", "/library/waiting") == [] and do(FAR, "GET", "/library/waiting") == []
    waits = do(OFFICE, "GET", "/library/waiting")
    assert [(w["name"], w["asked_name"], w["subject"], w["grade"]) for w in waits] == [("balance.txt", "Dana Levi", "maths", 8)] and do(OFFICE, "GET", "/library/folders/top")["waiting"] == 1
    assert do(OFFICE, "GET", f"/library/waiting/{waits[0]['id']}/file") == TEXT
    do(FAR, "POST", f"/library/waiting/{waits[0]['id']}", 404, json={"yes": True})
    with db.school(haifa) as c:
        assert not knowledge.answer(c, "What is an equation like?", avatar_id=None)["sure"], "nobody said yes yet"
    assert do(OFFICE, "POST", f"/library/waiting/{waits[0]['id']}", json={"yes": True}) == {"waiting": 0}
    assert do(TEACHER, "GET", f"/library/items/{file['id']}")["given"][0]["state"] == "uavatar"
    waits = do(UM, "GET", "/library/waiting")
    assert [(w["school"], w["office_name"], w["avatar"]) for w in waits] == [("Haifa Practice School", "Ruth Halevi", "eitan")]
    assert do(UM, "POST", f"/library/waiting/{waits[0]['id']}", 422, json={"yes": True})["code"] == "needs_licence"
    do(UM, "POST", f"/library/waiting/{waits[0]['id']}", json={"yes": True, **LICENCE})
    until(do, TEACHER, file["id"], "on")
    with db.school(haifa) as c:
        eitan = c.execute("select id from core.avatar where trainer_id = 'eitan'").fetchone()["id"]
        said = knowledge.answer(c, "How do we keep the balance?", avatar_id=eitan)
        assert said["sure"] and "balance" in str(said["sources"]), said
    with db.school(bergen) as c:
        eitan = c.execute("select id from core.avatar where trainer_id = 'eitan'").fetchone()["id"]
        assert not knowledge.answer(c, "How do we keep the balance?", avatar_id=eitan)["sure"], "a school's own document is only for that school"
    # off again: at once, without anybody's yes
    assert do(TEACHER, "DELETE", f"/library/items/{file['id']}/avatars/eitan")["given"] == []
    with db.school(haifa) as c:
        assert not knowledge.search(c, "balance", None, None, "en", avatar_id=c.execute("select id from core.avatar where trainer_id = 'eitan'").fetchone()["id"])


def test_no_with_a_reason_and_asked_again(do, put):
    file = put(TEACHER, "mine")
    do(TEACHER, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})
    w = do(OFFICE, "GET", "/library/waiting")[0]
    assert do(OFFICE, "POST", f"/library/waiting/{w['id']}", 422, json={"yes": False})["code"] == "no_reason"
    do(OFFICE, "POST", f"/library/waiting/{w['id']}", json={"yes": False, "reason": "name", "words": "Please leave out page 3"})
    assert do(TEACHER, "GET", f"/library/items/{file['id']}")["given"] == [{"avatar": "eitan", "name": "Eitan", "state": "no", "reason": "name", "answer": "Please leave out page 3"}]
    do(OFFICE, "POST", f"/library/waiting/{w['id']}", 404, json={"yes": True})
    do(TEACHER, "PATCH", f"/library/items/{file['id']}", json={"grade": 9})
    assert do(TEACHER, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})["asked"] == 1
    do(OFFICE, "POST", f"/library/waiting/{do(OFFICE, 'GET', '/library/waiting')[0]['id']}", json={"yes": True})
    do(UM, "POST", f"/library/waiting/{do(UM, 'GET', '/library/waiting')[0]['id']}", json={"yes": False, "reason": "copy"})
    given = do(TEACHER, "GET", f"/library/items/{file['id']}")["given"][0]
    assert (given["state"], given["reason"]) == ("no", "copy") and do(UM, "GET", "/library/waiting") == []


def test_a_whole_folder_for_an_avatar_and_what_cannot_go(do, put):
    f = do(UM, "POST", "/library/folders", json={"name": "Equations"})
    one, two = put(UM, f["id"], "one.txt"), put(UM, f["id"], "two.txt", TEXT + b"\n\nA variable is a letter that stands for a number.")
    put(UM, f["id"], "nothing.txt", subject="", grade="")
    link = do(UM, "POST", "/library/links", json={"url": "openmaths.example/fractions", "at": f["id"]})
    assert link["url"] == "https://openmaths.example/fractions" and link["name"] == "openmaths.example"
    assert do(UM, "POST", f"/library/items/{link['id']}/avatars", 409, json={"avatar": "eitan", **LICENCE})["code"] == "link_not_read"
    assert do(UM, "POST", f"/library/items/{f['id']}/avatars", 422, json={"avatar": "eitan"})["code"] == "needs_licence"
    assert do(UM, "POST", f"/library/items/{f['id']}/avatars", 404, json={"avatar": "nobody", **LICENCE})["code"] == "no_avatar"
    said = do(UM, "POST", f"/library/items/{f['id']}/avatars", json={"avatar": "eitan", **LICENCE})
    assert (said["asked"], said["left_out"]) == (2, 2)
    until(do, UM, one["id"], "on"), until(do, UM, two["id"], "on")
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from knowledge.kset").fetchone()["n"] == 1, "one set for one avatar, subject and class level"
    assert do(OFFICE, "GET", f"/library/items/{one['id']}")["given"][0]["state"] == "on", "a school sees it at the shared file"
    # off and on again takes the approved book; into the bin takes it away
    do(UM, "DELETE", f"/library/items/{one['id']}/avatars/eitan")
    do(UM, "POST", f"/library/items/{one['id']}/avatars", json={"avatar": "eitan", **LICENCE})
    until(do, UM, one["id"], "on")
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from knowledge.book").fetchone()["n"] == 2
    do(UM, "DELETE", f"/library/items/{f['id']}")
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from knowledge.set_book").fetchone()["n"] == 0
    do(UM, "DELETE", f"/library/items/{f['id']}?for_good=true")
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from knowledge.passage").fetchone()["n"] == 0
        assert c.execute("select array_agg(distinct state) as s from knowledge.book").fetchone()["s"] == ["withdrawn"]


def test_only_what_is_a_document_and_not_too_large(do, put, monkeypatch):
    assert put(OFFICE, name="a.exe", content=b"MZ\x00\x01\x02", ok=422)["code"] == "unreadable"
    assert put(OFFICE, content=b"", ok=422)["code"] == "empty_file"
    assert do(OFFICE, "POST", "/library/links", 422, json={"url": "javascript:alert(1)"})["code"] == "no_address"
    monkeypatch.setattr(api, "MOST_MB", 0)
    assert put(OFFICE, ok=413)["code"] == "too_large"
    monkeypatch.undo()
    picture = put(OFFICE, name="../../balance.png", content=b"\x89PNG\r\n\x1a\n" + b"0" * 40)
    assert picture["name"] == ".. .. balance.png" and picture["format"] == "picture" and picture["reading"] == "unreadable"
    assert do(OFFICE, "POST", f"/library/items/{picture['id']}/avatars", 409, json={"avatar": "eitan"})["code"] == "no_text"
    said = do(OFFICE, "PATCH", f"/library/items/{picture['id']}", json={"about": "A scale with three bags on the left and fifteen balls on the right."})
    assert said["reading"] == "read", "the words about a picture are what an avatar knows of it"
    assert do(OFFICE, "POST", f"/library/items/{picture['id']}/avatars", json={"avatar": "eitan"})["asked"] == 1


def test_what_is_handed_in_can_be_taken_back(do, put):
    file = put(OFFICE)
    do(OFFICE, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})
    assert len(do(UM, "GET", "/library/waiting")) == 1
    do(OFFICE, "DELETE", f"/library/items/{file['id']}")
    assert do(UM, "GET", "/library/waiting") == [] and do(OFFICE, "POST", f"/library/items/{file['id']}/back")["given"] == [], "back from the bin it needs a new yes"


def test_strange_addresses(do):
    for at in ("nowhere", "of-x", f"of-{uuid.uuid4()}", str(uuid.uuid4()), "drafts"):
        do(OFFICE, "GET", f"/library/folders/{at}", 404)
    do(OFFICE, "POST", "/library/folders", 404, json={"name": "x", "at": "mine"})
    do(OFFICE, "GET", "/library/find?q=%25_%5C")


def test_what_is_held_about_a_person_and_its_end(do, put):
    file = put(TEACHER, "mine")
    me = by_email("teacher@haifa.example")
    with db.school(me) as c:
        assert [d["name"] for d in offers.export_person(c, me.id)["knowledge_base"]] == ["balance.txt"]
        assert offers.export_person(c, by_email("teacher2@haifa.example").id) == {}
        assert offers.forget_person(c, me.id) == 1
    do(TEACHER, "GET", f"/library/items/{file['id']}", 404)


def test_the_number_that_the_start_page_shows(do, put, client, as_, haifa):
    """offers.waiting: for the bell of the school's office, and nobody else's."""
    file = put(TEACHER, "mine")
    do(TEACHER, "POST", f"/library/items/{file['id']}/avatars", json={"avatar": "eitan"})
    with db.school(haifa) as c:
        assert (offers.waiting(c, by_email(f"{OFFICE}.example")), offers.waiting(c, haifa), offers.waiting(c, by_email("parent@haifa.example"))) == (1, 0, 0)
    with db.platform() as c:
        assert offers.waiting(c, by_email(f"{UM}.example")) == 0, "the school's office comes first"
    waits = do(OFFICE, "GET", "/library/waiting")
    do(OFFICE, "POST", f"/library/waiting/{waits[0]['id']}", json={"yes": True})
    with db.platform() as c:
        assert offers.waiting(c, by_email(f"{UM}.example")) == 1
