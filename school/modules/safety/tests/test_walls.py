"""The walls of the database, for every table of every module (PDF 9.1, 9.6): row level security forced wherever a school's rows lie, and the service's role
without any right that it does not need."""
from __future__ import annotations

from school import db
from school.modules.safety import walls


def test_every_wall_of_the_database_stands():
    with db.pool().connection() as c:
        wrong = walls.problems(c)
    assert not wrong, "\n".join(wrong)
