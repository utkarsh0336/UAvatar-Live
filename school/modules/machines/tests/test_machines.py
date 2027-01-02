"""Module 15, task 15.1: the page "Servers" only for UAvatar's admin, states with since when, alarms kept until they are acknowledged, the money counter
from the private ledger (here: invented numbers in a folder of the test), the proof of Modal's lists only for the admin with the second factor, and
machines.face for the classroom. Attacked with every other role, the other school, and directly in the database."""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from school import db
from school.modules.machines import api, keep, look, modal, module1, money, offers, practice, proof, watch
from school.people import by_email
from school.problems import Refused
from school.settings import REPO

ADMIN = {"X-Stand-In": "platform@uavatar"}
LOOK = look.everything  # the real one; the tests put a stand-in in its place
EVERYBODY = ["admin@haifa", "principal@haifa", "trustee@haifa", "teacher@haifa", "teacher2@haifa", "parent@haifa", "student1@haifa", "admin@bergen", "teacher@bergen", "student1@bergen"]
CALLS = [("GET", "/machines/state", None), ("POST", "/machines/check", {}), ("GET", "/machines/alarms", None),
         ("POST", "/machines/alarms/over/seen", None), ("POST", "/machines/alarms/00000000-0000-0000-0000-000000000000/acknowledge", {"note": ""})]


def seen(**states) -> list[look.Seen]:
    """All things working, except those named: seen(trainer="down")."""
    out = []
    for what, group in look.GROUP.items():
        state = states.get(what, "works")
        why = "" if state == "works" else "trainer_off" if what == "trainer" else f"{what}_{state}"
        out.append(look.Seen(what, group, state, why, answered=datetime.now(UTC) if state in ("works", "slow") else None))
    return out


@pytest.fixture(autouse=True)
def fresh(database, monkeypatch, tmp_path):
    """Every test begins without states, counts and alarms, with an invented ledger folder, and never with a real proof."""
    with db.pool().connection() as c:
        c.execute("delete from machines.alarm; delete from machines.state; delete from machines.day; delete from machines.taken_in")
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path / "trainer"))  # never the private folder of module 1 on this PC
    monkeypatch.setenv("UAVATAR_TRAINER_BIG", str(tmp_path / "big"))
    monkeypatch.delenv("TRAINER_MODAL_WALLS", raising=False)
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", "import sys; sys.exit('a real proof in a test')"]))
    monkeypatch.delenv("MACHINES_SPENT", raising=False)  # with MACHINES_PROOF set nothing else of module 1 is called either
    monkeypatch.setattr(look, "everything", lambda: seen())
    proof._reset()
    watch._reset()
    yield
    wait_for_looks()
    proof._reset()
    watch._reset()


def wait_for_looks() -> None:
    for _ in range(200):
        if not (proof.REAL.began or proof.PRACTICE.began):
            return
        time.sleep(0.05)
    raise AssertionError("a look at Modal's lists did not end")


def shows(client) -> dict:
    return client.get("/machines/state", headers=ADMIN).json()


def listed(client) -> list[dict]:
    return client.get("/machines/alarms", headers=ADMIN).json()["alarms"]


def at(ago: float = 0) -> str:
    return (datetime.now() - timedelta(seconds=ago)).strftime("%Y-%m-%d %H:%M:%S")


def open_run(ago: float, limit: int = 1800, id: str = "b-run") -> dict:
    return {"id": id, "step": "b", "dollars": 9.0, "reserved": 9.0, "open": True, "began": at(ago), "deadline_s": limit}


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
    monkeypatch.setattr(look, "everything", lambda: seen(trainer="down", acecloud="not_set_up"))
    state = client.get("/machines/state", headers=ADMIN).json()
    things = {t["what"]: t for t in state["things"]}
    assert set(things) == set(look.GROUP)
    assert things["trainer"]["state"] == "down" and things["trainer"]["why"] == "trainer_off"
    assert things["acecloud"]["state"] == "not_set_up"
    assert things["school"]["state"] == "works"
    assert state["looks_only"] is True and state["stand_in"] is True
    assert state["alarms"] == {"open": 1, "over": 0, "urgent": 1}
    first = things["trainer"]["since"]
    time.sleep(0.05)
    again = {t["what"]: t for t in client.post("/machines/check", headers=ADMIN, json={}).json()["things"]}
    assert again["trainer"]["since"] == first, "the same state keeps its since"
    monkeypatch.setattr(look, "everything", lambda: seen())
    well = {t["what"]: t for t in client.post("/machines/check", headers=ADMIN, json={}).json()["things"]}
    assert well["trainer"]["state"] == "works" and well["trainer"]["since"] > first


def test_the_real_checks_run_on_this_pc_and_only_look(monkeypatch):
    """The real functions, without the stand-in of the fixture: each thing has one of the four states; the module of the avatar is not running here."""
    monkeypatch.setenv("TRAINER_URL", "http://127.0.0.1:9")
    found = {s.what: s for s in LOOK()}
    assert set(found) == set(look.GROUP)
    assert all(s.state in ("works", "slow", "down", "off", "not_checked", "not_set_up") for s in found.values())
    assert all(s.answered for s in found.values() if s.state in ("works", "slow")), "works only with the time of an answer"
    assert found["database"].state in ("works", "slow")
    assert found["knowledge"].state in ("works", "slow")
    assert found["trainer"].state == "off" and found["trainer"].why == "trainer_off", "normally off on a PC: no fault"
    assert found["acecloud"].state == "not_set_up" and found["acecloud"].why == "waits_owner"
    assert found["modal"].state == "not_set_up"  # no ledger in the folder of the test
    assert 0 < found["memory"].numbers["free_share"] <= 1 and found["disk"].numbers["free_gb"] > 0


def test_the_voice_and_the_ear_are_never_works_because_nobody_asks_them(tmp_path):
    assert look.voice().state == "not_set_up" and look.voice().why == "no_voice"
    assert look.ear().state == "not_set_up" and look.ear().why == "no_ear"
    files = [tmp_path / "big" / n for n in ("envs/speech/Scripts/python.exe", "envs/speech/bin/python", "models/kokoro/kokoro-v1.0.onnx", "models/whisper-base.en/model.bin")]
    for f in files:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"")
    assert (look.voice().state, look.voice().why) == (look.ear().state, look.ear().why) == ("not_set_up", "files_broken"), "three files of 0 bytes are no voice"
    for f in files:
        f.write_bytes(b"x" * look.MODEL_LEAST)
    assert (look.voice().state, look.voice().why, look.voice().answered) == ("not_checked", "installed", None)
    assert (look.ear().state, look.ear().numbers) == ("not_checked", {"models": 1})


def test_the_knowledge_door_works_only_when_a_real_search_answers(monkeypatch):
    asked = []

    def ask(what, c, *words, **more):
        asked.append(what)
        return []
    monkeypatch.setattr(look, "ask", ask)
    assert look.knowledge().state in ("works", "slow") and asked == ["knowledge.search"]

    def broken(*_, **__):
        raise psycopg.errors.UndefinedTable
    monkeypatch.setattr(look, "ask", broken)
    assert (look.knowledge().state, look.knowledge().why) == ("down", "no_answer"), "its tables are there, and it does not answer"
    monkeypatch.setattr(look, "database_there", lambda seconds=1.0: False)
    assert (look.knowledge().state, look.knowledge().why) == ("not_checked", "no_database")


def test_the_pages_that_start_beside_the_service_are_no_outage(monkeypatch):
    monkeypatch.setenv("SCHOOL_PAGES_URL", "http://127.0.0.1:9/school.html")
    monkeypatch.setattr(look, "STARTED", datetime.now(UTC))
    assert (look.pages().state, look.pages().why) == ("not_checked", "starting")
    monkeypatch.setattr(look, "STARTED", datetime.now(UTC) - timedelta(minutes=5))
    assert look.pages().state == "down"


def test_what_was_seen_long_ago_is_not_checked(client):
    watch.save(seen())
    with db.pool().connection() as c:
        c.execute("update machines.state set checked_at = now() - interval '3 minutes', answered_at = now() - interval '3 minutes'")
    shown = {t.what: t for t in api._things(rows(), True)}
    assert {t.state for t in shown.values()} == {"not_checked"} and shown["database"].why == "old_look" and shown["database"].answered_at


def rows() -> dict:
    with watch.connection() as c:
        return {r["what"]: r for r in c.execute("select * from machines.state").fetchall()}


def test_the_processor_says_cores_and_threads():
    n = look.processor().numbers
    assert 1 <= n["cores"] <= n["threads"]


def test_every_place_for_gpus_says_not_connected_connected_or_running(tmp_path):
    place = lambda s: s.numbers["place"]
    assert [place(f(None)) for f in (look.runpod, look.amd, look.acecloud)] == ["not_connected"] * 3
    assert look.acecloud().why == "waits_owner" and look.runpod().why == "runpod_not_connected"
    assert place(look.modal()) == "not_connected"
    (tmp_path / "trainer" / "rented").mkdir(parents=True, exist_ok=True)
    (tmp_path / "trainer" / "rented" / "byhand.json").write_text(json.dumps({"amd": {"host": "203.0.113.7", "user": "root", "port": 22}}), "utf-8")
    amd = look.amd()
    assert (amd.state, amd.why, place(amd)) == ("not_checked", "address_given", "set_up"), "entered in a list is not connected"
    assert "203.0.113.7" not in json.dumps(amd.numbers), "never an address"
    assert place(look.acecloud()) == "not_connected"
    book(tmp_path / "trainer/rented/modal", [1.0], 50.0)
    assert (look.modal().state, place(look.modal())) == ("not_checked", "set_up"), "a ledger file is no answer of Modal"
    modal.remember({"at": at(), "nothing_runs": True, "apps": 0, "containers": 0})
    assert (look.modal().state, place(look.modal())) == ("works", "connected") and look.modal().answered
    later = look.modal(now=datetime.now() + timedelta(minutes=20))
    assert (later.state, place(later)) == ("not_checked", "set_up"), "an answer of twenty minutes ago says nothing about now"
    assert place(look.modal(places={"modal": {"id": "modal", "ready": True, "running": 1}})) == "running"
    assert place(look.runpod({"runpod": {"running": 2}})) == "running"
    began = f"{datetime.now():%Y-%m-%d %H:%M:%S}"
    book(tmp_path / "trainer/rented/modal", [1.0], 50.0, {"id": "c", "step": "c", "dollars": 2.0, "reserved": 2.0, "open": True, "began": began, "deadline_s": 900})
    assert place(look.modal()) == "running" and look.modal().state != "works"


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


def test_how_long_a_class_waits_for_his_first_word(client, monkeypatch):
    """The school where it takes longest, and never the words of an answer."""
    real = api.ask
    said = iter([{"n": 3, "middle": 900, "slow": 1500, "most": 1600}, {"n": 2, "middle": 2500, "slow": 3100, "most": 3200}])
    monkeypatch.setattr(api, "ask", lambda what, c, **more: next(said, {"n": 0, "middle": 0, "slow": 0, "most": 0}))
    api._answers.clear()
    assert shows(client)["answers"] == {"n": 5, "middle": 2500, "slow": 3100, "most": 3200}
    monkeypatch.setattr(api, "ask", real)
    assert shows(client)["answers"]["n"] == 5, "not asked again within a minute"
    api._answers.clear()
    assert set(shows(client)["answers"]) == {"n", "middle", "slow", "most"}, "and with the real question to the classroom"


def test_availability_is_counted_per_day(client):
    for _ in range(3):
        watch.save(seen(acecloud="not_set_up", voice="not_checked"))
    watch.save(seen(trainer="down", acecloud="not_set_up", voice="not_checked"))
    rows = {a["what"]: a for a in client.get("/machines/state", headers=ADMIN).json()["availability"]}
    assert rows["trainer"]["checks"] >= 4 and rows["trainer"]["good"] == rows["trainer"]["checks"] - 1
    assert rows["school"]["share"] == 1.0
    assert "acecloud" not in rows and "voice" not in rows, "what is not asked is not counted"


# --- the alarms ------------------------------------------------------------------------------------------------------------------------------------
def test_an_alarm_is_one_event_with_a_beginning_and_an_end(client):
    watch.save(seen(database="down"))
    watch.save(seen(database="down"))
    first = listed(client)
    assert [(a["kind"], a["about"], a["level"], a["cleared_at"]) for a in first] == [("down", "database", "urgent", None)]
    client.post(f"/machines/alarms/{first[0]['id']}/acknowledge", headers=ADMIN, json={"note": "Known."})
    for _ in range(3):
        watch.save(seen(database="down"))
    assert len(listed(client)) == 1, "acknowledged stays acknowledged while the same fault lasts"
    assert shows(client)["alarms"] == {"open": 0, "over": 0, "urgent": 0}
    watch.save(seen())
    assert listed(client)[0]["cleared_at"], "over when it is over, also after it was acknowledged"
    watch.save(seen(database="down"))
    again = listed(client)
    assert len(again) == 2 and again[0]["read_at"] is None and again[0]["id"] != first[0]["id"], "a new outage is a new alarm, not read yet"


def test_an_alarm_that_is_over_does_not_begin_again(client):
    watch.save(seen(database="down"))
    watch.save(seen())
    watch.save(seen(database="down"))
    alarms = listed(client)
    assert len(alarms) == 2 and shows(client)["alarms"] == {"open": 2, "over": 1, "urgent": 1}
    with pytest.raises(psycopg.errors.RaiseException), watch.connection() as c:
        c.execute("update machines.alarm set cleared_at = null where cleared_at is not null")


def test_what_is_not_checked_ends_no_alarm(client):
    watch.save(seen(knowledge="down"))
    watch.save(seen(knowledge="not_checked"))
    assert listed(client)[0]["cleared_at"] is None
    watch.save(seen())
    assert listed(client)[0]["cleared_at"]


def test_a_practice_alarm_is_one_that_the_watch_could_raise(client):
    assert practice.build() is True
    found = [a for a in client.get("/machines/alarms", headers=ADMIN).json()["alarms"] if a["practice"]]
    assert {(a["kind"], a["about"]) for a in found} >= {("down", "trainer"), ("memory", "memory"), ("disk", "disk")}
    assert all(a["why"] != "trainer_off" for a in found), "normally off is no alarm, so no practice alarm may say so"


def low(state: str, share: float) -> list[look.Seen]:
    return [look.Seen("memory", "pc", state, "memory_low" if state == "slow" else "memory_very_low" if state == "down" else "", {"free_share": share})]


def test_a_shortage_of_memory_is_an_alarm_after_five_minutes_and_one_alarm(client):
    began, minute = datetime.now(UTC) - timedelta(hours=2), timedelta(minutes=1)
    when = lambda m: began + m * minute
    for m in range(0, 5):
        watch.save(low("slow" if m % 2 else "down", 0.11), at=when(m))
    assert listed(client) == [], "four minutes are no alarm yet"
    watch.save(low("works", 0.2), at=when(5))
    for m in range(6, 11):
        watch.save(low("slow", 0.11), at=when(m))
    assert listed(client) == [], "after a pause the five minutes begin again"
    watch.save(low("slow", 0.11), at=when(11))
    assert [(a["level"], datetime.fromisoformat(a["raised_at"])) for a in listed(client)] == [("warn", when(6))], "it says when the trouble really began"
    for m in range(12, 30):  # up and down, as on a practice PC all day long
        watch.save(low("works", 0.4) if m % 3 else low("slow", 0.1), at=when(m))
    assert len(listed(client)) == 1 and listed(client)[0]["cleared_at"] is None, "one trouble is one alarm, not six"
    for m in range(30, 37):
        watch.save(low("works", 0.4), at=when(m))
    assert [datetime.fromisoformat(a["cleared_at"]) for a in listed(client)] == [when(28)], "over after five good minutes"
    watch.save(low("slow", 0.1), at=when(40))
    watch.save(low("slow", 0.1), at=when(50))
    assert len(listed(client)) == 1, "nobody looked for ten minutes: nobody knows whether it lasted"


def test_memory_gets_worse_after_the_warning_was_acknowledged(client):
    began = datetime.now(UTC) - timedelta(hours=1)
    for m in range(6):
        watch.save(low("slow", 0.11), at=began + timedelta(minutes=m))
    client.post(f"/machines/alarms/{listed(client)[0]['id']}/acknowledge", headers=ADMIN, json={"note": ""})
    watch.save(low("down", 0.03), at=began + timedelta(minutes=6))
    alarms = listed(client)
    assert [a["level"] for a in alarms] == ["urgent", "warn"] and alarms[0]["acknowledged_at"] is None, "a warning that was acknowledged and gets urgent is news"


def test_the_service_of_the_avatar_is_off_until_it_was_on_and_fell(client, monkeypatch):
    now = {"trainer": "off"}
    monkeypatch.setattr(look, "everything", lambda: seen(**now))
    trainer = lambda: {t["what"]: t for t in client.post("/machines/check", headers=ADMIN, json={}).json()["things"]}["trainer"]
    assert trainer()["state"] == "off" and listed(client) == [], "normally off on this PC: no alarm from the first minute"
    now["trainer"] = "works"
    assert trainer()["state"] == "works"
    now["trainer"] = "off"
    fell = trainer()
    assert (fell["state"], fell["why"]) == ("down", "trainer_fell") and fell["answered_at"]
    assert [(a["about"], a["level"]) for a in listed(client)] == [("trainer", "urgent")]
    assert trainer()["state"] == "down", "still down at the next look"
    now["trainer"] = "works"
    assert trainer()["state"] == "works" and listed(client)[0]["cleared_at"]
    watch._before.clear()  # a new run of the service, in which it was never on
    now["trainer"] = "off"
    assert trainer()["state"] == "off" and len(listed(client)) == 1, "never on in this run of the service: off, no fall"


def test_a_service_that_was_ended_on_purpose_is_off_and_no_outage(client, monkeypatch):
    now = {"trainer": "works"}
    monkeypatch.setattr(look, "everything", lambda: seen(**now))
    watch.look_now(counts=True)
    now["trainer"] = "off"
    watch.look_now(counts=True)
    fell = listed(client)[0]
    client.post(f"/machines/alarms/{fell['id']}/acknowledge", headers=ADMIN, json={"note": "Ended on purpose."})
    trainer = lambda: {t["what"]: t for t in shows(client)["things"]}["trainer"]
    assert trainer()["state"] == "off", "at once, not at the next look"
    for _ in range(3):
        watch.look_now(counts=True)
    assert trainer()["state"] == "off" and len(listed(client)) == 1 and listed(client)[0]["cleared_at"]
    counted = {a["what"]: a for a in shows(client)["availability"]}["trainer"]
    assert (counted["checks"], counted["good"]) == (2, 1), "the looks after it count for nothing"
    with db.platform() as c:
        assert c.execute("select machines.health() as word").fetchone()["word"] == "good", "no school needs a look because of it"
    now["trainer"] = "works"
    watch.look_now()
    now["trainer"] = "off"
    watch.look_now()
    assert trainer()["state"] == "down" and len(listed(client)) == 2, "it was on again and fell again: that is new"


def test_all_that_is_over_with_one_click(client):
    watch.save(seen(pages="down", knowledge="down"))
    watch.save(seen(database="down"))
    assert [bool(a["cleared_at"]) for a in listed(client)] == [False, True, True], "what still burns stands first"
    assert client.post("/machines/alarms/over/seen", headers=ADMIN).json() == {"n": 2}
    left = listed(client)
    assert [(a["about"], bool(a["acknowledged_at"])) for a in left][0] == ("database", False) and all(a["acknowledged_by"] == "Platform Practice" for a in left[1:])
    assert client.post("/machines/alarms/over/seen", headers=ADMIN).json() == {"n": 0}


def test_no_alarm_for_what_is_not_set_up_or_a_busy_processor(client):
    watch.save(seen(acecloud="not_set_up", graphics="not_set_up", processor="slow", pages="slow"))
    assert client.get("/machines/alarms", headers=ADMIN).json()["total"] == 0


def test_acknowledge_with_a_note_in_the_log(client):
    watch.save(seen(database="down"))
    alarm = client.get("/machines/alarms", headers=ADMIN).json()["alarms"][0]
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
    assert log == ["machines.alarm_acknowledged"]
    zero = client.post(f"/machines/alarms/{alarm['id']}/acknowledge", headers=ADMIN, json={"note": "a\u0000b"})
    assert zero.status_code == 422 and zero.json()["field"] == "note", "a sign that the database cannot keep is a wrong note, not a mistake of the service"
    assert client.post("/machines/alarms/00000000-0000-0000-0000-000000000000/acknowledge", headers=ADMIN, json={"note": ""}).json()["code"] == "no_alarm"


def test_of_many_acknowledges_at_once_one_counts(client):
    watch.save(seen(database="down"))
    id = listed(client)[0]["id"]
    with ThreadPoolExecutor(6) as many:
        said = list(many.map(lambda n: client.post(f"/machines/alarms/{id}/acknowledge", headers=ADMIN, json={"note": str(n)}).status_code, range(6)))
    assert sorted(said) == [200, 409, 409, 409, 409, 409]


def test_the_number_of_open_alarms_on_the_start_page(client):
    step = lambda: [s for s in client.get("/home/start", headers=ADMIN).json()["steps"] if s["path"] == "/machines"]
    assert [(s["key"], s["n"]) for s in step()] == [("machines", None)], "nothing there without an alarm"
    watch.save(seen(database="down", pages="down", ledger="down"))
    first = client.get("/home/start", headers=ADMIN).json()["steps"][0]
    assert (first["key"], first["path"], first["n"]) == ("alarms", "/machines?tab=alarms", 2), "the alarm about the ledger is only for the real admin"
    admin = two_factors()
    with db.platform() as c:
        assert offers.alarms(c, admin) == 3
        assert offers.alarms(c, by_email("admin@haifa.example")) == 0
    client.post(f"/machines/alarms/{listed(client)[0]['id']}/acknowledge", headers=ADMIN, json={"note": ""})
    client.post(f"/machines/alarms/{listed(client)[0]['id']}/acknowledge", headers=ADMIN, json={"note": ""})
    assert [(s["key"], s["n"]) for s in step()] == [("machines", None)]


# --- the database is away --------------------------------------------------------------------------------------------------------------------------
@contextmanager
def without_database(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(look, "database_there", lambda seconds=1.0: False)
        m.setattr(look, "everything", lambda: seen(database="down", knowledge="not_checked"))
        yield


def test_every_call_says_at_once_that_the_database_is_away(client, monkeypatch):
    with without_database(monkeypatch):
        for method, path, body in CALLS:
            answer = client.request(method, path, headers=ADMIN, json=body)
            assert (answer.status_code, answer.json()["code"]) == (503, "no_database"), path


def test_nobody_listens_at_a_database_that_was_stopped(monkeypatch):
    assert look.database_there() and look.database().state in ("works", "slow")
    monkeypatch.setattr(db, "address", lambda: "postgresql://postgres:@127.0.0.1:9/postgres")
    began = time.monotonic()
    assert (look.database().state, look.database().why) == ("down", "database_gone")
    assert time.monotonic() - began < 8, "not half a minute"


def test_an_outage_that_the_database_cannot_record_is_counted_with_its_own_time(client, monkeypatch):
    for _ in range(4):
        watch.look_now(counts=True)
    with without_database(monkeypatch):
        for _ in range(3):
            watch.look_now(counts=True)
    lines = (keep.folder() / watch.OUTAGE).read_text("utf-8").splitlines()
    assert len(lines) == 4 and "free_share" not in lines[1], "its number and three looks, only states"
    middle = datetime.now(UTC)
    kept = (keep.folder() / watch.OUTAGE).read_bytes()
    time.sleep(0.05)
    watch.look_now(counts=True)
    assert not (keep.folder() / watch.OUTAGE).exists()
    counts = lambda: {a["what"]: (a["good"], a["checks"]) for a in shows(client)["availability"]}
    assert counts()["database"] == (5, 8) and counts()["pages"] == (8, 8) and counts()["knowledge"] == (5, 5)
    alarm = listed(client)[0]
    assert (alarm["about"], alarm["read_at"]) == ("database", None)
    assert datetime.fromisoformat(alarm["raised_at"]) < middle < datetime.fromisoformat(alarm["cleared_at"]), "when it really began, not when the database was back"
    (keep.folder() / watch.OUTAGE).write_bytes(kept)  # the service ended after the database had it and before the file was gone
    watch.look_now(counts=True)
    assert counts()["database"] == (6, 9) and len(listed(client)) == 1, "every file counts once"


def test_a_look_that_is_cut_off_in_the_file_does_not_stop_the_others(monkeypatch):
    with without_database(monkeypatch):
        watch.look_now(counts=True)
    with open(keep.folder() / watch.OUTAGE, "a", encoding="utf-8") as f:
        f.write('{"at": "2026-12-')
    watch.look_now(counts=True)
    with watch.connection() as c:
        assert c.execute("select checks, good from machines.day where what = 'database'").fetchall() == [{"checks": 2, "good": 1}]


def test_the_list_of_alarms_has_pages(client):
    with watch.connection() as c:
        for n in range(23):
            c.execute("insert into machines.alarm (kind, about, level, practice, read_at, acknowledged_at) values ('down', %s, 'warn', true, now(), now())", (f"thing{n}",))
    first = client.get("/machines/alarms", headers=ADMIN).json()
    assert first["pages"] == 3 and len(first["alarms"]) == 10 and first["total"] == 23
    assert len(client.get("/machines/alarms?page=3", headers=ADMIN).json()["alarms"]) == 3
    assert client.get("/machines/alarms?page=0", headers=ADMIN).status_code == 422


# --- the rented GPU: "something may still run" until a real look says that nothing runs -------------------------------------------------------------
PRINTS = "import json; print('looking ...'); print(json.dumps({'at': %r, 'nothing_runs': %s, 'apps_running': ['x'] * %d, 'containers': %d, 'volumes': [{'name': 'x', 'dollars_a_day': 9.99}]}, indent=1))"


def modal_says(monkeypatch, runs: bool, ago: float = 0) -> None:
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", PRINTS % (at(ago), not runs, runs, runs)]))


def modal_is_silent(monkeypatch) -> None:
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", "print('no json here')"]))


def real_look(monkeypatch) -> dict:
    """The admin with the second factor presses "Look at Modal's lists", and sees this in the end."""
    proof.REAL.ended = 0.0
    monkeypatch.setattr(proof, "AGAIN_AFTER", -1)
    api.check(api.Check(proof=True), me=two_factors())
    wait_for_looks()
    return api._state(two_factors()).model_dump(mode="json")


def modal_of(state: dict) -> tuple[str, str, str]:
    m = next(t for t in state["things"] if t["what"] == "modal")
    return m["state"], m["why"], m["numbers"]["place"]


@pytest.fixture
def real_checks(monkeypatch):
    """The real checks of Modal and of its ledger; everything else works."""
    monkeypatch.setattr(look, "everything", lambda: [look.modal() if s.what == "modal" else look.ledger() if s.what == "ledger" else s for s in seen()])


def rented_alarms() -> list[tuple]:
    with watch.connection() as c:
        return [(r["kind"], r["why"], r["over"]) for r in c.execute("select kind, why, cleared_at is not null as over from machines.alarm where about in ('modal', 'ledger') order by raised_at, id").fetchall()]


def test_something_runs_stays_until_a_real_look_says_nothing_runs(client, tmp_path, monkeypatch, real_checks):
    book(tmp_path / "trainer/rented/modal", [1.0], 50.0)
    modal_says(monkeypatch, runs=True)
    assert modal_of(real_look(monkeypatch)) == ("down", "something_runs", "may_run")
    assert rented_alarms() == [("may_run", "something_runs", False)]
    # a) a stand-in presses the same button: his practice changes nothing for the real admin
    assert client.post("/machines/check", headers=ADMIN, json={"proof": True}).json()["proof"]["practice"] is True
    wait_for_looks()
    watch.look_now()
    real = api._state(two_factors()).model_dump(mode="json")
    assert modal_of(real) == ("down", "something_runs", "may_run") and real["proof"]["last"]["nothing_runs"] is False and real["alarms"]["urgent"] == 1
    # b) a real look that fails
    modal_is_silent(monkeypatch)
    failed = real_look(monkeypatch)
    assert failed["proof"]["last"]["why"] == "proof_failed" and modal_of(failed) == ("down", "something_runs", "may_run")
    # a new start of the service
    proof._reset()
    watch._before.clear()
    watch.look_now()
    assert modal_of(api._state(two_factors()).model_dump(mode="json")) == ("down", "something_runs", "may_run")
    # a broken ledger, then a new one of another month
    (tmp_path / "trainer/rented/modal/ledger.json").write_text("{broken", "utf-8")
    watch.look_now()
    book(tmp_path / "trainer/rented/modal", [], 50.0)
    watch.look_now()
    assert rented_alarms() == [("may_run", "something_runs", False), ("ledger", "ledger_broken", True)]
    modal_says(monkeypatch, runs=False, ago=-1)
    assert modal_of(real_look(monkeypatch)) == ("works", "nothing_runs", "connected")
    assert rented_alarms()[0] == ("may_run", "something_runs", True)


def test_a_run_longer_than_its_limit_and_then_a_broken_ledger(tmp_path, monkeypatch, real_checks):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [1.0], 50.0, open_run(7200))
    watch.look_now()
    assert (look.modal().state, look.modal().why) == ("down", "run_too_long")
    assert rented_alarms() == [("may_run", "run_too_long", False)]
    (folder / "ledger.json").write_text("{broken", "utf-8")
    watch.look_now()
    assert (look.modal().state, look.modal().why, look.ledger().state) == ("down", "run_too_long", "down")
    assert rented_alarms() == [("may_run", "run_too_long", False), ("ledger", "ledger_broken", False)], "a broken ledger is an alarm of its own and ends no other"
    book(folder, [1.0], 50.0, open_run(7200))
    modal_says(monkeypatch, runs=False)
    assert modal_of(real_look(monkeypatch))[0] == "works", "only its line is still open"
    assert rented_alarms() == [("may_run", "run_too_long", True), ("ledger", "ledger_broken", True)]


def test_a_run_that_vanishes_from_the_ledger_is_not_proven_ended(tmp_path, monkeypatch, real_checks):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [], 50.0, open_run(60))
    watch.look_now()
    assert (look.modal().state, look.modal().numbers["place"]) == ("not_checked", "running")
    book(folder, [], 50.0)  # the new book of a new month, or a line that somebody took out
    assert (look.modal().state, look.modal().why) == ("down", "end_not_proven")
    assert look.modal().why == "end_not_proven", "and it stays so at the next look"
    modal_says(monkeypatch, runs=False, ago=-1)
    assert modal_of(real_look(monkeypatch))[0] == "works"


def test_a_run_that_module_1_has_closed_after_its_proof_is_over(tmp_path):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [], 50.0, open_run(60))
    assert look.modal().numbers["place"] == "running"
    done = open_run(60) | {"open": False, "nothing_runs": True, "dollars": 0.4, "proof": {"at": at(20), "nothing_runs": True}}  # its proof is older than our last look
    book(folder, [], 50.0, done)
    assert (look.modal().state, look.modal().why) == ("works", "nothing_runs")


def test_a_look_without_a_clear_answer_counts_as_may_still_run(tmp_path, monkeypatch, real_checks):
    book(tmp_path / "trainer/rented/modal", [1.0], 50.0)
    monkeypatch.setattr(proof, "LONGEST", 0.5)
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", "import time; time.sleep(5)"]))
    state = modal_of(real_look(monkeypatch))
    assert state == ("down", "look_unclear", "may_run") and rented_alarms() == [("may_run", "look_unclear", False)]
    monkeypatch.setattr(proof, "LONGEST", 60)
    modal_says(monkeypatch, runs=False)
    assert modal_of(real_look(monkeypatch))[0] == "works" and rented_alarms() == [("may_run", "look_unclear", True)], "only a clear look ends it"


def test_the_look_at_modal_never_writes_into_module_1s_ledger(tmp_path, monkeypatch):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [1.0], 50.0)
    before = (folder / "ledger.json").read_bytes()
    monkeypatch.setenv("TOLD", str(tmp_path / "told"))
    program = ("import json, os, pathlib; f = pathlib.Path(os.environ['UAVATAR_TRAINER_DATA']) / 'rented/modal'; pathlib.Path(os.environ['TOLD']).write_bytes((f / 'ledger.json').read_bytes()); "
               "(f / 'ledger.json').write_text('{}'); print(json.dumps(dict(nothing_runs=True, containers=0)))")
    assert proof._real([sys.executable, "-c", program])["nothing_runs"] is True
    assert (folder / "ledger.json").read_bytes() == before == (tmp_path / "told").read_bytes(), "it read the same ledger, and in a new month it may begin a new one: on its copy"


def test_the_look_at_modal_ends_in_the_service_as_the_app_starts_it(tmp_path):
    """`python -m school` holds a line to the input of the service, which waits on it in a thread. A child that inherits it hangs on Windows until the app ends."""
    program = f"""import json, os, sys, threading, time
threading.Thread(target=lambda: sys.stdin.buffer.read(), daemon=True).start()
time.sleep(0.5)
sys.path.insert(0, {str(REPO)!r})
from school.modules.machines import proof
proof.LONGEST = 25
print(json.dumps(proof._real([sys.executable, "-c", "import json; print(json.dumps(dict(at='2026-12-27 10:00:00', nothing_runs=True, containers=0)))"])), flush=True)
os._exit(0)"""
    with subprocess.Popen([sys.executable, "-c", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=REPO) as service:
        said = json.loads(service.stdout.readline())
    assert said["nothing_runs"] is True and said.get("why") is None, said


# --- the money: the same sum as module 1 counts against its wall ----------------------------------------------------------------------------------------
def fill(ago_days: float, dollars_a_day: float = 1.4, gib: float = 140.0) -> dict:
    """The Volumes were filled then; module 1's proof afterwards wrote what they hold and cost a day. Invented."""
    return {"id": "practice-fill", "word": "fill", "what": "fill", "dollars": 0.2, "open": False, "nothing_runs": True, "began": at(ago_days * 86400), "deadline_s": 600,
            "proof": {"at": at(ago_days * 86400 - 600), "nothing_runs": True, "volumes": [{"name": "uavatar-models", "gib": gib, "dollars_a_day": dollars_a_day}, {"name": "x", "gib": "not ours or empty"}]}}


def with_volumes(folder, steps: list[float], wall: float | None, ago_days: float = 2) -> dict:
    book(folder, steps, wall)
    said = json.loads((folder / "ledger.json").read_text("utf-8"))
    said["practice"].append(fill(ago_days))
    (folder / "ledger.json").write_text(json.dumps(said), "utf-8")
    return said


def test_the_counter_is_the_sum_of_module_1_with_the_storage(tmp_path):
    folder = tmp_path / "trainer/rented/modal"
    said, now = with_volumes(folder, [3.0, 2.0], 50.0), datetime.now()
    counter, cloud = money.money(False, now), module1.cloud()
    storage = cloud.storage(said, 1.4 / 140 * cloud.A_MONTH_DAYS, now)
    assert storage["so_far"] > 0
    assert counter["work"] == 5.2 and counter["storage"] == round(storage["so_far"], 2) and counter["storage_to_come"] == round(storage["to_come"], 2)
    stored = cloud.stored_dollars(said, {"storage": 1.4 / 140 * cloud.A_MONTH_DAYS}, {"volumes": 0.0})
    assert counter["spent"] == pytest.approx(5.2 + stored, abs=0.011), "as its page 'Talk with Eitan' says: the work and all that the Volumes cost this month"
    assert counter["left"] == pytest.approx(50.0 - 5.2 - stored, abs=0.011) and counter["left"] < 44.8
    billed = money.money(False, now, {"at": at(), "month": f"{now:%Y-%m}", "all": 9.0, "volumes": 0.5})
    assert billed["work"] == pytest.approx(cloud.spent(said, 9.0, 0.5)) == 8.5 and billed["bill_at"], "the bill counts when it is higher than the ledger"
    assert money.money(False, now, {"at": at(), "month": "2026-01", "all": 99.0, "volumes": 0})["work"] == 5.2, "a bill of another month does not"


def test_without_the_price_of_storage_nothing_is_said_to_be_left(tmp_path):
    folder = tmp_path / "trainer/rented/modal"
    said = with_volumes(folder, [3.0], 50.0)
    for line in said["practice"]:
        line["proof"].pop("volumes")
    (folder / "ledger.json").write_text(json.dumps(said), "utf-8")
    counter = money.money(False)
    assert (counter["why"], counter["left"], counter["storage"]) == ("no_storage_price", None, None)


def test_the_money_counter_with_invented_numbers(tmp_path):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [3.0, 2.5], 50.0, {"id": "open", "step": "c", "dollars": 4.0, "reserved": 4.0, "open": True, "began": at(), "deadline_s": 900})
    said = money.money(practice_numbers=False)
    assert said["spent"] == 9.5 and said["left"] == 40.5 and said["share"] == 0.19 and said["open"] == 1 and said["why"] == "" and said["this_month"]
    for spent, word in ((41.0, "near"), (48.0, "very_near")):
        book(folder, [spent], 50.0)
        assert money.money(False)["why"] == money.nearness() == word
    book(folder, [60.0], 50.0)
    assert money.money(False)["left"] == 0.0 and money.money(False)["share"] == 1.0
    book(folder, [48.0], None)
    assert money.money(False)["why"] == "no_walls" and money.nearness() is None
    book(folder, [48.0], 50.0, month="2026-01")
    old = money.money(False, datetime(2026, 12, 27))
    assert (old["there"], old["why"], old["month"]) == (False, "other_month", "2026-01") and "spent" not in old, "a ledger of another month says nothing about this one"
    assert money.nearness(datetime(2026, 12, 27)) == ""
    for broken in ("{broken", json.dumps({"month": f"{datetime.now():%Y-%m}", "steps": {}, "practice": []}),
                   json.dumps({"month": f"{datetime.now():%Y-%m}", "start": 0, "steps": [{"id": "x", "dollars": "much"}], "practice": []})):
        (folder / "ledger.json").write_text(broken, "utf-8")
        assert (money.money(False)["there"], money.money(False)["why"], money.nearness()) == (False, "ledger_broken", None)
        assert (look.ledger().state, look.ledger().why) == ("down", "ledger_broken")


def test_a_broken_ledger_does_not_end_the_alarm_about_the_money(tmp_path, real_checks):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [47.5317], 50.0219)  # amounts that no measured time has by chance
    watch.look_now()
    (folder / "ledger.json").write_text("{broken", "utf-8")
    watch.look_now()
    assert rented_alarms() == [("money", "very_near", False), ("ledger", "ledger_broken", False)]
    with watch.connection() as c:
        kept = json.dumps([c.execute("select * from machines.state").fetchall(), c.execute("select * from machines.alarm").fetchall()], default=str)
    assert not any(x in kept for x in ("47.53", "50.02", "2.49")), "never an amount in the database"


# --- a stand-in: practice, and none of the owner's -------------------------------------------------------------------------------------------------------
def test_a_stand_in_gets_none_of_the_owners_runs_looks_and_money(tmp_path, client, monkeypatch, real_checks):
    folder = tmp_path / "trainer/rented/modal"
    book(folder, [12.34], 77.0, open_run(7200, 1777, "secret-run"))
    modal_says(monkeypatch, runs=True)
    real = real_look(monkeypatch)
    assert real["stand_in"] is False and real["money"]["practice"] is False and real["money"]["work"] == 21.34 and real["alarms"]["open"] == 1
    assert "secret-run" in json.dumps(real)
    state = shows(client)
    text = json.dumps(state) + json.dumps(client.get("/machines/alarms", headers=ADMIN).json())
    assert state["stand_in"] is True and state["money"]["practice"] is True and state["money"]["spent"] == 6.0
    for private in ("12.34", "21.34", "secret-run", "1777", "something_runs", "run_too_long", "may_run", real["proof"]["last"]["at"]):
        assert private not in text, private
    things = {t["what"]: t for t in state["things"]}
    assert all(things[w]["practice"] for w in ("modal", "runpod", "amd", "acecloud", "ledger")) and not things["database"]["practice"]
    assert (things["modal"]["state"], state["proof"]["last"], state["alarms"]["open"]) == ("not_checked", None, 0)
    with watch.connection() as c:
        id = c.execute("select id from machines.alarm where about = 'modal'").fetchone()["id"]
    assert client.post(f"/machines/alarms/{id}/acknowledge", headers=ADMIN, json={"note": ""}).status_code == 404


def test_a_stand_in_does_not_see_which_rented_machines_module_1_has_at_work(client):
    places = [{"id": "desktop", "ready": True, "running": 0}, {"id": "modal", "ready": True, "running": 1}]
    watch.save([look.Seen("trainer", "module1", "works", "", {"places": places}, datetime.now(UTC))])
    trainer = {t["what"]: t for t in shows(client)["things"]}["trainer"]
    assert [p["id"] for p in trainer["numbers"]["places"]] == ["desktop"]


def test_a_practice_look_asks_no_cloud(client, tmp_path, monkeypatch):
    touched = tmp_path / "touched"
    monkeypatch.setenv("MACHINES_PROOF", json.dumps([sys.executable, "-c", f"open(r'{touched}', 'w').write('x')"]))
    asked = "select count(*) as n from core.platform_audit where what = 'machines.proof_asked'"
    with db.pool().connection() as c:
        before = c.execute(asked).fetchone()["n"]
    said = client.post("/machines/check", headers=ADMIN, json={"proof": True}).json()
    assert said["proof"]["running"] is True and said["proof"]["practice"] is True
    wait_for_looks()
    after = shows(client)
    assert after["proof"]["last"]["practice"] is True and after["proof"]["last"]["nothing_runs"] is True
    assert modal_of(after) == ("works", "nothing_runs", "connected") and proof.REAL.state()["last"] is None
    assert not touched.exists(), "a stand-in never runs the real look"
    assert client.post("/machines/check", headers=ADMIN, json={"proof": True}).status_code == 429
    with db.pool().connection() as c:
        assert c.execute(asked).fetchone()["n"] == before, "a practice look is not in the log of UAvatar's admin"


def test_a_real_look_keeps_only_yes_or_no_and_reads_the_bill(monkeypatch, tmp_path, real_checks):
    with_volumes(tmp_path / "trainer/rented/modal", [1.0], 50.0)
    modal_says(monkeypatch, runs=False)
    monkeypatch.setenv("MACHINES_SPENT", json.dumps([sys.executable, "-c", "import json; print(json.dumps({'bill_this_month': 7.5, 'of_it_volumes': 0.25}))"]))
    done = real_look(monkeypatch)
    assert {k: v for k, v in done["proof"]["last"].items() if k != "at"} == {"nothing_runs": True, "apps": 0, "containers": 0, "practice": False}
    assert done["money"]["work"] == 7.25 and done["money"]["bill_at"]
    kept = (keep.folder() / modal.FILE).read_text("utf-8")
    assert "9.99" not in json.dumps(done) and "7.5" not in kept and "7.25" not in kept
    with db.pool().connection() as c:
        assert c.execute("select count(*) as n from core.platform_audit where what = 'machines.proof_asked'").fetchone()["n"] >= 1


def test_a_look_that_is_not_there(monkeypatch, tmp_path):
    monkeypatch.delenv("MACHINES_PROOF")
    monkeypatch.setattr(proof, "REPO", tmp_path)
    with pytest.raises(Refused) as no:
        api.check(api.Check(proof=True), me=two_factors())
    assert no.value.status == 409 and no.value.problem.code == "proof_not_there"
    monkeypatch.setenv("MACHINES_PROOF", json.dumps(["x"]))
    assert proof.command("spent") is None, "with a stand-in for one command the other never reaches the cloud"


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


def test_face_never_touches_the_place_of_a_running_lesson(haifa, bergen, monkeypatch):
    """The face server has one place and gives it to the newest line: a line that only looks ends the live face of the lesson."""
    session, came = running_session(haifa), []
    server = socket.create_server(("127.0.0.1", 0))
    server.settimeout(0.2)
    port, over = server.getsockname()[1], threading.Event()

    def lesson():
        while not over.is_set():
            try:
                came.append(server.accept()[0])
            except TimeoutError:
                continue
    listens = threading.Thread(target=lesson, daemon=True)
    listens.start()
    try:
        monkeypatch.setenv("TRAINER_FACE", f"127.0.0.1:{port}")
        with db.school(haifa) as c:
            assert offers.face(c, session) == {"state": "unknown", "address": "", "wait": 0}, "it cannot say whether its place is free, so nobody claims it"
        with db.school(bergen) as c:
            assert offers.face(c, session)["state"] == "none", "a session of another school does not exist for this one"
            assert offers.face(c, "not an id")["state"] == "none"
            c.execute("select 1")  # the transaction of the caller still works
        time.sleep(0.2)
        assert came == [], "nothing was sent to the face server"
    finally:
        over.set()
        listens.join(5)
        server.close()
    with db.school(haifa) as c:
        assert offers.face(c, session) == {"state": "waiting", "address": "", "wait": 0}, "nobody listens there: certain, without asking"
        monkeypatch.setenv("TRAINER_FACE", "203.0.113.7:8803")
        assert offers.face(c, session)["state"] == "unknown"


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


def test_a_pc_without_module_1_has_a_page_too(client):
    """The reason "no_module1" holds a digit: the database refused it, and the whole page was an error on every PC without the avatar trainer."""
    try:
        watch.save([look.Seen("trainer", "module1", "not_set_up", "no_module1")])
        page = client.get("/machines/state", headers={"X-Stand-In": "platform@uavatar"})
        assert page.status_code == 200 and '"no_module1"' in page.text
        reasons = json.loads((Path(__file__).parents[4] / "frontend/src/school/modules/machines/texts/en.json").read_text("utf-8"))
        assert all(re.fullmatch("[a-z0-9_]{0,40}", key.removeprefix("machines.why.")) for key in reasons if key.startswith("machines.why.") and not key.endswith(".simple"))
    finally:
        watch.save(seen())
