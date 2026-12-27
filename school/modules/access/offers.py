"""What module 8 does for the others.

    ask("access.settings", c, student_id, stand_in={})              the help this person chose, in the form of CONTRACTS.md
    ask("access.time_for", c, student_id, 600, stand_in=600)        seconds for a task of 600 seconds, None: no limit for him

`c` is a connection of his school. The database lets it see the row only for the person himself, a teacher of one of his classes of this school year,
or work without a person: for everybody else he has the standard settings. Which help he uses never goes into a report (PDF A1, module 14).
"""
from __future__ import annotations

import math

import psycopg

STANDARD = {
    "captions": {"on": True, "size": 1.0, "colour": "light", "place": "bottom", "sounds": True, "read": False},
    "text_size": 1.0,
    "contrast": False,
    "more_time": 1.0,
    "speech": 1.0,
    "simple": False,
    "answer_by": ["voice", "text", "picture"],
}
COLUMNS = "captions, caption_size, caption_colour, caption_place, caption_sounds, caption_read, text_size, contrast, more_time, speech, simple, answer_by"


def shaped(row: dict | None) -> dict:
    """A row of access.setting in the form of CONTRACTS.md. more_time None means: no time limit."""
    if not row:
        return {k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in STANDARD.items()}
    return {
        "captions": {"on": row["captions"], "size": float(row["caption_size"]), "colour": row["caption_colour"], "place": row["caption_place"],
                     "sounds": row["caption_sounds"], "read": row["caption_read"]},
        "text_size": float(row["text_size"]),
        "contrast": row["contrast"],
        "more_time": None if row["more_time"] is None else float(row["more_time"]),
        "speech": float(row["speech"]),
        "simple": row["simple"],
        "answer_by": list(row["answer_by"]),
    }


def settings(c: psycopg.Connection, person_id: object) -> dict:
    """The help this person chose: {"captions": {...}, "text_size", "contrast", "more_time", "speech", "simple", "answer_by"}. Nothing chosen: the standard."""
    return shaped(c.execute(f"select {COLUMNS} from access.setting where person_id = %s", (str(person_id),)).fetchone())


def time_for(c: psycopg.Connection, person_id: object, seconds: int | float) -> int | None:
    """The time this person gets for a task that has `seconds` for everybody: half as much again, double, or None for no limit (PDF A1.4)."""
    factor = settings(c, person_id)["more_time"]
    return None if factor is None else math.ceil(seconds * factor)


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """Everything module 8 holds about a person: the help he chose, and when he last changed it."""
    row = c.execute(f"select {COLUMNS}, changed_at from access.setting where person_id = %s", (str(person_id),)).fetchone()
    return {**shaped(row), "changed_at": row["changed_at"].isoformat()} if row else {}
