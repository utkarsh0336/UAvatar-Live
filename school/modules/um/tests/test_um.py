"""UMaster: schools with their first School Admin, a school that is stopped, UAvatar's own people, who sees which page, and the languages.
Every test puts back what it made: the practice schools of the other tests stay as they are."""
from __future__ import annotations

import re

import pytest

from school import db
from school.modules.um import engines, gate
from school.people import by_email
from school.settings import REPO

ME = "platform@uavatar"
NEW = {"name": "Um Test School", "city": "Acre", "country": "IL", "time_zone": "Asia/Jerusalem", "languages": ["he", "en"], "admin": "Dana Test", "email": "dana@um-test.example"}


@pytest.fixture(autouse=True)
def nothing_left():
    yield
    with db.pool().connection() as c:
        c.execute("delete from um.access; delete from um.staff; delete from um.language; delete from um.asked; delete from core.platform_person where email like '%um-test.example'")
        c.execute("update um.school set stops_at = null")
        c.execute("select um.remove_unused(id) from core.school where name like 'Um Test%'")
    gate._kept.clear()


@pytest.fixture
def ask(client, as_):
    def go(method: str, path: str, body: object = None, who: str = ME, want: int = 200):
        answer = client.request(method, path, json=body, headers=as_(who))
        assert answer.status_code == want, f"{method} {path}: {answer.status_code} {answer.text[:300]}"
        return answer.json() if answer.content else None
    return go


def test_only_uavatar(ask):
    for path in ("/um/schools", "/um/today", "/um/staff", "/um/access", "/um/languages", "/um/ai"):
        for who in ("admin@haifa", "teacher@haifa", "student1@haifa", "parent@haifa"):
            ask("GET", path, who=who, want=403)
    ask("GET", "/um/questions", want=403)
    ask("GET", "/um/questions", who="teacher@haifa", want=403)


def test_a_school_from_the_first_day_to_a_mistake(ask, client, as_):
    made = ask("POST", "/um/schools", NEW, want=201)
    ask("POST", "/um/schools", NEW, want=409)
    ask("POST", "/um/schools", NEW | {"name": "Um Test Two", "time_zone": "Nowhere/City"}, want=422)
    card = ask("POST", f"/people/schools/{made['id']}/admins/{made['admin']}/start")
    assert card["code"] and card["login"] == NEW["email"]
    one = next(s for s in ask("GET", "/um/schools") if s["id"] == made["id"])
    assert (one["city"], one["languages"], one["state"], one["unused"], one["students"]) == ("Acre", ["he", "en"], "open", True, 0)
    assert one["admins"][0]["until"] and not one["admins"][0]["in_already"]
    one = ask("PATCH", f"/um/schools/{made['id']}", {"name": "Um Test School 2", "city": "Haifa", "time_zone": "Asia/Jerusalem", "languages": ["ar"]})
    assert (one["name"], one["language"], one["languages"], one["city"]) == ("Um Test School 2", "ar", ["ar"], "Haifa")
    ask("DELETE", f"/um/schools/{made['id']}", want=204)
    assert made["id"] not in {s["id"] for s in ask("GET", "/um/schools")}


def test_a_school_that_was_used_is_never_deleted(ask, haifa):
    ask("DELETE", f"/um/schools/{haifa.school_id}", want=409)
    assert by_email("teacher@haifa.example")


def test_a_stopped_school_lets_nobody_in(ask, client, as_, haifa):
    assert ask("POST", f"/um/schools/{haifa.school_id}/stop", {"when": "now"})["state"] == "stopped"
    for who in ("teacher@haifa", "admin@haifa", "student1@haifa"):
        answer = client.get("/home/start", headers=as_(who))
        assert answer.status_code == 403 and answer.json()["code"] == "school_stopped"
    ask("GET", "/home/start", who="teacher@bergen")  # the other school goes on
    assert ask("POST", f"/um/schools/{haifa.school_id}/go-on")["state"] == "open"
    ask("GET", "/home/start", who="teacher@haifa")
    assert ask("POST", f"/um/schools/{haifa.school_id}/stop", {"when": "after"})["state"] in ("stopping", "stopped")


def test_a_school_that_left_stands_in_no_list(ask, haifa):
    """Its row stays for the log and the invoices (module 14, leaving.py), but it is no school of ours any more."""
    def names():
        return {"schools": {s["name"] for s in ask("GET", "/um/schools")}, "today": {s["school"] for s in ask("GET", "/um/today")["learnt"]},
                "languages": {n for u in ask("GET", "/um/languages")["use"] for n in u["schools"]}, "licences": {s["name"] for s in ask("GET", "/licences/overview")["schools"]}}
    name = next(s["name"] for s in ask("GET", "/um/schools") if s["id"] == str(haifa.school_id))
    assert all(name in there for there in names().values())
    with db.platform() as c:
        c.execute("update core.school set state = 'closed' where id = %s", (haifa.school_id,))
    try:
        assert not any(name in there for there in names().values())
        assert ask("POST", f"/um/schools/{haifa.school_id}/asks", {"what": ["marks"], "why": "A wish", "hours": 1}, want=404)["code"] == "no_school"
        assert ask("GET", f"/licences/schools/{haifa.school_id}")["school"]["name"] == name, "its invoices can still be read"
    finally:
        with db.platform() as c:
            c.execute("update core.school set state = 'active' where id = %s", (haifa.school_id,))


def test_the_school_says_yes_or_no_once(ask, haifa):
    asked = ask("POST", f"/um/schools/{haifa.school_id}/asks", {"what": ["marks"], "why": "A mark looks wrong", "hours": 1}, want=201)
    ask("POST", f"/um/schools/{haifa.school_id}/asks", {"what": ["names"], "why": "x", "hours": 1}, want=409)
    assert ask("GET", "/um/questions", who="admin@bergen") == []  # not the question of another school
    ask("POST", f"/um/questions/{asked['id']}", {"yes": True}, who="admin@bergen", want=404)
    assert ask("POST", f"/um/questions/{asked['id']}", {"yes": False}, who="admin@haifa")["answer"] is False
    ask("POST", f"/um/questions/{asked['id']}", {"yes": True}, who="admin@haifa", want=404)
    ask("DELETE", f"/um/asks/{asked['id']}", want=404)


def test_our_own_people(ask, client, as_):
    new = ask("POST", "/um/staff", {"name": "Lea Test", "email": "lea@um-test.example", "role": "licences"}, want=201)
    ask("POST", "/um/staff", {"name": "Lea Test", "email": "LEA@um-test.example", "role": "reader"}, want=409)
    assert re.fullmatch(r"\w{4}-\w{4}-\w{4}", new["code"])
    lea = next(s for s in ask("GET", "/um/staff") if s["id"] == new["id"])
    assert (lea["state"], lea["tabs"], lea["locked"], lea["me"]) == ("invited", ["dash", "schools", "plans"], False, False)
    who = {"X-Stand-In": "lea@um-test"}
    assert client.get("/licences/plans", headers=who).status_code == 200
    assert client.get("/um/tabs", headers=who).json() == {"um": ["dash", "schools", "plans"]}
    for path in ("/safety/log", "/um/staff", "/links/keys", "/knowledge/admin/books"):
        assert client.get(path, headers=who).status_code == 403, path
    ask("PATCH", f"/um/staff/{new['id']}", {"role": "reader"})
    assert client.get("/machines/state", headers=who).status_code == 200 and client.post("/machines/check", json={}, headers=who).status_code == 403
    changed = ask("PATCH", f"/um/staff/{new['id']}", {"role": "reader", "tabs": ["users"], "locked": True})
    assert changed["locked"] and changed["own_choice"] and changed["tabs"] == ["dash", "users"]
    assert client.get("/home/start", headers=who).json()["code"] == "account_locked"
    ask("DELETE", f"/um/staff/{new['id']}", want=204)


def test_nobody_takes_the_keys_from_themselves(ask):
    mine = next(s for s in ask("GET", "/um/staff") if s["me"])
    ask("PATCH", f"/um/staff/{mine['id']}", {"role": "admin", "locked": True}, want=409)
    ask("PATCH", f"/um/staff/{mine['id']}", {"role": "licences"}, want=409)
    ask("DELETE", f"/um/staff/{mine['id']}", want=409)


def test_who_sees_what(ask, haifa):
    all_ = list(gate.TABS["te"])
    assert ask("GET", "/um/tabs", who="teacher@haifa") == {"te": all_}
    ask("PUT", "/um/access", {"module": "te", "sees": [t for t in all_ if t != "tips"]}, want=204)
    assert "tips" not in ask("GET", "/um/tabs", who="teacher@haifa")["te"] and "tips" not in ask("GET", "/um/tabs", who="teacher@bergen")["te"]
    ask("PUT", "/um/access", {"module": "te", "school_id": haifa.school_id, "sees": all_}, want=204)  # this school keeps it
    assert "tips" in ask("GET", "/um/tabs", who="teacher@haifa")["te"] and "tips" not in ask("GET", "/um/tabs", who="teacher@bergen")["te"]
    one = ask("GET", "/um/access/find?who=teacher@haifa.example")
    assert one["module"] == "te" and one["id"] is None
    ask("PUT", "/um/access", {"module": "te", "school_id": one["school_id"], "person_id": one["person_id"], "sees": ["live"]}, want=204)
    assert ask("GET", "/um/tabs", who="teacher@haifa") == {"te": ["classes", "live"]}
    row = ask("GET", "/um/access")["people"][0]
    assert row["sees"] == ["classes", "live"] and row["usual"] == all_
    ask("DELETE", f"/um/access/{row['id']}", want=204)
    assert ask("GET", "/um/tabs", who="teacher@haifa") == {"te": all_}
    ask("PUT", "/um/access", {"module": "te", "sees": ["users"]}, want=422)


def test_a_rule_ends_by_itself(ask, haifa):
    ask("PUT", "/um/access", {"module": "te", "school_id": haifa.school_id, "person_id": haifa.id, "sees": ["live"], "until": "2020-01-01"}, want=204)
    assert ask("GET", "/um/tabs", who="teacher@haifa") == {"te": list(gate.TABS["te"])}


def test_students_are_not_found_by_name_or_id(ask, haifa):
    student = by_email("student1@haifa.example")
    ask("GET", "/um/access/find?who=student1@haifa.example", want=404)
    ask("GET", f"/um/access/find?who={student.uid}", want=404)
    ask("PUT", "/um/access", {"module": "st", "school_id": haifa.school_id, "person_id": student.id, "sees": ["class"]}, want=404)


def test_today_gives_totals_only(ask):
    said = ask("GET", "/um/today")
    assert {x["school"] for x in said["learnt"]} >= {"Haifa Practice School"}
    assert all(x["right"] is None or 0 <= x["right"] <= 100 for x in said["learnt"])
    with db.pool().connection() as c:
        students = {r["uid"] for r in c.execute("select uid from core.person where kind = 'student'").fetchall()}
    assert not students & set(re.findall(r"S-\w{4}-\w{4}", str(said)))


def test_languages(ask):
    ask("POST", "/um/languages", {"code": "he", "name": "Hebrew", "reader": "R", "reader_email": "r@um-test.example"}, want=409)
    ask("POST", "/um/languages", {"code": "fr", "name": "French", "reader": "R", "reader_email": "r@um-test.example"}, want=201)
    said = ask("GET", "/um/languages")
    assert [x["code"] for x in said["coming"]] == ["fr"] and {x["code"] for x in said["use"]} == {"en", "he", "ar"}
    ask("DELETE", "/um/languages/fr", want=204)
    ask("DELETE", "/um/languages/fr", want=404)


def test_the_models_are_the_ones_in_the_code(ask):
    assert not engines.missing()
    assert {e["key"] for e in ask("GET", "/um/ai")} == {"mind", "ears", "voice", "picture", "camera"}


def test_which_models_are_set_and_none_where_there_is_none(monkeypatch, tmp_path):
    """um.models: for the log of safety and for who asks. Names only, as the settings say them now."""
    from school.languages import CODES
    from school.modules.um import offers
    for name in ("SCHOOL_MIND", "SCHOOL_MIND_MODEL", "SCHOOL_MIND_ADDRESS", "SCHOOL_MIND_KEY", "SCHOOL_MEANING", "TRAINER_FACE", "CLASSROOM_FACE", "TRAINER_EAR_EN", "TRAINER_EAR_HE", "TRAINER_VOICE_EN", "TRAINER_VOICE_HE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("UAVATAR_CAMERA_MODELS", str(tmp_path))
    monkeypatch.setenv("UAVATAR_TRAINER_BIG", str(tmp_path))
    now = offers.models()
    assert {k: now[k] for k in ("answers", "search", "face", "drawings", "camera")} == dict.fromkeys(("answers", "search", "face", "drawings", "camera"), "none")
    assert {f"ear {c}" for c in CODES} | {f"voice {c}" for c in CODES} < set(now) and now["voice en"].startswith("VoxCPM2") and now["pictures"].startswith("FLUX")
    assert now["ear he"] == "whisper-he, not on this computer", "chosen in languages.json, but nobody has loaded it"
    (tmp_path / "models/whisper-he").mkdir(parents=True)
    (tmp_path / "models/whisper-he/model.bin").write_bytes(b"x")
    for name, value in {"SCHOOL_MIND": "ollama", "SCHOOL_MIND_MODEL": "qwen3.5:4b", "SCHOOL_MIND_ADDRESS": "https://mind.example", "SCHOOL_MIND_KEY": "top-secret-key", "SCHOOL_MEANING": "bge-m3",
                        "TRAINER_FACE": "10.1.2.3:8800", "TRAINER_VOICE_HE": "windows", "TRAINER_EAR_EN": "off"}.items():
        monkeypatch.setenv(name, value)
    now = offers.models()
    assert (now["answers"], now["search"], now["ear he"], now["ear en"], now["voice he"]) == ("qwen3.5:4b", "bge-m3", "whisper-he", "none", "the voice of Windows") and now["face"].startswith("SoulX-FlashHead")
    assert all(isinstance(v, str) and v for v in now.values()) and not [x for x in ("top-secret", "mind.example", "10.1.2.3") if x in str(now)], "no key and no address"
    monkeypatch.setenv("SCHOOL_MIND_MODEL", "https://me:top-secret-key@mind.example/x")
    assert offers.models()["answers"] == "a model whose name is not shown"
    monkeypatch.setenv("SCHOOL_MIND", "stand-in")
    assert offers.models()["answers"] == "stand-in"


def test_the_menus_are_those_of_the_pages():
    menu = (REPO / "frontend/src/school/kit/menu.ts").read_text("utf-8")
    for module, tabs in gate.TABS.items():
        part = re.search(rf"\n  {module}: \[(.*?)\n  \]", menu, re.S)[1]
        assert tuple(re.findall(r'key: "(\w+)"', part)) == tabs, module
