"""Task 3.2: sign-in for student, teacher, school admin and UAvatar's admin; staff only with two factors. Every person here has a test of his own, so the tests do not
depend on each other. Each test signs in with a client of its own, so no cookie wanders from one to the next.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import uuid
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from school import db, rights
from school.app import application
from school.modules.people import api, guard, offers
from school.modules.people.__main__ import platform
from school.people import by_email, signed_in
from school.problems import Refused

GOOD = "blue tiger jumps over the fence"


def fresh(**kw) -> TestClient:
    return TestClient(application(), raise_server_exceptions=False, **kw)


def card(client, as_, who: str, office: str = "") -> dict:
    """The office of the person's school makes a start code for him, as the page does."""
    person = by_email(f"{who}.example")
    office = office or f"admin@{who.split('@')[1]}"
    made = client.post(f"/people/accounts/{person.id}/start", headers=as_(office))
    assert made.status_code == 200, made.text
    return made.json() | {"id": person.id}


def code_now(key: str, later: int = 0) -> str:
    secret = base64.b32decode(key.replace(" ", "") + "=" * (-len(key.replace(" ", "")) % 8))
    return guard.code_at(secret, int(time.time() // guard.STEP) + later)


def first_time(c: TestClient, login: str, code: str, password: str = GOOD):
    return c.post("/people/start", json={"login": login, "code": code, "password": password})


def test_a_student_signs_in_with_the_card_and_the_id(client, as_):
    made = card(client, as_, "student5@haifa")
    assert made["login"] == "student5@haifa.example" and len(made["code"]) == 14
    me = fresh()
    assert me.get("/me").status_code == 401
    step = first_time(me, made["uid"], made["code"])
    assert step.status_code == 200 and step.json()["next"] == "done", step.text
    assert me.get("/me").json()["roles"] == ["student"]
    assert me.post("/people/sign-out").status_code == 204 and me.get("/me").status_code == 401
    typed = made["uid"].lower().replace("-", " ")  # as a child types it
    assert me.post("/people/sign-in", json={"login": typed, "password": GOOD}).json()["next"] == "done"
    assert me.get("/me").json()["uid"] == made["uid"]
    assert first_time(fresh(), made["uid"], made["code"]).status_code == 401, "a start code works once"


def test_signing_out_stands_in_the_log(client, as_):
    """PDF 9.5 asks for sign-ins and sign-outs. Without a session there is nothing to write down (module 14, 27 Dec)."""
    made, me = card(client, as_, "student4@haifa"), fresh()
    with db.school(by_email("admin@haifa.example")) as c:
        before = c.execute("select coalesce(max(n), 0) as n from core.audit").fetchone()["n"]  # other modules' tests write about this student too
    assert first_time(me, made["uid"], made["code"]).json()["next"] == "done"
    for _ in range(2):  # the second time there is no session any more
        assert me.post("/people/sign-out").status_code == 204
    with db.school(by_email("admin@haifa.example")) as c:
        lines = c.execute("select what from core.audit where person_id = %s and what like 'people.%%' and n > %s order by n", (made["id"], before)).fetchall()
    assert [r["what"] for r in lines] == ["people.start_used", "people.signed_in", "people.signed_out"]


def test_staff_get_in_only_with_the_second_factor(client, as_):
    made = card(client, as_, "teacher2@bergen")
    me = fresh()
    step = first_time(me, made["login"], made["code"]).json()
    assert step["next"] == "enrol" and step["uri"].startswith("otpauth://totp/UAvatar:") and "secret=" in step["uri"]
    assert me.get("/me").status_code == 401, "not in before the second factor"
    assert me.post("/people/enrol", json={"code": "000000"}).json()["code"] == "wrong_first_code", "no spare codes exist yet: not the words of wrong_code"
    code = code_now(step["key"])
    done = me.post("/people/enrol", json={"code": code}).json()
    assert done["next"] == "done" and len(done["spare"]) == 10 and len(set(done["spare"])) == 10
    assert me.get("/me").json()["roles"] == ["teacher"]
    with db.door() as c:
        assert c.execute("select factors from people.session where person_id = %s and step = 'in'", (made["id"],)).fetchone()["factors"] == 2

    again = fresh()
    assert again.post("/people/sign-in", json={"login": made["login"], "password": GOOD}).json()["next"] == "factor"
    assert again.get("/me").status_code == 401
    assert again.post("/people/factor", json={"code": code}).status_code == 401, "the code that was used for enrol counts once"
    assert again.post("/people/factor", json={"code": code_now(step["key"], 1)}).json()["next"] == "done"
    assert again.get("/me").status_code == 200

    spare = fresh()
    spare.post("/people/sign-in", json={"login": made["login"], "password": GOOD})
    assert spare.post("/people/factor", json={"code": done["spare"][0].lower()}).json()["next"] == "done"
    used = fresh()
    used.post("/people/sign-in", json={"login": made["login"], "password": GOOD})
    assert used.post("/people/factor", json={"code": done["spare"][0]}).status_code == 401, "a spare code works once"
    assert again.get("/people/mine").json() | {"password_at": None, "signed_in_at": None} == {
        "login": made["login"], "uid": made["uid"], "factor_needed": False, "factor_on": True, "spare_left": 9, "password_at": None, "signed_in_at": None, "stand_in": False}


def test_a_step_that_waits_for_the_factor_is_no_sign_in(client, as_):
    made = card(client, as_, "principal@bergen")
    me = fresh()
    first_time(me, made["login"], made["code"])
    for call in ("/people/mine", "/people/accounts", "/me"):
        assert me.get(call).status_code == 401
    assert fresh().post("/people/enrol", json={"code": "123456"}).json()["code"] == "sign_in_again"


def test_uavatars_admin_has_two_factors_and_the_knowledge_right(monkeypatch):
    line = platform("boss@uavatar.example", "Boss Practice")
    code = line.split("start code ")[1].split()[0]
    me = fresh()
    step = first_time(me, "boss@uavatar.example", code).json()
    assert step["next"] == "enrol"
    me.post("/people/enrol", json={"code": code_now(step["key"])})
    assert me.get("/me").json()["roles"] == ["platform_admin"]
    asking = Request({"type": "http", "headers": [(b"cookie", f"{api.cookie()}={me.cookies.get(api.cookie())}".encode())]})
    person = signed_in(asking)
    assert person.factors == 2
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert rights.may_manage_knowledge(person), "on a server only with the second factor"
    with db.platform() as c:
        assert {r["what"] for r in c.execute("select what from core.platform_audit where person_id = %s", (person.id,)).fetchall()} >= {"people.start_used", "people.signed_in"}
    assert not rights.may_manage_knowledge(person.__class__(**{**person.__dict__, "factors": 1}))


def test_on_a_server_no_stand_in_works_but_the_sign_in_does(client, as_, monkeypatch):
    made = card(client, as_, "student6@haifa")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    monkeypatch.setattr(guard, "LIVE_COST", 2**12)
    me = fresh(base_url="https://testserver")
    assert me.get("/me", headers=as_("admin@haifa")).status_code == 401
    assert me.get("/people/ways").json()["practice"] is False
    answer = first_time(me, made["login"], made["code"])
    assert answer.json()["next"] == "done"
    set_cookie = answer.headers["set-cookie"].lower()
    assert set_cookie.startswith("__host-uav-school=") and all(w in set_cookie for w in ("secure", "httponly", "samesite=strict", "path=/"))
    assert me.get("/me").json()["roles"] == ["student"]
    with db.door() as c:
        kept = c.execute("select password from people.secret where person_id = %s", (made["id"],)).fetchone()["password"]
    assert kept.startswith("scrypt$4096$8$1$")


def test_a_server_without_its_key_does_not_start(monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    monkeypatch.delenv("SCHOOL_KEY", raising=False)
    guard._key.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="SCHOOL_KEY"):
            guard.keyed("x")
    finally:
        guard._key.cache_clear()


def test_a_wrong_name_and_a_wrong_password_get_the_same_answer(client, as_):
    made = card(client, as_, "parent@bergen")
    first_time(fresh(), made["login"], made["code"])
    wrong = [fresh().post("/people/sign-in", json={"login": login, "password": "not the right one at all"}) for login in (made["login"], "nobody@bergen.example")]
    assert wrong[0].status_code == wrong[1].status_code == 401 and wrong[0].json() == wrong[1].json()
    assert wrong[0].json()["code"] == "wrong_sign_in"
    for strange in ("x' or '1'='1", "admin@haifa.example' --", "%", "S-%"):
        assert fresh().post("/people/sign-in", json={"login": strange, "password": "x"}).status_code == 401


def test_guessing_is_slowed_down(client, as_):
    made = card(client, as_, "student7@haifa")
    first_time(fresh(), made["login"], made["code"])
    me = fresh()
    for _ in range(5):
        assert me.post("/people/sign-in", json={"login": made["login"], "password": "a wrong guess, again"}).status_code == 401
    slow = me.post("/people/sign-in", json={"login": made["login"], "password": GOOD})
    assert slow.status_code == 429 and slow.json()["code"] == "slow_down", "also the right password waits"
    assert fresh().post("/people/sign-in", json={"login": made["login"].upper(), "password": GOOD}).status_code == 429, "the same name in capitals"
    with db.pool().connection() as c:  # 15 minutes later
        c.execute("update people.attempt set at = at - interval '1 hour' where login = %s", (guard.keyed("login", made["login"]),))
    assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).json()["next"] == "done"


def test_the_office_sees_who_is_locked_out_and_unlocks_him(client, as_):
    made = card(client, as_, "student8@haifa")
    first_time(fresh(), made["login"], made["code"])
    for _ in range(5):
        fresh().post("/people/sign-in", json={"login": made["uid"], "password": "a wrong guess, again"})
    assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).status_code == 429
    office = as_("admin@haifa")
    seen = {p["id"]: p for p in client.get("/people/locked", headers=office).json()}
    assert seen[made["id"]]["name"] == made["name"] and 0 < seen[made["id"]]["wait"] <= 31
    assert any(s["key"] == "locked" and s["n"] >= 1 for s in client.get("/home/start", headers=office).json()["steps"])
    assert made["id"] not in {p["id"] for p in client.get("/people/locked", headers=as_("admin@bergen")).json()}
    for who in ("teacher@haifa", "student1@haifa"):
        assert client.get("/people/locked", headers=as_(who)).status_code == 403 == client.post(f"/people/accounts/{made['id']}/unlock", headers=as_(who)).status_code
    assert client.post(f"/people/accounts/{made['id']}/unlock", headers=as_("admin@bergen")).status_code == 404, "the wall between the schools"
    assert client.post(f"/people/accounts/{made['id']}/unlock", headers=office).status_code == 204
    assert made["id"] not in {p["id"] for p in client.get("/people/locked", headers=office).json()}
    assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).json()["next"] == "done", "at once, with the same password"


def test_a_password_has_to_be_safe(client, as_):
    made = card(client, as_, "student8@haifa")
    for password, problem in (("short pass", "password_short"), ("iloveyou12345", "password_common"), ("1234567890abcd", "password_common"),
                              ("aaaaaaaaaaaaaaaa", "password_common"), ("Rania Saad 2026!!", "password_personal"), ("zyxwvutsrqponm", "password_simple")):
        answer = first_time(fresh(), made["login"], made["code"], password)
        assert (answer.status_code, answer.json()["code"]) == (422, problem), password
    assert first_time(fresh(), made["login"], made["code"], "Correct Horse Battery Staple").json()["next"] == "done", "the code stays until a good password comes"


def test_only_the_own_office_gives_cards(client, as_):
    student = by_email("student9@haifa.example")
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"):
        assert client.post(f"/people/accounts/{student.id}/start", headers=as_(who)).status_code == 403, who
        assert client.get("/people/accounts", headers=as_(who)).status_code == 403, who
    other = [client.post(f"/people/accounts/{x}/start", headers=as_("admin@bergen")) for x in (student.id, uuid.uuid4())]
    assert other[0].status_code == other[1].status_code == 404 and other[0].json() == other[1].json(), "another school's person is like one that does not exist"
    seen = {r["uid"] for r in client.get("/people/accounts", headers=as_("admin@bergen")).json()}
    assert student.uid not in seen and len(seen) == 18


def test_the_school_never_reads_a_hash_or_a_key(client, as_):
    card(client, as_, "student9@haifa")
    admin = by_email("admin@haifa.example")
    for attack in ("select password from people.secret", "select factor from people.secret", "select start_code from people.secret", "select spare from people.secret",
                   "select * from people.secret", "update people.secret set password = 'x'", "update people.secret set factor_on = false",
                   "select * from people.session", "select * from people.attempt", "select * from people.platform_secret", "delete from people.session"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(admin) as c:
            c.execute(attack)
    with db.school(admin) as c:
        assert c.execute("select count(*) as n from people.secret where factor_on is not null").fetchone()["n"] >= 1


def test_a_session_ends(client, as_):
    made = card(client, as_, "student10@haifa")
    me = fresh()
    first_time(me, made["login"], made["code"])
    stolen = me.cookies.get(api.cookie())
    other = fresh()
    other.post("/people/sign-in", json={"login": made["login"], "password": GOOD})
    assert other.get("/me").status_code == 200
    assert me.post("/people/password", json={"old": GOOD, "new": "a new and longer sentence"}).status_code == 204
    assert me.get("/me").status_code == 200, "this device stays in"
    assert other.get("/me").status_code == 401, "every other device is out"
    me.post("/people/sign-out")
    replay = fresh()
    replay.cookies.set(api.cookie(), stolen)
    assert replay.get("/me").status_code == 401, "an old cookie opens nothing"
    assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).status_code == 401, "the old password is gone"

    back = fresh()
    back.post("/people/sign-in", json={"login": made["login"], "password": "a new and longer sentence"})
    with db.door() as c:
        c.execute("update people.session set seen = now() - interval '3 hours' where person_id = %s", (made["id"],))
    assert back.get("/me").status_code == 401, "two hours without a call"


def test_an_open_page_alone_is_no_use(client, as_):
    """The pages say by themselves every few seconds that they are here (module 9). That does not keep a session alive whose person has gone away."""
    made = card(client, as_, "student12@haifa")
    me = fresh()
    first_time(me, made["login"], made["code"])

    def seen(minutes: int | None = None):
        with db.door() as c:
            if minutes:
                c.execute("update people.session set seen = now() - make_interval(mins => %s) where person_id = %s", (minutes, made["id"]))
            return c.execute("select seen from people.session where person_id = %s", (made["id"],)).fetchone()["seen"]

    here = {"device": "test-idle", "page": str(uuid.uuid4()), "mode": "online", "practice": "", "waiting": 0, "refused": 0, "open": True}
    left = seen(90)
    for _ in range(3):
        assert me.post("/box/here", json=here).status_code == 200
        assert me.get("/box/questions").status_code == 200
    assert seen() == left, "only the clock of the page has asked"
    assert me.get("/me").status_code == 200
    assert seen() > left, "one real call counts"
    seen(121)
    assert me.post("/box/here", json=here).status_code == 401, "two hours without the person: the page is out too"


def test_who_left_cannot_sign_in(client, as_):
    made = card(client, as_, "student11@haifa")
    me = fresh()
    first_time(me, made["login"], made["code"])
    admin = by_email("admin@haifa.example")
    try:
        with db.school(admin) as c:
            c.execute("update core.person set left_on = current_date where id = %s", (made["id"],))
        assert me.get("/me").status_code == 401
        assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).status_code == 401
    finally:
        with db.school(admin) as c:
            c.execute("update core.person set left_on = null where id = %s", (made["id"],))


def test_the_same_email_in_two_schools(client, as_):
    """Bergen's office gives somebody the e-mail of Haifa's principal. Each password still opens only its own school."""
    bergen_admin = by_email("admin@bergen.example")
    with db.school(bergen_admin) as c:
        copy = str(c.execute("""insert into core.person (school_id, kind, given_name, shown_name, email) values (%s, 'guardian', 'Copy', 'Copy', 'principal@haifa.example') returning id""",
                             (bergen_admin.school_id,)).fetchone()["id"])
        c.execute("insert into core.role (person_id, school_id, role) values (%s, %s, 'guardian')", (copy, bergen_admin.school_id))
    try:
        theirs = client.post(f"/people/accounts/{copy}/start", headers=as_("admin@bergen")).json()
        assert first_time(fresh(), "principal@haifa.example", theirs["code"], "the copy has its own sentence").json()["next"] == "done"
        ours = card(client, as_, "principal@haifa")
        me = fresh()
        assert first_time(me, "principal@haifa.example", ours["code"]).json()["next"] == "enrol", "the code of the copy is not the code of the principal"
        copy_in = fresh()
        copy_in.post("/people/sign-in", json={"login": "principal@haifa.example", "password": "the copy has its own sentence"})
        assert copy_in.get("/me").json()["roles"] == ["guardian"]
        assert fresh().post("/people/sign-in", json={"login": "principal@haifa.example", "password": GOOD}).json()["next"] == "enrol"
    finally:
        with db.school(bergen_admin) as c:
            c.execute("delete from core.person where id = %s", (copy,))


def test_no_password_and_no_code_is_ever_written_down(client, as_):
    made = card(client, as_, "student12@haifa")
    me = fresh()
    first_time(me, made["login"], made["code"], "the secret words of student twelve")
    me.post("/people/sign-in", json={"login": made["login"], "password": "a wrong guess of student twelve"})
    with db.pool().connection() as c:
        written = json.dumps([*c.execute("select to_jsonb(a) as r from core.audit a").fetchall(), *c.execute("select to_jsonb(a) as r from people.attempt a").fetchall(),
                              *c.execute("select to_jsonb(s) as r from people.secret s").fetchall()], default=str)
        whats = {r["what"] for r in c.execute("select what from core.audit where target = %s", (made["uid"],)).fetchall()}
    for secret in ("the secret words", "a wrong guess", made["code"], made["code"].replace("-", "")):
        assert secret not in written
    assert {"people.start_code_made", "people.start_used", "people.signed_in", "people.sign_in_failed"} <= whats


def test_the_page_knows_the_way(monkeypatch):
    ways = fresh().get("/people/ways").json()
    assert ways | {"people": []} == {"practice": True, "shortest": 12, "factor_for": ["platform_admin", "school_admin", "teacher"], "idle_hours": 2, "longest_hours": 12, "people": []}
    cedar = [p for p in ways["people"] if p["stand_in"].endswith("@cedar")]  # Cedar Hill of module 17, when its tests have built it
    assert len(ways["people"]) - len(cedar) == 17 and len(cedar) in (0, 8) and ways["people"][0] == {"stand_in": "admin@haifa", "name": "Ruth Halevi", "school": "Haifa Practice School", "role": "school_admin", "position": "office"}
    assert ways["people"][-1] | {"name": ""} == {"stand_in": "platform@uavatar", "name": "", "school": "", "role": "platform_admin", "position": ""}
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    monkeypatch.setenv("SCHOOL_KEY", base64.b64encode(b"k" * 32).decode())
    assert fresh().get("/people/ways").json()["people"] == [], "never on a server"


WRONG = "a wrong guess, again"


def test_every_spelling_of_an_id_counts_for_the_same_person(client, as_):
    made = card(client, as_, "student2@bergen")
    first_time(fresh(), made["uid"], made["code"])
    plain = made["uid"].replace("-", "")  # as SCENGW8T1
    for typed in (plain, f"{plain[0]} {plain[1:5]} {plain[5:]}", f"{plain[0]}--{plain[1:5]}-{plain[5:]}", f"{plain[0]}  {plain[1:5]}  {plain[5:]}".lower(), made["login"].upper()):
        assert fresh().post("/people/sign-in", json={"login": typed, "password": WRONG}).status_code == 401
    for typed in (made["uid"], made["login"], plain):
        assert fresh().post("/people/sign-in", json={"login": typed, "password": GOOD}).status_code == 429, typed


def test_the_e_mail_and_the_id_of_a_teacher_count_together(client, as_):
    made = card(client, as_, "teacher@bergen")
    first_time(fresh(), made["login"], made["code"])
    for typed in [made["login"]] * 3 + [made["uid"]] * 2:
        assert fresh().post("/people/sign-in", json={"login": typed, "password": WRONG}).status_code == 401
    for typed in (made["login"], made["uid"].lower()):
        assert fresh().post("/people/sign-in", json={"login": typed, "password": GOOD}).status_code == 429, typed


def test_a_caller_cannot_choose_the_address_that_is_counted(monkeypatch):
    from urllib.error import HTTPError
    from urllib.request import Request as Asking, urlopen

    from school.settings import serving
    from school.tests.test_serving import served
    monkeypatch.delenv("SCHOOL_PROXY", raising=False)
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    monkeypatch.setenv("HOME_PRACTICE_SCHOOL", "0")  # a service that really starts builds the third practice school, and every later test would find it
    login = f"nobody-{uuid.uuid4().hex[:8]}@nowhere.example"
    with served(application(), **serving()) as base:
        asking = Asking(base + "/people/sign-in", data=json.dumps({"login": login, "password": WRONG}).encode(),
                        headers={"Content-Type": "application/json", "X-Forwarded-For": "203.0.113.9"}, method="POST")
        with pytest.raises(HTTPError) as said:
            urlopen(asking, timeout=10)
        assert said.value.code == 401
    with db.door() as c:
        assert [r["address"] for r in c.execute("select address from people.attempt where login = %s", (api.login_key(login),)).fetchall()] == ["127.0.0.1"]


def test_a_code_counts_once_also_when_the_factor_is_set_up(client, as_):
    made = card(client, as_, "teacher2@haifa")
    first = fresh()
    assert first_time(first, made["login"], made["code"]).json()["next"] == "enrol"
    second = fresh()
    step = second.post("/people/sign-in", json={"login": made["login"], "password": GOOD}).json()
    assert step["next"] == "enrol"
    code = code_now(step["key"])
    assert second.post("/people/enrol", json={"code": code}).json()["next"] == "done"
    again = first.post("/people/enrol", json={"code": code})
    assert again.status_code == 401 and first.get("/me").status_code == 401, "the older window cannot use the same code"
    with db.door() as c:
        assert c.execute("select count(*) as n from people.session where person_id = %s and step <> 'in'", (made["id"],)).fetchone()["n"] == 0


def test_the_changes_of_uavatars_admin_are_in_the_platforms_log():
    line = platform("keeper@uavatar.example", "Keeper Practice")
    code = line.split("start code ")[1].split()[0]
    me = fresh()
    step = first_time(me, "keeper@uavatar.example", code).json()
    assert me.post("/people/enrol", json={"code": code_now(step["key"])}).json()["next"] == "done"
    person = signed_in(Request({"type": "http", "headers": [(b"cookie", f"{api.cookie()}={me.cookies.get(api.cookie())}".encode())]}))
    assert me.post("/people/spare-codes", json={"code": code_now(step["key"], 1)}).status_code == 200
    assert me.post("/people/password", json={"old": GOOD, "new": "seven green kites over the harbour"}).status_code == 204
    assert me.post("/people/sign-out-everywhere").status_code == 204
    with db.platform() as c:
        done = {r["what"] for r in c.execute("select what from core.platform_audit where person_id = %s", (person.id,)).fetchall()}
    assert done >= {"people.spare_codes_made", "people.password_changed", "people.signed_out_everywhere"}


def test_a_password_may_not_be_the_name_of_the_school(client, as_):
    made = card(client, as_, "teacher@haifa")
    said = first_time(fresh(), made["login"], made["code"], "Haifa Practice School")
    assert said.status_code == 422 and said.json()["code"] == "password_personal"
    assert first_time(fresh(), made["login"], made["code"]).status_code == 200, "the start code is still good after a refused password"
    changed = client.post("/people/password", json={"old": GOOD, "new": "haifa practice school 2026"}, headers=as_("teacher@haifa"))
    assert changed.status_code == 422 and changed.json()["code"] == "password_personal"


def test_uavatars_admin_invites_the_administrator_of_a_school(client, as_, monkeypatch):
    from dataclasses import replace

    from school.problems import Refused
    line = platform("opener@uavatar.example", "Opener Practice")
    me = fresh()
    step = first_time(me, "opener@uavatar.example", line.split("start code ")[1].split()[0]).json()
    me.post("/people/enrol", json={"code": code_now(step["key"])})
    person = signed_in(Request({"type": "http", "headers": [(b"cookie", f"{api.cookie()}={me.cookies.get(api.cookie())}".encode())]}))
    haifa = next(s for s in me.get("/people/schools").json() if s["name"] == "Haifa Practice School")
    office = next(a for a in me.get(f"/people/schools/{haifa['id']}/admins").json() if a["login"] == "admin@haifa.example")
    made = me.post(f"/people/schools/{haifa['id']}/admins/{office['id']}/start").json()
    assert made["login"] == "admin@haifa.example" and len(made["code"]) == 14
    for other in ("student3@haifa.example", "admin@bergen.example"):  # no admin, or the admin of another school
        assert me.post(f"/people/schools/{haifa['id']}/admins/{by_email(other).id}/start").json()["code"] == "no_person"
    assert me.get(f"/people/schools/{uuid.uuid4()}/admins").json()["code"] == "no_school"
    assert client.get("/people/schools", headers=as_("admin@haifa")).status_code == 403
    with db.platform() as c:
        assert c.execute("select count(*) as n from core.platform_audit where person_id = %s and what = 'people.start_code_made'", (person.id,)).fetchone()["n"] == 1
    with db.school_by_id(haifa["id"]) as c:
        assert c.execute("select count(*) as n from core.audit where person_id = %s and what = 'people.start_code_made'", (person.id,)).fetchone()["n"] == 1
    assert first_time(fresh(), made["login"], made["code"]).json()["next"] in ("enrol", "factor"), "the invitation works"
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert api.uavatar_admin(person) == person
    with pytest.raises(Refused):
        api.uavatar_admin(replace(person, factors=1))


def test_the_office_ends_a_stolen_sign_in(client, as_):
    made, thief = card(client, as_, "student9@haifa"), fresh()
    assert first_time(thief, made["login"], made["code"]).json()["next"] == "done" and thief.get("/me").status_code == 200
    stop, office = f"/people/accounts/{made['id']}/stop", as_("admin@haifa")
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"):
        assert client.post(stop, headers=as_(who)).status_code == 403, who
    assert client.post(stop, headers=as_("admin@bergen")).status_code == 404, "the wall between the schools"
    assert thief.get("/me").status_code == 200, "nobody who may not could end it"
    waiting = card(client, as_, "student9@haifa")["code"]
    assert client.post(stop, headers=office).status_code == 204
    assert thief.get("/me").status_code == 401
    assert fresh().post("/people/sign-in", json={"login": made["login"], "password": GOOD}).status_code == 401, "the old password opens nothing"
    assert first_time(fresh(), made["login"], waiting).status_code == 401, "nor does a card that was made before"
    with db.school(by_email("admin@haifa.example")) as c:
        line = c.execute("select detail from core.audit where what = 'people.stopped' order by n desc limit 1").fetchone()
    assert line["detail"]["number"] == 1
    again = card(client, as_, "student9@haifa")
    assert first_time(fresh(), again["login"], again["code"]).json()["next"] == "done"
    assert client.post(f"/people/accounts/{by_email('admin@haifa.example').id}/stop", headers=office).json()["code"] == "own_account"


def test_codes_of_other_doors_are_slowed_down_by_their_address(client, as_):
    """people.slow: the code of a classroom box. A hundred wrong codes from one address, then it waits; another address does not."""
    at = lambda address: SimpleNamespace(client=SimpleNamespace(host=address))
    for _ in range(99):
        offers.slow(at("203.0.113.90"), "box", wrong=True)
    offers.slow(at("203.0.113.90"), "box")
    offers.slow(at("203.0.113.90"), "box", wrong=True)
    with pytest.raises(Refused) as no:
        offers.slow(at("203.0.113.90"), "box")
    assert (no.value.status, no.value.problem.code) == (429, "slow_down")
    offers.slow(at("203.0.113.91"), "box")
    with db.pool().connection() as c:
        kept = c.execute("select distinct login from people.attempt where address = '203.0.113.90'").fetchall()
        c.execute("delete from people.attempt where address = '203.0.113.90'")
    assert len(kept) == 1 and "203" not in kept[0]["login"]
    assert offers.keyed("box", "AAAA-BBBB") not in (offers.keyed("box", "AAAA-BBBC"), hashlib.sha256(b"AAAA-BBBB").hexdigest())
