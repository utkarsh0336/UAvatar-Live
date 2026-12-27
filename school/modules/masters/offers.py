"""What the masters (module 18, for module 3) offer the other modules: ask("masters.curriculum", c, subject_id, grade, stand_in=[])."""
from __future__ import annotations

import psycopg


def curriculum(c: psycopg.Connection, subject_id: object, grade: int | None = None) -> list[dict]:
    """The topics of a subject that the school office entered, in their order: [{"code", "name", "grade"}], the same form as learning.topics."""
    return c.execute("""select code, name, grade from masters.topic where subject_id = %s and (%s::int is null or grade = %s::int) order by grade, place, code""",
                     (str(subject_id), grade, grade)).fetchall()
