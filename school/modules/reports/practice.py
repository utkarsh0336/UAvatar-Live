"""Practice data of module 6: once in a new practice database, never on a server, never in the tests (they make their own).

The two practice schools of demo.py get a practice term of six weeks before the day before yesterday (term.py), so that the reports have something to count:
the level of a topic needs five answers, and the trustee sees only groups of ten. Every name and answer is invented. The lesson of yesterday stays as it is.
"""
from __future__ import annotations

from school import db, demo
from school.people import by_email
from school.settings import practice

from .term import MARK, term


def build() -> list[str]:
    """Returns the schools that got a term now; a school that has one already gets nothing."""
    if not practice():
        return []
    done = []
    for key in demo.SCHOOLS:
        teacher = by_email(f"teacher@{key}.example")
        if teacher is None:
            continue
        with db.school_by_id(teacher.school_id) as c:
            if c.execute("select 1 as there from core.event where kind = 'answer.given' and data->>'question' like %s limit 1", (f"{MARK}%",)).fetchone():
                continue
            term(c, teacher.school_id)
            done.append(key)
    return done
