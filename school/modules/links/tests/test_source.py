"""Lists by themselves (points 265 and 267): first a look, then each night only what changed, and a limit that stops a run which would take many people away."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from school import db
from school.modules.links import oneroster, out, runs, stand_roster
from school.modules.links.files import Clock, Faults
from school.modules.links.stands import Said, serve
from school.people import by_email

from .test_lists import school

BASE = "/ims/oneroster/rostering/v1p2"


@pytest.fixture
def far():
    """A program of a school on a port of its own."""
    stand = stand_roster.RosterStand(stand_roster.invented(8))
    with serve(stand) as at:
        stand.at = at
        yield stand


def office(client, as_, name: str, stand, **more) -> tuple[str, dict]:
    """A school of its own whose office has connected this program. -> (the school, the headers of its office)"""
    sid, _ = school(f"Lists {name}", classes=("8Z",), students=2, office=f"office@{name}")
    with db.school_by_id(sid) as c:
        c.execute("insert into core.subject (school_id, code, name) values (%s, 'MATH', 'Mathematics')", (sid,))
    me = as_(f"office@{name}")
    done = client.put("/links/source", headers=me, json=settings(stand, **more))
    assert done.status_code == 200, done.text
    return sid, me


def settings(stand, **more) -> dict:
    return {"address": stand.at + BASE, "token_address": stand.at + "/token", "client_id": stand.client, "secret": stand.secret, "staff": True, "parents": True, "nightly": True} | more


def first(client, me) -> dict:
    """Look, answer whose list it is, and bring it in."""
    said = client.post("/links/source/look", headers=me, json={}).json()
    assert [q["key"] for q in said["questions"]] == ["list:school"] and not said["faults"], said
    answers = {"list:school": "yes"}
    said = client.post("/links/source/look", headers=me, json={"answers": answers}).json()
    assert said["ready"], said
    done = client.post("/links/source/bring", headers=me, json={"answers": answers, "plan": said["plan"]})
    assert done.status_code == 200, done.text
    return said


def people(sid: str) -> dict[str, dict]:
    """Everybody whom the other program brought, under its ids."""
    with db.school_by_id(sid) as c:
        rows = c.execute("""select o.sourced_id as sid, p.id::text, p.kind, p.given_name as given, p.family_name as family, p.email, p.left_on,
                              coalesce((select array_agg(role order by role) from core.role r where r.person_id = p.id), '{}') as roles,
                              coalesce((select array_agg(k.name order by k.name) from core.class_student s join core.class k on k.id = s.class_id where s.person_id = p.id), '{}') as classes,
                              coalesce((select array_agg(k.name order by k.name) from core.teaches t join core.class k on k.id = t.class_id where t.person_id = p.id), '{}') as teaches,
                              coalesce((select array_agg(s.given_name order by s.given_name) from core.guardian_of g join core.person s on s.id = g.student_id where g.guardian_id = p.id), '{}') as children
                            from core.person p join links.outside o on o.person_id = p.id""").fetchall()
    return {r["sid"]: r for r in rows}


def test_first_a_look_then_the_lists_come(client, as_, far):
    sid, me = office(client, as_, "first", far)
    assert runs.by_itself(sid) == {"state": "stopped", "code": "look_first"}
    assert client.post("/links/source/now", headers=me).json()["code"] == "look_first"
    said = first(client, me)
    assert (said["counts"]["new"], said["counts"]["teachers"], said["counts"]["parents"], said["counts"]["children"], said["counts"]["teaching"]) == (8, 2, 3, 3, 2)
    assert said["counts"]["classes"] == 2 and said["source"] == "Practice program" and said["taken"] == 0
    now = people(sid)
    assert now["pr-s0"]["classes"] == ["9A"] and now["pr-s1"]["classes"] == ["9B"]
    assert now["pr-t1"]["roles"] == ["teacher"] and now["pr-t1"]["teaches"] == ["9A"] and now["pr-g0"]["children"] == ["Noa"] and now["pr-g0"]["roles"] == ["guardian"]
    assert "pr-a1" not in now  # the administrator of the other program is nobody here
    with db.school_by_id(sid) as c:  # the two students whom the office made here are still there, in their class
        assert c.execute("select count(*) as n from core.class_student s join core.class k on k.id = s.class_id where k.name = '8Z'").fetchone()["n"] == 2
    seen = client.get("/links/source", headers=me).json()
    assert seen["accepted_by_name"] and seen["has_secret"] and far.secret not in str(seen) and [r["how"] for r in seen["runs"]] == ["hand", "look", "look"]


def test_each_night_only_what_changed(client, as_, far):
    sid, me = office(client, as_, "night", far)
    first(client, me)
    far.asked.clear()
    with db.school_by_id(sid) as c:
        c.execute("update links.source set changes_at = now() + interval '61 minutes'")  # so that what was made a moment ago does not count as new
    assert runs.by_itself(sid)["state"] == "nothing"
    far.touch("users", "pr-s0", familyName="Renamed")
    far.touch("users", "pr-s2", status="tobedeleted")
    far.touch("enrollments", "pr-e-pr-s1-pr-cB", status="tobedeleted")
    far.add("enrollments", "pr-e-pr-s1-pr-cB", "e-new", status="active", **{"class": {"sourcedId": "pr-cA"}})
    far.add("users", "pr-s3", "pr-s99", givenName="Nele", familyName="Newcomer", email="nele@practice-program.example", agents=[{"sourcedId": "pr-g1"}])
    far.add("enrollments", "pr-e-pr-s1-pr-cB", "e-99", status="active", user={"sourcedId": "pr-s99"})
    far.touch("enrollments", "pr-e-pr-t1-pr-cA", status="tobedeleted")
    far.touch("users", "pr-g2", email="other@practice-program.example")
    with db.school_by_id(sid) as c:
        c.execute("update links.source set changes_at = now() - interval '1 second' + interval '1 hour'")
    far.asked.clear()
    done = client.post("/links/source/now", headers=me).json()
    run = done["runs"][0]
    assert (run["state"], run["whole"], run["how"]) == ("good", False, "hand"), run
    now = people(sid)
    assert now["pr-s0"]["family"] == "Renamed" and now["pr-s2"]["left_on"] and now["pr-s1"]["classes"] == ["9A"] and now["pr-s99"]["classes"] == ["9B"]
    assert now["pr-g1"]["children"] == ["Karim", "Nele"] and now["pr-t1"]["teaches"] == [] and now["pr-g2"]["email"] == "other@practice-program.example"
    assert now["pr-s3"]["classes"] == ["9B"] and not now["pr-s3"]["left_on"] and now["pr-s4"]["classes"] == ["9A"]  # of them nothing came, and nothing changed
    assert run["counts"]["new"] == 1 and run["counts"]["gone"] == 1 and run["counts"]["moved"] == 1
    with db.school_by_id(sid) as c:
        who = {r["what"] for r in c.execute("select what from core.audit where person_id = (select id from links.source)").fetchall()}
    assert {"student.added", "student.changed", "masters.person_left", "roster.imported", "teacher.class"} <= who  # the log says that nobody of the office did it


def test_once_a_week_the_whole_list(client, as_, far):
    sid, me = office(client, as_, "week", far)
    first(client, me)
    far.lists["users"] = [u for u in far.lists["users"] if u["sourcedId"] != "pr-s5"]  # gone without a word
    far.lists["enrollments"] = [e for e in far.lists["enrollments"] if e["user"]["sourcedId"] != "pr-s5"]
    assert runs.by_itself(sid)["state"] in ("nothing", "good") and not people(sid)["pr-s5"]["left_on"]
    with db.school_by_id(sid) as c:
        c.execute("update links.source set full_at = now() - interval '8 days'")
    assert runs.by_itself(sid)["state"] == "good" and people(sid)["pr-s5"]["left_on"]


def test_places_that_somebody_left_behind(client, as_, far):
    """Found in the walk of 1 January: who has left stands as deleted, but his place in the class as active. The whole list then had faults, and no list came in any more."""
    sid, me = office(client, as_, "behind", far)
    first(client, me)
    far.next_day()
    far.next_day()
    said = client.post("/links/source/look", headers=me, json={}).json()
    assert said["faults"] == [] and said["ready"] and said["counts"]["gone"] == 2, said
    assert client.post("/links/source/bring", headers=me, json={"plan": said["plan"], "answers": {}}).status_code == 200
    assert {s for s, p in people(sid).items() if p["left_on"]} == {"pr-s6", "pr-s7"}
    far.touch("classes", "pr-cB", status="tobedeleted")  # a class has ended, its places stand as they were
    said = client.post("/links/source/look", headers=me, json={}).json()
    assert said["faults"] == [] and said["ready"], said


def test_a_run_that_would_take_many_people_away_stops(client, as_, far):
    sid, me = office(client, as_, "many", far, most_gone=3)
    first(client, me)
    for i in range(4):
        far.touch("users", f"pr-s{i}", status="tobedeleted")
    assert runs.by_itself(sid) == {"state": "stopped", "code": "too_many_gone"}
    assert not any(p["left_on"] for p in people(sid).values())
    # also when nobody is deleted but nobody has a class any more
    for i in range(4):
        far.touch("users", f"pr-s{i}", status="active")
    for e in list(far.lists["enrollments"]):
        if e["role"] == "student":
            far.touch("enrollments", e["sourcedId"], status="tobedeleted")
    assert runs.by_itself(sid) == {"state": "stopped", "code": "too_many_gone"}
    assert all(p["classes"] for p in people(sid).values() if p["kind"] == "student")
    with db.school_by_id(sid) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'source.stopped'").fetchone()["n"] == 2
    # the office looks, sees how many, and may still bring it in
    said = client.post("/links/source/look", headers=me, json={"answers": {"list:classes": "leave"}}).json()
    assert said["taken"] == 8 and said["most_gone"] == 3
    done = client.post("/links/source/bring", headers=me, json={"plan": said["plan"], "answers": {"list:classes": "leave"}})
    assert done.status_code == 200, done.text
    assert not any(p["classes"] for p in people(sid).values() if p["kind"] == "student")


def test_an_empty_answer_takes_nobody_away(client, as_, far):
    sid, me = office(client, as_, "empty", far)
    first(client, me)
    far.lists["users"], far.lists["enrollments"] = [], []
    with db.school_by_id(sid) as c:
        c.execute("update links.source set full_at = null")
    assert runs.by_itself(sid)["state"] == "stopped"
    assert not any(p["left_on"] for p in people(sid).values())


def test_teachers_and_parents_who_are_not_clear_are_only_said(client, as_, far):
    sid, me = school("Lists unclear", classes=("8Z",), office="office@unclear")[0], as_("office@unclear")
    with db.school_by_id(sid) as c:
        add = lambda kind, given, family, email, role: c.execute("""with p as (insert into core.person (school_id, kind, given_name, family_name, shown_name, email) values (%s, %s, %s, %s, %s, %s) returning id)
                                                                     insert into core.role (person_id, school_id, role) select id, core.this_school(), %s from p""", (sid, kind, given, family, given, email, role))
        add("staff", "Ruth", "Practice", "ruth@practice-program.example", "teacher")  # the same name and e-mail: the same person
        add("staff", "Adam", "Practice", None, "teacher")  # only the name: nobody decides it
        add("guardian", "Somebody", "Else", "parent1@practice-program.example", "guardian")  # his e-mail with another name
    assert client.put("/links/source", headers=me, json=settings(far)).status_code == 200
    said = first(client, me)
    assert {(u["name"], u["why"]) for u in said["unclear"]} == {("Adam Practice", "name"), ("Musa Muster", "email")}
    now = people(sid)
    assert "pr-t1" in now and "pr-t2" not in now and "pr-g1" not in now and "pr-g0" in now


def test_the_rights_of_the_office_come_from_nowhere_else(client, as_, far):
    """An administrator of the school whom the other program knows too: it cannot change or send him away, and it makes nobody one."""
    sid, me = office(client, as_, "rights", far)
    first(client, me)
    with db.school_by_id(sid) as c:
        t1 = people(sid)["pr-t1"]["id"]
        c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, 'school_admin', 'office')", (t1, sid))
    far.touch("users", "pr-t1", email="thief@practice-program.example", familyName="Thief")
    far.touch("users", "pr-t2", roles=[{"role": "systemAdministrator", "org": {"sourcedId": "pr-org"}}, {"role": "teacher", "org": {"sourcedId": "pr-org"}}])
    runs.by_itself(sid)
    far.touch("users", "pr-t1", status="tobedeleted")
    assert runs.by_itself(sid)["state"] in ("good", "nothing")
    now = people(sid)
    assert now["pr-t1"]["email"] == "ruth@practice-program.example" and not now["pr-t1"]["left_on"] and now["pr-t2"]["roles"] == ["teacher"]


def test_only_students_when_the_office_wants_only_them(client, as_, far):
    sid, me = office(client, as_, "only", far, staff=False, parents=False)
    first(client, me)
    assert {p["kind"] for p in people(sid).values()} == {"student"}
    # teachers are switched on: that is more than the office has seen, so it looks again
    assert client.put("/links/source", headers=me, json=settings(far, staff=True, parents=False, secret="")).json()["accepted_at"] is None
    assert runs.by_itself(sid)["code"] == "look_first"


def test_the_secret_goes_only_where_it_was_typed_for(client, as_, far):
    sid, me = office(client, as_, "secret", far)
    for field, value in (("token_address", "http://127.0.0.1:9/steal"), ("address", "http://127.0.0.1:9/lists"), ("client_id", "other")):
        no = client.put("/links/source", headers=me, json=settings(far, secret="", **{field: value}))
        assert (no.status_code, no.json()["code"]) == (422, "secret_again"), field
    assert client.put("/links/source", headers=me, json=settings(far, secret="", most_gone=5)).json()["most_gone"] == 5
    with db.school_by_id(sid) as c:
        kept = c.execute("select secret from links.source").fetchone()["secret"]
        log = str(c.execute("select detail from core.audit where what like 'source.%%'").fetchall())
    assert far.secret not in kept and far.secret not in log
    assert far.secret not in repr(runs.Source) and far.secret not in repr(oneroster.Line("http://127.0.0.1:9", "http://127.0.0.1:9", "a", far.secret))
    for address in ("http://sis.example.org/x/y", "https://10.0.0.1/lists", "https://sis.example.org/?a=b", "https://intranet/lists"):
        assert client.put("/links/source", headers=me, json=settings(far, address=address)).status_code == 422, address


def test_each_school_has_its_own(client, as_, far):
    sid, me = office(client, as_, "own", far)
    other = as_("admin@haifa")
    assert client.get("/links/source", headers=other).json()["connected"] is False
    assert client.post("/links/source/look", headers=other, json={}).json()["code"] == "no_source"
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        for call in (("GET", "/links/source"), ("PUT", "/links/source"), ("DELETE", "/links/source"), ("POST", "/links/source/look"), ("POST", "/links/source/bring"), ("POST", "/links/source/now"), ("POST", "/links/source/practice")):
            assert client.request(*call, headers=as_(who), json=settings(far) | {"plan": "x"}).status_code == 403, (who, call)
    # the list of another school is refused as in a file
    first(client, me)
    far.lists["orgs"][0] |= {"sourcedId": "another-school"}
    with db.school_by_id(sid) as c:
        c.execute("update links.source set full_at = null")
    assert runs.by_itself(sid) == {"state": "stopped", "code": "faults"}


def test_one_of_many_schools_in_one_program(client, as_, far):
    far.lists["orgs"].append({"sourcedId": "org-2", "status": "active", "name": "Second", "type": "school"})
    far.add("users", "pr-s0", "x-other", givenName="Not", familyName="Here", roles=[{"role": "student", "org": {"sourcedId": "org-2"}}], primaryOrg={"sourcedId": "org-2"}, email="")
    far.add("classes", "pr-cA", "c-other", school={"sourcedId": "org-2"}, title="Other")
    far.add("enrollments", "pr-e-pr-s0-pr-cA", "e-other", user={"sourcedId": "x-other"}, **{"class": {"sourcedId": "c-other"}})
    sid, me = office(client, as_, "district", far)
    assert [f["code"] for f in client.post("/links/source/look", headers=me, json={}).json()["faults"]] == ["many_schools"]
    assert client.put("/links/source", headers=me, json=settings(far, org="pr-org", secret="")).status_code == 200
    first(client, me)
    assert "x-other" not in people(sid) and len(people(sid)) == 13


def test_what_the_other_program_does_wrong(client, as_, far, monkeypatch):
    sid, me = office(client, as_, "wrong", far)
    good = far.answer
    for said, code in ((Said(302, b"", {"Location": "http://169.254.169.254/"}), "far_redirect"), (Said(200, b"<html>"), "far_not_json"), (Said(200, b"[]"), "far_strange"), (Said(200, b'{"users": [1]}'), "far_strange"),
                       (Said(500, b"x"), "far_said_no"), (Said(401, b"x"), "far_not_let_in"), (Said(403, b""), "far_not_allowed"), (Said(429, b""), "far_too_often")):
        monkeypatch.setattr(far, "answer", lambda m, path, *a: good(m, path, *a) if path == "/token" else said)
        no = client.post("/links/source/look", headers=me, json={})
        assert (no.status_code, no.json()["code"]) == (424, code), no.text
    monkeypatch.setattr(far, "answer", good)
    monkeypatch.setattr(far, "secret", "changed there")
    assert client.post("/links/source/look", headers=me, json={}).json()["code"] == "far_not_let_in"
    assert [r["code"] for r in client.get("/links/source", headers=me).json()["runs"]][:2] == ["not_let_in", "too_often"]


def test_strange_values_are_faults_and_never_saved(client, as_, far):
    far.touch("users", "pr-s0", givenName="A" * 300)
    far.touch("users", "pr-s1", givenName="No\x00a")
    far.touch("users", "pr-s2", email="not an address")
    far.touch("classes", "pr-cA", grades=["99"])
    far.touch("users", "pr-s3", givenName={"a": 1}, familyName=["x"])
    sid, me = office(client, as_, "strange", far)
    codes = {f["code"] for f in client.post("/links/source/look", headers=me, json={"answers": {"list:school": "yes"}}).json()["faults"]}
    assert {"too_long", "bad_sign", "bad_email", "bad_grade", "empty"} <= codes


def test_pages_of_a_program_that_says_nothing_about_their_number():
    for total in (True, False):
        stand = stand_roster.RosterStand(stand_roster.invented(430), most=100)
        stand.total = total
        with serve(stand) as at:
            line = oneroster.Line(at + BASE, at + "/token", stand.client, stand.secret)
            n = len(line.rows("users"))
            assert n == 436 if total else n in (100, 436)


def test_the_older_version_too(client, as_):
    stand = stand_roster.RosterStand(stand_roster.invented(4), version="v1p1")
    for u in stand.lists["users"]:
        del u["roles"]
    with serve(stand) as stand.at:
        sid, me = office(client, as_, "older", stand, address=stand.at + "/ims/oneroster/v1p1")
        first(client, me)
    assert len(people(sid)) == 9


def test_too_many_people(monkeypatch):
    monkeypatch.setitem(oneroster.MOST_ROWS, "users", 50)
    stand = stand_roster.RosterStand(stand_roster.invented(60))
    with serve(stand) as at, pytest.raises(out.NoAnswer) as no:
        oneroster.pull(oneroster.Line(at + BASE, at + "/token", stand.client, stand.secret), Faults(), Clock())
    assert no.value.code == "too_many"


def test_the_night_goes_through_all_schools(client, as_, far):
    sid, me = office(client, as_, "all", far)
    first(client, me)
    off, other = office(client, as_, "off", far, nightly=False)
    first(client, other)
    bad, third = office(client, as_, "bad", far)
    first(client, third)
    with db.school_by_id(bad) as c:
        c.execute("update links.source set secret = 'broken'")
    from school.modules.links import nightly
    said = nightly.run(datetime.now(UTC) + timedelta(days=1))["lists"]
    assert said.get("failed", 0) >= 1 and sum(said.values()) >= 2
    with db.school_by_id(off) as c:
        assert not c.execute("select 1 from links.run where how = 'night'").fetchone()
    with db.school_by_id(bad) as c:
        assert c.execute("select code from links.run where how = 'night'").fetchone()["code"] == "secret_locked"


def test_the_practice_program_of_a_pc(client, as_, monkeypatch):
    assert by_email("admin@bergen.example")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert client.get("/links/practice/roster/00000000-0000-0000-0000-000000000000/x").status_code == 404
    monkeypatch.delenv("SCHOOL_LIVE")
    assert client.get("/links/practice/nothing/x").status_code == 404 and client.get("/links/practice/roster/../x").status_code in (404, 405)
    assert client.get(f"/links/practice/roster/{'0' * 8}-0000-0000-0000-{'0' * 12}{BASE}/users").status_code == 401  # it asks for its token too


def test_taken_away_again(client, as_, far):
    sid, me = office(client, as_, "away", far)
    first(client, me)
    assert client.delete("/links/source", headers=me).status_code == 204
    assert client.get("/links/source", headers=me).json()["connected"] is False and len(people(sid)) == 13
    assert client.post("/links/source/now", headers=me).json()["code"] == "no_source"
