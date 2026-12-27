"""What module 9 does for the others (docs/school/CONTRACTS.md, section 2)."""
from __future__ import annotations

import psycopg

MODES = ("online", "weak", "offline")


def mode(c: psycopg.Connection, session_id: object) -> str:
    """online, weak or offline: the last change of the line that the teacher's device saw during this lesson, by the clock of that device.
    A device without line tells it when the line is back, so a time offline shows here afterwards. No word from the lesson yet: online.
    A cut that was only practised ("Cut the line" on the page) belongs to no lesson and never shows here."""
    row = c.execute("select mode from box.line where session_id = %s order by made_at desc, came_at desc limit 1", (str(session_id),)).fetchone()
    return row["mode"] if row else "online"


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything module 9 holds about one person: practice answers, the log of the rounds of the devices, the last words of their pages, and the changes of the line they reported."""
    read = lambda sql: [{k: str(v) for k, v in r.items()} for r in c.execute(sql, (person_id,)).fetchall()]
    return {
        "answers": read("select id, session_id, named, question, answer, device, made_at, clock_ok, waited, came_at from box.answer where person_id = %s order by came_at"),
        "rounds": read("select device, mode, practice, sent, saved, had, later, refused, waiting, at from box.round where person_id = %s order by at"),
        "words": read("select device, mode, practice, waiting, refused, open, seen_at from box.word where person_id = %s order by seen_at"),
        "line": read("select session_id, device, mode, was, practice, rtt_ms, loss, kbps, made_at, clock_ok, waited, came_at from box.line where person_id = %s order by made_at"),
    }
