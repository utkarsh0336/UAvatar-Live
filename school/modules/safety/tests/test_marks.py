"""The signed daily mark of the audit logs (task 14.4): also who owns the database cannot write a new chain without being seen. And the end of old lines."""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg.rows import dict_row

from school import db, vault
from school.modules.safety import logbook, marks
from school.settings import data

REBUILD = """do $$ declare r record; before text := ''; begin
  for r in select id from core.audit where school_id = '{school}' order by n loop
    update core.audit set before_hash = before where id = r.id;
    update core.audit a set hash = core.audit_hash(a) where id = r.id returning hash into before;
  end loop;
  update safety.log_end e set hash = before, n = (select max(n) from core.audit where school_id = e.school_id) where school_id = '{school}'; end $$"""


@pytest.fixture
def log(tmp_path, monkeypatch, database):
    """A school of its own with ten lines, marks and keys of their own, and the owner of the database, who may do everything there."""
    url = db.owner()
    monkeypatch.setenv("UAVATAR_SCHOOL_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
    (tmp_path / "second").mkdir()
    with psycopg.connect(url, row_factory=dict_row, autocommit=True) as c:
        school = str(c.execute("insert into core.school (name, country, language, time_zone) values ('Marked', 'IL', 'en', 'UTC') returning id").fetchone()["id"])
        monkeypatch.setattr(marks, "everybody", lambda _: [school])
        for i in range(10):
            c.execute("insert into core.audit (school_id, what, target, detail, n, before_hash, hash) values (%s, 'people.signed_in', %s, '{}', 0, '', '')", (school, str(i)))
        yield c, school
        for t in ("core.audit", "safety.log_end", "safety.log_start", "core.school"):
            c.execute(f"delete from {t} where {'id' if t == 'core.school' else 'school_id'} = %s", (school,))


def whole(school):
    with db.school_by_id(school) as c:
        return logbook.whole(c, False), marks.check(c, school)[0]


def line(c, school, target="x"):
    c.execute("insert into core.audit (school_id, what, target, detail, n, before_hash, hash) values (%s, 'people.signed_in', %s, '{}', 0, '', '')", (school, target))


def test_a_mark_a_day_in_two_places(log):
    c, school = log
    assert whole(school) == (True, "none")
    assert marks.mark_all(c) == 1
    line(c, school)
    marks.mark_all(c)
    assert whole(school) == (True, "")
    a, b = ((root / "marks" / f"{school}.jsonl").read_text() for root in (data(), marks.backup.place()))
    assert a == b and [json.loads(x)["n"] for x in a.splitlines()] == [10, 11]


@pytest.mark.parametrize("what, found", [
    ("update core.audit set target = 'somebody else' where school_id = '{school}' and n = 4", "other_line"),
    ("delete from core.audit where school_id = '{school}' and n > 7", "line_gone"),
])
def test_the_owner_of_the_database_writes_a_new_chain(log, what, found):
    """After it the chain itself is perfect: only the mark outside tells."""
    c, school = log
    marks.mark_all(c)
    c.execute(what.format(school=school))
    c.execute(REBUILD.format(school=school))
    assert whole(school) == (True, found)


def test_a_line_that_was_put_in_with_an_old_date(log):
    c, school = log
    marks.mark_all(c)
    line(c, school)
    c.execute("update core.audit set at = at - interval '3 hours' where school_id = %s and n = 11", (school,))
    c.execute(REBUILD.format(school=school))
    assert whole(school) == (True, "put_in")


def test_the_marks_themselves(log):
    c, school = log
    marks.mark_all(c)
    line(c, school)
    marks.mark_all(c)
    here, there = (root / "marks" / f"{school}.jsonl" for root in (data(), marks.backup.place()))
    good = here.read_text()
    rows = [json.loads(x) for x in good.splitlines()]
    for bad in (json.dumps(rows[0] | {"n": 9}) + "\n" + json.dumps(rows[1]), json.dumps(rows[1]), "no json", json.dumps([1, 2])):
        here.write_text(bad)
        assert whole(school)[1] == "changed", bad
        assert marks.mark_all(c) == 0, "no new mark covers it"
    here.write_text(good.splitlines()[0] + "\n")
    assert whole(school)[1] == "missing", "a mark was taken away in one place"
    here.unlink()
    assert whole(school)[1] == "missing"
    here.write_text(good)
    assert whole(school)[1] == ""
    there.unlink()  # a new second disk: the next mark fills it
    marks.mark_all(c)
    assert there.read_text() == here.read_text() and whole(school)[1] == ""
    os.environ["SCHOOL_MARK_KEY"] = "QUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUE="
    try:
        assert whole(school)[1] == "changed", "signed with another key"
    finally:
        del os.environ["SCHOOL_MARK_KEY"]


def test_a_copy_that_came_back_is_told_and_then_the_log_goes_on(log):
    c, school = log
    marks.mark_all(c)
    for _ in range(3):
        line(c, school)
    marks.mark_all(c)
    c.execute("delete from core.audit where school_id = %s and n > 11", (school,))  # the copy was made after line 11
    c.execute("update safety.log_end set n = 11, hash = (select hash from core.audit where school_id = %s and n = 11) where school_id = %s", (school, school))
    assert whole(school)[1] == "line_gone"
    marks.came_back(c)
    assert whole(school) == (True, "")
    line(c, school)
    marks.mark_all(c)
    assert whole(school) == (True, "") and [r["kind"] for r in marks.read(school)[0]] == ["day", "day", "back", "day"]


def test_old_lines_leave_the_database_sealed(log):
    c, school = log
    c.execute("update core.audit set at = at - interval '800 days' where school_id = %s and n <= 6", (school,))
    c.execute(REBUILD.format(school=school))
    marks.mark_all(c)
    now = datetime.now(UTC)
    assert marks.archive(c, now) == {school: 6} and marks.archive(c, now) == {}
    assert whole(school) == (True, "")
    line(c, school)
    assert whole(school) == (True, "")
    (file,) = (data() / "logs" / school).glob("*.sealed")
    assert vault.key_of(file) and b"signed_in" not in file.read_bytes()
    assert [json.loads(x)["n"] for x in vault.read(file).decode().splitlines()] == [1, 2, 3, 4, 5, 6]
    c.execute("delete from core.audit where school_id = %s and n = 7", (school,))  # somebody hides one more line behind a false beginning
    c.execute("update safety.log_start set n = 7, hash = (select before_hash from core.audit where school_id = %s and n = 8) where school_id = %s", (school, school))
    assert whole(school) == (True, "start")
    assert marks.forget_old(now) == 0 and marks.forget_old(now + timedelta(days=marks.ARCHIVED)) == 1 and not file.exists()


def test_the_newest_line_always_stays(log):
    c, school = log
    c.execute("update core.audit set at = at - interval '800 days' where school_id = %s", (school,))
    c.execute(REBUILD.format(school=school))
    assert marks.archive(c, datetime.now(UTC)) == {school: 9}
    line(c, school)
    with db.school_by_id(school) as s:
        assert [r["n"] for r in s.execute("select n from core.audit order by n").fetchall()] == [10, 11] and logbook.whole(s, False)


def test_the_page_says_it(client, as_, monkeypatch):
    said = client.get("/safety/log/check", headers=as_("platform@uavatar")).json()
    assert said["whole"] and said["marks"] in ("none", "good")
    monkeypatch.setattr(marks, "check", lambda c, of: ("line_gone", datetime.now(UTC)))
    for who in ("platform@uavatar", "admin@haifa"):
        said = client.get("/safety/log/check", headers=as_(who)).json()
        assert not said["whole"] and said["marks"] == "line_gone"
    assert client.get("/safety/log/check", headers=as_("teacher@haifa")).status_code == 403


def test_the_service_cannot_move_the_beginning(haifa):
    for change in ("update safety.log_start set n = 1", "insert into safety.log_start (school_id, n, hash) values (core.this_school(), 5, 'x')", "delete from safety.log_start"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
            c.execute(change)


def test_what_the_night_does(log, monkeypatch):
    from school.modules.safety import nightly
    c, school = log
    monkeypatch.setattr(nightly, "clean_up", lambda at: 7)
    monkeypatch.delenv("SCHOOL_CLEAN_UP", raising=False)
    monkeypatch.setenv("SCHOOL_DATABASE_OWNER", c.info.dsn)
    assert nightly.daily(datetime.now(UTC)) == {"marks": 1, "files_without_a_row": 0, "school_files_ended": 0}
    assert nightly.run(datetime.now(UTC)) == {"log_lines_archived": 0, "log_files_ended": 0}, "nothing is deleted by itself before somebody decided it"
    monkeypatch.setenv("SCHOOL_CLEAN_UP", "1")
    assert nightly.run(datetime.now(UTC))["deleted"] == 7


def test_a_start_says_what_changed_and_never_a_value(monkeypatch, database):
    from school.modules.safety import starts

    def newest():
        with db.platform() as c:
            return c.execute("select what, detail from core.platform_audit order by n desc limit 1").fetchone()
    monkeypatch.setattr(starts, "ask", lambda *a, **k: {"mind": "A 1"})
    monkeypatch.setattr(starts, "there", lambda _: True)
    starts.note()
    starts.note()
    assert newest()["what"] == "safety.started"
    monkeypatch.setenv("SCHOOL_PROXY", "10.0.0.77")
    monkeypatch.setattr(starts, "ask", lambda *a, **k: {"mind": "B 2"})
    starts.note()
    row = newest()
    assert row["what"] == "safety.setup_changed" and row["detail"]["settings"] == "SCHOOL_PROXY" and row["detail"]["models"] == "mind"
    with db.platform() as c:
        kept = c.execute("select settings::text as s from safety.started").fetchone()["s"]
    assert "10.0.0.77" not in kept and "SCHOOL_PROXY" in kept
    shown, hidden = logbook.readable(row["what"], row["detail"])
    assert shown["settings"] == "SCHOOL_PROXY" and not hidden


def test_another_model_stands_in_the_log_at_the_next_start(monkeypatch, database):
    """With the real um.models: the log names what changed, and the table keeps the names of the models."""
    from school.modules.safety import starts

    def newest():
        with db.platform() as c:
            return c.execute("select what, detail from core.platform_audit order by n desc limit 1").fetchone()
    for name in ("SCHOOL_MIND", "SCHOOL_MIND_MODEL", "SCHOOL_MIND_KEY", "TRAINER_VOICE_HE"):
        monkeypatch.delenv(name, raising=False)
    starts.note()
    starts.note()
    assert newest()["what"] == "safety.started", "the same as last time"
    monkeypatch.setenv("SCHOOL_MIND", "ollama")
    monkeypatch.setenv("SCHOOL_MIND_MODEL", "qwen3.5:4b")
    monkeypatch.setenv("SCHOOL_MIND_KEY", "top-secret-key")
    monkeypatch.setenv("TRAINER_VOICE_HE", "windows")
    starts.note()
    row = newest()
    assert row["what"] == "safety.setup_changed" and row["detail"]["models"] == "answers, voice he"
    with db.platform() as c:
        kept = c.execute("select models, settings::text as s from safety.started").fetchone()
    assert kept["models"]["answers"] == "qwen3.5:4b" and "top-secret" not in str(kept)
    assert logbook.readable(row["what"], row["detail"])[0]["models"] == "answers, voice he"
