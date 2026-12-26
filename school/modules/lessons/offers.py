"""What lessons (module 21) does for the others: docs/school/CONTRACTS.md.

    ask("lessons.for_door", c, "lesson:<id>", "0.5", "en", ["set-1"], stand_in=None)
"""
from __future__ import annotations

import re

import psycopg


def for_door(c: psycopg.Connection, topic: str, level: str, language: str, set_ids: list[str]) -> dict | None:
    """An approved lesson in the form `Lesson` of trainer/contract/openapi.json, made from one of these sets, or None. Never a draft: without
    approval nobody can start a lesson. `topic` is "lesson:<id>", a topic code such as "integers.add", or words of the title."""
    if not set_ids:
        return None
    base = """select l.body from core.lesson l join lessons.made m on m.lesson_id = l.id
              where l.state = 'approved' and m.set_id = any(%(sets)s) and (l.language = %(language)s or %(language)s = '')"""
    values = {"sets": list(set_ids), "language": language or ""}
    if (m := re.fullmatch(r"lesson:([0-9a-fA-F-]{36})", topic.strip())):
        row = c.execute(f"{base} and l.id = %(id)s", values | {"id": m[1]}).fetchone()
    else:
        row = c.execute(f"{base} and (m.topic = %(topic)s or l.title ilike %(like)s) order by l.approved_at desc limit 1",
                        values | {"topic": topic.strip(), "like": f"%{topic.strip()}%"}).fetchone()
    return row["body"] if row else None


def export_person(c: psycopg.Connection, person_id: str) -> dict:
    """Everything this part holds about one person: the lessons he made, the versions he saved, and what he said as a maths teacher."""
    made = c.execute("select lesson_id, set_name, book, first_page, last_page from lessons.made where made_by = %s", (person_id,)).fetchall()
    saved = c.execute("select lesson_id, n, why, at from lessons.version where person_id = %s order by at", (person_id,)).fetchall()
    said = c.execute("select lesson_id, verdict, remark, looked, at from lessons.review where person_id = %s order by at", (person_id,)).fetchall()
    return {"lessons_made": made, "versions_saved": saved, "reviews": said}
