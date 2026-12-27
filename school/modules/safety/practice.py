"""Practice data of module 14: once in a new practice database, never on a server.

A few lines in the audit log of each practice school, as the office would see them after a week (every line says practice: yes), and one check of old data
from 400 days ago, which the page "When data goes" shows as due: safety.sweep keeps a check for 365 days. All names are the invented ones of demo.py."""
from __future__ import annotations

from datetime import timedelta

from psycopg.types.json import Jsonb

from school import db, events
from school.demo import SCHOOLS
from school.people import by_email
from school.settings import practice

LINES = (  # who, what, whom (an e-mail of demo.py or a text), detail
    ("admin", "people.signed_in", "admin", {"step": "factor"}),
    ("admin", "people.start_code_made", "student3", {"kind": "student"}),
    ("teacher", "people.signed_in", "teacher", {"step": "factor"}),
    ("teacher", "session.planned", "8A", {}),
    ("student1", "people.sign_in_failed", "student1", {"step": "password"}),
    ("student1", "people.signed_in", "student1", {"step": "password"}),
    ("parent", "language.chosen", "parent", {"language": "he"}),
    ("principal", "people.signed_in", "principal", {"step": "factor"}),
)


def build() -> list[str]:
    """Once: a database that has a practice check already, or a server, gets nothing."""
    if not practice() or by_email("admin@haifa.example") is None:
        return []
    done = []
    for key in SCHOOLS:
        admin = by_email(f"admin@{key}.example")
        with db.school(admin) as c:
            if c.execute("select 1 as there from safety.sweep where by_uid = 'practice'").fetchone():
                continue
            for who, what, whom, detail in LINES:
                me = by_email(f"{who}@{key}.example")
                target = by_email(f"{whom}@{key}.example")
                events.audit(c, me, what, target.uid if target else whom, practice="yes", **detail)
            c.execute("insert into safety.sweep (school_id, at, dry, by_uid, due, total) values (%s, now() - %s, true, 'practice', %s, 0)",
                      (admin.school_id, timedelta(days=400), Jsonb({})))
        done.append(key)
    return done
