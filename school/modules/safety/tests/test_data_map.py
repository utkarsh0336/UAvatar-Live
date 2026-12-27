"""The data map (14.1): made from the database itself plus a short word for each table and column; every kind has a place, a reason and an end."""
from __future__ import annotations

from school import db
from school.modules.safety import datamap, keeping, offers


def test_the_map_and_the_database_agree():
    with db.pool().connection() as c:
        wrong = datamap.problems(c)
    assert not wrong, "The data map (docs/school/security/data.json and school/modules/<name>/data.json) is not true:\n" + "\n".join(wrong)


def test_a_new_table_or_column_without_a_word_makes_it_red():
    """As if a module had forgotten it: a real table and a real column, in a transaction that is put back."""
    with db.pool().connection() as c, c.transaction(force_rollback=True):
        c.execute("create table pattern.secret_list (id uuid, school_id uuid, words text); alter table core.person add column shoe_size int")
        wrong = datamap.problems(c)
        draft = datamap.draft(c)
    assert any(w.startswith("pattern.secret_list is not in the data map") for w in wrong)
    assert "core.person.shoe_size is not in the data map: which kind of data is it?" in wrong and len(wrong) == 2
    assert draft["tables"]["pattern.secret_list"]["columns"] == {"id": "key", "school_id": "key", "words": "content"}


def test_what_waits_for_its_module_does_not_count_yet(monkeypatch):
    m = datamap.load()
    monkeypatch.setattr(datamap, "load", lambda: {**m, "tables": {**m["tables"], "later.thing": {"waiting": "later", "columns": {}}, "never.thing": {"columns": {}}}})
    with db.pool().connection() as c:
        assert datamap.problems(c) == ["never.thing in the data map: the database has no such table"]
        assert datamap.here(datamap.columns(c), "core.person", m["tables"]["core.person"]) and not datamap.here(datamap.columns(c), "later.thing", {"waiting": "later", "columns": {}})


def test_every_end_is_real():
    """A kind with a number of days says it honestly: the clean-up can take each of its tables, or the kind is fixed and its note says why it stays."""
    for whose in ("school", "uavatar"):
        opened = db.platform() if whose == "uavatar" else db.school_by_id(_haifa())
        with opened as c:
            for rule in keeping.rules(c, whose == "uavatar"):
                assert bool(keeping.takes(c, rule)) != keeping.fixed(rule.kind), f"{rule.table}: '{rule.kind}' has an end, but the clean-up may not delete there: safety.may_clean(...) or 'fixed'"


def test_the_shortest_time_stands_in_the_database_too():
    """What may only grow is deleted in the role school_cleaner: the database's own border is the shortest time of the map, never less."""
    m = datamap.load()
    with db.pool().connection() as c:
        found = c.execute("select schemaname || '.' || tablename as t, qual from pg_policies where policyname = 'clean_up_takes'").fetchall()
    assert "core.event" in {f["t"] for f in found}
    for f in found:
        assert f"days => {m['keep'][m['tables'][f['t']]['keep']]['least']}" in f["qual"], f["t"]


def test_keep_days_for_the_others(haifa):
    assert offers.keep_days("sign_in_try") == 90
    assert offers.keep_days("audit") >= 730, "Israel's data security rules: access logs at least 24 months"
    assert offers.keep_days("with_person") is None
    assert offers.keep_days("nothing like this") == 365, "the stand-in of CONTRACTS.md"
    with db.school(haifa) as c:
        assert offers.keep_days("learning_record", c) == 730


def test_everybody_reads_what_we_store(client, as_):
    for who in ("student1@haifa", "parent@haifa", "teacher@haifa", "trustee@haifa", "admin@haifa", "platform@uavatar"):
        answer = client.get("/safety/map", headers=as_(who))
        assert answer.status_code == 200, who
        m = answer.json()
        tables = {t["name"]: t for g in m["groups"] for t in g["tables"]}
        assert {"core.person", "learning.answer", "core.audit"} <= set(tables), who
        assert set(tables["core.person"]["what"]) == {"en", "he", "ar"} and tables["core.person"]["days"] == 365
        assert "platform" not in tables["core.person"]["readers"], "UAvatar's admin sees no student, and the database says so"
        assert not any(t.startswith("later.") for t in tables)
        with db.pool().connection() as c:
            assert set(tables) == set(datamap.columns(c)), "every table of the database stands on the page"
    assert client.get("/safety/map").status_code == 401


def _haifa() -> str:
    from school.people import by_email
    return by_email("admin@haifa.example").school_id
