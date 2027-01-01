"""The rehearsal of docs/school/security/INCIDENTS.md: three bad days, played through with the same calls and commands that the paper names, each with its time.
`python -m school test safety -k rehearsal -s` prints the times."""
from __future__ import annotations

import time
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from school import backup, db
from school.app import application
from school.people import by_email

WORD = "green rivers run under the bridge"


@contextmanager
def within(what: str, seconds: float):
    began = time.perf_counter()
    yield
    took = time.perf_counter() - began
    print(f"  {what}: {took:.1f} s")
    assert took < seconds, f"{what} took {took:.0f} s"


def signed_in(client, as_, who: str) -> tuple[TestClient, str, str]:
    """Somebody who signs in with a card of the office: (the browser, the id, the U Avatar ID)."""
    person = by_email(f"{who}.example")
    made = client.post(f"/people/accounts/{person.id}/start", headers=as_(f"admin@{who.split('@')[1]}")).json()
    browser = TestClient(application(), raise_server_exceptions=False)
    assert browser.post("/people/start", json={"login": made["uid"], "code": made["code"], "password": WORD}).json()["next"] == "done"
    return browser, person.id, made["uid"]


def test_rehearsal_a_stolen_sign_in(client, as_):
    """A student's tablet is gone, and somebody reads in the account. The office hears of it."""
    thief, id, uid = signed_in(client, as_, "student11@haifa")
    assert thief.get("/me").status_code == 200
    office = as_("admin@haifa")
    with within("stolen sign-in: ended, and seen in the log what was done with it", 60):
        assert client.post(f"/people/accounts/{id}/stop", headers=office).status_code == 204
        assert thief.get("/me").status_code == 401
        assert thief.post("/people/sign-in", json={"login": uid, "password": WORD}).status_code == 401
        ended = client.get("/safety/log", params={"what": "people.stopped"}, headers=office).json()["lines"]
        assert uid in [line["target"] for line in ended]
        done = client.get("/safety/log", params={"who": uid}, headers=office).json()["lines"]
        assert "people.signed_in" in {line["what"] for line in done}, "what was done with this account, and when"


def test_rehearsal_somebody_sees_what_is_not_theirs(client, as_):
    """A teacher has a class by mistake, and looked at a student of it. The way is closed, and the office knows who saw what."""
    office, teacher, doer, student = as_("admin@haifa"), as_("teacher2@haifa"), by_email("teacher2@haifa.example"), by_email("student1@haifa.example")
    report = f"/reports/student/{student.id}"
    assert client.get(report, headers=teacher).status_code in (403, 404), "not hers"
    with db.school(by_email("admin@haifa.example")) as c:
        of = c.execute("select class_id::text as class_id, (select subject_id::text from core.teaches limit 1) as subject_id from core.class_student where person_id = %s", (student.id,)).fetchone()
    seen = lambda: client.get("/safety/log", params={"what": "report.read", "who": doer.uid}, headers=office).json()
    before = seen()["total"]  # what the tests of other modules had this teacher read
    wrong = client.post("/masters/teaching", json=of | {"person_id": doer.id}, headers=office)
    assert wrong.status_code == 201 and client.get(report, headers=teacher).status_code == 200, wrong.text
    with within("wrong access: closed, and in the log who saw which student", 60):
        assert client.delete(f"/masters/teaching/{wrong.json()['id']}", headers=office).status_code == 204
        assert client.get(report, headers=teacher).status_code in (403, 404)
        log = seen()
        assert log["total"] == before + 1 and log["lines"][0]["target"] == student.uid, log  # the newest stands first
        assert client.get("/safety/log/check", headers=office).json()["whole"], "and nobody changed the log"


def test_rehearsal_the_database_is_lost(database, tmp_path, monkeypatch):
    """The disk with the database is gone. The newest copy comes back into an empty place, and the same people are there."""
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
    with db.pool().connection() as c:
        people = c.execute("select count(*) as n from core.person").fetchone()["n"]
    made = backup.make()
    began = datetime.now(UTC)
    with within("lost database: the newest copy is back and compared", 3600):
        said = backup.prove(made["name"])
    assert datetime.fromisoformat(backup.proof()["proven_at"]) >= began and said["rows"] >= people
