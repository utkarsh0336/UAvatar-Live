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


def test_a_transaction_inside_is_a_savepoint_of_the_whole(haifa):
    """Between 02:50 and the fix nothing began the transaction: a module's first `with c.transaction()` was the whole transaction and committed at its
    own end, so a preview or an "everything or nothing" kept half of its rows (module 18). Now the whole `with db.school(me)` is one transaction."""
    from psycopg import pq
    for name, enter in (("school", lambda: db.school(haifa)), ("school_by_id", lambda: db.school_by_id(haifa.school_id)), ("platform", db.platform)):
        with enter() as c:
            assert c.info.transaction_status == pq.TransactionStatus.INTRANS, name
            with c.transaction():
                c.execute("select 1")
            assert c.info.transaction_status == pq.TransactionStatus.INTRANS, name  # the block inside was a savepoint: nothing is committed yet


def test_a_connection_back_in_the_pool_is_nobody(haifa):
    with db.school(haifa) as c:
        c.commit()
    for _ in range(3):  # the pool has more than one connection
        with db.front().connection() as c:
            row = c.execute("select current_user = session_user as own, current_setting('app.school', true) as school, current_setting('app.person', true) as person").fetchone()
            assert row == {"own": True, "school": "", "person": ""}
    with db._as("school_app") as c:
        assert c.execute("select count(*) as n from core.person").fetchone()["n"] == 0

