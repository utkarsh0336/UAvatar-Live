"""What module 11 (links) offers the others. The list of all offers: docs/school/CONTRACTS.md."""
from __future__ import annotations

import psycopg


def export_person(c: psycopg.Connection, person_id: object) -> dict:
    """The id that another program gives this person (OneRoster sourcedId), if a list brought one."""
    row = c.execute("select sourced_id from links.outside where person_id = %s", (str(person_id),)).fetchone()
    return {"links": {"outside_id": row["sourced_id"]}} if row else {}
