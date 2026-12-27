"""UMaster: the school's office manages every list, and nobody else sees one. The other school stays behind its wall."""
from __future__ import annotations

from datetime import date

import pytest

from school import db
from school.modules.masters import store
from school.people import by_email
from school.problems import Refused

OFFICE = "admin@haifa"


@pytest.fixture
def ask(client, as_):
    def call(method: str, path: str, who: str = OFFICE, **body):
        return client.request(method, f"/masters{path}", headers=as_(who), **({"json": body} if body else {}))

    return call


def first(rows: list[dict], **wanted) -> dict:
    return next(r for r in rows if all(r[k] == v for k, v in wanted.items()))


def test_only_the_office_of_the_school(ask):
    for who in ("admin@haifa", "principal@haifa"):
        assert ask("GET", "/summary", who).status_code == 200, who
    for who in ("teacher@haifa", "teacher2@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"):
        for method, path in (("GET", "/summary"), ("GET", "/people/students"), ("POST", "/years"), ("GET", "/excel/template"), ("PATCH", "/school")):
            assert ask(method, path, who).status_code == 403, (who, path)
    assert ask("GET", "/summary", "").status_code == 401


def test_the_other_school_stays_behind_its_wall(ask):
    haifa_class = ask("GET", "/classes").json()[0]
    bergen = ask("GET", "/people/students", "admin@bergen").json()
    assert bergen and all(s["uid"] not in {x["uid"] for x in ask("GET", "/people/students").json()} for s in bergen)
    assert ask("GET", f"/classes/{haifa_class['id']}", "admin@bergen").status_code == 404
    change = {"name": "X", "grade": 8, "year_id": haifa_class["year_id"]}
    assert ask("PATCH", f"/classes/{haifa_class['id']}", "admin@bergen", **change).status_code == 404
    student = first(ask("GET", "/people/students").json(), given_name="Noam")
    assert ask("POST", f"/classes/{ask('GET', '/classes', 'admin@bergen').json()[0]['id']}/students", "admin@bergen", person_id=student["id"]).status_code == 404
    moved = ask("POST", "/people/students", "admin@bergen", given_name="Stranger", class_id=haifa_class["id"])
    assert moved.status_code == 404 and moved.json()["code"] == "no_class"
    assert ask("POST", f"/people/{student['id']}/left", "admin@bergen", on="2026-12-01").status_code == 404


def test_a_class_with_its_teachers_students_and_timetable(ask, undo):
    year = ask("POST", "/years", name="2030-2031", starts_on="2030-09-01", ends_on="2031-06-30")
    assert year.status_code == 201 and year.json()["state"] == "new"
    assert ask("POST", "/years", name="2030-2031", starts_on="2030-09-01", ends_on="2031-06-30").json()["code"] == "twice"
    assert ask("POST", "/years", name="Back", starts_on="2031-09-01", ends_on="2031-06-30").json()["code"] == "wrong_input"
    art = ask("POST", "/subjects", code="Art", name="Art").json()
    staff = ask("GET", "/people/staff").json()
    dana, karim = first(staff, given_name="Dana"), first(staff, given_name="Karim")
    made = ask("POST", "/classes", name="9C", grade=9, year_id=year.json()["id"], in_charge=dana["id"])
    assert made.status_code == 201, made.text
    group = made.json()["id"]
    guardian = first(ask("GET", "/people/parents").json(), given_name="Miriam")
    assert ask("POST", "/classes", name="9D", grade=9, year_id=year.json()["id"], in_charge=guardian["id"]).json()["code"] == "no_teacher"
    assert ask("POST", "/teaching", class_id=group, subject_id=art["id"], person_id=karim["id"]).json()["state"] == "new"
    three = [ask("POST", "/people/students", given_name=f"Pupil{i}", family_name="Invented", class_id=group).json()["id"] for i in range(3)]
    lesson = {"class_id": group, "subject_id": art["id"], "person_id": karim["id"], "weekday": 2, "starts": "10:00", "minutes": 45}
    assert ask("POST", "/slots", **lesson).status_code == 201
    clash = ask("POST", "/slots", **lesson | {"starts": "10:30", "person_id": None})
    assert clash.status_code == 409 and clash.json()["code"] == "clash", "the same class twice at one time"
    other = ask("POST", "/classes", name="9E", grade=9, year_id=year.json()["id"]).json()["id"]
    assert ask("POST", "/slots", **lesson | {"class_id": other, "starts": "10:15"}).json()["code"] == "clash", "the same teacher in two classes at one time"
    assert ask("POST", "/slots", **lesson | {"class_id": other, "starts": "10:45"}).status_code == 201
    assert ask("POST", "/slots", **lesson | {"starts": "23:30", "minutes": 60}).json()["code"] == "wrong_input"
    seen = ask("GET", f"/classes/{group}").json()
    assert seen["in_charge_name"] == "Dana Levi" and seen["students"] == 3 and {s["id"] for s in seen["students_list"]} == set(three)
    assert [t["teacher"] for t in seen["teaching"]] == ["Karim Mansour"] and len(seen["timetable"]) == 1
    assert ask("DELETE", f"/classes/{group}").json()["code"] == "class_not_empty"
    assert ask("DELETE", f"/years/{year.json()['id']}").json()["code"] == "in_use"
    assert ask("DELETE", f"/classes/{other}").status_code == 204


def test_people_get_an_id_that_never_changes_and_are_never_deleted(ask, undo):
    group = first(ask("GET", "/classes").json(), name="8A")
    made = ask("POST", "/people/students", given_name="Avi", family_name="Inventa", class_id=group["id"], seat="C3")
    assert made.status_code == 201, made.text
    who = made.json()["id"]
    pupil = first(ask("GET", "/people/students").json(), id=who)
    assert pupil["uid"].startswith("S-") and pupil["class_name"] == "8A" and pupil["shown_name"] == "Avi"
    again = ask("POST", "/people/students", given_name="avi", family_name="INVENTA")
    assert again.status_code == 409 and again.json()["code"] == "maybe_twice", "a possible double is shown before saving"
    assert [a["uid"] for a in ask("GET", "/alike?kind=student&given_name=Avi&family_name=Inventa").json()] == [pupil["uid"]]
    assert ask("POST", "/people/students", given_name="Avi", family_name="Inventa", confirmed=True).status_code == 201
    moved = ask("PATCH", f"/people/students/{who}", given_name="Avital", family_name="Inventa", class_id=first(ask("GET", "/classes").json(), name="8B")["id"], uid="S-0000-0000")
    assert moved.json()["state"] == "changed"
    now = first(ask("GET", "/people/students").json(), id=who)
    assert now["uid"] == pupil["uid"] and now["class_name"] == "8B" and now["given_name"] == "Avital"
    assert ask("PATCH", f"/people/staff/{who}", given_name="X", email="x@y.example").json()["code"] == "no_person", "a student is no member of the staff"
    gone = ask("POST", f"/people/{who}/left", on="2026-12-20")
    assert gone.json()["state"] == "changed"
    assert who not in {s["id"] for s in ask("GET", "/people/students").json()} and who in {s["id"] for s in ask("GET", "/people/students?left=true").json()}
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from core.class_student where person_id = %s", (who,)).fetchone()["n"] == 1, "the class and the marks stay"
        assert c.execute("select count(*) as n from core.audit where target = %s and what = 'masters.person_left'", (who,)).fetchone()["n"] == 1
    assert ask("POST", f"/people/{who}/left", on=None).json()["state"] == "changed"


def test_staff_rights_and_who_has_left_cannot_sign_in(ask, undo):
    made = ask("POST", "/people/staff", given_name="Gil", family_name="Inventor", email="gil@haifa.example", rights="teacher", job_title="Art teacher", phone="04-1234567")
    assert made.status_code == 201, made.text
    who = made.json()["id"]
    assert ask("POST", "/people/staff", given_name="Gal", email="GIL@haifa.example").json()["code"] == "email_taken"
    assert by_email("gil@haifa.example").roles == {"teacher"}
    promoted = ask("PATCH", f"/people/staff/{who}", given_name="Gil", family_name="Inventor", email="gil@haifa.example", rights="school_admin", position="office", also_teaches=True,
                   job_title="Art teacher", phone="04-1234567")
    assert promoted.json()["state"] == "changed" and by_email("gil@haifa.example").roles == {"teacher", "school_admin"}
    row = first(ask("GET", "/people/staff").json(), id=who)
    assert row["job_title"] == "Art teacher" and row["position"] == "office"
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from core.audit where target = %s and what = 'masters.rights_changed'", (who,)).fetchone()["n"] == 1
    me = by_email("admin@haifa.example")
    own = ask("PATCH", f"/people/staff/{me.id}", given_name="Ruth", family_name="Halevi", email="admin@haifa.example", rights="teacher")
    assert own.json()["code"] == "own_rights"
    assert ask("POST", f"/people/{me.id}/left", on="2026-12-20").json()["code"] == "own_rights"
    assert ask("POST", f"/people/{who}/left", on="2026-12-20").json()["state"] == "changed"
    assert by_email("gil@haifa.example") is None, "who has left can no longer sign in"


def test_the_last_administrator_stays():
    """A safety net under the rule that nobody takes his own rights: the school never stands without an administrator."""
    office, teacher = by_email("admin@haifa.example"), by_email("teacher@haifa.example")
    with pytest.raises(Refused) as no, store.school(office) as c:
        for who in ("admin", "principal"):
            store.leave(c, teacher, by_email(f"{who}@haifa.example").id, date(2026, 12, 20))
    assert no.value.problem.code == "last_admin"
    assert by_email("principal@haifa.example") is not None, "nothing was kept"


def test_parents_and_their_children(ask, undo):
    noam = first(ask("GET", "/people/students").json(), given_name="Noam")
    made = ask("POST", "/people/parents", given_name="Hadas", family_name="Inventa", language="he", children=[noam["id"]])
    assert made.status_code == 201, made.text
    parent = first(ask("GET", "/people/parents").json(), id=made.json()["id"])
    assert [k["id"] for k in parent["children"]] == [noam["id"]] and parent["roles"] == ["guardian"]
    assert "Hadas Inventa" in [g["name"] for g in first(ask("GET", "/people/students").json(), id=noam["id"])["guardians"]]
    stranger = ask("GET", "/people/students", "admin@bergen").json()[0]
    assert ask("PATCH", f"/people/parents/{parent['id']}", given_name="Hadas", family_name="Inventa", children=[stranger["id"]]).json()["code"] == "no_student"
    trustee = ask("POST", "/people/parents", given_name="Tova", family_name="Inventa", trustee=True)
    assert first(ask("GET", "/people/parents").json(), id=trustee.json()["id"])["position"] == "trustee"


def test_devices_and_avatars_but_never_what_an_avatar_knows(ask, undo, client):
    device = ask("POST", "/devices", name="Room 99", kind="box")
    assert device.status_code == 201
    assert ask("PATCH", f"/devices/{device.json()['id']}", name="Room 99", kind="box", blocked=True).json()["state"] == "changed"
    assert first(ask("GET", "/devices").json(), id=device.json()["id"])["blocked"] is True
    eitan = first(ask("GET", "/avatars").json(), name="Eitan")
    assert eitan["made_by_name"] is None and eitan["languages"] == ["en"]
    made = ask("POST", "/avatars", name="Nour", trainer_id="nour-practice", languages=["ar", "he"])
    nour = first(ask("GET", "/avatars").json(), id=made.json()["id"])
    assert nour["made_by_name"] == "Ruth Halevi" and nour["uid"].startswith("A-") and nour["active"] is True
    off = ask("PATCH", f"/avatars/{nour['id']}", name="Nour", trainer_id="someone-else", languages=["ar"], active=False, knowledge=["all books"])
    assert off.json()["state"] == "changed"
    nour = first(ask("GET", "/avatars").json(), id=nour["id"])
    assert nour["trainer_id"] == "nour-practice" and nour["active"] is False, "the name in the trainer is given once"
    paths = [p for p in client.get("/openapi.json").json()["paths"] if p.startswith("/masters")]
    assert paths and not [p for p in paths if "knowledge" in p], "the school never changes what an avatar knows"


def test_the_school_and_its_curriculum(ask, undo):
    old = ask("GET", "/school").json()
    try:
        assert ask("PATCH", "/school", name="Haifa Practice School", language="he", time_zone="Mars/Olympus").json()["code"] == "no_zone"
        assert ask("PATCH", "/school", name="Haifa Practice School 2", language="he", time_zone="Asia/Jerusalem").json()["state"] == "changed"
        assert ask("GET", "/summary").json()["school"]["name"] == "Haifa Practice School 2"
    finally:
        ask("PATCH", "/school", name=old["name"], language=old["language"], time_zone=old["time_zone"])
    maths = first(ask("GET", "/subjects").json(), code="maths")
    for place, code in enumerate(["equations.balance", "equations.one_step"], 1):
        assert ask("POST", "/topics", subject_id=maths["id"], grade=8, code=code, name=code, place=place).status_code == 201
    assert [t["code"] for t in ask("GET", f"/topics?subject_id={maths['id']}").json()] == ["equations.balance", "equations.one_step"]
    from school.offers import ask as offer
    with store.school(by_email("teacher@haifa.example")) as c:
        assert [t["code"] for t in offer("masters.curriculum", c, maths["id"], 8, stand_in=[])] == ["equations.balance", "equations.one_step"]
    assert ask("POST", "/topics", subject_id=maths["id"], grade=14, code="x", name="x").json()["code"] == "wrong_input"
