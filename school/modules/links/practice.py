"""Practice data of module 11: once in a new practice database, never on a server.

Each practice school whose licence has the interface gets two keys that are marked as practice: one that works (for an invented timetable program) and one that was revoked.
Their secrets are random and shown to nobody: to try the interface, the office makes a key of its own on the page, which shows it once.
The settings for Google and Microsoft stay empty: the page shows them as "account needed", which is the truth.
"""
from __future__ import annotations

from datetime import timedelta

from school import db, events
from school.people import by_email
from school.settings import practice

from .keys import make


def build() -> bool:
    if not practice():
        return False
    done = False
    for key in ("haifa", "cedar"):  # Bergen has no interface in its licence (module 12), so it has no key
        office = by_email(f"admin@{key}.example")
        if office is None:
            continue
        with db.school(office) as c:
            if c.execute("select 1 from links.key limit 1").fetchone():
                continue
            for name, scopes, days, revoked in (("Timetable program (practice)", ["classes.read", "students.read"], 180, False),
                                                ("Old library program (practice)", ["classes.read"], 30, True)):
                _, prefix, hashed = make()
                row = c.execute("""insert into links.key (school_id, name, prefix, hash, scopes, expires_at, made_by, made_by_name, practice, revoked_at, revoked_by_name, revoked_why)
                                   values (%s, %s, %s, %s, %s, now() + %s, %s, %s, true, case when %s then now() end, case when %s then %s else '' end, case when %s then 'office' else '' end)
                                   returning id""",
                                (office.school_id, name, prefix, hashed, scopes, timedelta(days=days), office.id, office.name, revoked, revoked, office.name, revoked)).fetchone()
                events.audit(c, office, "key.made", str(row["id"]), name=name, scopes=scopes, days=days, per_minute=60, by="practice")
            done = True
    return done
