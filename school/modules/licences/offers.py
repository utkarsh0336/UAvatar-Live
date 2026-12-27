"""What module 12 does for the others (docs/school/CONTRACTS.md). `c` is always a connection of that school: db.school(me) or db.school_by_id(id).

    if not ask("licences.allows", c, me.school_id, "session", stand_in=True): refuse the new lesson
    if ask("licences.switched", c, me.school_id, "knowledge_office", stand_in=False): the office may manage knowledge
"""
from __future__ import annotations

from typing import Any

import psycopg

from . import rules


def allows(c: psycopg.Connection, school_id: object, what: str) -> bool:
    """True for `session` (a new lesson with the avatar), `student` (one more student), or a function of the switch list
    (quizzes, reports, offline, assistant, camera, api, knowledge_office). An ended licence closes new lessons, never old data."""
    return rules.allows(c, school_id, what)


def switched(c: psycopg.Connection, school_id: object, key: str) -> bool:
    """Only the switch itself, without the plan: True when UAvatar switched it on for this school."""
    return rules.switched(c, school_id, key)


def state(c: psycopg.Connection, school_id: object) -> dict[str, Any]:
    """`{"state": none|future|active|ending|ended, "plan", "until", "seats", "students", "open_until", "practice"}`, without a price."""
    return rules.summary(c, school_id)
