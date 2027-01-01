"""Lessons with the AI teacher that are planned already follow the timetable of the office (module 18, masters/days.py): to another hour, to who stands in, or away."""
from __future__ import annotations

from datetime import datetime

import psycopg


def replan(c: psycopg.Connection, class_id: object, subject_id: object, since: datetime, until: datetime, *, to: datetime | None = None, drop: bool = False,
           teacher: object = None, of: object = None) -> int:
    """The planned lessons of this class in this subject from `since` to before `until` (of: only those of this teacher) get the time `to`, or the teacher `teacher`; drop: they do not take place.
    What has begun is never touched. Returns how many it were. Only for a caller that has looked at the rights: the office of this school."""
    find = """class_id = %(class)s and subject_id = %(subject)s and state = 'planned' and planned_at >= %(since)s and planned_at < %(until)s and (%(of)s::uuid is null or teacher_id = %(of)s::uuid)"""
    values = {"class": str(class_id), "subject": str(subject_id), "since": since, "until": until, "of": of and str(of), "to": to, "teacher": teacher and str(teacher)}
    if drop:
        return c.execute(f"update core.session set state = 'ended', ended_at = now() where {find}", values).rowcount
    if to:
        return c.execute(f"update core.session set planned_at = %(to)s where {find}", values).rowcount
    return c.execute(f"update core.session set teacher_id = %(teacher)s where {find}", values).rowcount if teacher else 0
