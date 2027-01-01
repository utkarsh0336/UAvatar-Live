"""The end of a contract (task 14.5), on a copy of the practice schools that came back into a folder of its own: there a whole school can really go."""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row

from school import backup, db, keeper, keys, vault
from school.modules.safety import leaving
from school.settings import data

HERE = "/safety/leaving"


@pytest.fixture
def copied(tmp_path, monkeypatch, database):
    """The practice schools once more, with a database, files and keys of their own; afterwards everybody sees the first ones again."""
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
    made, key = backup.make(), base64.b64encode(keys.ring("copies")[0]).decode()
    backup.restore(made["name"], tmp_path / "back")
    with backup._engine(tmp_path / "back/database") as address:
        db.close()
        with monkeypatch.context() as m:
            m.setenv("SCHOOL_DATABASE_OWNER", address)
            m.setenv("UAVATAR_SCHOOL_DATA", str(tmp_path / "back"))
            m.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
            m.setenv("SCHOOL_BACKUP_KEY", key)  # it is never in a copy: a server has it in its key store
            with psycopg.connect(address, row_factory=dict_row, autocommit=True) as c:
                try:
                    yield c
                finally:
                    db.close()


RULES = "select tgrelid::regclass::text as of, tgname, tgenabled from pg_trigger where not tgisinternal order by 1, 2"


def everywhere(c, word: str) -> dict[str, int]:
    """In how many rows of which table this stands, in any column."""
    found = {}
    for r in c.execute("select n.nspname as s, k.relname as t from pg_class k join pg_namespace n on n.oid = k.relnamespace where k.relkind in ('r', 'p') and n.nspname !~ '^(pg_|information_schema)'").fetchall():
        if n := c.execute(sql.SQL("select count(*) as n from {} x where x::text ilike %s").format(sql.Identifier(r["s"], r["t"])), (f"%{word}%",)).fetchone()["n"]:
            found[f"{r['s']}.{r['t']}"] = n
    return found


def test_a_whole_school_leaves(copied, client, as_, monkeypatch, tmp_path):
    c, office, uavatar = copied, as_("admin@bergen"), as_("platform@uavatar")
    ids = {r["country"]: str(r["id"]) for r in c.execute("select id, country from core.school where country in ('NO', 'IL')").fetchall()}
    bergen, haifa = ids["NO"], ids["IL"]
    teacher = c.execute("select id from core.person where school_id = %s and kind = 'staff' order by uid limit 1", (bergen,)).fetchone()["id"]
    c.execute("update core.person set family_name = 'Qvistgaardson' where id = %s", (teacher,))
    c.execute("update people.secret set password = ''")  # another test may have given the office a password; here only one student has one
    c.execute("""insert into people.secret (school_id, person_id, password) select school_id, id, 'scrypt$the-hash-of-a-password' from core.person where school_id = %s and kind = 'student' order by uid limit 1
                 on conflict (person_id) do update set password = excluded.password""", (bergen,))
    hashes = {}
    for school in (bergen, haifa):
        content = f"A page of {school}".encode()
        hashes[school] = hashlib.sha256(content).hexdigest()
        vault.write(data() / "library" / school / hashes[school], content)
        c.execute("insert into library.item (school_id, kind, name, format, file_name, file_hash, size, about) values (%s, 'file', %s, 'text', 'plan.txt', %s, 9, '=2+2')", (school, 'Plan: "one"/two', hashes[school]))
    avatar = c.execute("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Nora', 'nora-1') returning id", (bergen,)).fetchone()["id"]
    c.execute("insert into studio.avatar (school_id, avatar_id, maker_id, trainer_id, name, language, person, adult) values (%s, %s, %s, 'nora-1', 'Nora', 'en', 'ai', true)", (bergen, avatar, teacher))
    real = c.execute("insert into core.avatar (school_id, name, trainer_id) values (%s, 'Ruth', 'ruth-1') returning id", (bergen,)).fetchone()["id"]
    form = c.execute("insert into studio.avatar (school_id, avatar_id, maker_id, trainer_id, name, language, person, adult, consent_at) values (%s, %s, %s, 'ruth-1', 'Ruth', 'en', 'real', true, now()) returning id",
                     (bergen, real, teacher)).fetchone()["id"]
    vault.write(data() / "studio/forms" / f"{form}.form", b"A signed form")
    before, rules = leaving._counts(c, haifa), c.execute(RULES).fetchall()
    assert len(rules) > 50 and all(r["tgenabled"] != "D" for r in rules)

    # ---- the file with everything
    assert client.get(HERE, headers=office).json()["file"]["state"] == "none"
    c.execute("delete from core.keeper")
    assert client.post(f"{HERE}/file", headers=office).json()["code"] == "no_keeper"
    assert client.post(HERE, json={"name": "Bergen Practice School"}, headers=office).json()["code"] == "file_first"
    k = keeper.Keeper()
    k.begin()
    k.once()
    assert client.post(f"{HERE}/file", headers=office).json()["file"]["state"] == "making"
    assert client.post(f"{HERE}/file", headers=office).status_code == 202, "asked twice is one file"
    assert k.once() == 1
    said = client.get(HERE, headers=office).json()["file"]
    assert said["state"] == "ready" and said["rows"] > 50 and said["files"] == 2, c.execute("select said from core.task where kind = 'school_file'").fetchall()
    (lies,) = (data() / "exports" / bergen).iterdir()
    assert vault.key_of(lies) and b"Qvistgaardson" not in lies.read_bytes()
    assert client.get(HERE, headers=as_("admin@haifa")).json()["file"]["state"] == "none"
    assert client.post(f"{HERE}/file/take", json={}, headers=as_("admin@haifa")).json()["code"] == "no_school_file"
    got = client.post(f"{HERE}/file/take", json={}, headers=office)
    assert got.status_code == 200 and "attachment" in got.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(got.content)) as z:
        told, whole = json.loads(z.read("list.json")), {n: z.read(n) for n in z.namelist()}
        assert all(hashlib.sha256(whole[n]).hexdigest() == e["sha256"] for n, e in told["entries"].items()) and told["files"] == 2 and not told["not_found"]
        everything = b"".join(whole.values())
        assert b"Qvistgaardson" in everything and haifa.encode() not in everything and b"Haifa" not in everything
        secrets = [r["password"] for r in c.execute("select password from people.secret where password <> ''").fetchall()]
        assert len(secrets) == 1 and secrets[0].encode() not in everything and "data/people.secret.jsonl" not in whole
        assert f"A page of {bergen}".encode() in everything and b"A signed form" in everything and not any(".." in n or n.startswith("/") for n in whole)
        people = list(csv.DictReader(io.StringIO(whole["tables/core.person.csv"].decode("utf-8-sig"))))
        assert len(people) == c.execute("select count(*) as n from core.person where school_id = %s", (bergen,)).fetchone()["n"]
        assert list(csv.DictReader(io.StringIO(whole["tables/library.item.csv"].decode("utf-8-sig"))))[0]["about"] == "'=2+2", "a table program does not run it"
        assert b"<h1>Everything of the school" in whole["index.html"]

    # ---- two yeses
    assert client.post(HERE, json={"name": "Haifa Practice School"}, headers=office).json()["code"] == "wrong_school_name"
    assert client.post(HERE, json={"name": " Bergen Practice School "}, headers=office).json()["end"]["state"] == "asked"
    assert client.post(HERE, json={"name": "Bergen Practice School"}, headers=office).json()["code"] == "ends_already"
    assert client.get(HERE, headers=as_("admin@haifa")).json()["end"] is None
    (one,) = client.get("/safety/leavings", headers=uavatar).json()
    yes = f"/safety/leavings/{one['id']}/yes"
    assert one["school"] == "Bergen Practice School" and client.post(yes, json={"word": "yes"}, headers=uavatar).json()["code"] == "erase_word"
    assert client.post(yes, json={"word": "delete"}, headers=office).status_code == 403
    assert client.post(f"{HERE}/stop", headers=office).json()["end"] is None  # the office thinks again
    assert client.post(yes, json={"word": "delete"}, headers=uavatar).status_code == 404
    assert client.post(HERE, json={"name": "Bergen Practice School"}, headers=office).status_code == 201
    id = client.get(HERE, headers=office).json()["end"]["id"]
    (waits, _) = client.post(f"/safety/leavings/{id}/yes", json={"word": "delete"}, headers=uavatar).json()
    assert waits["state"] == "waiting" and datetime.fromisoformat(waits["due_at"]) > datetime.now(UTC) + leaving.WAIT - timedelta(hours=1)

    # ---- nobody shortens the wait
    assert client.post(f"/safety/leavings/{id}/now", headers=uavatar).json()["code"] == "not_over"
    with pytest.raises(leaving.NotYet):
        leaving.finish(id)
    for change in ("update safety.leaving set due_at = now() where id = %s", "update safety.leaving set state = 'done', due_at = now() + interval '9 days' where id = %s"):
        with pytest.raises(psycopg.Error), db.platform() as p:
            p.execute(change, (id,))
    with pytest.raises(psycopg.Error), db.school_by_id(bergen) as p:
        p.execute("update safety.leaving set state = 'waiting' where id = %s", (id,))
    for role in (db.platform, lambda: db.school_by_id(bergen)):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), role() as p:
            p.execute("delete from safety.leaving")

    # ---- the days are over
    c.execute("update safety.leaving set yes_at = now() - interval '31 days', due_at = now() - interval '1 day' where id = %s", (id,))
    monkeypatch.setenv("STUDIO_TRAINER", "http://127.0.0.1:9")
    assert client.post(f"/safety/leavings/{id}/now", headers=uavatar).json()[0]["running"]
    k.once()
    failed = client.get("/safety/leavings", headers=uavatar).json()[0]
    assert failed["state"] == "waiting" and failed["failed"] and leaving._counts(c, bergen)["core.person"] > 5, "the avatar trainer does not answer: nothing goes"
    monkeypatch.setenv("STUDIO_TRAINER", "stand-in")
    from school.modules.safety import nightly
    assert nightly.run(datetime.now(UTC)) is not None and k.once() == 1  # the night finds it by itself
    done = client.get("/safety/leavings", headers=uavatar).json()[0]
    assert done["state"] == "done" and done["rows"] > 50 and done["files"] >= 1 and not done["failed"], c.execute("select said from core.task where kind = 'school_end'").fetchall()
    assert timedelta(days=34) < datetime.fromisoformat(done["copies_until"]) - datetime.now(UTC) < timedelta(days=36)

    # ---- the proof
    assert set(leaving._counts(c, bergen)) <= {*leaving.STAYS, "core.school"}
    assert set(everywhere(c, bergen)) <= {*leaving.STAYS, "core.platform_audit", "core.task"}, everywhere(c, bergen)
    assert everywhere(c, "Qvistgaardson") == {} and everywhere(c, "@bergen.example") == {}
    assert not (data() / "library" / bergen).exists() and not (data() / "exports" / bergen).exists() and not (data() / "studio/forms" / f"{form}.form").exists()
    after = leaving._counts(c, haifa)
    assert {t: n for t, n in after.items() if t != "core.audit"} == {t: n for t, n in before.items() if t != "core.audit"}, "the other school has lost nothing"
    assert vault.read(data() / "library" / haifa / hashes[haifa]) == f"A page of {haifa}".encode()
    assert client.get("/me", headers=office).status_code == 401
    assert client.get("/me", headers=as_("admin@haifa")).status_code == 200
    assert c.execute(RULES).fetchall() == rules, "every rule that was put aside for the deletion stands again"

    # ---- an old copy comes back: the school is gone again
    old = backup.copies()[0]["name"]
    again = backup.restore(old, tmp_path / "older")
    assert again["deleted_again"] >= 1
    with backup._engine(tmp_path / "older/database") as address, psycopg.connect(address, row_factory=dict_row) as o:
        assert set(leaving._counts(o, bergen)) <= set(leaving.STAYS) and leaving._counts(o, haifa)["core.person"] == before["core.person"]


def test_who_may_ask(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar", "trustee@haifa"):
        assert client.get(HERE, headers=as_(who)).status_code == 403, who
        assert client.post(HERE, json={"name": "Haifa Practice School"}, headers=as_(who)).status_code == 403, who
    for who in ("admin@haifa", "teacher@haifa"):
        assert client.get("/safety/leavings", headers=as_(who)).status_code == 403


def test_files_without_a_row_go(database, tmp_path):
    """Only after a day: a file is written before its row."""
    kept = tmp_path / "library/uavatar/kept"
    for f in (kept, tmp_path / "library/uavatar/alone", tmp_path / "studio/forms/alone.form", tmp_path / "knowledge/files/alone"):
        vault.write(f, b"x")
    with psycopg.connect(db.owner(), row_factory=dict_row) as c:
        c.execute("insert into library.ours (kind, name, format, file_hash) values ('file', 'k', 'text', 'kept')")
        assert leaving.sweep(c, tmp_path) == 0
        assert leaving.sweep(c, tmp_path, timedelta(0)) == 3 and kept.is_file()
        c.rollback()
