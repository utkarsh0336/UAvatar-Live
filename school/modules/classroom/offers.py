"""What module 2 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg

from . import live


def send(c: psycopg.Connection, session_id: str, kind: str, data: dict, to: str = "all") -> int | None:
    """Sends to the screens of a session: `all`, `teacher`, `students`, `board` or one person's id. In the transaction of the caller; the screens get it
    within half a second after the commit. Returns the number of the message, or None if the session has no running class."""
    if not kind.replace("_", "").isalpha() or not kind.islower():
        raise ValueError("kind: small letters and _ only, for example quiz_open")
    return live.send(c, session_id, kind, data, to)


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything that module 2 holds about one person: the lessons taken part in and the questions asked, as text. No sound and no picture is ever kept."""
    joined = c.execute("select session_id, way, named, joined_at from classroom.participant where person_id = %s order by joined_at", (person_id,)).fetchall()
    asked = c.execute("select session_id, way, text, picture, state, at from classroom.question where person_id = %s order by at", (person_id,)).fetchall()
    return {"lessons": [{k: str(v) for k, v in r.items()} for r in joined], "questions": [{k: str(v) for k, v in r.items()} for r in asked]}
