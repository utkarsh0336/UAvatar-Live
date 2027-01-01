"""Roles of the school's own and the stricter sign-in. The gate closes what a role does not name, and the database keeps the same walls when a call forgets to ask."""
from __future__ import annotations

import psycopg
import pytest

from school import db
from school.modules.um import gate
from school.people import by_email

OFFICE = "admin@haifa"


@pytest.fixture
def ask(client, as_):
    def go(method: str, path: str, body: object = None, caller: str = OFFICE, want: int = 200):
        answer = client.request(method, path, json=body, headers=as_(caller))
        assert answer.status_code == want, f"{method} {path}: {answer.status_code} {answer.text[:300]}"
        return answer.json() if answer.content else None
    return go


@pytest.fixture
def person(client, as_):
    """A new person of the staff, who is a teacher of no class. Everything is gone afterwards."""
    made = client.post("/masters/people/staff", headers=as_(OFFICE), json={"given_name": "Duty", "family_name": "Test", "email": "duty.test@haifa.example", "rights": "teacher"}).json()["id"]
    yield made
    with db.pool().connection() as c:
        c.execute("delete from um.duty_of; delete from um.duty; delete from um.sign_rule")
        c.execute("delete from people.secret where person_id = %s", (made,))
        c.execute("delete from core.role where person_id = %s", (made,))
        c.execute("delete from core.person where id = %s or email like 'duty.new%%'", (made,))
    gate._kept.clear()


def duty(ask, person, sees=(), changes=()) -> str:
    made = ask("POST", "/um/duties", {"name": "Front office", "sees": list(sees), "changes": list(changes)}, want=201)["id"]
    ask("PUT", f"/um/duties/people/{person}", {"duty": made})
    return made


ME = "duty.test@haifa"


def test_a_role_opens_what_it_names_and_nothing_else(ask, person):
    ask("GET", "/masters/people/students", caller=ME, want=403)
    duty(ask, person, sees=["plan"], changes=["students"])
    assert ask("GET", "/um/tabs", caller=ME)["sm"] == ["dash", "students", "plan"]
    child = ask("GET", "/masters/people/students", caller=ME)[0]
    ask("GET", "/masters/slots", caller=ME)
    ask("GET", "/home/start", caller=ME)
    for method, path, body in (("GET", "/reports/school", None), ("GET", "/safety/requests", None), ("GET", "/safety/log", None), ("GET", "/um/duties", None), ("PUT", "/um/sign-rules", {"shortest": 20, "idle_minutes": 10, "longest_hours": 1}),
                               ("POST", "/um/duties", {"name": "More", "changes": ["privacy"]}), ("PATCH", "/masters/school", {"name": "X", "language": "en", "time_zone": "UTC"}), ("POST", "/masters/free", {"name": "x", "starts_on": "2027-05-05", "ends_on": "2027-05-05"}),
                               ("GET", "/links/keys", None), ("GET", "/licences/overview", None), ("PUT", f"/um/duties/people/{child['id']}", {"duty": None})):
        ask(method, path, body, caller=ME, want=403)
    ask("POST", f"/people/accounts/{child['id']}/start", caller=ME)


def test_nobody_gets_more_rights_through_a_role(ask, person):
    office = next(p for p in ask("GET", "/masters/people/staff") if "school_admin" in p["roles"] and p["email"] and p["email"].startswith("admin@"))
    duty(ask, person, changes=["teachers"])
    ask("POST", f"/people/accounts/{office['id']}/start", caller=ME, want=403)
    new = {"given_name": "Duty", "family_name": "New", "email": "duty.new@haifa.example"}
    ask("POST", "/masters/people/staff", new | {"rights": "school_admin", "position": "office"}, caller=ME, want=403)
    ask("POST", "/masters/people/staff", new | {"rights": "teacher"}, caller=ME, want=201)
    ask("PUT", f"/um/duties/people/{person}", {"duty": None}, caller=ME, want=403)
    me = by_email("duty.test@haifa.example")
    assert me.is_a("school_admin") and not by_email("duty.new@haifa.example").is_a("school_admin")


def test_the_database_keeps_the_same_walls(ask, person):
    duty(ask, person, sees=["students"])
    me = by_email("duty.test@haifa.example")
    with db.pool().connection() as c:
        answer = c.execute("insert into core.event (school_id, kind, person_id, data) values (%s, 'answer.given', %s, '{\"topic\": \"x\", \"subject\": \"maths\", \"right\": true}') returning id", (me.school_id, by_email("student1@haifa.example").id)).fetchone()["id"]
    with db.school(me) as c:
        assert c.execute("select count(*) as n from core.event where kind = 'answer.given'").fetchone()["n"] == 0
        student = c.execute("select person_id from core.class_student limit 1").fetchone()["person_id"]
        for sql, values in (("update core.person set shown_name = 'x' where id = %s", (student,)), ("delete from core.class_student where person_id = %s", (student,)), ("update core.role set position = 'principal' where person_id = %s", (me.id,)),
                            ("insert into core.role (person_id, school_id, role) values (%s, core.this_school(), 'school_admin')", (student,)), ("delete from um.duty_of where person_id = %s", (me.id,)),
                            ("update um.duty set changes = array['students', 'privacy']", ()), ("insert into um.sign_rule (school_id) values (core.this_school())", ())):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), c.transaction():
                c.execute(sql, values)
        c.execute("update core.person set language = 'he' where id = %s", (me.id,))  # the own one
    with db.school(by_email("admin@haifa.example")) as c:
        assert c.execute("select count(*) as n from core.event where kind = 'answer.given'").fetchone()["n"] > 0
    with db.pool().connection() as c:
        c.execute("delete from core.event where id = %s", (answer,))
    with db.school(by_email("admin@bergen.example")) as c:
        assert not c.execute("select 1 from um.duty").fetchone() and not c.execute("select 1 from um.duty_of").fetchone()


def test_data_protection_and_back_to_a_teacher(ask, person):
    found = ask("PUT", f"/um/duties/people/{person}", {"duty": "guard"})
    guard = next(d for d in found if d["kind"] == "guard")
    assert [p["id"] for p in guard["people"]] == [person] and guard["changes"] == ["privacy"]
    ask("GET", "/safety/requests", caller=ME)
    ask("GET", "/safety/log", caller=ME)
    ask("GET", "/reports/school", caller=ME, want=403)
    ask("PATCH", f"/um/duties/{guard['id']}", {"name": "x", "sees": ["reports"]}, want=409)
    ask("DELETE", f"/um/duties/{guard['id']}", want=409)
    ask("PUT", f"/um/duties/people/{person}", {"duty": None})
    assert by_email("duty.test@haifa.example").roles == {"teacher"}
    ask("GET", "/safety/requests", caller=ME, want=403)


def test_what_is_refused(ask, person):
    made = duty(ask, person, sees=["plan"])
    assert ask("DELETE", f"/um/duties/{made}", want=409)["code"] == "role_in_use"
    assert ask("POST", "/um/duties", {"name": "front OFFICE", "sees": ["plan"]}, want=409)["code"] == "twice"
    assert ask("POST", "/um/duties", {"name": "Empty"}, want=422)["code"] == "no_rights_chosen"
    ask("POST", "/um/duties", {"name": "All", "changes": ["roles"]}, want=422)
    me = next(p for p in ask("GET", "/masters/people/staff") if p["email"] and p["email"].startswith("admin@"))
    assert ask("PUT", f"/um/duties/people/{me['id']}", {"duty": made}, want=409)["code"] == "own_rights"
    ask("PUT", f"/um/duties/people/{person}", {"duty": made}, caller="admin@bergen", want=404)
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        ask("GET", "/um/duties", caller=who, want=403)
        ask("PUT", "/um/sign-rules", {"shortest": 20, "idle_minutes": 10, "longest_hours": 1}, caller=who, want=403)


def test_the_sign_in_gets_stricter_never_weaker(ask, person):
    for wrong in ({"shortest": 8}, {"idle_minutes": 240}, {"longest_hours": 24}):
        ask("PUT", "/um/sign-rules", {"shortest": 12, "idle_minutes": 120, "longest_hours": 12} | wrong, want=422)
    with db.school(by_email("admin@haifa.example")) as c, pytest.raises(psycopg.errors.CheckViolation), c.transaction():
        c.execute("insert into um.sign_rule (school_id, shortest) values (core.this_school(), 6)")
    ask("PUT", "/um/sign-rules", {"shortest": 16, "idle_minutes": 30, "longest_hours": 8})
    assert ask("GET", "/um/sign-rules")["shortest"] == 16 and ask("GET", "/um/sign-rules", caller="admin@bergen")["shortest"] == 12


def test_every_call_of_the_office_is_named():
    """A new call that the office may use is closed for the roles of a school's own until somebody writes here which page it belongs to."""
    from school.app import application

    whole_office = {"/um/duties", "/um/sign-rules", "/licences", "/masters/practice", "/pattern", "/access", "/links", "/um/access"}
    open_to = []
    for r in application().routes:
        needs = [getattr(d.call, "roles", frozenset()) for d in getattr(getattr(r, "dependant", None), "dependencies", [])]
        if any("school_admin" in n for n in needs) and not any(r.path == x or r.path.startswith(x + "/") for x in (*gate.OPEN, *(c[0] for c in gate.OFFICE_CALLS), *whole_office)):
            open_to.append(r.path)
    assert not open_to, open_to


def test_a_session_ends_by_the_rule_of_its_school(ask, person, client):
    from school.modules.people import guard
    from school.modules.people.api import cookie

    ask("PUT", "/um/sign-rules", {"shortest": 12, "idle_minutes": 30, "longest_hours": 4})

    def session(seen: str, started: str, whose: str = person, school: str = "admin@haifa.example") -> int:
        token = guard.new_token()
        with db.pool().connection() as c:
            c.execute("insert into people.session (token, person_id, school_id, factors, step, started, seen, ends, address) values (%s, %s, %s, 2, 'in', now() - %s::interval, now() - %s::interval, now() + interval '1 hour', 'x')",
                      (guard.token_hash(token), whose, by_email(school).school_id, started, seen))
        answer = client.get("/me", headers={"Cookie": f"{cookie()}={token}"}).status_code
        with db.pool().connection() as c:
            c.execute("delete from people.session where token = %s", (guard.token_hash(token),))
        return answer

    assert session("20 minutes", "1 hour") == 200
    assert session("40 minutes", "1 hour") == 401, "not used for longer than the school allows"
    assert session("1 minute", "5 hours") == 401, "open for longer than the school allows"
    other = by_email("admin@bergen.example")
    assert session("40 minutes", "5 hours", other.id, "admin@bergen.example") == 200, "another school keeps the rule of UAvatar"


def test_what_is_kept_for_a_moment_never_fills_the_memory(monkeypatch):
    from school.modules.um import gate

    monkeypatch.setattr(gate, "_kept", {})
    monkeypatch.setattr(gate, "MOST", 10)
    for n in range(95):
        assert gate.once(f"plan s GET /reports/{n}", lambda n=n: {"no": n}) == {"no": n}
    assert len(gate._kept) <= 10
