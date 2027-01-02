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
    (quizzes, reports, offline, assistant, camera, api, avatars, knowledge_office). An ended licence closes new lessons, never old data."""
    return rules.allows(c, school_id, what)


def switched(c: psycopg.Connection, school_id: object, key: str) -> bool:
    """Only the switch itself, without the plan: True when UAvatar switched it on for this school."""
    return rules.switched(c, school_id, key)


def state(c: psycopg.Connection, school_id: object) -> dict[str, Any]:
    """`{"state": none|future|active|ending|ended, "plan", "until", "seats", "students", "open_until", "days", "practice"}`, without a price. `days`: until it ends, below zero after it."""
    return rules.summary(c, school_id)


def closed_call(c: psycopg.Connection, school_id: object, method: str, address: str) -> tuple[str, str] | None:
    """For the door of the service only (um/gate.py): (code, function) when the plan of the school does not open this call."""
    return rules.refusal(c, school_id, method, address)


def call_of(method: str, address: str) -> tuple[str, bool] | None:
    """For the same door: (function, whether an ended licence closes it too), without a look into the database. Two calls with the same pair get the same answer from `closed_call`."""
    return rules.call_of(method, address)


def hidden_pages(c: psycopg.Connection, school_id: object) -> dict[str, set[str]]:
    """The pages that show nothing because the plan does not have their function: {"te": {"reports", "tips"}}."""
    away: dict[str, set[str]] = {}
    for key, pages in rules.PAGES.items():
        if rules.closed(c, school_id, key):
            for module, names in pages.items():
                away.setdefault(module, set()).update(names)
    return away


def no_new_student(c: psycopg.Connection, school_id: object) -> str:
    """Before one more student is added or comes back: "" (there is room), "no_seats" (every place of the licence is taken) or "licence_over"."""
    return rules.no_new_student(c, school_id)
