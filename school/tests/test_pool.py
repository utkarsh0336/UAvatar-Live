"""The wall between schools holds also when the code inside `with db.school(me)` commits or rolls back (module 3, task 3.1, 27 December 2026).
Before, the connection then went back to its owner, who sees all schools: 36 people instead of 18."""
from __future__ import annotations

from school import db


def test_a_commit_or_a_rollback_inside_keeps_the_wall(haifa):
    """Before 27 December a commit inside `with db.school(me)` gave the connection back to its owner, who sees all schools: 36 people instead of 18."""
    for end in ("commit", "rollback"):
        with db.school(haifa) as c:
            getattr(c, end)()
            row = c.execute("select count(*) as n, count(distinct school_id) as schools, current_user as who from core.person").fetchone()
        assert (row["n"], row["schools"], row["who"]) == (18, 1, "school_app"), end


def test_a_connection_back_in_the_pool_is_nobody(haifa):
    with db.school(haifa) as c:
        c.commit()
    for _ in range(3):  # the pool has more than one connection
        with db.pool().connection() as c:
            row = c.execute("select current_user = session_user as own, current_setting('app.school', true) as school, current_setting('app.person', true) as person").fetchone()
            assert row == {"own": True, "school": "", "person": ""}
    with db._as("school_app") as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == 0

