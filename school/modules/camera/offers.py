"""What module 10 (the classroom camera) does for the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg


def on(c: psycopg.Connection, session_id: object) -> bool:
    """True while a camera counts in this lesson. Never a picture and never a number, only this yes or no."""
    from .api import GONE, RUNNING
    return bool(c.execute("""select 1 from camera.run r join core.session s on s.id = r.session_id where s.id = %s and s.state = any(%s)
                             and r.seen_at > clock_timestamp() - make_interval(secs => %s)""", (str(session_id), list(RUNNING), GONE)).fetchone())


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """The camera keeps nothing about a student: no picture, no face, no name, no number. About a grown-up only what he himself switched for a class."""
    rows = c.execute("""select k.name as class, y.is_on, y.why, y.at from camera.class_yes y join core.class k on k.id = y.class_id where y.person_id = %s order by y.at""",
                     (str(person_id),)).fetchall()
    return {"camera_switched": [r | {"at": str(r["at"])} for r in rows]} if rows else {}
