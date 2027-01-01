"""Keys that may also write (point 265): one student, with narrow rights, and what is not clear stays with the office."""
from __future__ import annotations

from school import db

from .test_lists import school


def made(client, as_, name: str, *scopes: str, **more) -> tuple[str, dict, dict]:
    sid, _ = school(f"Writes {name}", students=3, classes=("7A", "7B"), office=f"office@{name}")
    me = as_(f"office@{name}")
    assert client.put(f"/licences/schools/{sid}/switches/api", headers=as_("platform@uavatar"), json={"on": True}).status_code == 200
    key = client.post("/links/keys", headers=me, json={"name": "Registry", "scopes": list(scopes)} | more)
    assert key.status_code == 201, key.text
    return sid, {"Authorization": f"Bearer {key.json()['key']}"}, me


def put(client, key, id, **body):
    return client.put(f"/links/v1/students/{id}", headers=key, json={"given_name": "Nele", "family_name": "Newcomer"} | body)


def classes(client, key) -> dict[str, str]:
    return {k["name"]: k["id"] for k in client.get("/links/v1/classes", headers=key).json()}


def test_a_student_comes_changes_and_goes(client, as_):
    sid, key, _ = made(client, as_, "comes", "students.write", "seats.write", "classes.read")
    k = classes(client, key)
    new = put(client, key, "sis-77", email="nele@example.org", classes=[k["7A"]])
    assert new.status_code == 200 and new.json()["state"] == "new" and new.json()["outside_id"] == "sis-77", new.text
    assert put(client, key, "sis-77", email="nele@example.org", classes=[k["7A"]]).json()["changed"] is False
    assert put(client, key, "sis-77", family_name="Changed", classes=[k["7B"]]).json()["state"] == "changed"
    assert put(client, key, new.json()["id"], family_name="Changed").json()["state"] == "same"  # under his U Avatar ID too; without `classes` they stay
    with db.school_by_id(sid) as c:
        row = c.execute("""select p.family_name, p.email, array_agg(k.name) as classes from core.person p join links.outside o on o.person_id = p.id join core.class_student s on s.person_id = p.id
                           join core.class k on k.id = s.class_id where o.sourced_id = 'sis-77' group by p.id""").fetchone()
    assert row == {"family_name": "Changed", "email": "nele@example.org", "classes": ["7B"]}
    assert put(client, key, "sis-77", classes=[]).json()["changed"]
    gone = put(client, key, "sis-77", active=False)
    assert gone.json()["state"] == "gone" and gone.json()["changed"]
    with db.school_by_id(sid) as c:
        assert c.execute("select p.left_on from core.person p join links.outside o on o.person_id = p.id where o.sourced_id = 'sis-77'").fetchone()["left_on"]
        assert {"student.added", "masters.person_left"} <= {r["what"] for r in c.execute("select what from core.audit where person_id = (select id from links.key)").fetchall()}
    assert put(client, key, "sis-77").json()["state"] == "changed"  # and is back


def test_only_with_the_right(client, as_):
    _, reads, _ = made(client, as_, "reads", "students.read", "classes.read")
    assert put(client, reads, "x-1").json()["code"] == "key_scope"
    _, seats, _ = made(client, as_, "seats", "seats.write")
    assert put(client, seats, "x-1").json()["code"] == "key_scope"
    _, names, _ = made(client, as_, "names", "students.write")
    assert put(client, names, "x-1", classes=["C-0000-0000"]).json()["code"] == "key_scope"
    assert put(client, names, "x-1").status_code == 200
    assert client.put("/links/v1/students/x-1", json={"given_name": "A"}).status_code == 401
    assert client.put("/links/v1/students/x-1", headers=as_("admin@haifa"), json={"given_name": "A"}).status_code == 401  # the office has its own pages


def test_what_is_not_clear_stays_with_the_office(client, as_):
    sid, key, _ = made(client, as_, "clear", "students.write")
    with db.school_by_id(sid) as c:
        him = c.execute("select given_name, family_name from core.person where kind = 'student' and email is null limit 1").fetchone()
    no = put(client, key, "sis-1", given_name=him["given_name"], family_name=him["family_name"])
    assert (no.status_code, no.json()["code"]) == (409, "needs_office")
    assert put(client, key, "sis-2", email="first.student@example.org").json()["code"] in ("needs_office", "wrong_input")
    with db.school_by_id(sid) as c:
        assert not c.execute("select 1 from links.outside").fetchone()


def test_strange_input(client, as_):
    _, key, _ = made(client, as_, "input", "students.write", "seats.write")
    for id, body in (("=1+1", {}), ("a" * 256, {}), ("x", {"given_name": "a\x00"}), ("x", {"given_name": ""}), ("x", {"email": "no"}), ("x", {"given_name": "a" * 101})):
        assert put(client, key, id, **body).status_code == 422, (id, body)
    assert put(client, key, "x", classes=["C-ZZZZ-ZZZZ"]).json()["code"] == "no_class"
    assert put(client, key, "nobody", active=False).json()["code"] == "no_student"


def test_a_class_of_another_school_is_not_there(client, as_):
    _, one, _ = made(client, as_, "one", "students.write", "seats.write", "classes.read")
    _, two, _ = made(client, as_, "two", "students.write", "seats.write", "classes.read")
    assert put(client, two, "sis-9", classes=[classes(client, one)["7A"]]).json()["code"] == "no_class"


def test_a_key_changes_only_so_much_in_a_day(client, as_):
    _, key, me = made(client, as_, "much", "students.write", writes_a_day=12)
    assert put(client, key, "d-1").status_code == 200 and put(client, key, "d-1").status_code == 200  # the second one changes nothing and does not count
    assert put(client, key, "d-1", active=False).status_code == 200  # counts ten times
    assert put(client, key, "d-2", given_name="Other").status_code == 200
    no = put(client, key, "d-3", given_name="Third")
    assert (no.status_code, no.json()["code"]) == (429, "key_writes")
    seen = client.get("/links/keys", headers=me).json()[0]
    assert (seen["wrote_today"], seen["writes_a_day"]) == (12, 12)
