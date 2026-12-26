"""What module 7 does for the others: ask("languages.of", c, person_id, stand_in="en")"""
from __future__ import annotations

import psycopg

THREE = ("en", "he", "ar")


def of(c: psycopg.Connection, person_id: object) -> str:
    """The language in which this person reads the pages and the avatar speaks to him: en, he or ar.
    What he chose on the page "Languages"; else the language of the person, if it is one of the three; else that of the school; else English.
    `c` is a connection of his school: a person of another school is not found, and gets English."""
    row = c.execute("""select (select language from languages.choice where person_id = p.id) as chosen, p.language as own, s.language as school
                       from core.person p join core.school s on s.id = p.school_id where p.id = %s""", (person_id,)).fetchone()
    return next((v for v in (row or {}).values() if v in THREE), "en")


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """Everything module 7 holds about a person: the language he chose, and when."""
    row = c.execute("select language, at from languages.choice where person_id = %s", (person_id,)).fetchone()
    return {"language": row["language"], "chosen_at": row["at"].isoformat()} if row else {}
