"""`undo`: what a test of the masters adds to the practice schools is taken away afterwards, so that the other tests find them as they were."""
from __future__ import annotations

import time

import pytest

from school import db

# In this order: what points to a row goes before it.
TABLES = ["masters.change", "masters.cover", "masters.free", "masters.term", "masters.room", "core.slot", "core.teaches", "core.class_student", "core.guardian_of", "masters.staff", "masters.topic", "core.role", "core.class", "core.person",
          "core.year", "core.subject", "core.device", "core.avatar"]


@pytest.fixture
def undo(database):
    """Rows get keys that grow with time (core.uuid7): everything newer than the mark was made by the test."""
    with db.pool().connection() as c:
        mark = c.execute("select core.uuid7() as mark").fetchone()["mark"]
    time.sleep(0.005)
    yield
    with db.pool().connection() as c:
        for table in TABLES:
            c.execute(f"delete from {table} where id > %s", (mark,))
