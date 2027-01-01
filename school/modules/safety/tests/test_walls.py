"""The walls of the database, for every table of every module (PDF 9.1, 9.6): row level security forced wherever a school's rows lie, the service's role
without any right that it does not need, and the service's login that owns nothing and cannot become the owner (fault F2)."""
from __future__ import annotations

import psycopg
import pytest

from school import db
from school.modules.safety import walls


def test_every_wall_of_the_database_stands():
    with db.pool().connection() as c:
        wrong = walls.problems(c)
    assert not wrong, "\n".join(wrong)


def test_the_service_cannot_become_the_owner(haifa):
    """F2: whatever SQL ran in a line of the service, there is no way from it to the owner of the tables or to the rows behind the walls."""
    with db.pool().connection() as c:
        owner = c.execute("select current_user as who").fetchone()["who"]
    for enter in (lambda: db.school(haifa), db.platform, db.door, db.visitor, lambda: db.front().connection()):
        with enter() as c:
            assert c.execute("select session_user as who").fetchone()["who"] == db.SERVICE
            assert walls.leaves(c, owner) == []
    with db.pool().connection() as c:  # the test sees a way that is open: the owner himself can do all of it, except what the disk refuses
        assert len(walls.leaves(c, owner)) >= 12


def test_the_test_finds_a_login_that_has_too_much():
    """Each of these is one careless line of a server's administrator."""
    for careless in (f"alter role {db.SERVICE} inherit", f"alter role {db.SERVICE} bypassrls", f"grant select on core.person to {db.SERVICE}", f"grant pg_read_all_data to {db.SERVICE}"):
        with pytest.raises(ZeroDivisionError), db.pool().connection() as c:
            c.execute(careless)
            assert walls.problems(c), careless
            raise ZeroDivisionError  # puts it back


def test_the_service_does_not_start_as_the_owner(monkeypatch):
    """A server whose SCHOOL_DATABASE names the owner does not begin to work; nor does one whose tables are older than its code. And a service never builds anything."""
    strong, plain = db.owner(), db.address()
    monkeypatch.delenv("SCHOOL_DATABASE_OWNER", raising=False)
    monkeypatch.setenv("SCHOOL_DATABASE", strong)
    with pytest.raises(RuntimeError, match="as the owner"):
        db._not_the_owner()
    monkeypatch.setenv("SCHOOL_DATABASE", plain)
    db._not_the_owner()
    for only_the_owner in (db.owner, db.migrate):
        with pytest.raises(RuntimeError, match="SCHOOL_DATABASE_OWNER"):
            only_the_owner()
    monkeypatch.setattr(db, "files", lambda: [db.REPO / "school/core/migrations/2099-01-01_0000_later.sql"])
    with pytest.raises(RuntimeError, match="school migrate"):
        db._not_the_owner()


def test_a_server_names_its_login_and_password(monkeypatch):
    """`python -m school migrate` makes the login that SCHOOL_DATABASE names, with its password as a hash, and only with the roles of the service."""
    name, owner = "school_service_test", db.owner()
    monkeypatch.setenv("SCHOOL_DATABASE", psycopg.conninfo.make_conninfo(owner, user=name, password="only for this test, 24 signs"))
    try:
        with psycopg.connect(owner, autocommit=True) as c:
            for _ in range(2):  # a second time changes nothing
                db._let_the_service_in(c, db.address())
            kept = c.execute("select rolpassword from pg_authid where rolname = %s", (name,)).fetchone()[0]
            assert kept.startswith("SCRAM-SHA-256$") and "only for" not in kept
        db._not_the_owner()
    finally:
        with psycopg.connect(owner, autocommit=True) as c:
            c.execute(f"drop owned by {name}")
            c.execute(f"drop role {name}")
