"""Module 15, task 15.1: the page "Servers" only for UAvatar's admin, states with since when, alarms kept until they are acknowledged, the money counter
from the private ledger (here: invented numbers in a folder of the test), the proof of Modal's lists only for the admin with the second factor, and
machines.face for the classroom. Attacked with every other role, the other school, and directly in the database."""
from __future__ import annotations

import json
import socket
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta

import psycopg
import pytest

from school import db
from school.modules.machines import api, look, money, offers, practice, proof, watch
from school.people import by_email
from school.problems import Refused

ADMIN = {"X-Stand-In": "platform@uavatar"}
LOOK = look.everything  # the real one; the tests put a stand-in in its place
EVERYBODY = ["admin@haifa", "principal@haifa", "trustee@haifa", "teacher@haifa", "teacher2@haifa", "parent@haifa", "student1@haifa", "admin@bergen", "teacher@bergen", "student1@bergen"]
CALLS = [("GET", "/machines/state", None), ("POST", "/machines/check", {}), ("GET", "/machines/alarms", None),
         ("POST", "/machines/alarms/00000000-0000-0000-0000-000000000000/read", None), ("POST", "/machines/alarms/00000000-0000-0000-0000-000000000000/acknowledge", {"note": ""})]


def seen(**states) -> list[look.Seen]:
    """All things working, except those named: seen(trainer="down")."""
    out = []
    for what, group in look.GROUP.items():
        state = states.get(what, "works")
        out.append(look.Seen(what, group, state, "" if state == "works" else "trainer_off" if what == "trainer" else f"{what}_{state}"))
    return out


@pytest.fixture(autouse=True)
def fresh(database, monkeypatch, tmp_path):
    """Every test begins without states, counts and alarms, with an invented ledger folder, and never with a real proof."""
    with db.pool().connection() as c:
        c.execute("delete from machines.alarm; delete from machines.state; delete from machines.day")
    monkeypatch.setenv("MACHINES_MODAL_FOLDER", str(tmp_path / "modal"))
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path / "trainer"))  # never the private folder of module 1 on this PC
    monkeypatch.setenv("UAVATAR_TRAINER_BIG", str(tmp_path / "big"))
    monkeypatch.delenv("TRAINER_MODAL_WALLS", raising=False)
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", "import sys; sys.exit('a real proof in a test')"]))
    monkeypatch.setattr(look, "everything", lambda proof=None: seen())
    proof._reset()
    yield
    proof._reset()


def book(folder, spent_steps: list[float], wall: float | None, open_run: dict | None = None, month: str | None = None) -> None:
    """An invented ledger in the form of module 1 (trainer/gpu/cloud.py)."""
    folder.mkdir(parents=True, exist_ok=True)
    steps = [{"id": f"s{i}", "step": "a", "dollars": d, "open": False, "began": "2026-12-27 01:00:00", "deadline_s": 600,
              "proof": {"at": f"2026-12-27 0{i + 1}:00:00", "nothing_runs": True}} for i, d in enumerate(spent_steps)]
    if open_run:
        steps.append(open_run)
    (folder / "ledger.json").write_text(json.dumps({"month": month or f"{datetime.now():%Y-%m}", "start": 0.0, "steps": steps, "practice": []}), "utf-8")
    (folder / "walls.json").unlink(missing_ok=True)
    if wall is not None:
        (folder / "walls.json").write_text(json.dumps({"month": wall, "steps": {k: 1 for k in "abcdef"}, "practice": 1}), "utf-8")


def two_factors():
    return replace(by_email("platform@uavatar.example"), factors=2)


# --- the wall ------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("who", EVERYBODY)
def test_nobody_else_gets_in(client, who):
    for method, path, body in CALLS:
        answer = client.request(method, path, headers={"X-Stand-In": who}, json=body)
        assert answer.status_code == 403, f"{who} {method} {path}: {answer.status_code}"
        assert answer.json()["code"] == "no_right"


def test_without_a_sign_in_nothing(client):
    for method, path, body in CALLS:
        assert client.request(method, path, json=body).status_code == 401


def test_on_a_server_only_with_the_second_factor(client, monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert client.get("/machines/state", headers=ADMIN).status_code == 401  # no stand-in on a server
    admin = by_email("platform@uavatar.example")
    with pytest.raises(Refused) as no:
        api.our_admin(admin)
    assert no.value.status == 403
    assert api.our_admin(replace(admin, factors=2)).factors == 2
    teacher = by_email("teacher@haifa.example")
    with pytest.raises(Refused):
        api.our_admin(replace(teacher, factors=2))


def test_a_school_has_no_right_on_the_tables(haifa, bergen):
    watch.save(seen(trainer="down"))
    for person in (haifa, bergen, by_email("admin@haifa.example")):
        for table in ("machines.state", "machines.day", "machines.alarm"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(person) as c:
                c.execute(f"select * from {table}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
        c.execute("insert into machines.alarm (kind, about, level) values ('down', 'school', 'urgent')")


def test_an_alarm_is_never_deleted_and_keeps_what_it_was_raised_for():
    watch.save(seen(trainer="down"))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), watch.connection() as c:
        c.execute("delete from machines.alarm")
    with pytest.raises(psycopg.errors.RaiseException), watch.connection() as c:
        c.execute("update machines.alarm set about = 'school'")


# --- the states ------------------------------------------------------------------------------------------------------------------------------------
def test_the_page_shows_every_thing_with_its_state_and_since_when(client, monkeypatch):
    monkeypatch.setattr(look, "everything", lambda proof=None: seen(trainer="down", acecloud="not_set_up"))
    state = client.get("/machines/state", headers=ADMIN).json()
    things = {t["what"]: t for t in state["things"]}
    assert set(things) == set(look.GROUP)
    assert things["trainer"]["state"] == "down" and things["trainer"]["why"] == "trainer_off"
    assert things["acecloud"]["state"] == "not_set_up"
    assert things["school"]["state"] == "works"
    assert state["looks_only"] is True and state["stand_in"] is True
    assert state["alarms"] == {"open": 1, "unread": 1, "urgent": 1}
    first = things["trainer"]["since"]
    time.sleep(0.05)
    again = {t["what"]: t for t in client.post("/machines/check", headers=ADMIN, json={}).json()["things"]}
    assert again["trainer"]["since"] == first, "the same state keeps its since"
    monkeypatch.setattr(look, "everything", lambda proof=None: seen())
    well = {t["what"]: t for t in client.post("/machines/check", headers=ADMIN, json={}).json()["things"]}
    assert well["trainer"]["state"] == "works" and well["trainer"]["since"] > first


def test_the_real_checks_run_on_this_pc_and_only_look(monkeypatch):
    """The real functions, without the stand-in of the fixture: each thing has one of the four states; the module of the avatar is not running here."""
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    found = {s.what: s for s in LOOK()}
    assert set(found) == set(look.GROUP)
    assert all(s.state in ("works", "slow", "down", "not_set_up") for s in found.values())
    assert found["database"].state in ("works", "slow")
    assert found["knowledge"].state == "works"
    assert found["trainer"].state == "down" and found["trainer"].why == "trainer_off"
    assert found["acecloud"].state == "not_set_up" and found["acecloud"].why == "waits_owner"
    assert found["modal"].state == "not_set_up"  # no ledger in the folder of the test
    assert 0 < found["memory"].numbers["free_share"] <= 1 and found["disk"].numbers["free_gb"] > 0


def test_the_voice_and_the_ear_of_module_1_only_when_they_are_there(tmp_path):
    assert look.voice().state == "not_set_up" and look.voice().why == "no_voice"
    assert look.ear().state == "not_set_up" and look.ear().why == "no_ear"
    for name in ("envs/speech/Scripts/python.exe", "envs/speech/bin/python", "models/kokoro/kokoro-v1.0.onnx", "models/whisper-base.en/model.bin"):
        (tmp_path / "big" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "big" / name).write_bytes(b"")
    assert (look.voice().state, look.voice().why) == ("works", "installed")
    assert (look.ear().state, look.ear().numbers) == ("works", {"models": 1})


def test_every_place_for_gpus_says_not_connected_connected_or_running(tmp_path):
    place = lambda s: s.numbers["place"]
    assert [place(f(None)) for f in (look.runpod, look.amd, look.acecloud)] == ["not_connected"] * 3
    assert look.acecloud().why == "waits_owner" and look.runpod().why == "runpod_not_connected"
    assert place(look.modal()) == "not_connected"
    (tmp_path / "trainer" / "rented").mkdir(parents=True)
    (tmp_path / "trainer" / "rented" / "byhand.json").write_text(json.dumps({"amd": {"host": "203.0.113.7", "user": "root", "port": 22}}), "utf-8")
    amd = look.amd()
    assert (amd.state, amd.why, place(amd)) == ("works", "address_given", "connected")
    assert "203.0.113.7" not in json.dumps(amd.numbers), "never an address"
    assert place(look.acecloud()) == "not_connected"
    book(tmp_path / "modal", [1.0], 50.0)
    assert place(look.modal()) == "connected"
    assert place(look.modal(places={"modal": {"id": "modal", "ready": True, "running": 1}})) == "running"
    assert place(look.runpod({"runpod": {"running": 2}})) == "running"
    began = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    book(tmp_path / "modal", [1.0], 50.0, {"id": "c", "step": "c", "dollars": 2.0, "reserved": 2.0, "open": True, "began": began, "deadline_s": 900})
    assert place(look.modal()) == "running"


def test_the_places_learn_from_module_1_what_is_at_work(monkeypatch):
    monkeypatch.setattr(look, "trainer", lambda: look.Seen("trainer", "module1", "works", "", {"places": [{"id": "amd", "ready": True, "running": 1}]}))
    monkeypatch.setattr(look, "CHECKS", tuple(look.trainer if c.__name__ == "trainer" else c for c in look.CHECKS))
    found = {s.what: s for s in LOOK()}
    assert found["amd"].numbers["place"] == "running" and found["acecloud"].numbers["place"] == "not_connected"


def test_a_check_that_breaks_is_one_red_line(monkeypatch):
    def broken():
        raise ZeroDivisionError

    broken.__name__ = "memory"
    monkeypatch.setattr(look, "CHECKS", tuple(broken if c.__name__ == "memory" else c for c in look.CHECKS))
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    found = {s.what: s for s in LOOK()}
    assert found["memory"].state == "down" and found["memory"].why == "check_failed"
    assert found["database"].state in ("works", "slow")


def test_availability_is_counted_per_day(client):
    for _ in range(3):
        watch.save(seen(acecloud="not_set_up"))
    watch.save(seen(trainer="down", acecloud="not_set_up"))
    rows = {a["what"]: a for a in client.get("/machines/state", headers=ADMIN).json()["availability"]}
    assert rows["trainer"]["checks"] >= 4 and rows["trainer"]["good"] == rows["trainer"]["checks"] - 1
    assert rows["school"]["share"] == 1.0
    assert "acecloud" not in rows, "what is not set up is not counted"


# --- the alarms ------------------------------------------------------------------------------------------------------------------------------------
def test_one_alarm_for_one_thing_more_urgent_over_and_back(client):
    watch.save(seen(trainer="down"))
    watch.save(seen(trainer="down"))
    page = client.get("/machines/alarms", headers=ADMIN).json()
    assert page["total"] == 1 and page["alarms"][0]["kind"] == "down" and page["alarms"][0]["about"] == "trainer" and page["alarms"][0]["level"] == "urgent"
    watch.save(seen(memory="slow"))  # the trainer is back, the memory runs low
    alarms = {a["about"]: a for a in client.get("/machines/alarms", headers=ADMIN).json()["alarms"]}
    assert alarms["trainer"]["cleared_at"] is not None, "over, but it waits for the admin"
    assert alarms["memory"]["level"] == "warn" and alarms["memory"]["why"] == "memory_slow"
    watch.save(seen(memory="down"))
    alarms = {a["about"]: a for a in client.get("/machines/alarms", headers=ADMIN).json()["alarms"]}
    assert alarms["memory"]["level"] == "urgent"
    watch.save(seen(memory="slow"))
    assert {a["about"]: a for a in client.get("/machines/alarms", headers=ADMIN).json()["alarms"]}["memory"]["level"] == "urgent", "a level does not sink by itself"
    watch.save(seen(trainer="down"))
    alarms = {a["about"]: a for a in client.get("/machines/alarms", headers=ADMIN).json()["alarms"]}
    assert alarms["trainer"]["cleared_at"] is None, "back again: the same alarm, not a second one"
    assert client.get("/machines/alarms", headers=ADMIN).json()["total"] == 2


def test_no_alarm_for_what_is_not_set_up_or_a_busy_processor(client):
    watch.save(seen(acecloud="not_set_up", graphics="not_set_up", processor="slow", pages="slow"))
    assert client.get("/machines/alarms", headers=ADMIN).json()["total"] == 0


def test_read_and_acknowledge_with_a_note_in_the_log(client):
    watch.save(seen(database="down"))
    alarm = client.get("/machines/alarms", headers=ADMIN).json()["alarms"][0]
    read = client.post(f"/machines/alarms/{alarm['id']}/read", headers=ADMIN).json()
    assert read["read_at"] and read["read_by"] == "Platform Practice" and read["acknowledged_at"] is None
    too_long = client.post(f"/machines/alarms/{alarm['id']}/acknowledge", headers=ADMIN, json={"note": "x" * 501})
    assert too_long.status_code == 422
    done = client.post(f"/machines/alarms/{alarm['id']}/acknowledge", headers=ADMIN, json={"note": "  The database was started again.  "}).json()
    assert done["acknowledged_at"] and done["note"] == "The database was started again." and done["acknowledged_by"] == "Platform Practice"
    again = client.post(f"/machines/alarms/{alarm['id']}/acknowledge", headers=ADMIN, json={"note": ""})
    assert again.status_code == 409 and again.json()["code"] == "already_acknowledged"
    with pytest.raises(psycopg.errors.RaiseException), watch.connection() as c:
        c.execute("update machines.alarm set note = 'changed later' where id = %s", (alarm["id"],))
    with db.pool().connection() as c:
        log = [r["what"] for r in c.execute("select what from core.platform_audit where target = %s order by n", (alarm["uid"],)).fetchall()]
    assert log == ["machines.alarm_read", "machines.alarm_acknowledged"]
    watch.save(seen(database="down"))  # still down after it was acknowledged: a new alarm
    assert client.get("/machines/alarms?only_open=true", headers=ADMIN).json()["total"] == 1
    assert client.post("/machines/alarms/00000000-0000-0000-0000-000000000000/read", headers=ADMIN).json()["code"] == "no_alarm"


def test_the_list_of_alarms_has_pages(client):
    with watch.connection() as c:
        for n in range(23):
            c.execute("insert into machines.alarm (kind, about, level, practice, read_at, acknowledged_at) values ('down', %s, 'warn', true, now(), now())", (f"thing{n}",))
    first = client.get("/machines/alarms", headers=ADMIN).json()
    assert first["pages"] == 3 and len(first["alarms"]) == 10 and first["total"] == 23
    assert len(client.get("/machines/alarms?page=3", headers=ADMIN).json()["alarms"]) == 3
    assert client.get("/machines/alarms?page=0", headers=ADMIN).status_code == 422


# --- the rented GPU and the money ------------------------------------------------------------------------------------------------------------------
def test_a_gpu_run_longer_than_its_limit_raises_an_alarm(tmp_path):
    began = (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    book(tmp_path / "modal", [1.0], 50.0, {"id": "b-run", "step": "b", "dollars": 9.0, "reserved": 9.0, "open": True, "began": began, "deadline_s": 1800})
    found = look.modal()
    assert found.state == "slow" and found.why == "run_too_long" and found.numbers["over"] == 1
    watch.save([found])
    with watch.connection() as c:
        assert c.execute("select kind, level from machines.alarm").fetchall() == [{"kind": "gpu_long", "level": "urgent"}]
    still = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    book(tmp_path / "modal", [1.0], 50.0, {"id": "b-run", "step": "b", "dollars": 9.0, "reserved": 9.0, "open": True, "began": still, "deadline_s": 1800})
    assert look.modal().state == "works" and look.modal().why == "run_at_work"


def test_something_that_runs_without_a_line_in_the_ledger_is_down(tmp_path):
    book(tmp_path / "modal", [1.0], 50.0)
    assert look.modal().state == "works"
    assert look.modal({"at": "2099-01-01 00:00:00", "nothing_runs": False}).state == "down"
    assert look.modal({"at": "2099-01-01 00:00:00", "nothing_runs": False, "practice": True}).state == "works", "a practice proof says nothing about Modal"
    assert look.modal({"at": "2099-01-01 00:00:00", "nothing_runs": None}).state == "works", "a proof that failed says nothing either"


def test_the_money_counter_with_invented_numbers(tmp_path):
    book(tmp_path / "modal", [3.0, 2.5], 50.0, {"id": "open", "step": "c", "dollars": 4.0, "reserved": 4.0, "open": True, "began": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "deadline_s": 900})
    said = money.money(practice_numbers=False)
    assert said["spent"] == 9.5 and said["left"] == 40.5 and said["share"] == 0.19 and said["open"] == 1 and said["why"] == "" and said["this_month"]
    book(tmp_path / "modal", [41.0], 50.0)
    assert money.money(False)["why"] == "near" and money.nearness() == "near"
    book(tmp_path / "modal", [48.0], 50.0)
    assert money.money(False)["why"] == "very_near" and money.nearness() == "very_near"
    book(tmp_path / "modal", [60.0], 50.0)
    assert money.money(False)["left"] == 0.0 and money.money(False)["share"] == 1.0
    book(tmp_path / "modal", [48.0], None)
    assert money.money(False)["why"] == "no_walls" and money.nearness() == ""
    book(tmp_path / "modal", [48.0], 50.0, month="2026-01")
    assert money.nearness(datetime(2026, 12, 27)) == "", "a ledger of another month says nothing about this one"
    (tmp_path / "modal" / "ledger.json").write_text("{broken", "utf-8")
    assert money.money(False) == {"there": False, "practice": False, "why": "no_ledger"}
    (tmp_path / "modal" / "ledger.json").write_text(json.dumps({"month": "x", "start": "NaN", "steps": [{"dollars": "Infinity"}, {"dollars": -5}], "practice": []}), "utf-8")
    assert money.money(False)["spent"] == 0.0, "no number that is not a finite amount counts"


def test_money_near_the_wall_is_an_alarm_without_a_dollar_in_the_database(tmp_path, client):
    book(tmp_path / "modal", [47.5], 50.0)
    watch.save(seen(), money.nearness())
    with watch.connection() as c:
        rows = c.execute("select kind, about, level, why from machines.alarm").fetchall()
        kept = json.dumps([c.execute("select * from machines.state").fetchall(), c.execute("select * from machines.alarm").fetchall()], default=str)
    assert rows == [{"kind": "money", "about": "modal", "level": "urgent", "why": "very_near"}]
    assert "47.5" not in kept and "50.0" not in kept


def test_the_stand_in_sees_practice_numbers_never_the_owners(tmp_path, client):
    book(tmp_path / "modal", [12.34], 77.0)
    state = client.get("/machines/state", headers=ADMIN).json()
    assert state["stand_in"] is True and state["money"]["practice"] is True
    text = json.dumps(state)
    assert "12.34" not in text and "64.66" not in text
    assert state["money"]["spent"] == round(money.counted(money.PRACTICE), 2)
    real = api._state(two_factors())
    assert real.stand_in is False and real.money["spent"] == 12.34 and real.money["left"] == 64.66 and real.money["practice"] is False


# --- check now: the proof of Modal's lists ------------------------------------------------------------------------------------------------------------
def wait_for_proof() -> dict:
    for _ in range(100):
        if not proof.state()["running"]:
            return proof.state()
        time.sleep(0.05)
    raise AssertionError("the proof did not end")


def test_a_stand_in_gets_a_practice_proof_and_no_cloud(client, tmp_path, monkeypatch):
    touched = tmp_path / "touched"
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", f"open(r'{touched}', 'w').write('x')"]))
    asked = "select count(*) as n from core.platform_audit where what = 'machines.proof_asked'"
    with db.pool().connection() as c:
        before = c.execute(asked).fetchone()["n"]
    said = client.post("/machines/check", headers=ADMIN, json={"proof": True}).json()
    assert said["proof"]["running"] is True and said["proof"]["practice"] is True
    done = wait_for_proof()
    assert done["last"]["practice"] is True and done["last"]["nothing_runs"] is True
    assert not touched.exists(), "a stand-in never runs the real proof"
    assert client.post("/machines/check", headers=ADMIN, json={"proof": True}).status_code == 429
    with db.pool().connection() as c:
        assert c.execute(asked).fetchone()["n"] == before, "a practice proof is not in the log of UAvatar's admin"


def test_the_real_proof_only_with_two_factors_keeps_only_yes_or_no(monkeypatch, tmp_path):
    printed = {"at": "2026-12-27 10:00:00", "nothing_runs": False, "apps_running": ["uavatar-m01 running"], "containers": 1, "volumes": [{"name": "x", "dollars_a_day": 9.99}]}
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", f"print('looking ...'); print({json.dumps(json.dumps(printed, indent=1))})"]))
    admin = two_factors()
    api.check(api.Check(proof=True), me=admin)
    done = wait_for_proof()
    assert done["last"] == {"at": "2026-12-27 10:00:00", "nothing_runs": False, "apps": 1, "containers": 1, "practice": False}
    assert "9.99" not in json.dumps(done)
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from core.platform_audit where what = 'machines.proof_asked'").fetchone()["n"] >= 1
    book(tmp_path / "modal", [1.0], 50.0)
    found = look.modal(proof.last())  # as the watch does: something runs at Modal that no open line of the ledger explains
    assert found.state == "down" and found.why == "something_runs"
    watch.save([found])
    with watch.connection() as c:
        assert c.execute("select kind, about from machines.alarm").fetchall() == [{"kind": "down", "about": "modal"}]


def test_a_proof_that_is_not_there_or_breaks_says_so(monkeypatch, tmp_path):
    monkeypatch.delenv("MACHINES_PROOF")
    monkeypatch.setattr(proof, "REPO", tmp_path)
    with pytest.raises(Refused) as no:
        api.check(api.Check(proof=True), me=two_factors())
    assert no.value.status == 409 and no.value.problem.code == "proof_not_there"
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", "print('no json here')"]))
    proof.start(real=True)
    assert wait_for_proof()["last"]["nothing_runs"] is None and proof.state()["last"]["why"] == "proof_failed"


# --- machines.face for the classroom ------------------------------------------------------------------------------------------------------------------
def running_session(person) -> str:
    with db.school(person) as c:
        row = c.execute("select class_id, subject_id from core.session limit 1").fetchone()
        return str(c.execute("insert into core.session (school_id, class_id, subject_id, state) values (%s, %s, %s, 'running') returning id",
                             (person.school_id, row["class_id"], row["subject_id"])).fetchone()["id"])


def test_face_is_none_without_a_face_server(haifa, monkeypatch):
    monkeypatch.delenv("TRAINER_FACE", raising=False)
    session = running_session(haifa)
    with db.school(haifa) as c:
        assert offers.face(c, session) == {"state": "none", "address": "", "wait": 0}


def test_face_ready_waiting_and_never_for_another_school(haifa, bergen, monkeypatch):
    session = running_session(haifa)
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    try:
        monkeypatch.setenv("TRAINER_FACE", f"127.0.0.1:{server.getsockname()[1]}")
        with db.school(haifa) as c:
            assert offers.face(c, session) == {"state": "ready", "address": f"127.0.0.1:{server.getsockname()[1]}", "wait": 0}
        with db.school(bergen) as c:
            assert offers.face(c, session)["state"] == "none", "a session of another school does not exist for this one"
            assert offers.face(c, "not an id")["state"] == "none"
            c.execute("select 1")  # the transaction of the caller still works
    finally:
        server.close()
    with db.school(haifa) as c:
        assert offers.face(c, session) == {"state": "waiting", "address": "", "wait": 0}


def test_face_through_ask_as_the_classroom_does(haifa, monkeypatch):
    from school.offers import ask
    monkeypatch.delenv("TRAINER_FACE", raising=False)
    with db.school(haifa) as c:
        assert ask("machines.face", c, running_session(haifa), stand_in={"state": "x"}) == {"state": "none", "address": "", "wait": 0}


# --- practice ---------------------------------------------------------------------------------------------------------------------------------------
def test_practice_alarms_once_marked_and_answered(client):
    assert practice.build() is True
    assert practice.build() is False
    page = client.get("/machines/alarms", headers=ADMIN).json()
    assert page["total"] == len(practice.ALARMS)
    assert all(a["practice"] and a["acknowledged_at"] and a["note"].startswith("Practice:") for a in page["alarms"])
    assert client.get("/machines/state", headers=ADMIN).json()["alarms"]["open"] == 0


# --- machines.health for the page of all schools (module 12) -----------------------------------------------------------------------------------------
def test_health_for_the_page_of_all_schools(haifa, bergen):
    from school.offers import ask
    with db.platform() as c:
        assert offers.health(c, haifa.school_id) == "unknown", "nobody has looked yet"
    watch.save(seen())
    with db.platform() as c:
        assert ask("machines.health", c, haifa.school_id, stand_in="x") == "good"
        assert offers.health(c, bergen.school_id) == "good"
        assert offers.health(c, "00000000-0000-0000-0000-000000000000") == "unknown"
        assert offers.health(c, "not an id") == "unknown"
    for things, word in ((seen(trainer="down"), "warning"), (seen(memory="slow"), "warning"), (seen(acecloud="not_set_up", processor="slow", graphics="down"), "good"),
                         (seen(database="down"), "bad"), (seen(disk="down"), "bad"), (seen(pages="down", trainer="down"), "bad")):
        watch.save(things)
        with db.platform() as c:
            assert offers.health(c, haifa.school_id) == word, things
    with db.pool().connection() as c:
        c.execute("update machines.state set checked_at = now() - interval '11 minutes'")
    with db.platform() as c:
        assert offers.health(c, haifa.school_id) == "unknown", "an old look says nothing about now"
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("select * from machines.state")
