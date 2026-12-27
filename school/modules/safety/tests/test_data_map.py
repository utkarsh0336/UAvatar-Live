"""The data map (14.1): every column of every table of every module has an entry, every entry is in the database, every kind has a place, a reason and an end."""
from __future__ import annotations

from school import db
from school.modules.safety import datamap, offers


def test_the_map_and_the_database_agree():
    with db.pool().connection() as c:
        wrong = datamap.problems(c)
    assert not wrong, "The data map (docs/school/security/data.json) is not true:\n" + "\n".join(wrong)


def test_every_kind_of_data_has_a_place_a_reason_and_an_end():
    m = datamap.load()
    for name, t in m["tables"].items():
        group = m["groups"][t["group"]]
        assert all(group[p]["en"] for p in ("whose", "why", "who")), name
        assert m["where"][t["where"]]["en"] and m["keep"][t["keep"]]["en"], name
    used = {k for t in m["tables"].values() for k in t["columns"].values()}
    assert used <= set(m["data_kinds"]), used - set(m["data_kinds"])


def test_keep_days_for_the_others():
    assert offers.keep_days("sign_in_try") == 90
    assert offers.keep_days("audit") >= 730, "Israel's data security rules: access logs at least 24 months"
    assert offers.keep_days("with_person") is None
    assert offers.keep_days("nothing like this") == 365, "the stand-in of CONTRACTS.md"


def test_a_column_without_an_entry_makes_it_red(monkeypatch):
    whole = datamap.load()
    shorter = {**whole, "tables": {**whole["tables"], "core.person": {**whole["tables"]["core.person"], "columns": {
        k: v for k, v in whole["tables"]["core.person"]["columns"].items() if k != "email"}}}}
    monkeypatch.setattr(datamap, "load", lambda: shorter)
    with db.pool().connection() as c:
        assert "core.person.email is not in the data map: which kind of data is it?" in datamap.problems(c)
        draft = datamap.draft(c)
    assert draft == {"tables": {}}, "a draft only names whole tables that are missing"


def test_the_map_page_speaks_three_languages(client, as_):
    for who in ("student1@haifa", "parent@haifa", "teacher@haifa", "admin@haifa", "platform@uavatar"):
        answer = client.get("/safety/map", headers=as_(who))
        assert answer.status_code == 200, who
    m = answer.json()
    assert {g["id"] for g in m["groups"]} >= {"people", "sign_in", "lessons", "log"}
    people = next(g for g in m["groups"] if g["id"] == "people")
    assert set(people["why"]) == {"en", "he", "ar"} and any(t["name"] == "core.person" for t in people["tables"])
    assert client.get("/safety/map").status_code == 401
