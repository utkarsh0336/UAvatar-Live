"""The copies (backup.py) and the keeper (keeper.py): sealed, whole, and what counts most: they come back."""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from school import backup, db, keeper, keys, vault
from school.settings import data


@pytest.fixture
def second(tmp_path, monkeypatch):
    """A second place of its own, and a book in the library of this PC."""
    monkeypatch.setenv("SCHOOL_BACKUP", str(tmp_path / "second"))
    book = data() / "library/uavatar/test-of-the-copies"
    vault.write(book, b"Photosynthesis needs light. " * 5000)
    with db.pool().connection() as c:  # its row: a file without one is swept away when a copy comes back
        row = c.execute("insert into library.ours (kind, name, format, file_hash) values ('file', 'Of the copies', 'text', 'test-of-the-copies') returning id").fetchone()["id"]
    yield tmp_path / "second"
    book.unlink(missing_ok=True)
    with db.pool().connection() as c:
        c.execute("delete from library.ours where id = %s", (row,))


def _person(c, school_id, name="Copy Testperson"):
    return c.execute("insert into core.person (school_id, uid, given_name, family_name, shown_name, kind) values (%s, 'SCH-COPY-TEST', 'Copy', 'Testperson', %s, 'student') returning id", (school_id, name)).fetchone()["id"]


def _in_plain(folder) -> list[str]:
    """Files outside of the database itself in which the words of pg_dump lie open: on Windows they go through a file for some seconds (backup._bring_back)."""
    return [f.name for f in folder.rglob("*") if f.is_file() and "database" not in f.relative_to(folder).parts[:1] and b"PGDMP" in f.read_bytes()]


def test_a_copy_comes_back_whole_and_tells_nobody_anything(second, haifa, tmp_path):
    with db.pool().connection() as c:
        gone = _person(c, haifa.school_id)
    try:
        said = backup.make()
        assert said["rows"] > 200 and said["files"] >= 1 and not list(second.rglob("*.half")) and not list(second.rglob("*.part"))
        for file in second.rglob("*"):  # no name, no mail, no text of a book, no name of a file, no key
            if file.is_file():
                raw = file.read_bytes()
                assert not any(w in raw for w in (b"Testperson", b"@haifa.example", b"Photosynthesis", b"test-of-the-copies", b"PGDMP", keys.ring("files")[0], base64.b64encode(keys.ring("files")[0]))), file.name
        again = backup.make()
        blobs = list((second / "files").glob("*/*"))
        assert again["name"] != said["name"] and len(blobs) == again["files"], "the same file lies there once, however many copies hold it"
        with db.pool().connection() as c:
            assert c.execute("delete from core.person where id = %s", (gone,)).rowcount == 1  # deleted after the copy
        backup.remember_gone("person", str(gone))
        assert str(gone).encode() not in (second / "gone").read_bytes()
        back = tmp_path / "back"
        result = backup.restore(said["name"], back)
        assert result["rows"] == said["rows"] and result["deleted_again"] == 1 and not _in_plain(back)
        assert (back / "library/uavatar/test-of-the-copies").read_bytes().startswith(vault.FIRST)
        ring = [base64.b64decode(w) for w in (back / "keys/files.key").read_text().split()]
        with open(back / "library/uavatar/test-of-the-copies", "rb") as f:
            assert b"".join(vault.unseal(f.read, ring, "test-of-the-copies")) == b"Photosynthesis needs light. " * 5000
        assert not (back / "keys/copies.key").exists(), "the key of the copies is never in a copy"
        with pytest.raises(backup.NoCopy, match="not empty"):
            backup.restore(said["name"], back)
        with backup._engine(back / "database") as address, psycopg.connect(address) as c:
            assert c.execute("select count(*) from core.person where id = %s", (gone,)).fetchone()[0] == 0
            assert c.execute("select count(*) from core.person").fetchone()[0] > 20
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.person where id = %s", (gone,))


def test_a_damaged_copy_or_another_key_is_refused(second, tmp_path, monkeypatch):
    said = backup.make()
    folder = second / "copies" / said["name"]
    raw = (folder / "database").read_bytes()
    (folder / "database").write_bytes(raw[:5000] + bytes([raw[5000] ^ 1]) + raw[5001:])
    with pytest.raises(backup.NoCopy, match="changed or is damaged"):
        backup.restore(said["name"], tmp_path / "a")
    facts = json.loads((folder / "copy.json").read_text())
    facts["marks"]["database"] = backup._hash(folder / "database")  # also when somebody writes the new mark beside it: the seal needs the key
    (folder / "copy.json").write_text(json.dumps(facts))
    with pytest.raises((vault.Locked, backup.NoCopy)):
        backup.restore(said["name"], tmp_path / "b")
    assert not _in_plain(tmp_path)
    monkeypatch.setenv("SCHOOL_BACKUP_KEY", base64.b64encode(os.urandom(32)).decode())
    with pytest.raises(vault.Locked, match="key of this file is not here"):
        backup.restore(said["name"], tmp_path / "c")
    with pytest.raises(backup.NoCopy):
        backup.restore("../../x", tmp_path / "d")
    (folder / "copy.json").unlink()
    assert backup.copies() == [] and backup.copies(good=False) == [{"name": said["name"]}]
    with pytest.raises(backup.NoCopy, match="no finished copy"):
        backup.newest()


def _old_copy(second, days: int, files: list[str], now: datetime):
    made = now - timedelta(days=days)
    folder = second / "copies" / made.strftime("%Y-%m-%dT%H%MZ")
    folder.mkdir(parents=True)
    backup._sealed(folder / "list", io.BytesIO(json.dumps({"files": [{"blob": f} for f in files]}).encode()).read, keys.ring("copies")[0], folder.name)
    (folder / "copy.json").write_text(json.dumps({"made_at": made.isoformat()}))
    for f in files:
        blob = second / "files" / f[:2] / f
        blob.parent.mkdir(parents=True, exist_ok=True)
        blob.write_bytes(b"x")
    return folder.name


def test_old_copies_go_and_the_last_good_one_never(second):
    now = datetime(2027, 3, 31, 2, 0, tzinfo=UTC)
    names = {days: _old_copy(second, days, ["every" * 4, f"only{days:02}" * 3], now) for days in range(60)}
    backup.thin_out(now)
    left = {c["name"] for c in backup.copies()}
    ages = sorted(d for d, n in names.items() if n in left)
    assert ages[:7] == list(range(7)) and max(ages) < backup.DAYS and 10 <= len(ages) <= 13, ages
    assert all(b - a <= 8 for a, b in zip(ages, ages[1:])), "no week without a copy"
    blobs = {b.name for b in (second / "files").glob("*/*")}
    assert blobs == {"every" * 4} | {f"only{d:02}" * 3 for d in ages}
    assert backup.last_with(now - timedelta(days=3)) == now - timedelta(days=3) + timedelta(days=backup.DAYS)
    assert backup.last_with(now - timedelta(days=50)) is None
    backup.thin_out(now + timedelta(days=400))  # nobody made a copy for a year: the newest stays
    assert [c["name"] for c in backup.copies()] == [names[0]]


def test_a_copy_that_breaks_off_leaves_nothing(second, monkeypatch):
    monkeypatch.setattr(backup, "_sealed", lambda *a: (_ for _ in ()).throw(OSError("the disk is full")))
    with pytest.raises(OSError):
        backup.make()
    assert list((second / "copies").iterdir()) == []


def test_the_service_only_asks_and_the_keeper_does_it(second, monkeypatch):
    k = keeper.Keeper()
    monkeypatch.setitem(keeper.WORK, "test_work", lambda about: {"did": about})
    monkeypatch.setitem(keeper.WORK, "test_fault", lambda about: 1 / 0)
    with db.platform() as c:
        for kind in ("test_work", "test_fault", "test_nobody"):
            c.execute("insert into core.task (kind, about, asked_by) values (%s, 'this', 'a test')", (kind,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
        c.execute("update core.task set state = 'good'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.platform() as c:
        c.execute("insert into core.task (kind, state) values ('copy', 'good')")  # nobody can say that there is a copy
    with pytest.raises(psycopg.errors.UniqueViolation), db.platform() as c:
        c.execute("insert into core.task (kind, about) values ('test_work', 'this')")
    assert k.once() == 3
    with db.platform() as c:
        rows = {r["kind"]: r for r in c.execute("select kind, state, said from core.task where kind like 'test%'").fetchall()}
        set_up = c.execute("select set_up from core.keeper").fetchone()["set_up"]
    assert rows["test_work"]["state"] == "good" and rows["test_work"]["said"] == {"did": "this"}
    assert rows["test_fault"]["state"] == "failed" and rows["test_fault"]["said"] == {"why": "ZeroDivisionError"} and rows["test_nobody"]["state"] == "failed"
    assert set_up["named"] is True and set_up["days"] == backup.DAYS and str(second) not in json.dumps(set_up)


def test_the_service_role_of_a_school_sees_nothing_of_it(haifa):
    for look in ("select * from core.task", "select * from core.keeper"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.school(haifa) as c:
            c.execute(look)


def test_the_night_goes_on_when_something_fails(second, monkeypatch):
    did = []
    monkeypatch.setattr(backup, "make", lambda: did.append("copy") or 1 / 0)
    monkeypatch.setattr(vault, "take_over", lambda: did.append("seal") or 0)
    monkeypatch.setattr(keeper, "_modules", lambda: [])
    done = keeper.Keeper().night()
    assert did == ["copy", "seal"] and done == {"copy": False, "seal": True}
    with db.platform() as c:
        assert c.execute("select said->>'why' as why from core.task where kind = 'night' order by asked_at desc limit 1").fetchone()["why"] == "copy"


def test_when_it_is_night(monkeypatch):
    k, at = keeper.Keeper(), lambda text: datetime.fromisoformat(text).astimezone()
    monkeypatch.setenv("SCHOOL_NIGHT", "02:30")
    assert not k.due(at("2027-01-05T02:29")) and k.due(at("2027-01-05T02:30")) and k.due(at("2027-01-05T09:00")), "also when the computer slept at that time"
    k.done_on = "2027-01-05"
    assert not k.due(at("2027-01-05T23:00")) and not k.due(at("2027-01-06T01:00")) and k.due(at("2027-01-06T02:31"))
    monkeypatch.delenv("SCHOOL_NIGHT")
    assert not k.due(at("2027-01-07T03:00")), "a PC deletes nothing by itself, unless somebody set a time"
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert k.due(at("2027-01-07T03:00"))
    monkeypatch.setenv("SCHOOL_NIGHT", "25:00")
    with pytest.raises(ValueError):
        k.due()


def test_the_proof_throws_its_place_away(second, monkeypatch, tmp_path):
    made = []
    monkeypatch.setattr(backup.tempfile, "mkdtemp", lambda prefix: str(made.append(tmp_path / "proof") or (tmp_path / "proof")))
    backup.make()
    said = backup.prove()
    assert not made[0].exists() and backup.proof()["name"] == said["name"] and said["until_back"] < 3600
    print(f"brought back in {said['until_back']} s, checked after {said['seconds']} s")
    shutil.rmtree(second)
    assert backup.proof() is None


@pytest.mark.skipif(os.name != "nt", reason="only Windows takes the rights of an administrator away from PostgreSQL")
def test_a_database_begins_in_a_folder_that_only_administrators_may_open(tmp_path):
    """GitHub's Windows works as an administrator, and so may the PC of a school: there every way back of a copy ended with "initdb ... exit status 1" (2 January 2027)."""
    quiet = {"capture_output": True, "creationflags": subprocess.CREATE_NO_WINDOW}
    closed = tmp_path / "closed"
    db.opened(closed / "database")  # as an administrator does it, who may do that in the closed folder too; then PostgreSQL works without those rights, as this test does
    try:
        assert subprocess.run(["icacls", str(closed), "/inheritance:r", "/grant", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"], **quiet).returncode == 0
        with backup._engine(closed / "database") as address, psycopg.connect(address) as c:
            assert c.execute("select 1").fetchone() == (1,)
    finally:
        subprocess.run(["icacls", str(closed), "/reset", "/T", "/C", "/Q"], **quiet)
