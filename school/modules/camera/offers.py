"""What module 10 (the classroom camera) does for the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg


def on(c: psycopg.Connection, session_id: object) -> bool:
    """True while the camera counts in this lesson: the big screen (module 2) shows its sign the whole time. Never a picture, only this yes or no."""
    row = c.execute("""select 1 from camera.run r join core.session s on s.id = r.session_id join camera.school_yes y on y.school_id = s.school_id and y.is_on
                       where r.session_id = %s and r.stopped_at is null and s.state in ('running', 'paused', 'taken_over')""", (str(session_id),)).fetchone()
    return bool(row)


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """The camera keeps nothing about a student: no picture, no face, no name. About a teacher only when he switched it on and off."""
    rows = c.execute("select session_id, started_at, stopped_at, stopped_by from camera.run where person_id = %s order by started_at", (str(person_id),)).fetchall()
    return {"camera_switched_on": [{k: str(v) if v is not None else None for k, v in r.items()} for r in rows]} if rows else {}
